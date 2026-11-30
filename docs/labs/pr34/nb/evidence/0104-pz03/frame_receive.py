"""Receive bounded frames from the inherited pipe."""

import argparse
import os
import struct
import sys

HEADER = struct.Struct(">I")
LIMIT = 64


def read_exact(size, *, allow_eof=False):
    result = bytearray()
    while len(result) < size:
        chunk = os.read(0, size - len(result))
        if not chunk:
            if allow_eof and not result:
                return None
            raise ValueError(f"truncated input: {len(result)}/{size} bytes")
        result.extend(chunk)
    return bytes(result)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--stop-before-read", action="store_true")
    args = p.parse_args()
    try:
        if args.stop_before_read:
            return 0
        while (header := read_exact(HEADER.size, allow_eof=True)) is not None:
            size, = HEADER.unpack(header)
            if not 1 <= size <= LIMIT:
                raise ValueError(f"frame length {size} outside 1..{LIMIT}")
            print(f"FRAME {read_exact(size).hex()}", flush=True)
        print("EOF", flush=True)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    finally:
        os.close(0)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
