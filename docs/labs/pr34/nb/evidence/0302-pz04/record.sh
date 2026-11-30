#!/bin/sh
set -eu
cd /lab/evidence
printf 'revision=%s\n' "$HIT178_REV"
python --version
strace -V | head -1
uname -smr
printf '%s\n' 'python -B -X dev diagnose.py --trials 50'
python -B -X dev diagnose.py --trials 50 > diagnostic-after.json
printf '%s\n' 'strace -f -yy -e trace=openat,read,close,newfstatat -P /lab/fixture/ready.json -P /lab/fixture/absent.json -o trace.txt python -B -X dev diagnose.py --trials 1 --directory /lab/fixture'
strace -f -yy -e trace=openat,read,close,newfstatat -P /lab/fixture/ready.json -P /lab/fixture/absent.json \
  -o trace.txt python -B -X dev diagnose.py --trials 1 --directory /lab/fixture > diagnostic-trace.json
(
  printf 'revision=%s\n' "$HIT178_REV"
  printf '%s\n' 'python -B -X dev -m unittest -v test_diagnostics.LocalDiagnosticsTests.test_failed_attempts_are_not_counted_as_success'
  python -B -X dev -m unittest -v test_diagnostics.LocalDiagnosticsTests.test_failed_attempts_are_not_counted_as_success
  printf '%s\n' 'exit=0'
) > regression-after.txt 2>&1
(
  printf 'revision=%s\n' "$HIT178_REV"
  printf '%s\n' 'cd /lab/provider-demo && python -B -X dev -m unittest discover -v'
  (cd /lab/provider-demo && python -B -X dev -m unittest discover -v)
  printf '%s\n' 'exit=0'
) > full-after.txt 2>&1
(
  printf '%s\n' 'Combined KT-5 check on the same adapter revision'
  python -B -X dev /lab/previous/resource_probe.py all
  python -B -X dev /lab/previous/pipe_probe.py
  printf '%s\n' 'exit=0'
) > kt05-combined.txt 2>&1
