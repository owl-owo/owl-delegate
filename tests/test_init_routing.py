"""Regression for successful discovery followed by three empty routes."""

import json
import sys

import owl_delegate as cli
import pytest


@pytest.mark.parametrize("legacy", [False, True], ids=["fresh", "existing-empty-table"])
def test_init_persists_agent_choices_and_route_shows_them(tmp_path, monkeypatch, capsys, legacy):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.setenv("PATH", str(tmp_path))
    monkeypatch.delenv("OWL_DELEGATE_ACTIVE", raising=False)
    path = tmp_path / "owl-delegate/routes.yaml"
    if legacy:
        path.parent.mkdir()
        path.write_text("low: []\nmedium: []\nhigh: []\n", encoding="utf-8")
        path.with_name("default-model").write_text("agy/orbit-7", encoding="utf-8")

    catalog = {
        "claude": {"status": "manual", "models": []},
        "agy": {"status": "listed", "models": ["orbit-7", "orbit-2"]},
        "codex": {"status": "listed", "models": ["nova-3"]},
    }
    choices = {
        "low": ["agy/orbit-2", "codex/nova-3"],
        "medium": ["agy/orbit-7", "codex/nova-3"],
        "high": ["codex/nova-3", "agy/orbit-7"],
    }
    calls = []

    def suggest(host, model, prompt, *, permission, **kwargs):
        calls.append((host, model))
        assert permission == "read-only"
        assert all(name in prompt for item in catalog.values() for name in item["models"])
        return cli.runners.outcome("completed", result=json.dumps(choices))

    monkeypatch.setattr(cli.discovery, "discover", lambda: catalog)
    monkeypatch.setattr(cli.runners, "run_once", suggest)
    monkeypatch.setattr(sys, "argv", ["owl-delegate", "init"])
    assert cli.main() == 0
    capsys.readouterr()

    # Verify what a subsequent CLI invocation can read, not just the init response.
    table = cli.routes.load(path)
    for tier, targets in choices.items():
        assert table[tier] == targets
    assert "default: agy/orbit-7" in path.read_text(encoding="utf-8").splitlines()
    monkeypatch.setattr(sys, "argv", ["owl-delegate", "route"])
    assert cli.main() == 0
    lines = capsys.readouterr().out.splitlines()
    assert "default: agy/orbit-7" in lines
    for tier, targets in choices.items():
        assert f"{tier}: {' -> '.join(targets)}" in lines
    assert len(calls) == 1


@pytest.mark.parametrize(
    "reply",
    [
        {"status": "unknown", "error": "timeout"},
        {"status": "completed", "result": "not JSON"},
        {"status": "completed", "result": '{"low":[],"medium":[],"high":[]}'},
        {"status": "completed", "result": '{"low":["agy/fake"],"medium":[],"high":[]}'},
        {"status": "completed", "result": '{"low":["agy/a","agy/a"],"medium":[],"high":[]}'},
        {"status": "completed", "result": '{"low":["agy/a"],"high":[]}'},
    ],
)
def test_bad_proposals_keep_default_and_explain_failure(tmp_path, monkeypatch, capsys, reply):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.delenv("OWL_DELEGATE_ACTIVE", raising=False)
    monkeypatch.setattr(cli.discovery, "discover", lambda: {"agy": {"models": ["a"]}})
    monkeypatch.setattr(cli.runners, "run_once", lambda *args, **kwargs: reply)
    monkeypatch.setattr(sys, "argv", ["owl-delegate", "init"])
    assert cli.main() == 0
    output = capsys.readouterr()
    report = json.loads(output.out)
    assert "route generation failed" in output.err and report["warning"]
    assert cli.routes.default_target(cli.routes.config_path()) == "agy/a"
    assert report["routes"] == {"low": [], "medium": [], "high": []}


def test_migrate_custom_order_once_without_agent(tmp_path):
    path = tmp_path / "routes.yaml"
    original = "# user order\nlow:\n  - claude/custom\nmedium: []\nhigh: []\n"
    path.write_text(original)
    legacy = tmp_path / "default-model"
    legacy.write_text("codex/manual")
    for _ in range(2):
        cli.routes.initialize(path, {"agy/new": ""}, pytest.fail)
        assert path.read_text() == "default: codex/manual\n" + original
        assert not legacy.exists()


def test_agent_cannot_overwrite_edits_during_generation(tmp_path):
    path = tmp_path / "routes.yaml"
    path.write_text(cli.routes.EMPTY)
    edited = "low: []\nmedium: []\nhigh:\n  - codex/manual\n"

    def suggest(*args):
        path.write_text(edited)
        return {"low": ["agy/a"], "medium": [], "high": []}

    with pytest.raises(ValueError, match="changed during initialization"):
        cli.routes.initialize(path, {"agy/a": ""}, suggest)
    assert path.read_text() == edited


def test_partial_suggestion_warns_and_is_not_regenerated(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.delenv("OWL_DELEGATE_ACTIVE", raising=False)
    catalog = {"agy": {"models": ["new-id"], "descriptions": {"new-id": "Fast edits"}}}
    monkeypatch.setattr(cli.discovery, "discover", lambda: catalog)

    def suggest(host, model, prompt, **kwargs):
        assert (host, model) == ("agy", "new-id")
        assert "Fast edits" in prompt
        return cli.runners.outcome(
            "completed", result='{"low":["agy/new-id"],"medium":[],"high":[]}'
        )

    monkeypatch.setattr(cli.runners, "run_once", suggest)
    monkeypatch.setattr(sys, "argv", ["owl-delegate", "init"])
    assert cli.main() == 0
    output = capsys.readouterr()
    assert "unassigned tiers: medium, high" in output.err
    assert json.loads(output.out)["routes"]["low"] == ["agy/new-id"]
    monkeypatch.setattr(cli.runners, "run_once", pytest.fail)
    assert cli.main() == 0
    assert json.loads(capsys.readouterr().out)["routes"]["low"] == ["agy/new-id"]


@pytest.mark.parametrize(
    "invalid", [["codex/a"], ["codex/a", "codex/b"], [], ["agy/c", "codex/a", "agy/d"]]
)
def test_multi_host_plans_must_cover_every_host_once_per_tier(tmp_path, invalid):
    targets = dict.fromkeys(["codex/a", "codex/b", "agy/c", "agy/d"], "")
    path = tmp_path / "routes.yaml"
    choices = {"low": ["agy/c", "codex/a"], "medium": invalid, "high": ["codex/b", "agy/d"]}
    report = cli.routes.initialize(path, targets, lambda *_: choices)
    assert "route generation failed" in report["warning"] and "medium" in report["warning"]
    assert cli.routes.default_target(path) == "codex/a"
    assert not any(report["routes"].values())


def test_manual_same_host_backups_are_preserved(tmp_path):
    path = tmp_path / "routes.yaml"
    original = "default: codex/a\nlow:\n  - codex/a\n  - codex/b\nmedium: []\nhigh: []\n"
    path.write_text(original)
    report = cli.routes.initialize(path, {"codex/a": "", "agy/c": ""}, pytest.fail)
    assert report["routes"]["low"] == ["codex/a", "codex/b"]
    assert path.read_text() == original


def test_single_host_cannot_offer_cross_host_backup(tmp_path):
    path = tmp_path / "routes.yaml"
    choices = dict.fromkeys(cli.routes.TIERS, ["codex/a"])
    report = cli.routes.initialize(path, {"codex/a": ""}, lambda *_: choices)
    assert report["routes"] == choices
    assert "no cross-host backup" in report["warning"]
