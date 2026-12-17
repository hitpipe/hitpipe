"""Drive two real processes with a bounded anonymous pipe."""

from contextlib import ExitStack
import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
NORMAL = ["FRAME " + frame.hex() for frame in (b"alpha", b"x" * 64, b"omega")] + ["EOF"]
CASES = {
    "normal": (0, 0, NORMAL, ""),
    "fragment": (0, 0, ["FRAME " + b"hello!".hex(), "EOF"], ""),
    "oversize": (0, 2, [], "frame length 65 outside 1..64"),
    "short-header": (0, 2, [], "truncated input: 2/4 bytes"),
    "short-body": (0, 2, [], "truncated input: 1/3 bytes"),
    "writer-copy": (0, 0, NORMAL, ""),
    "reader-close": (3, 0, [], ""),
}


def child(stack, script, args, **options):
    process = subprocess.Popen(
        [sys.executable, "-B", str(HERE / script), *args],
        stderr=subprocess.PIPE, text=True, **options,
    )
    stack.enter_context(process)
    stack.callback(process.kill)
    return process


def run(case):
    read_fd, write_fd = os.pipe()
    keeper = None
    with ExitStack() as stack:
        try:
            reader = child(stack, "frame_receive.py",
                           ["--stop-before-read"] if case == "reader-close" else [],
                           stdin=read_fd, stdout=subprocess.PIPE)
            writer = child(stack, "frame_send.py",
                           [case if case in ("fragment", "oversize", "short-header", "short-body") else "normal"],
                           stdin=subprocess.PIPE, stdout=write_fd)
            if case == "writer-copy":
                keeper = os.dup(write_fd)
        finally:
            os.close(read_fd)
            os.close(write_fd)

        try:
            pipe = os.readlink(f"/proc/{writer.pid}/fd/1")
            print(f"case={case} sender PID={writer.pid} fd=1 {pipe}", flush=True)
            if case == "reader-close":
                reader.wait(timeout=5)
                print(f"case={case} receiver PID={reader.pid} exited before sender was released", flush=True)
            else:
                read_target = os.readlink(f"/proc/{reader.pid}/fd/0")
                assert read_target == pipe
                print(f"case={case} receiver PID={reader.pid} fd=0 {read_target}", flush=True)
            writer.stdin.write("g")
            writer.stdin.flush()
            writer.stdin.close()
            writer.stdin = None
            _, writer_err = writer.communicate(timeout=5)

            if keeper is not None:
                print(f"case={case} controller PID={os.getpid()} duplicate fd={keeper}", flush=True)
                try:
                    reader.wait(timeout=0.2)
                except subprocess.TimeoutExpired:
                    print("receiver still alive after sender exit, EOF pending", flush=True)
                else:
                    raise AssertionError("unexpected EOF with an open write end")
                os.close(keeper)
                keeper = None
                print("controller closed the last write end", flush=True)

            frames, reader_err = reader.communicate(timeout=5)
            expected_sender, expected_reader, expected_frames, expected_error = CASES[case]
            assert (writer.returncode, reader.returncode, frames.splitlines(), reader_err.strip()) == (
                expected_sender, expected_reader, expected_frames, expected_error,
            )
            assert bool(writer_err) == (case == "reader-close") and (not writer_err or "BrokenPipeError" in writer_err)
            print(f"case={case} exit sender={writer.returncode} receiver={reader.returncode} "
                  f"receiver_stdout={frames.splitlines()} receiver_stderr={reader_err.strip()!r} "
                  f"sender_stderr={writer_err.strip()!r} check=OK", flush=True)
        finally:
            if keeper is not None:
                os.close(keeper)


if __name__ == "__main__":
    for scenario in CASES:
        run(scenario)
