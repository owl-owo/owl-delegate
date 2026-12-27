"""One non-interactive host turn. No routing, project files or fallback here."""

from __future__ import annotations

import json
import os
import re
import shutil
import signal
import subprocess
from pathlib import Path


def _claude(model: str, prompt: str, session: str):
    args = [
        "--print",
        "--model",
        model,
        "--output-format",
        "json",
        "--tools",
        "",
        "--strict-mcp-config",
        "--safe-mode",
        "--disable-slash-commands",
        "--permission-mode",
        "dontAsk",
        "--permission-prompts",
        "none",
    ]
    if session:
        args += ["--resume", session]
    return args, prompt


def _codex(model: str, prompt: str, session: str):
    args = [
        "exec",
        "--json",
        "--model",
        model,
        "--sandbox",
        "read-only",
        "--skip-git-repo-check",
        "--disable",
        "shell_tool",
        "-c",
        'web_search="disabled"',
        "-c",
        'approval_policy="never"',
        "--ignore-user-config",
    ]
    if session:
        # The two fresh-thread switches are rejected by exec resume.
        for feature in ("memories", "multi_agent", "multi_agent_v2"):
            args += ["--disable", feature]
        args += ["resume", session]
    else:
        args += ["--no-subagents", "--no-read-memories"]
    return args + ["-"], prompt


def _agy(model: str, prompt: str, session: str):
    deny = [
        "command(*)",
        "read_file(*)",
        "write_file(*)",
        "read_url(*)",
        "execute_url(*)",
        "mcp(*)",
        "unsandboxed(*)",
    ]
    args = [
        "--model",
        model,
        "--input-format",
        "stream-json",
        "--output-format",
        "stream-json",
        "--no-server",
        "--disable-slash-commands",
        "--settings",
        json.dumps({"permissions": {"deny": deny}}),
    ]
    if session:
        args += ["--conversation", session]
    return args, json.dumps({"event": "user", "message": {"content": prompt}}) + "\n"


_BUILD = {"claude": _claude, "codex": _codex, "agy": _agy}
_DENIAL = re.compile(
    r"permission (?:was )?denied|permission required|not (?:allowed|authorized)|"
    r"tool .*?(?:denied|blocked|requires approval)|soft.denied|permission_denied",
    re.IGNORECASE,
)
SESSION_ID = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,127}")


def outcome(status: str, **details) -> dict:
    # Unknown means the caller cannot safely infer whether the host is still active.
    started = {"unavailable": False, "completed": True, "failed": True}.get(status)
    return {
        "status": status,
        "started": started,
        "stopped": None if status == "unknown" else True,
        **details,
    }


def unique_object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError("duplicate JSON key")
        obj[key] = value
    return obj


def _codex_turn(events):
    types = [e["type"] for e in events]
    if (
        types[0] != "thread.started"
        or types.count("thread.started") != 1
        or types.count("turn.started") > 1
        or ("turn.started" in types and types[1] != "turn.started")
        or types[-1] not in ("turn.completed", "turn.failed")
        or any(t in ("turn.completed", "turn.failed", "error") for t in types[:-1])
    ):
        raise ValueError("inconsistent Codex turn")
    sid = events[0]["thread_id"]
    if not sid or any(e.get("thread_id", sid) != sid for e in events):
        raise ValueError("mixed threads")
    if types[-1] == "turn.failed":
        return None
    text = None
    for event in events:
        if event["type"] in ("item.started", "item.updated", "item.completed"):
            item = event["item"]
            if item["type"] not in {"agent_message", "reasoning", "todo_list"}:
                return None
            if event["type"] == "item.completed" and item["type"] == "agent_message":
                text = item["text"]
    return sid, text, events[-1].get("model")


def _agy_turn(events):
    kinds = [e["event"] for e in events]
    if kinds[-1] != "result" or "result" in kinds[:-1] or "init" in kinds[1:] or "error" in kinds:
        raise ValueError("inconsistent Antigravity turn")
    reply = events[-1]["result"]
    sid = reply.get("conversation_id")
    for event in events:
        step = event.get("step_update", {})
        if event.get("conversation_id", sid) != sid or step.get("conversation_id", sid) != sid:
            raise ValueError("mixed conversations")
        if step.get("step_type") in {"tool", "subagent"}:
            return None
    if reply["status"] == "SUCCESS" and not reply.get("error"):
        return sid, reply.get("response"), reply.get("model")
    if reply["status"] != "ERROR":
        raise ValueError("ambiguous Antigravity result")
    return None


