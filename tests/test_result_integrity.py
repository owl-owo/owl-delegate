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
    """混入其他会话、终态矛盾、缺少开始事件或模型不符时，防止误写。

    应以 5 退出，只调用一次，原件不变，改动列表为空且不返回续接信息。
    """
    reply(env, events)
    result = cli.invoke(env, cli.job(env, permission="write"), code=5)
    assert result["changed"] == [] and "resume" not in result
    assert Path(env["FILE"]).read_text() == "original"
    assert cli.calls(env) == [1]


def test_denial_without_terminal(env):
    """只有拒绝提示却没有结束事件时，防止误报任务已经停止。

    应保留拒绝线索，停止状态为未知，宿主只调用一次。
    """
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
    """防止会话不一致、结果互相矛盾或缺少有效终态的回执被当作成功。

    模拟的 Antigravity 和 Claude 异常回执均应在解析时抛出 ValueError。
    """
    with pytest.raises(ValueError):
        runners._decode(host, "\n".join(map(json.dumps, events)))


def test_alias_and_unreported_model(env):
    """模型返回日期版本或没有标识时，防止猜测或丢失实际型号。

    两次请求均应成功，有版本就原样记录，缺失时保留空值。
    """
    for model in ("example-2026-12-15", None):
        reply(env, [START, MSG, dict(END, model=model)])
        result = cli.invoke(env, cli.job(env), "--target", "codex/example")
        assert result["actual_model"] == model


def test_partial_write_reports_applied_files(env, monkeypatch):
    """模拟第二个文件写入中断，防止误报全部成功或继续使用不完整结果。

    只报告已改的第一个文件，第二个保留原文，返回失败且不附结果和续接信息。
    """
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
