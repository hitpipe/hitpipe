#!/usr/bin/env python3
"""Run the isolated Linux resource observations and preserve the syscall logs."""

import argparse
import datetime
import json
import os
from pathlib import Path
import shlex
import subprocess
import time


TRACE_CALLS = "openat,read,write,close"


def traced(strace, trace, command, *options):
    # -D keeps the traced process a direct child with the original PID.
    result = [strace, "-D", "-f", "-tt", "-y", "-o", trace, "-e", f"trace={TRACE_CALLS}", *options, *command]
    print("$", shlex.join(map(str, result)), flush=True)
    return result


def descriptors(pid):
    current = {}
    for fd in sorted(Path(f"/proc/{pid}/fd").iterdir(), key=lambda entry: int(entry.name)):
        try:
            current[int(fd.name)] = str(fd.readlink())
        except FileNotFoundError:
            pass
    return current


def wait_for(description, condition):
    deadline = time.monotonic() + 6
    while time.monotonic() < deadline:
        try:
            result = condition()
            if result:
                return result
        except FileNotFoundError:
            pass
        time.sleep(0.005)
    raise RuntimeError(f"did not observe {description}")


def process_state(pid):
    proc = Path(f"/proc/{pid}")
    stats = dict(line.split(":", 1) for line in (proc / "status").read_text().splitlines())
    stat_fields = (proc / "stat").read_text().rsplit(")", 1)[1].split()
    ticks = os.sysconf("SC_CLK_TCK")
    return {
        "pid": pid,
        "name": stats["Name"].strip(),
        "threads": int(stats["Threads"]),
        "rss": stats["VmRSS"].strip(),
        "vms": stats["VmSize"].strip(),
        "cpu_user_s": int(stat_fields[11]) / ticks,
        "cpu_system_s": int(stat_fields[12]) / ticks,
        "fds": descriptors(pid),
    }


def observe_cli(args):
    fixture = Path("testdata/valid.json").resolve()
    command = traced(
        args.strace, args.logs / "iam-contractcheck.strace",
        [args.cli, "--fixture", "testdata/valid.json", "--format", "json"],
        "-s", "0", "-e", "inject=openat:delay_enter=200ms:delay_exit=200ms",
    )
    print("strace delays openat observation only; CPU samples use /proc ticks.")
    with subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) as run:
        def before_fixture():
            state = process_state(run.pid)
            if state["threads"] > 1 and str(fixture) not in state["fds"].values():
                return state
            return None

        def both_open():
            state = process_state(run.pid)
            if list(state["fds"].values()).count(str(fixture)) == 2:
                return state
            return None

        try:
            print("startup", json.dumps(wait_for("CLI startup", before_fixture)))
            print("during", json.dumps(wait_for("both fixture descriptors", both_open)))
            # Keep the child's measured usage after reaping. The small outputs fit in their pipes.
            _, status, usage = os.wait4(run.pid, 0)
            run.returncode = os.waitstatus_to_exitcode(status)
            out, err = run.communicate(timeout=6)
            remaining = Path(f"/proc/{run.pid}").exists()
            print(f"finished pid={run.pid} proc_exists={remaining} exit={run.returncode} "
                  f"cpu_user_s={usage.ru_utime:.6f} cpu_system_s={usage.ru_stime:.6f}")
            print("stdout:", out.strip())
            print("stderr:", err.strip().replace("\n", " | "))
            if run.returncode != 0 or remaining or json.loads(out) != {"state": "valid", "reason": "session_valid"}:
                raise RuntimeError("unexpected CLI result")
        finally:
            if run.returncode is None:
                run.kill()


def report_result(label, process, out, err):
    print(f"{label} pid={process.pid} exit={process.returncode} stdout={out!r} stderr={err!r}")


