"""Run local Stripe readiness file paths with two isolated I/O faults."""

import argparse
from collections import Counter
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass
import errno
import gc
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import threading
import tracemalloc
from types import SimpleNamespace
from unittest.mock import patch

import school_stripe_ingress as ingress

FIXTURE = b'{"lab":"HIT-178","readiness":"synthetic"}\n'
SCENARIOS = ("success", "missing", "partial-eio")


@dataclass(frozen=True)
class Observation:
    scenario: str
    error: str | None
    errno: int | None
    prefix_bytes: int
    file_intact: bool
    output_bytes: int
    fd_restored: bool
    threads_restored: bool
    files_restored: bool


def fd_map():
    mapping = {}
    for entry in Path("/proc/self/fd").iterdir():
        try:
            mapping[int(entry.name)] = os.readlink(entry)
        except FileNotFoundError:
            continue
    return mapping


def runtime_state():
    gc.collect()
    stats = dict(line.split(":", 1) for line in Path("/proc/self/status").read_text().splitlines())
    return {
        "pid": os.getpid(), "fd": fd_map(), "threads": int(stats["Threads"]),
        "rss": stats["VmRSS"].strip(), "tracemalloc_bytes": tracemalloc.get_traced_memory()[0],
    }


@contextmanager
def fixture_at(root):
    ready = root / "ready.json"
    ready.write_bytes(FIXTURE)
    ready.chmod(0o600)
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
    try:
        yield fd
    finally:
        os.close(fd)


def run_case(root, fd, scenario):
    ready = root / "ready.json"
    output = root / "result"
    before = fd_map()
    threads = threading.active_count()
    files = set(root.iterdir())
    prefixes = []
    original = os.fdopen

    @contextmanager
    def partial_reader(raw_fd, mode, *args, **kwargs):
        with original(raw_fd, mode, 0, *args, **kwargs) as source:
            def read(_size):
                prefixes.append(len(source.read(8)))
                raise OSError(errno.EIO, "synthetic failure after first fragment")

            yield SimpleNamespace(fileno=source.fileno, read=read)

    name = "absent.json" if scenario == "missing" else ready.name
    replacement = patch.object(ingress.os, "fdopen", partial_reader) if scenario == "partial-eio" else nullcontext()
    error, error_number = None, None
    try:
        with replacement:
            result = ingress.private_file(fd, name)
        output.write_bytes(result)
    except OSError as exc:
        error, error_number = type(exc).__name__, exc.errno

    present = output.is_file()
    result = output.read_bytes() if present else b""
    if present:
        output.unlink()
    if present and result != FIXTURE:
        raise AssertionError("published bytes differ from fixture")
    intact = ready.read_bytes() == FIXTURE and (ready.stat().st_mode & 0o777) == 0o600
    return Observation(scenario, error, error_number, sum(prefixes), intact, len(result),
                       before == fd_map(), threads == threading.active_count(),
                       files == set(root.iterdir()))


def matches(observation):
    expected = {
        "success": (None, None, 0, len(FIXTURE)),
        "missing": ("FileNotFoundError", errno.ENOENT, 0, 0),
        "partial-eio": ("OSError", errno.EIO, 8, 0),
    }[observation.scenario]
    actual = (observation.error, observation.errno, observation.prefix_bytes, observation.output_bytes)
    return actual == expected and all((observation.file_intact, observation.fd_restored,
                                       observation.threads_restored, observation.files_restored))


def diagnostic(root, trials):
    tracemalloc.start()
    with fixture_at(root) as fd:
        if not matches(run_case(root, fd, "success")):
            raise AssertionError("warmup failed")
        before = runtime_state()
        counts = Counter()
        samples = {}
        for _ in range(trials):
            for scenario in SCENARIOS:
                result = run_case(root, fd, scenario)
                samples.setdefault(scenario, result.__dict__)
                counts[scenario] += int(matches(result))
        after = runtime_state()
    final = runtime_state()
    success = all(counts[name] == trials for name in SCENARIOS) and before["fd"] == after["fd"]
    expected_final = {n: path for n, path in after["fd"].items() if int(n) != fd}
    success = success and final["fd"] == expected_final
    return {
        "trials_per_scenario": trials, "fixture_bytes": len(FIXTURE),
        "passed": dict(counts), "observation_samples": samples, "process_start": before,
        "after_trials": after, "after_directory_close": final, "all_expected": success,
    }


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--trials", type=int, default=50)
    p.add_argument("--directory", type=Path)
    args = p.parse_args()
    if args.trials < 1:
        p.error("--trials must be positive")
    if args.directory:
        args.directory.mkdir()
        result = diagnostic(args.directory, args.trials)
    else:
        with TemporaryDirectory(prefix="hit178-") as tmp:
            result = diagnostic(Path(tmp), args.trials)
    json.dump(result, sys.stdout, sort_keys=True, indent=2)
    print()
    return 0 if result["all_expected"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
