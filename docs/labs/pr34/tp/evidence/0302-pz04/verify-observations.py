#!/usr/bin/env python3
"""Recheck the published descriptor experiment against text and syscall trace."""
import json
from pathlib import Path
import re
import sys

root = Path(sys.argv[1])
lifecycle = (root / "lifecycle.log").read_text()
trace = (root / "lifecycle.trace").read_text().splitlines()
needle = re.compile(r"pid=(\d+) attempt=(\d+) FD_before=(map\[.*?\]) FD_after=(map\[.*?\]) result=(.*)")
cases = {}
pids = set()
for line in lifecycle.splitlines():
    if line.startswith("=== RUN   TestFixtureResourceLifecycleLinux/"):
        case = line.split("/", 1)[1]
        cases[case] = []
    if match := needle.search(line):
        pid, attempt, before, after, outcome = match.groups()
        assert before == after, (case, attempt)
        assert int(attempt) == len(cases[case]) + 1, (case, attempt)
        pids.add(int(pid))
        cases[case].append(outcome)
assert len(pids) == 1
wants = {"normal": "<nil>", "missing": "FIXTURE_UNAVAILABLE",
         "partial-eio": "FIXTURE_SIZE_OR_READ", "malformed": "INVALID_JSON"}
assert cases == {name: [want] * 8 for name,want in wants.items()}
assert "all 32 lifecycle attempts passed; input files unchanged and missing file not created" in lifecycle
assert lifecycle.rstrip().endswith("EXIT 0")

for name in ("normal", "partial", "malformed", "absent"):
    filename = f"/{name}.json"
    opens = [i for i, line in enumerate(trace)
             if filename in line and "openat(" in line and "O_RDONLY" in line]
    if name == "absent":
        assert len(opens) == 8 and all("ENOENT" in trace[i] for i in opens)
        continue
    assert len(opens) == 9  # 8 scenarios, 1 read-back for byte equality.
    for index in opens[:8]:
        close = next(i for i in range(index + 1, len(trace))
                     if filename in trace[i] and "close(" in trace[i])
        assert trace[close].rstrip().endswith("= 0")
        reads = [line for line in trace[index + 1:close] if "read(" in line and filename in line]
        if name == "partial":
            assert len(reads) == 1 and reads[0].rstrip().endswith("= 32")
        else:
            assert reads
print(json.dumps({"pid":next(iter(pids)), "cases":cases, "same_fds":True,
                  "no_partial_result":True, "partial_read_bytes":32, "inputs_unchanged":True}, indent=2))
