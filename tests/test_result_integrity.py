import json
import os
import runpy
import sys
from argparse import Namespace
from pathlib import Path

import pytest
import runners
import test_dispatch as cli

env = cli.env
START = {"type": "thread.started", "thread_id": "first"}
END = {"type": "turn.completed"}
EDIT = json.dumps({"summary": "done", "files": {"a.txt": "new"}})
MSG = {"type": "item.completed", "item": {"type": "agent_message", "text": EDIT}}


def reply(env, events, *, denial=False):
    binary = Path(env["PATH"]) / "codex"
    raw = "\n".join(map(json.dumps, events))
    binary.write_text(
        f"#!{sys.executable} -S\nimport os,sys\nsys.stdin.read()\n"
        'with open(os.environ["LOG"],"a") as log: log.write("1\\n")\n'
        f"print({raw!r})\n" + ('print("permission denied",file=sys.stderr)\n' if denial else "")
    )


@pytest.mark.parametrize(
    "events",
    [
        [START, {"type": "turn.failed"}, dict(START, thread_id="other"), MSG, END],
        [START, MSG, {"type": "turn.failed"}, END],
        [START, dict(START, thread_id="other"), MSG, END],
        [START, dict(MSG, thread_id="other"), END],
        [MSG, END],
        [START, MSG, dict(END, model="model-other")],
    ],
)
def test_uncertain_result_never_written(env, events):
    reply(env, events)
    result = cli.invoke(env, cli.job(env, permission="write"), code=5)
    assert result["changed"] == [] and "resume" not in result
    assert Path(env["FILE"]).read_text() == "original"
    assert cli.calls(env) == [1]


def test_denial_without_terminal(env):
    reply(env, [START], denial=True)
    result = cli.invoke(env, cli.job(env), code=5)
    assert result["stopped"] is None and "deni" in result["error"]
    assert cli.calls(env) == [1]


@pytest.mark.parametrize(
    "host,events",
    [
        (
            "agy",
            [
                {"event": "init", "conversation_id": "one"},
                {
                    "event": "result",
                    "result": {"status": "SUCCESS", "response": "x", "conversation_id": "two"},
                },
            ],
        ),
        (
            "agy",
            [
                {"event": "result", "result": {"status": "ERROR"}},
                {
                    "event": "result",
                    "result": {"status": "SUCCESS", "response": "x", "conversation_id": "two"},
                },
            ],
        ),
        ("claude", [{"permission_denials": ["write"]}]),
    ],
)
def test_missing_or_inconsistent_terminal(host, events):
    with pytest.raises(ValueError):
        runners._decode(host, "\n".join(map(json.dumps, events)))


def test_alias_and_unreported_model(env):
    for model in ("example-2026-12-15", None):
        reply(env, [START, MSG, dict(END, model=model)])
        result = cli.invoke(env, cli.job(env), "--target", "codex/example")
        assert result["actual_model"] == model


def test_partial_write_reports_applied_files(env, monkeypatch):
    entry = runpy.run_path(str(cli.SCRIPT))
    files = {"a.txt": "one", "b.txt": "two"}
    root = Path(env["FILE"]).parent
    (root / "b.txt").write_text("old")
    job = cli.job(env, scope=list(files), permission="write")
    monkeypatch.setitem(entry["dispatch"].__globals__, "request", lambda: job)
    monkeypatch.delenv("OWL_DELEGATE_ACTIVE", raising=False)
    monkeypatch.setenv("HOME", env["HOME"])

    def run(*args, **kwargs):
        return runners.outcome(
            "completed", session_id="sid", result=json.dumps({"summary": "done", "files": files})
        )

    monkeypatch.setattr(runners, "run_once", run)
    replace = os.replace

    def interrupt(src, dest):
        if dest.name == "b.txt":
            raise OSError("interrupted")
        replace(src, dest)

    monkeypatch.setattr(os, "replace", interrupt)
    result = entry["dispatch"](Namespace(target="codex/test", timeout=2))
    assert result["status"] == "failed" and result["changed"] == ["a.txt"]
    assert "resume" not in result and "result" not in result
    assert (root / "a.txt").read_text() == "one" and (root / "b.txt").read_text() == "old"
