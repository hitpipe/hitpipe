"""Exercise failure cleanup with real Linux pipes, strace and the IPC binary."""
from contextlib import ExitStack
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import run as lab_run


class CleanupTests(unittest.TestCase):
    def setUp(self):
        temp = self.enterContext(TemporaryDirectory())
        self.lab = lab_run.Lab(Path(temp), Path(os.environ["HIT166_BIN_DIR"]))
        self.before = lab_run.fds(os.getpid())
        self.pids = []
        self.processes = []
        start = self.lab.start

        def capture(*args, **kwargs):
            proc = start(*args, **kwargs)
            self.processes.append(proc)
            self.pids.append(lab_run.child(proc, self.lab.demo))
            return proc

        self.enterContext(patch.object(self.lab, "start", side_effect=capture))

    def assert_clean(self, count):
        self.assertEqual(len(self.processes), count)
        self.assertEqual(lab_run.fds(os.getpid()), self.before)
        for proc, pid in zip(self.processes, self.pids):
            self.assertIsNotNone(proc.returncode)
            lab_run.observed(lambda: not Path(f"/proc/{pid}").exists(), f"reaped tracee {pid}")
            self.assertFalse(Path(f"/proc/{proc.pid}").exists())
            with self.assertRaises(ChildProcessError):
                os.waitpid(proc.pid, os.WNOHANG)
            print(f"{self._testMethodName}: tracer={proc.pid} tracee={pid} "
                  f"status={proc.returncode}; both gone, parent FDs unchanged", flush=True)

    def test_exception_after_both_starts(self):
        with patch.object(lab_run, "sample", side_effect=RuntimeError("observation failed")):
            with self.assertRaisesRegex(RuntimeError, "observation failed"):
                self.lab.pair("exception", keep_writer=True)
        self.assert_clean(2)

    def test_second_spawn_failure(self):
        popen = subprocess.Popen

        def fail_sender(args, **kwargs):
            if args[-2:] == [str(lab_run.FIX)] * 2:
                return popen([str(self.lab.out / "missing-executable")], **kwargs)
            return popen(args, **kwargs)

        with patch.object(subprocess, "Popen", side_effect=fail_sender):
            with self.assertRaises(FileNotFoundError):
                self.lab.pair("spawn-failed", keep_writer=True)
        self.assert_clean(1)

    def test_timeout_with_writer_retained(self):
        with self.assertRaises(subprocess.TimeoutExpired):
            with ExitStack() as resources:
                reader, writer = lab_run.open_pipe(resources)
                proc = self.lab.start(resources, "timeout", [self.lab.demo, "receive"], stdin=reader.fd)
                reader.close()
                os.fstat(writer.fd)  # Keep the receiver blocked until cleanup.
                self.lab.finish("timeout", proc, 0, timeout=0.05)
        self.assert_clean(1)


if __name__ == "__main__":
    unittest.main()
