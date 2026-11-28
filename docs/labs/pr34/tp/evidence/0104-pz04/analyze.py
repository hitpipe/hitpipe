#!/usr/bin/env python3
"""Convert the recorded HIT-167 sample rows into reviewable statistics."""
import csv
import json
import re
import statistics
import sys
from collections import defaultdict
from pathlib import Path

root = Path(sys.argv[1])
raw = (root / "samples.log").read_text()
series, metadata, warm = defaultdict(list), {}, defaultdict(list)
for row in csv.reader(line for line in raw.splitlines() if line.startswith("sample,")):
    _, name, mode, workers, warming, _, items, byte_count, elapsed_ns = row
    key = (name, mode, int(workers))
    metadata[key] = (int(items), int(byte_count))
    (warm if warming == "true" else series)[key].append(int(elapsed_ns))

assert all(len(xs) == 7 and len(warm[key]) == 2 for key, xs in series.items())
ordered = ("cpu", "io", "summary", "projection")
rows = []
for key, samples in sorted(series.items(), key=lambda e: (ordered.index(e[0][0]), 0 if e[0][1] in {"sequential", "copy", "mutex"} else 1, e[0][2])):
    name, mode, p = key
    minimum, median, maximum = min(samples), statistics.median(samples), max(samples)
    items, byte_count = metadata[key]
    row = dict(experiment=name, variant=mode, workers=p, items=items, bytes=byte_count,
               warmup_ns=warm[key], samples_ns=samples, min_ms=minimum / 1e6,
               median_ms=median / 1e6, max_ms=maximum / 1e6, relative_range_pct=100 * (maximum - minimum) / median)
    if name == "cpu":
        speedup = statistics.median(series[("cpu", "sequential", 1)]) / median
        row.update(speedup=speedup, efficiency=speedup/p,
                   effective_serial_fraction=(1/speedup - 1/p)/(1-1/p) if p > 1 else None)
    if name == "io":
        row["mib_per_second"] = byte_count / (1024**2) / (median / 1e9)
    rows.append(row)

negative = (root / "race-frequency.log").read_text()
detector_log = (root / "race-negative.log").read_text()
m = re.search(r"unsafe violations=(\d+)/(\d+)", negative)
assert m
negative_count = int(m[1])
assert negative_count == len(re.findall(r"\bviolation=true", negative))
safe_rows = re.findall(r"^safe round=.* mode=(\w+) .* violation=(true|false)$", raw, re.M)
safe = {key: [status for mode, status in safe_rows if mode == key] for key in ("mutex", "local")}
assert all(len(statuses) == 30 for statuses in safe.values())
assert all("true" not in statuses for statuses in safe.values())
payload = dict(samples=rows, race=dict(unsafe=negative_count, trials=int(m[2]), mutex=0, local=0,
                                       race_detector="WARNING: DATA RACE" in detector_log))
print(json.dumps(payload, ensure_ascii=False, indent=2))
