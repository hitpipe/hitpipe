"""Capture Linux observations of Processing and the two-process fixture lab."""
import argparse
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import signal
import struct
import subprocess
import time

TRACE = "execve,openat,read,write,close,exit_group"
FIX = Path("testdata/valid.json")
MAX = 1 << 20


def observed(probe, label):
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        try:
            value = probe()
        except (FileNotFoundError, ProcessLookupError):
            value = None
        if value:
            return value
        time.sleep(0.012)
    raise RuntimeError(f"not observed: {label}")


def child(tracer, binary):
    def probe():
        pids = Path(f"/proc/{tracer.pid}/task/{tracer.pid}/children").read_text().split()
        return next((int(p) for p in pids if os.readlink(f"/proc/{p}/exe") == str(binary)), None)
    return observed(probe, binary)


def fds(pid):
    result = {}
    for fd in sorted(Path(f"/proc/{pid}/fd").iterdir()):
        try:
            result[fd.name] = os.readlink(fd)
        except FileNotFoundError:
            continue
    return result


def sample(pid, phase):
    stats = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
    ps = subprocess.check_output(
        ["ps", "-p", str(pid), "-o", "pid,ppid,nlwp,rss,vsz,time,stat,comm"], text=True
    )
    return {"phase": phase, "pid": pid, "ps": ps.strip(), "fd": fds(pid),
            "utime_ticks": int(stats[11]), "stime_ticks": int(stats[12])}


class Descriptor:
    def __init__(self, resources, fd):
        self.fd = fd
        resources.callback(self.close)

    def close(self):
        if self.fd is not None:
            fd, self.fd = self.fd, None
            os.close(fd)


def open_pipe(resources):
    read_end, write_end = os.pipe()
    return Descriptor(resources, read_end), Descriptor(resources, write_end)


def signal_group(proc, sig):
    try:
        os.killpg(proc.pid, sig)
    except ProcessLookupError:
        pass


def stop_process(proc):
    if proc.returncode is not None and proc.returncode >= 0:
        return  # strace has already waited for the traced command.
    signal_group(proc, signal.SIGTERM)
    try:
        proc.wait(timeout=1)
    except subprocess.TimeoutExpired:
        pass
    finally:
        # Also stop a tracee if the tracer exited before its process group.
        signal_group(proc, signal.SIGKILL)
        proc.wait(timeout=5)


