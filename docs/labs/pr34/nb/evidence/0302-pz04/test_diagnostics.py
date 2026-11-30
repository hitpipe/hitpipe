from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from diagnose import SCENARIOS, fixture_at, matches, run_case
from lab_summary import summarize


class LocalDiagnosticsTests(unittest.TestCase):
    def test_failed_attempts_are_not_counted_as_success(self):
        with TemporaryDirectory(prefix="hit178-test-") as root:
            path = Path(root)
            with fixture_at(path) as fd:
                observations = [run_case(path, fd, scenario) for scenario in SCENARIOS]
        self.assertTrue(all(matches(row) for row in observations))
        self.assertEqual(summarize(observations), {"successful": 1, "failed": 2})


if __name__ == "__main__":
    unittest.main()
