import json
import subprocess
import sys
import time
from pathlib import Path

import test_dispatch as cli

env = cli.env


def host(env):
    binary = Path(env["PATH"]) / "codex"
    extra = """
with open(os.environ["CWD_LOG"],"a") as out:
    out.write(str(Path.cwd())+"\\n")
if os.getenv("DIRTY"):
    Path("residue").write_text("keep")
    sys.exit(42)
if os.getenv("HOLD"):
    for _ in range(500):
        if Path(os.environ["HOLD"]).exists():
            break
        time.sleep(0.01)
"""
    env["CWD_LOG"] = str(Path(env["HOME"]) / "cwd")
    binary.write_text(
        f"#!{sys.executable} -S\n" + cli.FAKE.replace("reply = ", extra + "\nreply = ")
    )
    return Path(env["CWD_LOG"])


def test_dirty_task_does_not_block_other_tasks(env):
    log = host(env)
    job = cli.job(env, task_id="../messy")
    cli.invoke(dict(env, DIRTY="1"), job, code=5)
    cli.invoke(env, cli.job(env, task_id="clean"))
    cli.invoke(env, job, code=5)
    first, second = map(Path, log.read_text().splitlines())
    assert first != second and (first / "residue").read_text() == "keep"
    assert "messy" not in first.parts and first.is_relative_to(Path(env["HOME"]).resolve())


def test_local_duplicate_stops_but_other_workspace_can_run(env):
    log = host(env)
    release = log.with_name("release")
    job = cli.job(env)
    cmd = [sys.executable, "-B", str(cli.SCRIPT), "run", "--target", "codex/second"]
    with subprocess.Popen(
        cmd,
        env=dict(env, HOLD=str(release)),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    ) as proc:
        try:
            proc.stdin.write(json.dumps(job))
            proc.stdin.close()
            deadline = time.monotonic() + 4
            while not log.exists() and time.monotonic() < deadline:
                time.sleep(0.01)
            assert log.exists()
            answer = cli.invoke(env, job, code=5)
            assert "busy" in answer["error"] and answer["stopped"] is None
            assert len(cli.calls(env)) == 1
            other = log.with_name("other")
            other.mkdir()
            cli.invoke(env, dict(job, workspace=str(other), scope=[]))
        finally:
            release.touch()
        assert proc.wait(timeout=5) == 0
        first = json.loads(proc.stdout.read())
    cli.invoke(env, dict(job, resume=first["resume"]), "--target", "codex/second")
    initial, other, resumed = log.read_text().splitlines()
    assert initial == resumed != other
