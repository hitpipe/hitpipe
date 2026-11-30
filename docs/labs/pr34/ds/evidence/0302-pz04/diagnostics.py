"""Repeat fixture-backed checks without invoking real provider transport."""
from contextlib import closing
import json
import os
from pathlib import Path
import platform
import sqlite3
import sys

ROOT = Path(__file__).resolve().parents[6]
sys.path.insert(0, str(ROOT / "deploy/edu/provider-demo"))
from provider_egress import CLICKUP, json_data, private_json
from test_provider_egress import EgressTests

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "0104-pz03"))
from resources import descriptors, files, log

ITERATIONS = 30


def journal_rows(app):
    with closing(app.database()) as db:
        return db.execute("SELECT id, reads FROM created ORDER BY id").fetchall()


def assert_file_refusal(path, kind):
    try:
        private_json(path)
    except kind:
        return
    raise AssertionError(f"expected {kind.__name__}")


def main():
    log("command", command="python3 -B docs/labs/pr34/ds/evidence/0302-pz04/diagnostics.py",
        python=platform.python_version(), sqlite=sqlite3.sqlite_version, repeats=ITERATIONS)
    outer = descriptors()
    for iteration in range(1, ITERATIONS + 1):
        test = EgressTests()
        test.setUp()
        root = Path(test.path.name)
        try:
            path = "/api/v2/list/200/task"
            request = json_data({"name": "Fixture", "description": "Synthetic", "assignees": [300]})
            assert test.app.handle("POST", f"/clickup{path}", request)[0] == 200
            assert test.app.handle("GET", "/clickup/api/v2/task/realTestId", b"")[0] == 200
            assert journal_rows(test.app) == [("realTestId", 1)]

            malformed = root / "invalid.json"
            malformed.write_bytes(b'{"id":')
            malformed.chmod(0o600)
            before, initial_files = descriptors(), files(root)
            assert_file_refusal(root / "missing.json", FileNotFoundError)
            assert descriptors() == before and files(root) == initial_files
            assert_file_refusal(malformed, json.JSONDecodeError)
            assert descriptors() == before and files(root) == initial_files

            calls = []

            def provider(url, _token, *, method, body):
                calls.append((url, method, body))
                return 201, {}, malformed.read_bytes()

            test.app.send = provider
            assert test.app.clickup_action("POST", path, request) == (502, {}, b"")
            assert calls == [(CLICKUP + path, "POST", request)]
            assert journal_rows(test.app) == [("realTestId", 1)]
            after, final_files = descriptors(), files(root)
            assert before == after and initial_files == final_files
            log("refusals", trial=iteration, acquire="FileNotFoundError", decode="JSONDecodeError",
                create=502, provider_calls=len(calls), journal_rows=journal_rows(test.app),
                fd_before=len(before), fd_after=len(after), files_before=initial_files, files_after=final_files)
        finally:
            test.doCleanups()
        assert not root.exists() and descriptors() == outer
    log("complete", trials=ITERATIONS, temp_dirs_remaining=0, outer_fd_before=len(outer),
        outer_fd_after=len(descriptors()), status="PASS")


if __name__ == "__main__":
    main()
