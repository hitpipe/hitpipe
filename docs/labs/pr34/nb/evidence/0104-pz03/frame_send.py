"""Write a finite sequence of synthetic frames to the inherited pipe."""

import argparse
import os
import struct
import sys
import time

HEADER = struct.Struct(">I")
LIMIT = 64


def write_all(data):
    pending = memoryview(data)
    while pending:
        count = os.write(1, pending)
        pending = pending[count:]


def send(case):
    if case == "oversize":
        write_all(HEADER.pack(LIMIT + 1))
    elif case == "short-header":
        write_all(HEADER.pack(3)[:2])
    elif case == "short-body":
        write_all(HEADER.pack(3) + b"x")
    elif case == "fragment":
        for part in (b"\0\0", b"\0\x06he", b"ll", b"o!"):
            write_all(part)
            time.sleep(0.08)
    else:
        for data in (b"alpha", b"x" * LIMIT, b"omega"):
            write_all(HEADER.pack(len(data)) + data)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("case", choices=("normal", "fragment", "oversize", "short-header", "short-body"))
    args = p.parse_args()
    if os.read(0, 1) != b"g":
        return 1
    try:
        send(args.case)
    except BrokenPipeError:
        print("BrokenPipeError: all read ends closed", file=sys.stderr)
        return 3
    finally:
        os.close(1)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