class Lab:
    def __init__(self, output, binaries):
        self.out, self.cli = output, binaries / "processing-contractcheck"
        self.demo = binaries / "processing-fixture-ipc"
        self.commands = {}
        output.mkdir(parents=True, exist_ok=True)

    def start(self, resources, name, cmd, *, stdin=None, stdout=None, delays=()):
        args = ["strace", "-f", "-ttt", "-yy", "-s", "64", "-e", f"trace={TRACE}"]
        for delay in delays:
            args.extend(["-e", f"inject={delay}"])
        args.extend(["-o", str(self.out / f"{name}.trace"), "--", *map(str, cmd)])
        with (self.out / f"{name}.stdout").open("wb") as log, (self.out / f"{name}.stderr").open("wb") as err:
            handle = subprocess.Popen(args, stdin=stdin, stdout=log if stdout is None else stdout,
                                      stderr=err, close_fds=True, start_new_session=True)
            resources.callback(stop_process, handle)
        self.commands[name] = {"argv": args, "command": shlex.join(args), "cwd": str(Path.cwd()),
                               "tracer_pid": handle.pid}
        return handle

    def finish(self, name, proc, expected, *, timeout=12):
        result = proc.wait(timeout=timeout)
        stdout = (self.out / f"{name}.stdout").read_text()
        stderr = (self.out / f"{name}.stderr").read_text()
        self.commands[name]["exit"] = result
        assert result == expected, (name, result, expected, stderr)
        return stdout, stderr

    def trace(self, name):
        return (self.out / f"{name}.trace").read_text()

    def observe_cli(self):
        name = "cli-observation"
        with ExitStack() as resources:
            proc = self.start(resources, name, [self.cli, "-fixture", FIX, "-format", "json"],
                              delays=("execve:delay_exit=330ms", "read:delay_enter=550ms"))
            pid = child(proc, self.cli)
            first = sample(pid, "после execve, задержка выхода")
            assert str(FIX.resolve()) not in first["fd"].values()
            observed(lambda: str(FIX.resolve()) in fds(pid).values(), "fixture fd")
            reading = sample(pid, "открытая fixture, задержка перед read")
            out, _ = self.finish(name, proc, 0)
            assert json.loads(out)["status"] == "VALID"
            final = {"phase": "после завершения", "pid": pid, "exit": proc.returncode,
                     "proc_exists": Path(f"/proc/{pid}").exists()}
            assert not final["proc_exists"]
            return [first, reading, final]

    def file_cases(self):
        missing = self.out / "missing.invalid"
        directory = self.out / "directory.invalid"
        directory.mkdir(exist_ok=True)
        large = self.out / "oversize.invalid"
        with large.open("wb") as size_fixture:
            size_fixture.truncate(MAX + 2)
        typed = self.out / "typed.invalid"
        typed.write_text('{"policy":{"config_id":"synthetic"},"facts":{"amount_total":"invalid"}}')
        bad_utf8 = self.out / "utf8.invalid"
        bad_utf8.write_bytes(b'{"policy":{"config_id":"\xff"}}')
        null_root = self.out / "null.invalid"
        null_root.write_bytes(b" \nnull\t")
        outcomes = {}
        for case, path, expected, diagnostic in [
            ("normal", FIX, 0, "VALID"),
            ("open-error", missing, 2, "FIXTURE_UNAVAILABLE"),
            ("read-error", directory, 2, "FIXTURE_SIZE_OR_READ"),
            ("typed-error", typed, 2, "INVALID_JSON_SHAPE"),
            ("invalid-utf8", bad_utf8, 2, "INVALID_JSON"),
            ("null-root", null_root, 2, "INVALID_JSON"),
            ("early-size-exit", large, 2, "FIXTURE_SIZE_OR_READ"),
        ]:
            name = f"file-{case}"
            with ExitStack() as resources:
                proc = self.start(resources, name, [self.cli, "-fixture", path, "-format", "json"])
                stdout, stderr = self.finish(name, proc, expected)
                if expected:
                    assert stdout == "" and diagnostic in stderr, (case, stdout, stderr)
                else:
                    assert json.loads(stdout)["status"] == diagnostic
                relevant = [line for line in self.trace(name).splitlines()
                            if str(path) in line or str(path.resolve()) in line]
                opens = sum("openat(" in line and " = -" not in line for line in relevant)
                closes = sum("close(" in line for line in relevant)
                assert opens == closes == (2 if expected == 0 else 0 if case == "open-error" else 1), relevant
                reads = [line for line in relevant if "read(" in line]
                if case == "read-error":
                    assert any("EISDIR" in line for line in reads), relevant
                if case == "early-size-exit":
                    amounts = [int(m[1]) for line in reads if (m := re.search(r" = (\d+)$", line))]
                    assert sum(amounts) == MAX + 1, (sum(amounts), relevant)
                outcomes[case] = {"stdout_bytes": len(stdout.encode()), "diagnostic": diagnostic,
                                  "exit": expected, "opens": opens, "closes": closes}
        return outcomes

    def pair(self, case, *, keep_writer=False, close_receiver=False):
        with ExitStack() as resources:
            reader, writer = open_pipe(resources)
            extra = Descriptor(resources, os.dup(writer.fd)) if keep_writer else None
            receive, send = f"{case}-receive", f"{case}-send"
            rx = self.start(resources, receive, [self.demo, "receive", *(["-limit", "1"] if close_receiver else [])], stdin=reader.fd)
            reader.close()
            rx_pid = child(rx, self.demo)
            tx = self.start(resources, send, [self.demo, "send", "-chunk", "128", "-pause", "65ms",
                                   "-gap", "400ms", FIX, FIX], stdout=writer.fd)
            writer.close()
            tx_pid = child(tx, self.demo)
            rx_state, tx_state = sample(rx_pid, "receiver"), sample(tx_pid, "sender")
            pipe = rx_state["fd"]["0"]
            assert pipe.startswith("pipe:[") and tx_state["fd"]["1"] == pipe
            assert list(rx_state["fd"].values()).count(pipe) == list(tx_state["fd"].values()).count(pipe) == 1
            _, txerr = self.finish(send, tx, 2 if close_receiver else 0)
            result = {"pipe": pipe, "receiver": rx_state, "sender": tx_state}
            if extra is not None:
                assert Path(f"/proc/{rx_pid}").exists()
                result["after_sender_exit_extra_writer"] = sample(rx_pid, "sender gone, parent fd retained")
                result["parent_copy"] = os.readlink(f"/proc/self/fd/{extra.fd}")
                assert result["parent_copy"] == pipe
                extra.close()
            out, _ = self.finish(receive, rx, 0)
            count = 1 if close_receiver else 2
            assert out.count("sha256=") == count
            assert out.endswith(f"{'LIMIT' if close_receiver else 'EOF'} frames={count}\n")
            reads = [line for line in self.trace(receive).splitlines() if f"read(0<{pipe}>" in line]
            assert len(reads) >= (4 if close_receiver else 8), reads
            if close_receiver:
                assert "FRAME_WRITE: EPIPE" in txerr and "EPIPE" in self.trace(send)
            result.update(receiver_exit=rx.returncode, sender_exit=tx.returncode,
                          receiver_frames=count, read_calls_visible=len(reads))
            return result

    def malformed_frames(self):
        data = FIX.read_bytes()
        bad_utf8 = b'{"policy":{"config_id":"\xff"}}'
        null_root = b" \nnull\t"
        results = {}
        for case, payload, detail in [
            ("oversized", struct.pack(">I", MAX+1), "FRAME_SIZE"),
            ("half-header", bytes(2), "FRAME_TRUNCATED_HEADER"),
            ("half-body", struct.pack(">I", len(data)) + data[:len(data)//2], "FRAME_TRUNCATED_PAYLOAD"),
            ("invalid-utf8", struct.pack(">I", len(bad_utf8)) + bad_utf8, "FRAME_JSON"),
            ("null-root", struct.pack(">I", len(null_root)) + null_root, "FRAME_JSON"),
        ]:
            with ExitStack() as resources:
                reader, writer = open_pipe(resources)
                proc = self.start(resources, case, [self.demo, "receive"], stdin=reader.fd)
                reader.close()
                with os.fdopen(writer.fd, "wb", closefd=False) as stream:
                    stream.write(payload)
                writer.close()
                out, err = self.finish(case, proc, 2)
                assert out == "" and detail in err
                results[case] = {"exit": proc.returncode, "stdout_bytes": 0, "diagnostic": detail}
        return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--bin-dir", type=Path, required=True)
    parser.add_argument("--sha", required=True)
    args = parser.parse_args()
    lab = Lab(args.output.resolve(), args.bin_dir.resolve())
    result = {"source_sha": args.sha, "fixture_sha256": hashlib.sha256(FIX.read_bytes()).hexdigest(),
              "ticks_per_second": os.sysconf("SC_CLK_TCK"), "cli": lab.observe_cli(),
              "file": lab.file_cases(),
              "ipc": {"normal": lab.pair("ipc-normal"),
                      "keep-writer": lab.pair("ipc-keep-writer", keep_writer=True),
                      "close-receiver": lab.pair("ipc-close-receiver", close_receiver=True),
                      "invalid": lab.malformed_frames()}}
    (lab.out / "observations.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    (lab.out / "commands.json").write_text(json.dumps(lab.commands, indent=2) + "\n")
    print("Linux observations and assertions PASS")


if __name__ == "__main__":
    main()
