from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from functools import partial
from multiprocessing import get_context
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import benchmark as lab


class BenchmarkTests(unittest.TestCase):
    def test_process_pool_keeps_order_and_matches_prepared_results(self):
        data = [lab.fixture(i) for i in (5, 2, 4, 3, 1, 0)]
        expected = lab.sequential(data)
        self.assertEqual([row[0] for row in expected], [5, 2, 4, 3, 1, 0])
        with ProcessPoolExecutor(max_workers=2, mp_context=get_context("spawn")) as pool:
            self.assertEqual(lab.parallel(pool, data), expected)
        self.assertEqual([lab.query(lab.prepare(p)) for p in data], expected)
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            lab.prepare(b'{"index":1,"index":2,"items":[]}')

    def test_file_reads_keep_order_and_exact_bytes(self):
        with TemporaryDirectory() as root:
            names = ["z.json", "a.json"]
            expected = [lab.fixture(7), lab.fixture(1)]
            for n, payload in zip(names, expected):
                path = Path(root, n)
                path.write_bytes(payload)
                path.chmod(0o600)
            fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
            try:
                read = partial(lab.ingress.private_file, fd)
                self.assertEqual(lab.read_batch(read, names), expected)
                with ThreadPoolExecutor(max_workers=2) as pool:
                    self.assertEqual(lab.threaded_read(pool, read, names), expected)
            finally:
                os.close(fd)

    def test_controlled_fault_and_both_corrections(self):
        work = [lab.fixture(i) for i in range(8)]
        partitions = lab.split(work)
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(lab.lost_updates(pool, partitions), 4)
            self.assertEqual(lab.locked_counter(pool, partitions), 8)
            self.assertEqual(lab.local_counter(pool, partitions), 8)


if __name__ == "__main__":
    unittest.main()
