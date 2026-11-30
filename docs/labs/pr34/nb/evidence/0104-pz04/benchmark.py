"""HIT-177: isolated CPU, file I/O, counter and reuse experiments."""

import argparse
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from functools import partial
from hashlib import sha256
import json
from multiprocessing import get_context
import os
from pathlib import Path
import platform
import sys
from tempfile import TemporaryDirectory
from threading import Lock
from time import perf_counter_ns

import school_stripe_ingress as ingress
from unsafe_counter import lost_updates

FILE_COUNT = 128
ROWS_PER_FILE = 96
BATCH_PASSES = 16
REUSES = 1_000
WARMUP = 2
SAMPLES = 5
CHUNK_SIZE = 16
RACE_TRIALS = 100
COUNTER_PASSES = 512


def fixture(number):
    return json.dumps({
        "index": number,
        "items": [
            {"sequence": index, "amount": number * 31 + index * 7, "count": index % 7 + 1,
             "public_id": f"lab-{number:03}-{index:03}"}
            for index in range(ROWS_PER_FILE)
        ],
    }, separators=(",", ":"), sort_keys=True).encode()


def prepare(payload):
    document = json.loads(payload, object_pairs_hook=ingress.unique_object)
    return (
        document["index"],
        tuple((row["sequence"], row["amount"], row["count"], row["public_id"])
              for row in document["items"]),
    )


def query(prepared):
    index, items = prepared
    return index, sum(amount * count for _, amount, count, _ in items), tuple(row[3] for row in items)


def parse_one(payload):
    return query(prepare(payload))


def sequential(payloads):
    return list(map(parse_one, payloads))


def parallel(pool, payloads):
    return list(pool.map(parse_one, payloads, chunksize=CHUNK_SIZE))


def read_batch(read, names):
    return list(map(read, names))


def threaded_read(pool, read, names):
    return list(pool.map(read, names))


def locked_counter(pool, partitions):
    counter = 0
    lock = Lock()

    def count(records):
        nonlocal counter
        for _ in records:
            with lock:
                counter += 1

    list(pool.map(count, partitions))
    return counter


def local_counter(pool, partitions):
    def count(records):
        local = 0
        for _ in records:
            local += 1
        return local

    return sum(pool.map(count, partitions))


def measure(operation, expected):
    warmup, raw = [], []
    for series, count in ((warmup, WARMUP), (raw, SAMPLES)):
        for _ in range(count):
            start = perf_counter_ns()
            result = operation()
            elapsed = perf_counter_ns() - start
            if result != expected:
                raise AssertionError("result or order differs from reference")
            series.append(elapsed)
    return {"warmup_ns": warmup, "samples_ns": raw}


def cpu_series(data, workers):
    batch = data * BATCH_PASSES
    expected = sequential(batch)
    results = {"sequential": measure(lambda: sequential(batch), expected)}
    for count in workers:
        start = perf_counter_ns()
        with ProcessPoolExecutor(max_workers=count, mp_context=get_context("spawn")) as pool:
            first = parallel(pool, batch)
            startup_and_first_ns = perf_counter_ns() - start
            if first != expected:
                raise AssertionError("first pool invocation differs from reference")
            result = measure(lambda: parallel(pool, batch), expected)
        results[str(count)] = {**result, "startup_and_first_ns": startup_and_first_ns}
    return results


def io_series(directory, names, expected):
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
    try:
        read = partial(ingress.private_file, fd)
        results = {"sequential": measure(lambda: read_batch(read, names), expected)}
        for count in (2, 4, 8):
            with ThreadPoolExecutor(max_workers=count) as pool:
                results[str(count)] = measure(lambda: threaded_read(pool, read, names), expected)
        return results
    finally:
        os.close(fd)


def split(work):
    return work[::2], work[1::2]


def counter_series(data):
    with ThreadPoolExecutor(max_workers=2) as pool:
        small = split(data)
        counts = {
            name: [operation(pool, small) for _ in range(RACE_TRIALS)]
            for name, operation in (("unsafe", lost_updates), ("lock", locked_counter), ("local", local_counter))
        }
        if any(count != len(data) for name in ("lock", "local") for count in counts[name]):
            raise AssertionError("corrected counter violates the invariant")
        if counts["unsafe"] != [len(data) // 2] * RACE_TRIALS:
            raise AssertionError("the controlled schedule did not produce the expected loss")
        work = data * COUNTER_PASSES
        partitions = split(work)
        cost = {
            name: measure(lambda: operation(pool, partitions), len(work))
            for name, operation in (("lock", locked_counter), ("local", local_counter))
        }
    return {"trial_expected": len(data), "trial_counts": counts, "cost_updates": len(work), "cost": cost}


def reuse_series(payload):
    ready = prepare(payload)
    expected = [query(ready)] * REUSES
    return {
        "reuses": REUSES,
        "reparse": measure(lambda: [parse_one(payload) for _ in range(REUSES)], expected),
        "prepared": measure(lambda: [query(ready) for _ in range(REUSES)], expected),
        "prepare_once": measure(lambda: prepare(payload), ready),
    }


def environment():
    return {
        "python": platform.python_version(), "kernel": platform.release(), "arch": platform.machine(),
        "logical_cpus": os.cpu_count(), "cpu_affinity": sorted(os.sched_getaffinity(0)),
        "cpu_max": (Path("/sys/fs/cgroup/cpu.max").read_text().strip()),
        "memory_max": (Path("/sys/fs/cgroup/memory.max").read_text().strip()),
        "clock": "perf_counter_ns", "storage": "temporary directory on container writable layer",
        "cache": "file creation, preload and warm-ups; no page cache drop",
    }


def run():
    env = environment()
    workers = sorted({1, 2, 4, len(env["cpu_affinity"])})
    if len(env["cpu_affinity"]) < 3:
        raise RuntimeError("a benchmark requires at least three available logical CPUs")
    names = [f"{index:04}.json" for index in range(FILE_COUNT)]
    with TemporaryDirectory(prefix="hit177-") as name:
        directory = Path(name)
        corpus = [fixture(index) for index in range(FILE_COUNT)]
        if max(map(len, corpus)) > ingress.MAX_METADATA:
            raise AssertionError("fixture exceeds the readiness reader's size limit")
        for path, payload in zip((directory / base for base in names), corpus):
            path.write_bytes(payload)
            path.chmod(0o600)
        data = [(directory / base).read_bytes() for base in names]
        if data != corpus:
            raise AssertionError("fixtures were not read back correctly")
        return {
            "environment": env,
            "fixture": {"files": len(data), "bytes": sum(map(len, data)),
                        "sha256": sha256(b"".join(data)).hexdigest(),
                        "cpu_items": len(data) * BATCH_PASSES, "chunk_size": CHUNK_SIZE},
            "cpu": cpu_series(data, workers),
            "io": io_series(directory, names, data),
            "counter": counter_series(data),
            "reuse": reuse_series(data[0]),
        }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path)
    output = parser.parse_args().output
    result = json.dumps(run(), indent=2, sort_keys=True) + "\n"
    if output:
        output.write_text(result)
    else:
        sys.stdout.write(result)


if __name__ == "__main__":
    main()
