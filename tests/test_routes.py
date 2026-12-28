import json
import os
import subprocess
import sys
from pathlib import Path

import discovery
import pytest
import routes

CLI = Path(__file__).resolve().parents[1] / "scripts/owl_delegate.py"
ORDERED = "high: []\nlow:\n  - claude/one\n  - agy/two\n  - codex/three\nmedium: []\n"


def invoke(tmp_path, *args):
    return subprocess.run(
        [sys.executable, str(CLI), *args],
        cwd=tmp_path,
        env={**os.environ, "XDG_CONFIG_HOME": str(tmp_path), "PATH": str(tmp_path)},
        capture_output=True,
        text=True,
    )


def test_no_probe_on_query_and_no_creation(tmp_path):
    """仅查看路径和路由时，防止产生配置或触发模型探测。

    应显示预期路径和未初始化提示，不创建配置目录，也不调用模拟的 Codex。
    """
    binary = tmp_path / "codex"
    binary.write_text(f"#!/bin/sh\n: > '{tmp_path}/probe'\nexit 1\n")
    binary.chmod(0o755)
    config = tmp_path / "owl-delegate/routes.yaml"
    assert invoke(tmp_path, "route", "--path").stdout == str(config) + "\n"
    assert "not initialized" in invoke(tmp_path, "route").stdout
    assert not config.parent.exists()
    assert not (tmp_path / "probe").exists()


def test_empty_init_preserves_custom_order(tmp_path):
    """没有可用宿主时，防止重复初始化覆盖手填的候选顺序。

    首次生成空表，再次初始化保留手填原文，查表按原顺序展示。
    """
    reply = json.loads(invoke(tmp_path, "init").stdout)
    assert reply["created"]
    assert all(h["status"] == "not_installed" for h in reply["hosts"].values())
    config = Path(reply["path"])
    assert config.read_text() == routes.EMPTY
    config.write_text(ORDERED)
    assert not json.loads(invoke(tmp_path, "init").stdout)["created"]
    assert config.read_text() == ORDERED
    assert "claude/one -> agy/two -> codex/three" in invoke(tmp_path, "route").stdout


def test_user_isolation(tmp_path, monkeypatch):
    """不同用户未指定配置目录时，防止读到另一人的路由。

    每个用户都应在自己的主目录下首次建表，初始低档为空。
    """
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    for user in ["alice", "bob"]:
        monkeypatch.setenv("HOME", str(tmp_path / user))
        path = routes.config_path()
        assert path == tmp_path / user / ".config/owl-delegate/routes.yaml"
        assert routes.initialize(path, {}, pytest.fail)["created"]
        assert routes.load(path)["low"] == []
        path.write_text(ORDERED)


@pytest.mark.parametrize(
    "bad",
    ["  - other/a", "  - codex/--flag", "  - agy/a;cmd", "low: []", "  - codex/model x", "key: []"],
)
def test_reject_invalid_config_with_line(tmp_path, bad):
    """错误的条目、档位或键名进入配置时，防止查询或初始化悄悄改写。

    两条命令都应以 2 退出并提示第 4 行，原始内容不变。
    """
    invoke(tmp_path, "init")
    config = tmp_path / "owl-delegate/routes.yaml"
    original = routes.EMPTY + bad + "\n"
    config.write_text(original)
    for cmd in ["route", "init"]:
        result = invoke(tmp_path, cmd)
        assert result.returncode == 2 and "line 4" in result.stderr
        assert config.read_text() == original


def test_invalid_target_and_missing_key():
    """防止把非法目标或不完整路由当作有效配置。

    非法宿主、模型名应被拒绝，缺少档位或错误的列表项应报告第 2 行。
    """
    for value in ("codex/--arg", "claude/model;touch", "x/abc", "agy/", "agy/a b"):
        with pytest.raises(ValueError):
            routes.split_target(value)
    with pytest.raises(ValueError, match="line 2"):
        routes.parse("low: []")
    with pytest.raises(ValueError, match="line 2"):
        routes.parse("low:\n  - codex/--flag\nmedium: []\nhigh: []")


def test_independent_probes(monkeypatch):
    """一端探测超时时，防止其他宿主的可见模型和描述一起丢失。

    Antigravity 应标超时，Claude 保持手工配置，Codex 只列出可见模型及描述。
    """
    monkeypatch.setattr(discovery.shutil, "which", lambda host: host)

    def probe(args, **kwargs):
        assert kwargs["timeout"] and not kwargs.get("shell")
        if args == ["agy", "models"]:
            raise subprocess.TimeoutExpired(args, 8)
        assert args == ["codex", "debug", "models"]
        data = {
            "models": [
                {"slug": "a", "visibility": "list", "description": "Fast edits"},
                {"slug": "b", "visibility": "hide"},
            ]
        }
        return subprocess.CompletedProcess(args, 0, json.dumps(data))

    monkeypatch.setattr(subprocess, "run", probe)
    found = discovery.discover()
    assert found["claude"]["status"] == "manual"
    assert found["agy"]["status"] == "timeout"
    assert found["codex"]["models"] == ["a"]
    assert found["codex"]["descriptions"] == {"a": "Fast edits"}


def test_unsupported_catalog_does_not_block_other_host(monkeypatch):
    """不同宿主返回同一份文本时，防止一端不识别格式就丢掉另一端的清单。

    Codex 应标为不可用，Antigravity 仍应提取模型名和描述。
    """
    monkeypatch.setattr(discovery.shutil, "which", lambda host: host)

    def probe(args, **kwargs):
        return subprocess.CompletedProcess(args, 0, "Models:\ngemini-x   (default)\n")

    monkeypatch.setattr(subprocess, "run", probe)
    found = discovery.discover()
    assert found["agy"]["models"] == ["gemini-x"]
    assert found["agy"]["descriptions"] == {"gemini-x": "(default)"}
    assert found["codex"]["status"] == "unavailable"
