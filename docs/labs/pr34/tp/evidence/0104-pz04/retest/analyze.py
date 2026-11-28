#!/usr/bin/env python3
"""Convert the recorded HIT-167 sample rows into reviewable statistics."""
import csv
from datetime import datetime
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

warm_count, streak = {}, defaultdict(int)
for line in raw.splitlines():
    if line.startswith("stability,"):
        _, experiment, count, change, consecutive = line.split(",")
        n = int(count)
        group = [values for key, values in warm.items() if key[0] == experiment]
        prior = [statistics.median(values[n-6:n-3]) for values in group]
        current = [statistics.median(values[n-3:n]) for values in group]
        largest = max(100 * abs(b-a)/a for a,b in zip(prior,current))
        assert abs(float(change)-largest) < 0.000001
        streak[experiment] = streak[experiment]+1 if largest <= 15 else 0
        assert streak[experiment] == int(consecutive)
        if streak[experiment] == 2:
            assert experiment not in warm_count
            warm_count[experiment] = n
assert set(warm_count) == {"cpu", "io", "summary", "projection"}
assert set(series) == set(warm)
for key, xs in series.items():
    assert len(xs) == 7, key
    assert len(warm[key]) == warm_count[key[0]], key
    assert 7 <= len(warm[key]) <= 30, key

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
phases = defaultdict(dict)
for line in raw.splitlines():
    if line.startswith("phase,"):
        _, name, step, when = line.split(",")
        phases[name][step] = datetime.fromisoformat(when)
points = list(csv.DictReader((root / "guest-load.csv").open()))
assert len(points) > 2
def when(row):
    return datetime.fromisoformat(row["utc"])

load_rows = {}
for name, markers in phases.items():
    # Use the nearest samples bracketing the phase. At most one monitor interval
    # on each side may include CPU from an adjacent phase.
    start = max((p for p in points if when(p) <= markers["start"]), key=when)
    end = min((p for p in points if when(p) >= markers["end"]), key=when, default=points[-1])
    assert when(end) > when(start), name
    ticks = {key: int(end[key]) - int(start[key]) for key in
             ("guest_total_ticks", "guest_busy_ticks", "test_ticks")}
    total = ticks["guest_total_ticks"]
    other = max(0, ticks["guest_busy_ticks"] - ticks["test_ticks"])
    load_rows[name] = dict(guest_other_cpu_pct=100 * other / total,
                           guest_busy_cpu_pct=100 * ticks["guest_busy_ticks"] / total,
                           test_cpu_pct=100 * ticks["test_ticks"] / total,
                           samples=sum(when(start) <= when(p) <= when(end) for p in points),
                           begin_utc=start["utc"], end_utc=end["utc"],
                           estimated_from_ticks=ticks)

by_variant = {(r["experiment"], r["variant"]): r for r in rows}
mutex_ms = by_variant[("summary","mutex")]["median_ms"]
local_ms = by_variant[("summary","local")]["median_ms"]
copy_ms = by_variant[("projection","copy")]["median_ms"]
borrow_ms = by_variant[("projection","borrow")]["median_ms"]
payload = dict(samples=rows, warmup_rounds=warm_count, background=load_rows,
               sync_absolute_diff_ms=mutex_ms-local_ms,
               projection_reduction_pct=100*(1-borrow_ms/copy_ms),
               race=dict(unsafe=negative_count, trials=int(m[2]), mutex=0, local=0,
                         race_detector="WARNING: DATA RACE" in detector_log))
print(json.dumps(payload, ensure_ascii=False, indent=2))
