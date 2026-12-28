"""通过模拟宿主的调用记录和工作区内容，核对文件交接与写回的边界。"""

import json
import os
from pathlib import Path

import pytest
import test_dispatch as cli

env = cli.env


def assert_not_sent(env, job, *options):
    before = cli.calls(env)
    reply = cli.invoke(env, job, *options, code=2)
    assert reply["status"] == "invalid" and reply["started"] is False
    assert reply["changed"] == [] and "resume" not in reply
    assert cli.calls(env) == before


@pytest.mark.parametrize("kind", ["hardlink", "non-utf8"])
def test_reject_unsafe_file_before_dispatch(env, kind):
    """避免把共享文件或无法解码的内容发给模型。

    授权路径指向硬链接或含非法 UTF-8 字节时，应拒绝请求，宿主不启动，原件不变。
    """
    path = Path(env["FILE"])
    if kind == "hardlink":
        os.link(path, path.parent.parent / "outside.txt")
    else:
        path.write_bytes(b"broken\xff")
    original = path.read_bytes()
    assert_not_sent(env, cli.job(env))
    assert path.read_bytes() == original


def test_directory_file_count_limit(env):
    """防止用一个目录绕过文件数上限，或静默丢掉末尾的文件。

    目录内 64 个文件应全部发出，增加第 65 个后应整批拒绝，不再调用宿主。
    """
    folder = Path(env["FILE"]).parent / "src"
    folder.mkdir()
    expected = {f"src/{i}.txt": str(i) for i in range(64)}
    for name, content in expected.items():
        (folder.parent / name).write_text(content)
    job = cli.job(env, scope=["src"])
    cli.invoke(env, job)
    [(_, _, prompt)] = cli.calls(env)
    assert json.loads(prompt.split("\n", 1)[1])["files"] == expected

    (folder / "extra.txt").write_text("extra")
    assert_not_sent(env, job)


def test_combined_utf8_byte_limit(env):
    """防止按字符或单个文件计算上限，导致超量发送。

    两个文件合计正好 256 KiB 时应完整发出，多一个字节时应在派发前拒绝。
    """
    path = Path(env["FILE"])
    other = path.with_name("b.txt")
    text = "文" * 65536  # UTF-8 编码后为 192 KiB
    tail = "b" * 65536
    path.write_text(text, encoding="utf-8")
    other.write_text(tail, encoding="utf-8")
    job = cli.job(env, scope=["a.txt", "b.txt"])
    cli.invoke(env, job)
    [(_, _, prompt)] = cli.calls(env)
    assert json.loads(prompt.split("\n", 1)[1])["files"] == {"a.txt": text, "b.txt": tail}

    other.write_text(tail + "x", encoding="utf-8")
    assert_not_sent(env, job)


@pytest.mark.parametrize("extra_path", [False, True], ids=["original", "outside-scope"])
def test_resume_digest_path_must_be_in_scope(env, extra_path):
    """防止文件摘要扩大原授权范围。

    原样续接应成功。只给摘要加上未授权的 b.txt 时，应在第二次调用前拒绝。
    """
    path = Path(env["FILE"])
    path.with_name("b.txt").write_bytes(path.read_bytes())
    job = cli.job(env)
    first = cli.invoke(env, job)
    follow_up = dict(job, task="follow-up", resume=first["resume"])
    target = ("--target", first["target"])
    if extra_path:
        digests = follow_up["resume"]["digests"]
        digests["b.txt"] = digests["a.txt"]
        assert_not_sent(env, follow_up, *target)
    else:
        assert cli.invoke(env, follow_up, *target)["status"] == "completed"
    assert len(cli.calls(env)) == (1 if extra_path else 2)


def test_read_only_ignores_valid_edit_proposal(env):
    """防止模型的回复把只读任务变成写入任务。

    即使修改建议格式正确且只涉及已授权读取的文件，也应原样返回文本，文件保持不变。
    """
    proposal = json.dumps({"summary": "edit", "files": {"a.txt": "replacement"}})
    env["REPLY"] = proposal
    reply = cli.invoke(env, cli.job(env, permission="read-only"))
    assert reply["result"] == proposal and reply["changed"] == []
    assert Path(env["FILE"]).read_text() == "original"
