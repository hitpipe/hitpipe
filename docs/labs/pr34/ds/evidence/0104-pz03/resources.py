"""Measure local Linux resources with fixture data and no provider connections."""
import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import socket
import struct
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[6]
sys.path.insert(0, str(ROOT / "deploy/edu/provider-demo"))
from provider_egress import json_data, private_json
from test_provider_egress import EgressTests

FRAME_LIMIT = 256


def log(event, **details):
    print(json.dumps({"event": event, "pid": os.getpid(), **details}), flush=True)


def descriptors():
    result = {}
    for path in sorted(Path("/proc/self/fd").iterdir()):
        try:
            result[int(path.name)] = os.readlink(path)
        except FileNotFoundError:
            # The directory descriptor used by iterdir has already closed.
            continue
    return result


def snapshot(phase):
    fields = Path("/proc/self/status").read_text().splitlines()
    fds = descriptors()
    log("process", phase=phase, cpu_s=round(time.process_time(), 6),
        rss_kib=int(next(row.split()[1] for row in fields if row.startswith("VmRSS:"))),
        threads=int(next(row.split()[1] for row in fields if row.startswith("Threads:"))),
        fd_count=len(fds), fds=fds)


def lifecycle(path):
    snapshot("start")
    fixture = path / "delivery-fixture.json"
    fd = os.open(fixture, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(b'{"case":"readback"}')
    assert private_json(fixture) == {"case": "readback"}
    test = EgressTests()
    test.setUp()
    try:
        with fixture.open("rb") as stream, closing(test.app.database()) as db:
            assert db.execute("SELECT count(*) FROM created").fetchone() == (0,)
            assert test.app.handle("GET", "/binding", b"")[0] == 200
            snapshot("work")
            assert stream.read() == b'{"case":"readback"}'
        snapshot("pre_exit")
    finally:
        test.doCleanups()


def read_exact(connection, size, *, allow_eof=False):
    data = bytearray()
    while len(data) < size:
        part = connection.recv(min(3, size - len(data)))
        log("recv", fd=connection.fileno(), received=len(part))
        if not part:
            if not data and allow_eof:
                return None
            raise ValueError("truncated frame")
        data.extend(part)
    return data


def receive(connection):
    while (header := read_exact(connection, 4, allow_eof=True)) is not None:
        size = struct.unpack("!I", header)[0]
        if not 0 < size <= FRAME_LIMIT:
            raise ValueError("invalid frame size")
        record = json.loads(read_exact(connection, size))
        if not isinstance(record, dict):
            raise ValueError("expected JSON object")
        yield record


def frame(record):
    message = json_data(record)
    return struct.pack("!I", len(message)) + message


def exchange(case):
    sender, receiver = socket.socketpair()
    sender.settimeout(3)
    receiver.settimeout(3)
    child = os.fork()
    if child == 0:
        sender.close()
        records = []
        expected = {"oversize": "invalid frame size", "truncated": "truncated frame"}.get(case)
        error = None
        try:
            with receiver:
                log("receiver", case=case, fd=receiver.fileno(), fds=descriptors())
                if case != "receiver_closes":
                    records.extend(receive(receiver))
        except ValueError as exc:
            error = str(exc)
        log("receiver_closed", case=case, records=records, error=error, fds=descriptors())
        expected_records = [{"status": "created"}, {"status": "known"}] if case == "normal" else []
        os._exit(int(error != expected or records != expected_records))

    receiver.close()
    try:
        with sender:
            log("sender", case=case, child=child, fd=sender.fileno(), fds=descriptors())
            if case == "receiver_closes":
                assert sender.recv(1) == b""
                try:
                    sender.sendall(frame({"status": "created"}))
                except BrokenPipeError as exc:
                    log("send_after_peer_eof", errno=exc.errno, status="expected_failure")
                else:
                    raise AssertionError("write after peer closure succeeded")
            else:
                payload = {
                    "normal": frame({"status": "created"}) + frame({"status": "known"}),
                    "oversize": struct.pack("!I", FRAME_LIMIT + 1),
                    "truncated": frame({"status": "created"})[:-2],
                }[case]
                for start in range(0, len(payload), 2):
                    sender.sendall(payload[start:start + 2])
                sender.shutdown(socket.SHUT_WR)
                assert sender.recv(1) == b""
                log("sender_eof", case=case, sent=len(payload))
    finally:
        _, status = os.waitpid(child, 0)
        assert os.waitstatus_to_exitcode(status) == 0
        log("sender_closed", case=case, fds=descriptors(), child_exit=0)


def publish(root, case):
    staged = None
    try:
        directory = root / "missing" if case == "open_error" else root
        with tempfile.NamedTemporaryFile(dir=directory, prefix="staged-", delete=False) as stream:
            staged = Path(stream.name)
            stream.write(b'{"status":"known"}')
            log("stage_open", case=case, fd=stream.fileno(), fd_count=len(descriptors()), files=files(root))
            if case == "early_return":
                return "skipped"
            if case == "work_error":
                raise OSError("synthetic work failure")
            stream.flush()
            os.fsync(stream.fileno())
        staged.replace(root / "result.json")
        return "published"
    finally:
        if staged is not None:
            staged.unlink(missing_ok=True)


def files(root):
    return sorted(item.name for item in root.iterdir())


def verify_publication(root):
    result = root / "result.json"
    for case in ("success", "open_error", "work_error", "early_return"):
        result.write_bytes(b'{"status":"previous"}')
        fds_before, files_before = descriptors(), files(root)
        try:
            outcome = publish(root, case)
        except OSError as exc:
            outcome = type(exc).__name__
        expected = {"success": "published", "open_error": "FileNotFoundError",
                    "work_error": "OSError", "early_return": "skipped"}[case]
        data = json.loads(result.read_bytes())
        fds_after, files_after = descriptors(), files(root)
        assert fds_before == fds_after and files_before == files_after
        assert outcome == expected and data == {"status": "known" if case == "success" else "previous"}
        log("publication", case=case, outcome=outcome, before=len(fds_before), after=len(fds_after),
            files_before=files_before, files_after=files_after, result=data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("lifecycle", "exchange", "publication"))
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="pr34-resources-") as temporary:
        if args.phase == "lifecycle":
            lifecycle(Path(temporary))
        elif args.phase == "exchange":
            for name in ("normal", "oversize", "truncated", "receiver_closes"):
                exchange(name)
        else:
            verify_publication(Path(temporary))
    log("exit", status=0)
