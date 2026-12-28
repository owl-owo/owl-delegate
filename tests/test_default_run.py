import io
import json
import sys
from pathlib import Path

import owl_delegate as cli
import pytest


@pytest.fixture
def calls(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.delenv("OWL_DELEGATE_ACTIVE", raising=False)
    monkeypatch.setattr(
        cli.discovery,
        "discover",
        lambda: {
            "claude": {"models": []},
            "agy": {"models": ["bad id", "first", "second"]},
            "codex": {"models": ["third", "fourth"]},
        },
    )
    monkeypatch.setattr(
        cli,
        "suggest_routes",
        lambda model, targets: dict.fromkeys(cli.routes.TIERS, [model, "codex/third"]),
    )
    log = []

    def run(host, model, prompt, *, permission, cwd, session, timeout):
        Path(cwd).mkdir(mode=0o700, parents=True, exist_ok=True)
        assert not list(Path(cwd).iterdir())
        log.append((host, model, prompt, permission))
        return cli.runners.outcome("completed", result="Python 3.9")

    monkeypatch.setattr(cli.runners, "run_once", run)
    return log


def initialize(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["owl-delegate", "init"])
    assert cli.main() == 0
    capsys.readouterr()


def delegate(monkeypatch, capsys, code=0):
    root = Path.home()
    (root / "pyproject.toml").write_text('requires-python = ">=3.9"')
    (root / "secret").write_text("unrelated")
    monkeypatch.chdir(root)
    data = dict(task="Minimum Python?", scope=["pyproject.toml"])
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(json.dumps(data).encode())))
    monkeypatch.setattr(sys, "argv", ["owl-delegate", "run"])
    assert cli.main() == code
    return json.loads(capsys.readouterr().out)


def test_default_uses_init_order_and_real_scope(calls, monkeypatch, capsys):
    path = cli.routes.config_path()
    path.parent.mkdir()
    original = "default: agy/first\nlow:\n  - claude/custom\nmedium: []\nhigh: []\n"
    path.write_text(original)
    initialize(monkeypatch, capsys)
    assert not calls and path.read_text() == original
    monkeypatch.setattr(cli.discovery, "discover", lambda: pytest.fail("unexpected probe"))
    answer = delegate(monkeypatch, capsys)
    assert answer["target"] == "agy/first" and answer["result"] == "Python 3.9"
    host, model, prompt, permission = calls[0]
    assert (host, model, permission) == ("agy", "first", "read-only")
    assert "Minimum Python?" in prompt and "requires-python" in prompt and "unrelated" not in prompt
    assert answer["version"] == 1
    assert delegate(monkeypatch, capsys)["target"] == "agy/first"
    assert len(calls) == 2


def test_missing_and_temporarily_undiscoverable_defaults(calls, monkeypatch, capsys):
    assert delegate(monkeypatch, capsys, 3)["started"] is False
    initialize(monkeypatch, capsys)
    assert cli.routes.default_target(cli.routes.config_path()) == "agy/first"
    monkeypatch.setattr(cli.discovery, "discover", lambda: {})
    initialize(monkeypatch, capsys)
    assert cli.routes.default_target(cli.routes.config_path()) == "agy/first"
    assert not calls


def test_default_never_retries(calls, monkeypatch, capsys):
    def unavailable(host, model, *args, **kwargs):
        calls.append((host, model))
        return cli.runners.outcome("unavailable", error="offline")

    monkeypatch.setattr(cli.runners, "run_once", unavailable)
    initialize(monkeypatch, capsys)
    assert delegate(monkeypatch, capsys, 3)["status"] == "unavailable"
    assert calls == [("agy", "first")]


def test_default_refuses_recursion(calls, monkeypatch, capsys):
    initialize(monkeypatch, capsys)
    monkeypatch.setenv("OWL_DELEGATE_ACTIVE", "1")
    assert delegate(monkeypatch, capsys, 2)["status"] == "invalid" and not calls


def test_route_shows_and_preserves_saved_default(calls, monkeypatch, capsys):
    initialize(monkeypatch, capsys)
    monkeypatch.setattr(sys, "argv", ["owl-delegate", "route"])
    assert cli.main() == 0
    assert "default: agy/first" in capsys.readouterr().out
    monkeypatch.setattr(cli.discovery, "discover", lambda: {"codex": {"models": ["new"]}})
    initialize(monkeypatch, capsys)
    assert delegate(monkeypatch, capsys)["target"] == "agy/first"
    assert len(calls) == 1
