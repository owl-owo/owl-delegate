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
    job = cli.job(env)
    first = cli.invoke(env, job)
    first["resume"]["digests"] = bad
    again(env, job, first, code=2)
    assert len(cli.calls(env)) == 1


def test_digest_does_not_authorize_more_files(env):
    job = cli.job(env)
    first = cli.invoke(env, job)
    again(env, dict(job, scope=[], permission="write"), first, code=2)
    again(env, dict(job, hosts=["agy"]), first, code=3)
    assert len(cli.calls(env)) == 1
