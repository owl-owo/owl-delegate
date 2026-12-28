import json
from pathlib import Path

import pytest
import test_dispatch as cli

env = cli.env


def payload(env):
    return json.loads(cli.calls(env)[-1][2].split("\n", 1)[1])


def again(env, job, previous, code=0):
    data = dict(job, task="follow-up", resume=previous["resume"])
    return cli.invoke(env, data, "--target", previous["target"], code=code)


def test_unchanged_and_changed(env):
    """连续追问时，防止重复发送大文件或漏发新内容。

    首轮发送完整大文件，未变化时只传追问，另一个文件变化后只传它的新内容。
    """
    path = Path(env["FILE"])
    path.write_text("x" * 32768)
    other = path.with_name("b.txt")
    other.write_text("before")
    job = cli.job(env, scope=["a.txt", "b.txt"])
    first = cli.invoke(env, job)
    assert len(payload(env)["files"]["a.txt"].encode()) == 32768
    second = again(env, job, first)
    assert payload(env)["files"] == {} and payload(env)["task"] == "follow-up"
    other.write_text("after")
    again(env, job, second)
    assert payload(env)["files"] == {"b.txt": "after"}


def test_directory_removal_and_addition(env):
    """授权目录中一删一增时，防止续接后仍沿用过时的文件清单。

    增量应标出移除的旧路径，并只附新文件及其内容。
    """
    folder = Path(env["FILE"]).parent / "src"
    folder.mkdir()
    old = folder / "one"
    old.write_text("one")
    job = cli.job(env, scope=["src"])
    first = cli.invoke(env, job)
    old.unlink()
    (folder / "two").write_text("new")
    again(env, job, first)
    assert payload(env)["removed"] == ["src/one"]
    assert payload(env)["files"] == {"src/two": "new"}


def test_written_snapshot_and_conflict(env):
    """写回后继续修改，防止重发已知内容或覆盖同时发生的本地编辑。

    第二轮不重发上轮写入的文件。冲突时保留本地修改，不再返回续接信息。
    """
    env["REPLY"] = json.dumps({"summary": "ok", "files": {"a.txt": "written"}})
    job = cli.job(env, permission="write")
    first = cli.invoke(env, job)
    assert first["changed"] == ["a.txt"]
    env["REPLY"] = json.dumps({"summary": "ok", "files": {"a.txt": "updated"}})
    second = again(env, job, first)
    assert payload(env)["files"] == {} and second["changed"] == ["a.txt"]
    result = again(dict(env, MODE="conflict"), job, second, code=4)
    assert "resume" not in result and Path(env["FILE"]).read_text() == "local changes"


def test_legacy_full_snapshot_and_original_directory(env):
    """续接没有摘要的旧会话时，防止误用增量传输或切换原工作目录。

    宿主应在旧目录收到完整文件，返回的续接信息仍与原对象一致。
    """
    job = cli.job(env)
    first = cli.invoke(env, job)
    first["resume"].pop("digests")
    binary = Path(env["PATH"]) / "codex"
    binary.write_text(
        binary.read_text().replace(
            "data = sys.stdin.read()",
            "assert Path.cwd()==Path.home().resolve()/'.cache/owl-delegate/empty'\n"
            "data = sys.stdin.read()",
        )
    )
    legacy = again(env, job, first)
    assert payload(env)["files"] == {"a.txt": "original"}
    assert legacy["resume"] == first["resume"]


@pytest.mark.parametrize("bad", [None, [], {"a.txt": "bad"}, {"../a": "0" * 64}])
def test_invalid_manifest_rejected_before_send(env, bad):
    """防止无效的续接摘要进入宿主。

    摘要为空值、列表、错误格式或越界路径时都应拒绝，调用次数停在首轮。
    """
    job = cli.job(env)
    first = cli.invoke(env, job)
    first["resume"]["digests"] = bad
    again(env, job, first, code=2)
    assert len(cli.calls(env)) == 1


def test_digest_does_not_authorize_more_files(env):
    """已有摘要时检查续接条件，防止调用方换权限和范围或沿用旧字段。

    同时清空范围并申请写入，或另传 hosts，都应拒绝且不追加宿主调用。
    """
    job = cli.job(env)
    first = cli.invoke(env, job)
    again(env, dict(job, scope=[], permission="write"), first, code=2)
    again(env, dict(job, hosts=["agy"]), first, code=2)
    assert len(cli.calls(env)) == 1
