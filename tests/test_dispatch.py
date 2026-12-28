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
    """区分按档派发和点名派发，防止错误配置挡住直接指定的目标。

    按档应跳过缺失宿主。损坏路由表后按档报错，直接点名仍能调用指定宿主。
    """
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
    """候选为空、请求带旧字段或指定宿主缺失时，防止误派发。

    空档和目标缺失应返回不可用，旧 hosts 字段应被拒绝，均无宿主调用。
    """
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
    """逐项传入错误版本、权限、范围、工作区或任务字段，防止无效请求外发。

    每种输入均应返回 invalid，宿主调用记录为空。
    """
    assert invoke(env, job(env, **fields), code=2)["status"] == "invalid"
    assert not calls(env)


def test_no_recursion_or_link_escape(env):
    """防止通过符号链接读取文件或由受托进程再次派发。

    指定符号链接和带递归标记的请求都应在调用宿主前被拒绝。
    """
    f = Path(env["FILE"])
    (f.parent / "other").symlink_to(f)
    invoke(env, job(env, scope=["other"]), code=2)
    invoke(dict(env, OWL_DELEGATE_ACTIVE="1"), job(env), code=2)
    assert not calls(env)


def test_directory_is_read_only_and_filtered(env):
    """按目录交接时，防止整目录授权写入或发送无关内容。

    目录写入应被拒绝。只读时只发送可见文件，隐藏内容和目录外文件不发送，正文不进参数。
    """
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
    """按档派发已经启动时，防止异常引起重复执行。

    超时或异常退出应以 5 退出，权限拒绝以 4 退出。均只调用一次原宿主。
    """
    args = ["--tier", "low", "--timeout", "0.4" if mode == "timeout" else "4"]
    result = invoke(dict(env, MODE=mode), job(env), *args, code=rc)
    assert result["status"] in ("unknown", "failed")
    assert result["started"] is not False
    assert [c[0] for c in calls(env)] == ["codex"]


def test_resume_requires_same_task_target_and_scope(env):
    """防止跨任务、目标、权限或文件范围复用原会话。

    原目标可带会话号追问。目标缺失或条件改变应拒绝，另开任务不带旧会话号。
    """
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
    """一次授权既包括已有文件也包括新文件，检查写回和报告是否一致。

    旧文件应被替换，新文件应被创建，两个路径都出现在 changed 中。
    """
    reply = {"summary": "updated", "files": {"a.txt": "replaced", "b.txt": "added"}}
    env["REPLY"] = json.dumps(reply)
    result = invoke(env, job(env, permission="write", scope=["a.txt", "b.txt"]))
    assert result["changed"] == ["a.txt", "b.txt"]
    assert Path(env["FILE"]).read_text() == "replaced"
    assert Path(env["FILE"]).with_name("b.txt").read_text() == "added"


def test_reject_invalid_writes_and_preserve_changes(env):
    """防止越界建议部分落盘，或用过时结果覆盖本地改动。

    含未授权文件的写回整批拒绝。若执行期间原件已变，保留用户的新内容。
    """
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
    """只复制运行脚本，检查独立安装是否依赖开发工具或看板。

    没有 uv、pytest、Rail 和看板时仍能查表和派发。移除副本后链接失效。
    """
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
    """把 README 示例作为输入，防止文档与实际返回格式脱节。

    成功结果与续接字段应匹配示例，空档返回与示例相同，两次请求只调用一次宿主。
    """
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
    """点名或按档只传任务和范围，检查省略字段时是否仍能正确交接。

    应选中指定目标，使用当前目录和只读权限，发送选中文件，每次生成不同任务号。
    """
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
    """缺少任务或范围，或仍传旧筛选字段时，防止不完整请求被执行。

    所有变体都应在启动前被拒绝，调用日志为空。
    """
    assert invoke(env, data, code=2)["started"] is False
    assert not calls(env)


def test_generated_routes_fail_over_to_another_host(env):
    """自动分档的首选宿主缺失时，检查备用顺序是否实际生效。

    三档都应记录跳过首选的原因，并各调用一次第二个宿主。
    """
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
