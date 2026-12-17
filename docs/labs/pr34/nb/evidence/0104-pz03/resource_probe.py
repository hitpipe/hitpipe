"""Observe the real Intake readiness reader with synthetic inputs on Linux."""

import argparse
from contextlib import contextmanager, nullcontext
import errno
import json
import os
from pathlib import Path
import resource
import tempfile
import threading
from types import SimpleNamespace
from unittest.mock import patch

import school_stripe_ingress as ingress

FIXTURE = b'{"fixture":"HIT-176"}\n'
CASES = ("ok", "missing", "wrap-error", "read-error", "early")
EXPECTED_ERROR = {
    "ok": None,
    "missing": "FileNotFoundError",
    "wrap-error": "OSError",
    "read-error": "OSError",
    "early": "ValueError",
}


def descriptors(pid="self"):
    targets = {}
    for entry in Path(f"/proc/{pid}/fd").iterdir():
        try:
            targets[int(entry.name)] = os.readlink(entry)
        except FileNotFoundError:
            # The descriptor used to enumerate /proc may already be gone.
            continue
    return targets


def emit(**data):
    print(json.dumps(data, sort_keys=True), flush=True)


def snapshot(phase):
    status = dict(line.split(":", 1) for line in Path("/proc/self/status").read_text().splitlines())
    cpu = resource.getrusage(resource.RUSAGE_SELF)
    emit(phase=phase, pid=os.getpid(), threads=int(status["Threads"]), rss=status["VmRSS"].strip(),
         user_cpu_us=round(cpu.ru_utime * 1_000_000), sys_cpu_us=round(cpu.ru_stime * 1_000_000),
         fd=descriptors())


@contextmanager
def fixture():
    with tempfile.TemporaryDirectory(prefix="hit176-file-") as name:
        directory = Path(name)
        ready = directory / "ready.json"
        ready.write_bytes(FIXTURE)
        ready.chmod(0o600)
        fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
        try:
            yield directory, ready, fd
        finally:
            os.close(fd)


def observe():
    opened, resume = threading.Event(), threading.Event()
    original = os.fdopen

    def paused_open(*args, **kwargs):
        source = original(*args, **kwargs)
        opened.set()
        if not resume.wait(5):
            source.close()
            raise TimeoutError("observation timed out")
        return source

    with fixture() as (_, _, fd):
        snapshot("start")
        result = []
        with patch.object(ingress.os, "fdopen", paused_open):
            reader = threading.Thread(target=lambda: result.append(ingress.private_file(fd, "ready.json")))
            reader.start()
            try:
                if not opened.wait(5):
                    raise TimeoutError("file was not observed")
                snapshot("file-open")
            finally:
                resume.set()
                reader.join(5)
        if result != [FIXTURE]:
            raise AssertionError("fixture not returned")
        snapshot("after-read")
    snapshot("before-exit")


def fail_read(*_args):
    raise OSError(errno.EIO, "synthetic read failure")


def run_case(case):
    real_fdopen = os.fdopen
    handed_off = []

    def fail_wrap(fd, *args, **kwargs):
        handed_off.append(fd)
        raise OSError(errno.EIO, "synthetic wrapper failure")

    @contextmanager
    def wrap_with_read_failure(*args, **kwargs):
        with real_fdopen(*args, **kwargs) as source:
            yield SimpleNamespace(fileno=source.fileno, read=fail_read)

    with fixture() as (directory, ready, fd):
        if case == "early":
            ready.chmod(0o644)
        name = "absent.json" if case == "missing" else ready.name
        wrappers = {"wrap-error": fail_wrap, "read-error": wrap_with_read_failure}
        wrapper = patch.object(ingress.os, "fdopen", wrappers[case]) if case in wrappers else nullcontext()
        output = directory / "result"
        before = descriptors()
        error = None
        try:
            with wrapper:
                data = ingress.private_file(fd, name)
            output.write_bytes(data)
        except (OSError, ValueError) as exc:
            error = type(exc).__name__
        after = descriptors()
        present = output.exists()
        content_ok = not present or output.read_bytes() == FIXTURE
        input_ok = ready.read_bytes() == FIXTURE
        ok = (before == after and error == EXPECTED_ERROR[case]
              and present == (case == "ok") and content_ok and input_ok)
        emit(case=case, pid=os.getpid(), error=error, output=present, input_unchanged=input_ok,
             output_content_ok=content_ok, fd_before=before, fd_after=after, pass_check=ok)

        # Clean up a descriptor leaked by the baseline after recording it.
        for leaked in handed_off:
            if leaked not in before and leaked in after:
                os.close(leaked)
        return ok


def main():
    p = argparse.ArgumentParser()
    p.add_argument("scenario", choices=("observe", "all", *CASES))
    scenario = p.parse_args().scenario
    if scenario == "observe":
        observe()
        return 0
    results = [run_case(case) for case in (CASES if scenario == "all" else (scenario,))]
    return 0 if all(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
