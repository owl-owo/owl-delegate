import json
import sys
from pathlib import Path

import pytest
import runners

FAKE = """
import json, os, sys, time
from pathlib import Path
host = Path(sys.argv[0]).name
args = sys.argv[1:]
payload = sys.stdin.read()
if host == "agy":
    payload = json.loads(payload)["message"]["content"]
Path(os.environ["LOG"]).write_text(json.dumps([args,payload,str(Path.cwd())]))
mode = os.environ.get("MODE")
if mode == "hang":
    time.sleep(15)
if mode == "partial":
    Path("partial").write_text("unfinished")
    sys.exit(42)
if mode == "deny":
    print("permission denied", file=sys.stderr)
if mode == "bad":
    print("not JSON")
    sys.exit(0)
if host == "codex":
    print(json.dumps({"type":"thread.started","thread_id":"abc123"}))
    print(json.dumps({"type":"item.completed","item":{"type":"agent_message","text":"ok"}}))
    if mode != "truncated":
        print(json.dumps({"type":"turn.completed"}))
elif host == "claude":
    print(json.dumps({"type":"result", "subtype":"success","session_id":"abc123",
        "is_error":False,"permission_denials":["write"] if mode=="blocked" else [],"result":"ok"}))
elif host == "agy":
    print(json.dumps({"event":"result","result":{"conversation_id":"abc123",
        "status":"SUCCESS","response":"ok"}}))
"""


@pytest.fixture(params=["claude", "codex", "agy"])
def host(request, tmp_path, monkeypatch):
    binary = tmp_path / request.param
    binary.write_text(f"#!{sys.executable}\n" + FAKE)
    binary.chmod(0o755)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("PATH", str(tmp_path))
    monkeypatch.setenv("LOG", str(tmp_path / "log"))
    monkeypatch.delenv("MODE", raising=False)
    return request.param


def call(host, **kwargs):
    return runners.run_once(host, "model-v1", "private task", permission="read-only", **kwargs)


def test_invocation_and_resume(host, tmp_path):
    """模拟三种宿主续接，检查私有任务的传递方式和各端调用限制。

    正文应走标准输入，目录独立且为空。模型、会话号、限制参数和返回结果均应匹配。
    """
    result = call(host, session="abc123")
    assert result["session_id"] == "abc123"
    assert result["status"] == "completed" and result["result"] == "ok"
    args, data, cwd = json.loads((tmp_path / "log").read_text())
    assert data == "private task" and data not in args
    assert Path(cwd) != tmp_path and not list(Path(cwd).iterdir())
    assert args[args.index("--model") + 1] == "model-v1"
    resume = {"claude": "--resume", "codex": "resume", "agy": "--conversation"}[host]
    assert args[args.index(resume) + 1] == "abc123"
    if host == "claude":
        assert args[args.index("--tools") + 1] == "" and "--strict-mcp-config" in args
    elif host == "codex":
        assert args[args.index("--sandbox") + 1] == "read-only" and "shell_tool" in args
    else:
        deny = json.loads(args[args.index("--settings") + 1])["permissions"]["deny"]
        assert {"read_file(*)", "write_file(*)", "command(*)", "mcp(*)"} <= set(deny)


@pytest.mark.parametrize(
    "mode,status",
    [
        ("bad", "unknown"),
        ("partial", "unknown"),
        ("deny", "failed"),
        ("hang", "unknown"),
    ],
)
def test_no_retry_after_start(host, mode, status, monkeypatch, tmp_path):
    """区分宿主启动后的异常，防止上层误认为尚未启动。

    损坏输出、中断或超时应为未知。即使退出码为零，明确的权限拒绝仍应判为失败。
    """
    monkeypatch.setenv("MODE", mode)
    result = call(host, timeout=0.25 if mode == "hang" else 5)
    assert result["status"] == status and result["started"] is not False
    if mode == "partial":
        assert result["exit_code"] == 42 and result["stopped"] is None
        assert not (tmp_path / "partial").exists()
    if mode == "deny":
        assert result["exit_code"] == 0


def test_no_capability_or_executable(host, tmp_path):
    """权限不支持、会话号像选项或程序缺失时，防止启动无效调用。

    前两种应返回不可用，程序缺失时应报告未启动，三种都不生成调用日志。
    """
    assert runners.run_once(host, "m", "x", permission="admin")["status"] == "unavailable"
    assert call(host, session="--last")["status"] == "unavailable"
    (tmp_path / host).unlink()
    assert call(host)["started"] is False
    assert not (tmp_path / "log").exists()


def test_unsafe_cwd_rejected(host, tmp_path):
    """旧工作目录已有文件时，防止带着残留内容启动宿主。

    三种宿主都应返回不可用且不生成调用日志。
    """
    cache = tmp_path / ".cache/owl-delegate/empty"
    cache.mkdir(parents=True)
    (cache / "instructions").write_text("not clean")
    assert call(host)["status"] == "unavailable"
    assert not (tmp_path / "log").exists()


def test_unexpected_response(host, monkeypatch):
    """防止不同宿主的异常回复被当作正常完成。

    Claude 明确拒绝时应失败，Codex 缺少终态或 Antigravity 会话号不符时应为未知。
    """
    if host == "claude":
        monkeypatch.setenv("MODE", "blocked")
        assert call(host)["status"] == "failed"
    elif host == "codex":
        monkeypatch.setenv("MODE", "truncated")
        assert call(host)["status"] == "unknown"
    else:
        assert call(host, session="xyz")["status"] == "unknown"
