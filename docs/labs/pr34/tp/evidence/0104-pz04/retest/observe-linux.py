#!/usr/bin/env python3
"""Sample guest CPU counters and the measured process while it runs."""
import csv
import os
from datetime import datetime, timezone
from pathlib import Path
import subprocess
import sys
import time

samples, measured, *command = sys.argv[1:]
with open(samples, "w", newline="") as observations, open(measured, "w") as log:
    writer = csv.writer(observations)
    writer.writerow(("utc", "elapsed_s", "guest_total_ticks", "guest_busy_ticks", "test_ticks", "load1"))
    print("MEASUREMENT_CWD", Path.cwd(), file=log, flush=True)
    print("ENV HIT167_MEASURE=1 GOMAXPROCS=" + os.environ["GOMAXPROCS"], file=log, flush=True)
    print("COMMAND", *command, file=log, flush=True)
    begin = time.monotonic()
    proc = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT)
    proc_stat = Path(f"/proc/{proc.pid}/stat")
    try:
        while proc.poll() is None:
            try:
                task = proc_stat.read_text().rsplit(")", 1)[1].split()
            except FileNotFoundError:
                break
            counters = list(map(int, Path("/proc/stat").read_text().splitlines()[0].split()[1:9]))
            load = Path("/proc/loadavg").read_text().split()[0]
            writer.writerow((datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
                             f"{time.monotonic() - begin:.6f}", sum(counters),
                             sum(counters) - counters[3] - counters[4], int(task[11]) + int(task[12]), load))
            time.sleep(0.025)
        result = proc.wait()
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
    print(f"EXIT {result}", file=log)
sys.exit(result)