def _decode(host: str, raw: str) -> dict:
    if host == "claude":
        reply = json.loads(raw, object_pairs_hook=unique_object)
        if reply.get("type") != "result" or not reply.get("subtype"):
            raise ValueError("no terminal result")
        if reply.get("permission_denials") or reply.get("is_error"):
            return outcome("failed", error="Claude reported an error or denied a tool")
        if reply["subtype"] != "success":
            raise ValueError("no terminal result")
        sid = reply.get("session_id")
        text = reply.get("result")
        used = reply.get("modelUsage") or {}
        actual = next(iter(used.keys())) if len(used) == 1 else reply.get("model")
    else:
        events = [
            json.loads(line, object_pairs_hook=unique_object)
            for line in raw.split("\n")
            if line.strip()
        ]
        if not events:
            raise ValueError("empty stream")
        result = _agy_turn(events) if host == "agy" else _codex_turn(events)
        if result is None:
            return outcome("failed", error=f"{host} turn failed or attempted a tool")
        sid, text, actual = result
    if not isinstance(text, str) or not text.strip():
        raise ValueError("empty response")
    if not isinstance(sid, str) or not SESSION_ID.fullmatch(sid):
        raise ValueError("invalid session")
    if actual is not None and (not isinstance(actual, str) or not actual.strip()):
        raise ValueError("invalid model")
    return outcome("completed", result=text, session_id=sid, actual_model=actual)


def _same_model(requested: str, actual: str) -> bool:
    # A dated release of the requested alias can resolve to a longer identifier.
    if requested == actual:
        return True
    if re.fullmatch(re.escape(requested) + r"-\d{4}-?\d{2}-?\d{2}", actual):
        return True
    return requested in {"sonnet", "haiku", "opus"} and actual.startswith(f"claude-{requested}-")


def _invoke(binary: str, args: list[str], payload: str, cwd: Path, timeout: float) -> dict:
    try:
        proc = subprocess.Popen(
            [binary, *args],
            cwd=cwd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            start_new_session=True,
            env={**os.environ, "OWL_DELEGATE_ACTIVE": "1"},
        )
    except OSError as exc:
        return outcome("unavailable", error=f"cannot start host: {exc.strerror}")
    try:
        stdout, stderr = proc.communicate(payload.encode("utf-8"), timeout=timeout)
    except (subprocess.TimeoutExpired, KeyboardInterrupt, OSError) as exc:
        # Close the local group. A remote turn may still be running.
        if os.name == "posix":
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        else:
            proc.kill()
        proc.wait()
        return outcome("unknown", error=f"interrupted: {type(exc).__name__}")
    denied = _DENIAL.search(stderr.decode("utf-8", errors="replace")) is not None
    try:
        result = _decode(Path(binary).name, stdout.decode("utf-8"))
    except (ValueError, TypeError, KeyError, AttributeError, IndexError, RecursionError):
        reason = "invalid or incomplete host response"
        if denied:
            reason += " (permission denial reported)"
        return outcome("unknown", error=reason, exit_code=proc.returncode)
    if proc.returncode and result["status"] != "failed":
        return outcome("unknown", error="conflicting host exit", exit_code=proc.returncode)
    if denied:
        return outcome("failed", error="host reported permission denial", exit_code=proc.returncode)
    return dict(result, exit_code=proc.returncode)


def run_once(
    host: str,
    model: str,
    prompt: str,
    *,
    permission: str,
    session: str = "",
    timeout: float = 300,
    cwd: Path | None = None,
) -> dict:
    """Always operate on the caller's inline snapshot, never the live project."""
    if host not in _BUILD or permission not in {"read-only", "write"}:
        return outcome("unavailable", error="unsupported host or permission")
    if session and not SESSION_ID.fullmatch(session):
        return outcome("unavailable", error="invalid session")
    binary = shutil.which(host)
    if not binary or not os.path.isabs(binary):
        return outcome("unavailable", error="host not found on absolute PATH")
    # Stable empty cwd for CLIs that bind session IDs to a project directory.
    legacy = cwd is None
    if legacy:
        cwd = Path.home() / ".cache" / "owl-delegate" / "empty"
    cwd.mkdir(mode=0o700, parents=True, exist_ok=True)
    if cwd.is_symlink() or any(cwd.iterdir()):
        return outcome(
            "unavailable" if legacy else "unknown", error="isolated host directory is not empty"
        )
    args, payload = _BUILD[host](model, prompt, session)
    result = _invoke(binary, args, payload, cwd, timeout)
    if session and result["status"] == "completed" and result.get("session_id") != session:
        return outcome("unknown", error="session changed during resume")
    actual = result.get("actual_model")
    if actual and not _same_model(model, actual):
        return outcome(
            "unknown",
            error="unconfirmed model identity",
            actual_model=actual,
            exit_code=result["exit_code"],
            session_id=result["session_id"],
        )
    return result
