"""Faulted counter used only to demonstrate one forced interleaving."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier


def lost_updates(pool: ThreadPoolExecutor, partitions):
    """Both workers read the same value before either writes its increment."""
    if len(partitions) != 2 or len(partitions[0]) != len(partitions[1]):
        raise ValueError("two balanced partitions required")

    value = 0
    step = Barrier(2, timeout=5)

    def count(records):
        nonlocal value
        for _ in records:
            previous = value
            step.wait()
            value = previous + 1
            step.wait()

    list(pool.map(count, partitions))
    return value
