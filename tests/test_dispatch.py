import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/owl_delegate.py"
TABLE = "low:\n  - agy/first\n  - codex/second\n  - claude/third\nmedium: []\nhigh: []\n"
FAKE = """
import json, os, sys, time
from pathlib import Path
args = sys.argv
host = Path(args[0]).name
data = sys.stdin.read()
with open(os.environ["LOG"],"a") as f:
    f.write(json.dumps([host, args[1:], data])+"\\n")
if os.environ.get("MODE")=="timeout":
    time.sleep(15)
if os.environ.get("MODE")=="broken":
    print("partial")
    sys.exit(1)
if os.environ.get("MODE")=="conflict":
    Path(os.environ["FILE"]).write_text("local changes")
if os.environ.get("MODE")=="permission":
    print("tool write blocked",file=sys.stderr)
reply = os.environ.get("REPLY","reviewed")
if host=="codex":
    print(json.dumps({"type":"thread.started","thread_id":"codex-1"}))
    print(json.dumps({"type":"item.completed","item":{"type":"agent_message","text":reply}}))
    print(json.dumps({"type":"turn.completed"}))
else:
    print(json.dumps({"type":"result","subtype":"success","session_id":"claude-1",
                      "result":reply}))
"""


@pytest.fixture
def env(tmp_path):
    tools = tmp_path / "bin"
    tools.mkdir()
    for name in ("codex", "claude"):
        exe = tools / name
        exe.write_text(f"#!{sys.executable} -S\n" + FAKE)
        exe.chmod(0o755)
    config = tmp_path / "config/owl-delegate/routes.yaml"
    config.parent.mkdir(parents=True)
    config.write_text(TABLE)
    project = tmp_path / "work"
    project.mkdir()
    (project / "a.txt").write_text("original")
    return {
        "HOME": str(tmp_path),
        "XDG_CONFIG_HOME": str(tmp_path / "config"),
        "PATH": str(tools),
        "LOG": str(tmp_path / "log"),
        "FILE": str(project / "a.txt"),
    }


def job(env, **fields):
    base = {
        "version": 1,
        "task": "review",
        "workspace": str(Path(env["FILE"]).parent),
        "scope": ["a.txt"],
        "task_id": "test",
    }
    return dict(base, **fields)


def invoke(env, data, *args, code=0):
    cmd = [sys.executable, "-B", str(SCRIPT), "run", *(args or ("--tier", "low"))]
    out = subprocess.run(
        cmd,
        cwd=env["HOME"],
        env=env,
        capture_output=True,
        input=json.dumps(data),
        text=True,
        timeout=10,
    )
    assert out.returncode == code, (out.stdout, out.stderr)
    response = json.loads(out.stdout)
    assert response["version"] == 1
    return response


