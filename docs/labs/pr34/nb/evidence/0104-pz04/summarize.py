"""Produce compact tables from the recorded raw series."""

from collections import Counter
import json
from pathlib import Path
from statistics import median
import sys


def stats(values):
    return min(values), median(values), max(values)


def durations(group):
    return tuple(value / 1e6 for value in stats(group["samples_ns"]))


def numbers(data):
    seq = median(data["cpu"]["sequential"]["samples_ns"])
    yield "CPU: milliseconds per 2048 JSON payloads; p=seq is sequential"
    yield "p     min       median    max       speedup  eff.      Amdahl f   first+spawn ms"
    for key in sorted(data["cpu"], key=lambda key: 0 if key == "sequential" else int(key)):
        group = data["cpu"][key]
        low, mid, high = durations(group)
        if key == "sequential":
            yield f"seq   {low:9.3f} {mid:9.3f} {high:9.3f}    1.000"
            continue
        p = int(key)
        speed = seq / (mid * 1e6)
        f = (1 / speed - 1 / p) / (1 - 1 / p) if p > 1 else None
        serial = "n/a" if f is None else f"{f:.3f}"
        yield (f"{p:<4}  {low:9.3f} {mid:9.3f} {high:9.3f}  {speed:7.3f}  {speed/p:7.3f}"
               f"  {serial:>8}   {group['startup_and_first_ns']/1e6:12.3f}")

    nbytes = data["fixture"]["bytes"]
    yield ""
    yield f"I/O: warm cache; {data['fixture']['files']} files, {nbytes} bytes per batch"
    yield "threads  min ms    median ms max ms     MiB/s"
    for key in sorted(data["io"], key=lambda key: 0 if key == "sequential" else int(key)):
        group = data["io"][key]
        low, mid, high = durations(group)
        name = "seq" if key == "sequential" else key
        yield f"{name:>7}  {low:9.3f} {mid:9.3f} {high:9.3f}  {nbytes/(2**20)/(mid/1000):8.2f}"

    counter = data["counter"]
    expected = counter["trial_expected"]
    yield ""
    yield f"COUNTER: expected={expected} across {len(counter['trial_counts']['unsafe'])} controlled trials"
    for key in ("unsafe", "lock", "local"):
        counts = counter["trial_counts"][key]
        yield f"{key:>7} violations={sum(n != expected for n in counts)}/{len(counts)} counts={dict(Counter(counts))}"
    yield f"Timing without forced schedule: {counter['cost_updates']} updates per run"
    for key in ("lock", "local"):
        group = counter["cost"][key]
        low, mid, high = durations(group)
        yield f"{key:>7} min={low:.3f} median={mid:.3f} max={high:.3f} ms"

    reuse = data["reuse"]
    yield ""
    yield f"REUSE: {reuse['reuses']} queries on the same payload; hypothesis >=20% median reduction"
    for key in ("reparse", "prepared", "prepare_once"):
        values = reuse[key]["samples_ns"]
        yield f"{key:>12} samples ms = " + " ".join(f"{value/1e6:.4f}" for value in values)
        low, mid, high = durations(reuse[key])
        yield f"{'':>12} min={low:.4f} median={mid:.4f} max={high:.4f} ms"
    baseline = reuse["reparse"]["samples_ns"]
    prepared = reuse["prepared"]["samples_ns"]
    setup = median(reuse["prepare_once"]["samples_ns"])
    gain = median(baseline) - median(prepared)
    reduction = gain / median(baseline)
    separation = 1 - max(prepared) / min(baseline)
    yield f"median_reduction={reduction:.2%}; conservative_range_reduction={separation:.2%}"
    if gain > 0:
        payback = int(setup * reuse["reuses"] // gain) + 1
        yield f"median_estimated_payback_queries={payback}"


def main():
    document = json.loads(Path(sys.argv[1]).read_text())
    print("\n".join(numbers(document)))


if __name__ == "__main__":
    main()
