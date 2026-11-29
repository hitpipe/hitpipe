#!/usr/bin/env python3
"""Verify the two historical series from Git blobs without rerunning mutations."""
import hashlib
import subprocess
import json

historical = "e8f6415dc30169de18b9c971d440f790eb6da583"
report_head = "945cd59b2c91dbb95df10611a18db1d8d23af37f"
folder = "docs/labs/pr12/tp"

def show(rev, rel):
    return subprocess.check_output(["git", "show", f"{rev}:{folder}/{rel}"])

def digest(blob):
    return hashlib.sha256(blob).hexdigest()

def read(rel):
    return show(historical, "evidence/" + rel)

def verify_log(record):
    assert digest(read("mutations/" + record["log"])) == record["sha256"]

series = json.loads(read("mutations/summary.json"))
observed = []
for mutant in series["mutants"]:
    assert mutant["outcome"] == "KILLED" and mutant["build"]["exit"] == 0 and mutant["test"]["exit"] == 1
    assert digest(read("mutations/" + mutant["patch"])) == mutant["patch_sha256"]
    verify_log(mutant["build"])
    verify_log(mutant["test"])
    observed.append(mutant["id"])
assert len(set(observed)) == series["seeded"] == series["detected"] == 6
assert series["baseline"]["exit"] == 0 and series["restored"]["exit"] == 0
verify_log(series["baseline"])
verify_log(series["restored"])
assert b"TestOutputFailure" in read("mutations/baseline.log")
natural = json.loads(read("natural-defect/record.json"))
assert series["natural_defects"] == 1 and natural["exit"] == 1
assert digest(read("natural-defect/red.log")) == natural["red_log_sha256"]
assert digest(read("natural-defect/reproducing-test.patch")) == natural["test_patch_sha256"]
subprocess.run(["git", "merge-base", "--is-ancestor", natural["base_sha"], series["baseline_sha"]], check=True)
submission = json.loads(show(report_head, "submission-record.json"))
report = show(report_head, "reports/0302-pz02-tp.docx")
report_manifest = json.loads(show(report_head, "reports/report-manifest.json"))
artifact = next(x for x in report_manifest if x["lab"] == "0302-pz02")
refreshed = json.loads(show(report_head, "evidence/report-refresh-20261019/accepted-mutations/summary.json"))
assert digest(report) == artifact["sha256"]
assert refreshed["baseline_sha"] != series["baseline_sha"] and refreshed["natural_defects"] == 2
print(json.dumps({
    "original_evidence_sha": historical, "original_execution_sha": series["baseline_sha"],
    "original_args": series["baseline"]["argv"], "original_go": series["tool_versions"]["go"],
    "original_mutants_verified": observed, "original_natural_red_sha": natural["base_sha"],
    "historical_M": 6, "historical_m": 6, "historical_n": 1,
    "report_pr10_head": report_head, "report_sha256": digest(report),
    "report_state": submission["state"], "tags_in_record": submission["tags_created"],
    "report_series_execution_sha": refreshed["baseline_sha"],
    "report_series_counts": [refreshed["seeded"], refreshed["detected"], refreshed["natural_defects"]],
    "report_matches_selected_series": False
}, indent=2))
