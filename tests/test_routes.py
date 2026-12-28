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
    binary = tmp_path / "codex"
    binary.write_text(f"#!/bin/sh\n: > '{tmp_path}/probe'\nexit 1\n")
    binary.chmod(0o755)
    config = tmp_path / "owl-delegate/routes.yaml"
    assert invoke(tmp_path, "route", "--path").stdout == str(config) + "\n"
    assert "not initialized" in invoke(tmp_path, "route").stdout
    assert not config.parent.exists()
    assert not (tmp_path / "probe").exists()


def test_empty_init_preserves_custom_order(tmp_path):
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
    invoke(tmp_path, "init")
    config = tmp_path / "owl-delegate/routes.yaml"
    original = routes.EMPTY + bad + "\n"
    config.write_text(original)
    for cmd in ["route", "init"]:
        result = invoke(tmp_path, cmd)
        assert result.returncode == 2 and "line 4" in result.stderr
        assert config.read_text() == original


def test_invalid_target_and_missing_key():
    for value in ("codex/--arg", "claude/model;touch", "x/abc", "agy/", "agy/a b"):
        with pytest.raises(ValueError):
            routes.split_target(value)
    with pytest.raises(ValueError, match="line 2"):
        routes.parse("low: []")
    with pytest.raises(ValueError, match="line 2"):
        routes.parse("low:\n  - codex/--flag\nmedium: []\nhigh: []")


def test_independent_probes(monkeypatch):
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
    monkeypatch.setattr(discovery.shutil, "which", lambda host: host)

    def probe(args, **kwargs):
        return subprocess.CompletedProcess(args, 0, "Models:\ngemini-x   (default)\n")

    monkeypatch.setattr(subprocess, "run", probe)
    found = discovery.discover()
    assert found["agy"]["models"] == ["gemini-x"]
    assert found["agy"]["descriptions"] == {"gemini-x": "(default)"}
    assert found["codex"]["status"] == "unavailable"
