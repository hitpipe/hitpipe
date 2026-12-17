#!/bin/sh
set -eu
cd "$(dirname "$0")"
export PYTHONPATH="${PYTHONPATH:-/repo/deploy/edu/provider-demo}"
python --version
strace -V | head -1
uname -sm
strace -f -yy -s 80 -e trace=openat,read,close,write,clone,clone3,exit_group \
    -o process.strace python -B resource_probe.py observe > process.jsonl
pid=$(python -c 'import json; print(json.loads(open("process.jsonl").readline())["pid"])')
test ! -e "/proc/$pid"
printf '{"phase":"exited","pid":%s,"proc_entry":false}\n' "$pid" >> process.jsonl
strace -f -yy -s 80 -e trace=pipe2,dup,dup2,dup3,read,write,close,exit_group \
    -o pipe.strace python -B pipe_probe.py > pipe.log
python -B resource_probe.py all > resource-final.jsonl
(cd "$PYTHONPATH"; python -B -m unittest discover -v) > tests-local.txt 2>&1
