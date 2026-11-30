"""Run fixed-input experiments for Delivery execution models."""
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
import json
from multiprocessing import get_context
import os
from pathlib import Path
import platform
import sqlite3
import statistics
import sys
import tempfile
from threading import Barrier, Lock
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[6] / "deploy/edu/provider-demo"))
from provider_egress import json_data

WARMUPS = 2
REPEATS = 5
FILES = 24
FILE_SIZE = 2 * 1024 * 1024
PROFILE_REUSES = 1000
TRIALS = 100
LOCK_STEPS = 200_000


def transform(source):
    return json_data(json.loads(source))


def pool_transform(workers, inputs):
    with ProcessPoolExecutor(max_workers=workers, mp_context=get_context("spawn")) as pool:
        return list(pool.map(transform, inputs))


def pool_read(paths):
    with ThreadPoolExecutor(max_workers=4) as pool:
        return list(pool.map(Path.read_bytes, paths))


def shared_state(guarded):
    errors = 0
    with ThreadPoolExecutor(max_workers=2) as pool:
        for _ in range(TRIALS):
            start = Barrier(2, timeout=5)
            interleave = Barrier(2, timeout=5)
            lock = Lock()
            totals = {"stored": 0}

            def update():
                start.wait()
                if guarded:
                    with lock:
                        totals["stored"] += 1
                else:
                    before = totals["stored"]
                    interleave.wait()
                    totals["stored"] = before + 1

            first = pool.submit(update)
            second = pool.submit(update)
            first.result(timeout=10)
            second.result(timeout=10)
            errors += totals["stored"] != 2
    return errors


def prepare(source):
    reply = json.loads(source)
    return reply["id"], reply["status"], tuple(reply["labels"])


def lock_cost(guarded):
    value = 0
    if guarded:
        lock = Lock()
        for _ in range(LOCK_STEPS):
            with lock:
                value += 1
    else:
        for _ in range(LOCK_STEPS):
            value += 1
    return value


def project(record):
    identifier, status, labels = record
    return json_data({"id": identifier, "status": status, "labels": labels})


def measure(variants, expected):
    samples = {name: [] for name in variants}
    names = list(variants)
    for iteration in range(WARMUPS + REPEATS):
        start = iteration % len(names)
        for name in names[start:] + names[:start]:
            before = time.perf_counter_ns()
            value = variants[name]()
            elapsed = (time.perf_counter_ns() - before) / 1e6
            assert value == expected[name], name
            if iteration >= WARMUPS:
                samples[name].append(elapsed)
    return {name: {"ms": values, "median": statistics.median(values),
                   "min": min(values), "max": max(values)} for name, values in samples.items()}


def main():
    batch = [json_data({"id": index, "values": list(range(8000))}) for index in range(FILES)]
    logical = os.cpu_count() or 1
    variants = {"seq": lambda: list(map(transform, batch))}
    for workers in sorted({1, 2, 4, logical}):
        variants[f"pool{workers}"] = lambda n=workers: pool_transform(n, batch)
    cpu = measure(variants, dict.fromkeys(variants, batch))

    with tempfile.TemporaryDirectory(prefix="pr34-models-") as temporary:
        paths = [Path(temporary) / f"input-{i}.bin" for i in range(FILES)]
        data = [bytes((i,)) * FILE_SIZE for i in range(FILES)]
        for path, content in zip(paths, data, strict=True):
            path.write_bytes(content)
        io = measure({"seq": lambda: list(map(Path.read_bytes, paths)), "threads4": lambda: pool_read(paths)},
                     {"seq": data, "threads4": data})

    race = measure({"unguarded": lambda: shared_state(False), "locked": lambda: shared_state(True)},
                   {"unguarded": TRIALS, "locked": 0})
    cost = measure({"plain": lambda: lock_cost(False), "locked": lambda: lock_cost(True)},
                   {"plain": LOCK_STEPS, "locked": LOCK_STEPS})
    source = json_data({"id": "fixture", "status": "known", "labels": ["a", "b"], "items": list(range(300))})
    representation = prepare(source)
    expected = project(representation)
    profile = measure({"parse_each": lambda: [project(prepare(source)) for _ in range(PROFILE_REUSES)],
                       "prepared": lambda: [project(representation) for _ in range(PROFILE_REUSES)],
                       "prepare": lambda: [prepare(source) for _ in range(PROFILE_REUSES)]},
                      {"parse_each": [expected] * PROFILE_REUSES, "prepared": [expected] * PROFILE_REUSES,
                       "prepare": [representation] * PROFILE_REUSES})
    print(json.dumps({"environment": {"python": platform.python_version(), "platform": platform.platform(),
                                     "sqlite": sqlite3.sqlite_version, "logical": logical,
                                     "affinity": len(os.sched_getaffinity(0)), "cpu_max": Path("/sys/fs/cgroup/cpu.max").read_text().strip(),
                                     "warmups": WARMUPS, "repeats": REPEATS, "input_count": FILES,
                                     "cpu_input_bytes": sum(map(len, batch)), "io_bytes": FILES * FILE_SIZE,
                                     "race_trials": TRIALS, "unguarded_errors": TRIALS, "locked_errors": 0,
                                     "lock_steps": LOCK_STEPS, "profile_reuses": PROFILE_REUSES},
                      "cpu": cpu, "io": io, "race": race, "lock_cost": cost, "profile": profile}, indent=2))


if __name__ == "__main__":
    main()