def calls(env):
    log = Path(env["LOG"])
    return [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []


def test_order_and_explicit_target(env):
    first = invoke(env, job(env))
    assert first["target"] == "codex/second" and first["skipped"][0]["target"] == "agy/first"
    assert first["result"] == "reviewed" and first["actual_model"] is None
    table = Path(env["XDG_CONFIG_HOME"]) / "owl-delegate/routes.yaml"
    table.write_text("bad")
    invoke(env, job(env), code=2)
    direct = invoke(env, job(env), "--target", "claude/third")
    assert direct["target"] == "claude/third"
    assert [c[0] for c in calls(env)] == ["codex", "claude"]


def test_empty_legacy_and_exhausted(env):
    assert invoke(env, job(env), "--tier", "medium", code=3)["started"] is False
    assert invoke(env, job(env, hosts=["agy"]), code=2)["started"] is False
    assert invoke(env, job(env, hosts=["agy"]), "--target", "codex/x", code=2)["started"] is False
    assert invoke(env, job(env), "--target", "agy/missing", code=3)["started"] is False
    assert not calls(env)


@pytest.mark.parametrize(
    "fields",
    [
        {"version": 2},
        {"version": True},
        {"permission": "root"},
        {"hosts": []},
        {"hosts": ["other"]},
        {"scope": None},
        {"scope": ["../a"]},
        {"scope": ["/tmp/test"]},
        {"scope": [".env"]},
        {"scope": ["unknown.txt"]},
        {"unexpected": "ignored"},
        {"task": ""},
        {"workspace": "."},
    ],
)
def test_invalid_requests(env, fields):
    assert invoke(env, job(env, **fields), code=2)["status"] == "invalid"
    assert not calls(env)


def test_no_recursion_or_link_escape(env):
    f = Path(env["FILE"])
    (f.parent / "other").symlink_to(f)
    invoke(env, job(env, scope=["other"]), code=2)
    invoke(dict(env, OWL_DELEGATE_ACTIVE="1"), job(env), code=2)
    assert not calls(env)


def test_directory_is_read_only_and_filtered(env):
    work = Path(env["FILE"]).parent
    (work / "src").mkdir()
    (work / "src/file").write_text("visible")
    (work / "src/.env").write_text("must-not-share")
    invoke(env, job(env, scope=["src"], permission="write"), code=2)
    invoke(env, job(env, scope=["src"]))
    [(host, argv, prompt)] = calls(env)
    assert host == "codex" and "visible" in prompt
    assert "original" not in prompt and "must-not-share" not in prompt
    assert "visible" not in str(argv)


@pytest.mark.parametrize("mode,rc", [("timeout", 5), ("broken", 5), ("permission", 4)])
def test_no_retry_after_start(env, mode, rc):
    args = ["--tier", "low", "--timeout", "0.4" if mode == "timeout" else "4"]
    result = invoke(dict(env, MODE=mode), job(env), *args, code=rc)
    assert result["status"] in ("unknown", "failed")
    assert result["started"] is not False
    assert [c[0] for c in calls(env)] == ["codex"]


def test_resume_requires_same_task_target_and_scope(env):
    first = invoke(env, job(env))
    retry = job(env, task="recheck", resume=first["resume"])
    invoke(env, retry, "--target", "codex/second")
    assert "codex-1" in calls(env)[1][1]
    invoke(env, retry, "--target", "claude/third", code=2)
    invoke(env, retry, code=2)
    for key, value in [("task_id", "new"), ("permission", "write"), ("scope", [])]:
        invoke(env, dict(retry, **{key: value}), "--target", "codex/second", code=2)
    fresh = invoke(env, job(env), "--target", "claude/third")
    assert fresh["session_id"] == "claude-1"
    assert len(calls(env)) == 3 and "codex-1" not in calls(env)[-1][1]


def test_edit_new_and_existing_files(env):
    reply = {"summary": "updated", "files": {"a.txt": "replaced", "b.txt": "added"}}
    env["REPLY"] = json.dumps(reply)
    result = invoke(env, job(env, permission="write", scope=["a.txt", "b.txt"]))
    assert result["changed"] == ["a.txt", "b.txt"]
    assert Path(env["FILE"]).read_text() == "replaced"
    assert Path(env["FILE"]).with_name("b.txt").read_text() == "added"


def test_reject_invalid_writes_and_preserve_changes(env):
    f = Path(env["FILE"])
    env["REPLY"] = json.dumps({"summary": "oops", "files": {"a.txt": "x", "b.txt": "y"}})
    invoke(env, job(env))
    result = invoke(env, job(env, permission="write"), code=4)
    assert result["changed"] == [] and f.read_text() == "original"
    assert not f.with_name("b.txt").exists()
    env["REPLY"] = json.dumps({"summary": "oops", "files": {"a.txt": "x"}})
    invoke(dict(env, MODE="conflict"), job(env, permission="write"), code=4)
    assert f.read_text() == "local changes"
    assert len(calls(env)) == 3


def test_independent_install(env):
    home = Path(env["HOME"])
    dest = home / "installed/scripts"
    dest.mkdir(parents=True)
    for name in ("owl_delegate.py", "routes.py", "runners.py", "discovery.py"):
        shutil.copy2(SCRIPT.parent / name, dest / name)
    tools = Path(env["PATH"])
    (tools / "python3").write_text(f'#!/bin/sh\nexec "{sys.executable}" -S -B "$@"\n')
    (tools / "python3").chmod(0o755)
    (tools / "owl-delegate").symlink_to(dest / "owl_delegate.py")
    assert not any(shutil.which(tool, path=env["PATH"]) for tool in ("uv", "pytest", "rail"))
    assert not (home / "kanban").exists()

    def cli(*args, data=""):
        return subprocess.run(
            ["owl-delegate", *args],
            cwd=home,
            env=env,
            text=True,
            input=data,
            capture_output=True,
            check=True,
        ).stdout

    assert cli("route", "--path").strip() == cli("route").splitlines()[0]
    result = json.loads(cli("run", "--tier", "low", data=json.dumps(job(env))))
    assert result["result"] == "reviewed"
    shutil.rmtree(dest.parent)
    assert not (tools / "owl-delegate").exists()


def test_readme_contract_round_trip(env):
    examples = (ROOT / "README.md").read_text().split("```json\n")[1:]
    request, expected, empty = [json.loads(block.split("```")[0]) for block in examples]
    request["workspace"] = str(Path(env["FILE"]).parent)
    reply = invoke(env, request, "--target", expected["target"])
    assert reply.keys() == expected.keys()
    assert reply["resume"].keys() == expected["resume"].keys()
    assert reply["status"] == expected["status"] and reply["target"] == expected["target"]
    assert invoke(env, request, "--tier", "medium", code=3) == empty
    assert len(calls(env)) == 1


@pytest.mark.parametrize("options", [("--target", "codex/second"), ("--tier", "low")])
def test_minimal_explicit_routes(env, options):
    data = {"task": "Review", "scope": ["work/a.txt"]}
    reply = invoke(env, data, *options)
    assert reply["target"] == "codex/second"
    assert reply["resume"]["workspace"] == str(Path(env["HOME"]).resolve())
    assert reply["resume"]["permission"] == "read-only"
    assert reply["resume"]["task_id"] != invoke(env, data, *options)["resume"]["task_id"]
    assert "original" in calls(env)[0][2]


@pytest.mark.parametrize(
    "data",
    [{}, {"task": "review"}, {"scope": []}, {"task": "review", "scope": [], "hosts": ["codex"]}],
)
def test_missing_fields_and_removed_filter_stop_before_dispatch(env, data):
    assert invoke(env, data, code=2)["started"] is False
    assert not calls(env)


def test_generated_routes_fail_over_to_another_host(env):
    import routes

    path = Path(env["XDG_CONFIG_HOME"]) / "owl-delegate/routes.yaml"
    path.write_text(routes.EMPTY)
    choices = dict.fromkeys(routes.TIERS, ["agy/first", "codex/second"])
    report = routes.initialize(path, {"agy/first": "", "codex/second": ""}, lambda *_: choices)
    assert report["warning"] is None
    for tier in routes.TIERS:
        reply = invoke(env, job(env), "--tier", tier)
        assert reply["target"] == "codex/second"
        assert reply["skipped"] == [
            {"target": "agy/first", "reason": "host not found on absolute PATH"}
        ]
    assert [call[0] for call in calls(env)] == ["codex"] * 3
