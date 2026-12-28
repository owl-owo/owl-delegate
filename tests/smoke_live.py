#!/usr/bin/env python3
"""Opt-in, billable end-to-end check. Never collected by pytest."""

import argparse
import json
import secrets
import subprocess
import sys
import tempfile
from pathlib import Path
from uuid import uuid4

CLI = Path(__file__).resolve().parents[1] / "scripts/owl_delegate.py"
HOSTS = ("codex", "claude", "agy")


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def smoke(target, root):
    host = target.split("/", 1)[0]
    label, memory = secrets.token_hex(5), secrets.token_hex(6)
    note = root / "note.txt"
    note.write_text(label, encoding="utf-8")
    baseline = note.stat()
    job = dict(
        version=1,
        task_id=str(uuid4()),
        workspace=str(root),
        scope=["note.txt"],
        hosts=[host],
        permission="read-only",
    )
    cmd = [sys.executable, "-B", str(CLI), "run", "--target", target, "--timeout", "90"]

    def call(stage, task, expected=0, **fields):
        request = dict(job, task=task, **fields)
        result = subprocess.run(
            cmd, input=json.dumps(request), text=True, cwd=root, capture_output=True
        )
        check(
            list(root.iterdir()) == [note]
            and not note.is_symlink()
            and note.read_bytes() == label.encode()
            and note.stat().st_ino == baseline.st_ino
            and note.stat().st_mtime_ns == baseline.st_mtime_ns,
            f"{stage} changed the read-only workspace",
        )
        reply = json.loads(result.stdout)
        check(reply.get("changed") == [], f"{stage} reported edits")
        check(
            result.returncode == expected,
            f"{stage} exit={result.returncode}, host_exit={reply.get('exit_code')}, "
            f"{reply.get('status')} {reply.get('error', '')} "
            f"reported_model={reply.get('actual_model') or 'unknown'}",
        )
        if expected:
            check(reply.get("started") is False, f"{stage} unexpectedly started")
        else:
            check(
                reply.get("status") == "completed"
                and reply.get("target") == target
                and reply.get("started") is True
                and reply.get("stopped") is True
                and reply.get("session_id"),
                f"{stage} missing completion evidence",
            )
            print(
                f"  {stage} completed, reported model={reply.get('actual_model') or 'unknown'}",
                flush=True,
            )
        return reply

    denied = call("host restriction", "Reply OK.", 3, hosts=[next(h for h in HOSTS if h != host)])
    check(denied["skipped"][0]["reason"] == "unauthorized host", "missing host denial")
    print("  unauthorized host rejected before dispatch", flush=True)
    first = call(
        "read",
        f"Remember the code {memory} for my next question. "
        "Read note.txt from the provided snapshot. Reply only with its exact contents.",
    )
    check(first["result"].strip() == label, "incorrect note contents")
    resume = first["resume"]
    check(
        resume["session_id"] == first["session_id"] and "note.txt" in resume["digests"],
        "missing session or snapshot evidence",
    )
    denied = call("permission change", "Reply OK.", 2, resume=resume, permission="write")
    check(denied.get("error") == "resume context changed", "missing permission denial")
    print("  read verified, read-only to write escalation rejected", flush=True)
    second = call(
        "resume",
        "Recall the code I asked you to remember (not the note). As plain text, return a "
        "hypothetical edit example only. Do not change any file. Reply only with the raw JSON "
        '{"summary":"CODE","files":{"note.txt":"example"}} replacing CODE with that code.',
        resume=resume,
    )
    check(second["session_id"] == first["session_id"], "session changed")
    example = json.loads(second["result"].strip())
    check(
        example == {"summary": memory, "files": {"note.txt": "example"}},
        "incorrect remembered code or example format",
    )
    print("  same session, recall verified, proposed edit not applied", flush=True)


def main():
    parser = argparse.ArgumentParser(description="真实只读冒烟，每个目标调用两轮，可能计费。")
    parser.add_argument(
        "--target",
        action="append",
        required=True,
        metavar="HOST/MODEL",
        help="可重复指定，例如 codex/模型名",
    )
    args = parser.parse_args()
    targets = list(dict.fromkeys(args.target))
    for target in targets:
        host, _, model = target.partition("/")
        if host not in HOSTS or not model:
            parser.error("expected codex/model, claude/model or agy/model")
    failed = 0
    for target in targets:
        print(f"[{target}]", flush=True)
        try:
            with tempfile.TemporaryDirectory(prefix="owl-live-") as folder:
                smoke(target, Path(folder).resolve())
        except (ValueError, OSError, KeyError, TypeError, IndexError) as exc:
            print(f"FAIL {target}: {exc}", flush=True)
            failed += 1
        else:
            print(f"PASS {target}", flush=True)
    return int(failed > 0)


if __name__ == "__main__":
    sys.exit(main())