def pipe_case(args, name, sender_args, receiver_args, expected, keep_writer=False):
    reader, writer = os.pipe()
    pipe = os.readlink(f"/proc/self/fd/{reader}")
    receiver = sender = None
    print(f"case={name} channel={pipe}")
    try:
        receiver = subprocess.Popen(
            traced(args.strace, args.logs / f"ipc-{name}-receive.strace", [args.ipc, "receive", *receiver_args]),
            stdin=reader, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        os.close(reader)
        reader = None
        sender = subprocess.Popen(
            traced(args.strace, args.logs / f"ipc-{name}-send.strace", [args.ipc, "send", *sender_args]),
            stdin=subprocess.DEVNULL, stdout=writer, stderr=subprocess.PIPE, text=True,
        )
        if not keep_writer:
            os.close(writer)
            writer = None
        if name == "split":
            print(f"send pid={sender.pid} fd=1 target={descriptors(sender.pid)[1]}")
            print(f"receive pid={receiver.pid} fd=0 target={descriptors(receiver.pid)[0]}")
            if sender.pid == receiver.pid or descriptors(sender.pid)[1] != pipe or descriptors(receiver.pid)[0] != pipe:
                raise RuntimeError("pipe endpoints do not match")
        _, sender_err = sender.communicate(timeout=8)
        report_result("send", sender, "<channel>", sender_err)
        if keep_writer:
            try:
                receiver.wait(timeout=0.25)
            except subprocess.TimeoutExpired:
                print(f"last_writer_held parent_pid={os.getpid()} fd={writer} receiver_waiting=True")
            else:
                raise RuntimeError("receiver exited while a writer was still open")
            os.close(writer)
            writer = None
            print("parent_closed_last_writer=True")
        receiver_out, receiver_err = receiver.communicate(timeout=8)
        report_result("receive", receiver, receiver_out, receiver_err)
        sender_exit, receiver_exit, frames, sender_message, receiver_message = expected
        if (sender.returncode, receiver.returncode, receiver_out) != (sender_exit, receiver_exit, frames):
            raise RuntimeError(f"unexpected exit code or receiver output in {name}")
        if sender_message not in sender_err or receiver_message not in receiver_err:
            raise RuntimeError(f"missing diagnostics in {name}")
    finally:
        for fd in (reader, writer):
            if fd is not None:
                os.close(fd)
        for process in (sender, receiver):
            if process is not None:
                if process.poll() is None:
                    process.kill()
                process.wait()
                for stream in (process.stdout, process.stderr):
                    if stream is not None:
                        stream.close()


def observe_ipc(args):
    if args.case in ("all", "split"):
        pipe_case(args, "split", ["--split", "one", "two", "three"], [],
                  (0, 0, 'frame="one"\nframe="two"\nframe="three"\n', "", "receive: eof"))
    if args.case in ("all", "closure"):
        pipe_case(args, "held-writer", ["one"], [], (0, 0, 'frame="one"\n', "", "receive: eof"), keep_writer=True)
        pipe_case(args, "closed-reader", ["--split", "one", "two"], ["--stop-after-one"],
                  (1, 0, 'frame="one"\n', "broken pipe", "closed after one frame"))
    if args.case in ("all", "faults"):
        for fault, message in (
            ("oversize", "invalid frame length 1025"),
            ("truncated-header", "frame header: unexpected EOF"),
            ("truncated-body", "frame body: unexpected EOF"),
        ):
            pipe_case(args, fault, ["--fault", fault], [], (0, 1, "", "", message))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--strace", type=Path, required=True)
    parser.add_argument("--cli", type=Path, required=True)
    parser.add_argument("--ipc", type=Path, required=True)
    parser.add_argument("--logs", type=Path, required=True)
    parser.add_argument("--case", choices=("all", "cli", "split", "closure", "faults"), default="all")
    args = parser.parse_args()
    args.logs.mkdir(parents=True, exist_ok=True)
    print(datetime.datetime.now().astimezone().isoformat(timespec="seconds"), os.uname().release)
    if args.case in ("all", "cli"):
        observe_cli(args)
    if args.case != "cli":
        observe_ipc(args)


if __name__ == "__main__":
    main()
