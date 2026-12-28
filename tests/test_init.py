"""Exercise the local and piped installer without touching real profiles or host CLIs."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "init.sh"
CC = ".cc-switch/skills/owl-delegate"
ENTRY = "scripts/owl_delegate.py"
LINK = ".local/bin/owl-delegate"


@pytest.fixture
def home(tmp_path):
    home = tmp_path / "test home"
    tools = home / "tools"
    tools.mkdir(parents=True)
    for name in ("chmod", "mkdir", "dirname", "ln", "grep", "uname"):
        (tools / name).symlink_to(shutil.which(name))
    (tools / "python3").symlink_to(sys.executable)
    return home


def install(root):
    root.mkdir(parents=True)
    for file in ("SKILL.md", "init.sh"):
        shutil.copy(ROOT / file, root)
    shutil.copytree(
        ROOT / "scripts", root / "scripts", ignore=shutil.ignore_patterns("__pycache__")
    )
    return root / ENTRY


def invoke(home, *args, script=None, **env):
    # No command arguments simulates curl | sh, without network access.
    if not args:
        args = ("/bin/sh", script) if script else ("/bin/sh",)
    return subprocess.run(
        args,
        input=SCRIPT.read_text() if args == ("/bin/sh",) else "",
        cwd=home,
        env={"HOME": str(home), "PATH": str(home / "tools"), "SHELL": "/bin/zsh", **env},
        capture_output=True,
        text=True,
    )


@pytest.mark.parametrize(
    "folder",
    [
        CC,
        ".agents/skills/owl-delegate",
        ".claude/skills/owl-delegate",
        ".codex/skills/owl-delegate",
        ".gemini/config/skills/owl-delegate",
        ".gemini/antigravity/skills/owl-delegate",
        ".local/share/owl-delegate",
        ".owl-delegate",
    ],
)
def test_pipe_finds_global_skill_and_creates_working_command(home, folder):
    entry = install(home / folder)
    entry.chmod(0o644)
    result = invoke(home)
    assert result.returncode == 0, result.stderr
    assert (home / LINK).readlink() == entry
    config = home / ".config/owl-delegate/routes.yaml"
    reply = json.loads(result.stdout)
    assert reply["created"] and reply["path"] == str(config)
    assert config.read_text() == "low: []\nmedium: []\nhigh: []\n"
    assert all(host["status"] == "not_installed" for host in reply["hosts"].values())
    route = invoke(home, "/bin/sh", "-c", '. "$HOME/.zshrc" && owl-delegate route --path')
    assert route.returncode == 0 and route.stdout.strip() == str(config)


def test_cc_switch_first_and_repeat_keeps_user_files(home):
    install(home / ".agents/skills/owl-delegate")
    entry = install(home / CC)
    profile = home / ".zshrc"
    profile.write_text("# custom")
    first = invoke(home)
    assert first.returncode == 0 and (home / LINK).readlink() == entry
    config = Path(json.loads(first.stdout)["path"])
    original = "low: []\nmedium: []\nhigh:\n  - codex/mine\n"
    config.write_text(original)
    before = profile.read_bytes()
    assert before.startswith(b"# custom\n") and before.count(b"# owl-delegate") == 1
    second = invoke(home)
    assert second.returncode == 0 and not json.loads(second.stdout)["created"]
    assert profile.read_bytes() == before and config.read_text() == original


def test_local_init_uses_own_directory_and_existing_path(home):
    install(home / CC)
    root = home / "custom folder"
    entry = install(root)
    path = os.pathsep.join([str(home / ".local/bin"), str(home / "tools")])
    result = invoke(home, script=root / "init.sh", PATH=path)
    assert result.returncode == 0, result.stderr
    assert (home / LINK).readlink() == entry
    assert not (home / ".zshrc").exists()


def test_xdg_data_and_config_with_linked_profile(home):
    entry = install(home / "data/owl-delegate")
    original = home / "dotfiles"
    original.write_text("# managed")
    (home / ".zshrc").symlink_to(original)
    result = invoke(home, XDG_DATA_HOME=str(home / "data"), XDG_CONFIG_HOME=str(home / "config"))
    assert result.returncode == 0 and (home / LINK).readlink() == entry
    assert json.loads(result.stdout)["path"] == str(home / "config/owl-delegate/routes.yaml")
    assert original.read_text() == "# managed" and str(home / LINK) in result.stderr


@pytest.mark.parametrize("kind", ["file", "directory", "dangling", "other", "shadow"])
def test_refuse_conflicts_before_initializing(home, kind):
    install(home / CC)
    link = home / LINK
    link.parent.mkdir(parents=True)
    other = home / "tools/owl-delegate" if kind == "shadow" else home / "other"
    other.write_text("#!/bin/sh\nexit 99\n")
    other.chmod(0o755)
    if kind == "file":
        link.write_text("mine")
    elif kind == "directory":
        link.mkdir()
    elif kind in ("dangling", "other"):
        link.symlink_to(other if kind == "other" else home / "missing")
    result = invoke(home)
    assert result.returncode != 0 and "owl-delegate" in result.stderr
    assert not (home / ".config").exists() and not (home / ".zshrc").exists()
    if kind == "file":
        assert link.read_text() == "mine"
    elif kind == "directory":
        assert not list(link.iterdir())
    elif kind == "shadow":
        assert not link.exists()
    else:
        assert link.readlink() == (other if kind == "other" else home / "missing")
    assert other.read_text() == "#!/bin/sh\nexit 99\n"


def test_pipe_does_not_install_from_current_project_or_partial_skill(home):
    (home / "SKILL.md").write_text("local")
    shutil.copytree(ROOT / "scripts", home / "scripts")
    entry = install(home / CC)
    (entry.parent / "routes.py").unlink()
    result = invoke(home)
    assert result.returncode != 0 and "Skill not found" in result.stderr
    assert not (home / ".local").exists() and not (home / ".config").exists()


@pytest.mark.parametrize("missing", [True, False])
def test_requires_python_before_making_changes(home, missing):
    install(home / CC)
    python = home / "tools/python3"
    python.unlink()
    if not missing:
        python.write_text("#!/bin/sh\nexit 1\n")
        python.chmod(0o755)
    result = invoke(home)
    assert result.returncode != 0 and "Python 3.9+" in result.stderr
    assert not (home / ".local").exists() and not (home / ".config").exists()


@pytest.mark.parametrize(
    ("shell", "platform", "profile"),
    [
        ("bash", "Darwin", ".bash_profile"),
        ("bash", "Linux", ".bashrc"),
        ("zsh", "Darwin", ".zshrc"),
    ],
)
def test_new_shell_finds_command_once(home, shell, platform, profile):
    shell_path = shutil.which(shell)
    if not shell_path:
        shell_path = "/bin/sh"  # The generated profile snippet is POSIX.
    install(home / CC)
    uname = home / "tools/uname"
    uname.unlink()
    uname.write_text(f"#!/bin/sh\necho {platform}\n")
    uname.chmod(0o755)
    (home / profile).write_text("# existing\n")
    result = invoke(home, SHELL=f"/bin/{shell}")
    assert result.returncode == 0 and str(home / profile) in result.stderr
    check = invoke(
        home,
        shell_path,
        "-c",
        f'. "./{profile}" && . "./{profile}" && command -v owl-delegate && echo "$PATH"',
    )
    assert check.returncode == 0, check.stderr
    assert check.stdout.splitlines() == [str(home / LINK), f"{home}/tools:{home}/.local/bin"]


def test_invalid_routes_reported_without_editing_config_or_profile(home):
    install(home / CC)
    config = home / ".config/owl-delegate/routes.yaml"
    config.parent.mkdir(parents=True)
    config.write_text("invalid")
    result = invoke(home)
    assert result.returncode == 2 and "line 1" in result.stderr
    assert config.read_text() == "invalid" and not (home / ".zshrc").exists()


@pytest.mark.parametrize("old_version", [None, "0.0.9", "0.2.0"])
def test_piped_installer_stops_before_running_stale_skill(home, old_version):
    entry = install(home / CC)
    entry.write_text(
        "import sys\n"
        "from pathlib import Path\n"
        "if 'init' in sys.argv:\n"
        "    Path('ran-init').touch()\n"
        + ("sys.exit(2)\n" if old_version is None else f"print('owl-delegate {old_version}')\n")
    )
    if old_version is None:
        # Early development copies had the same metadata but no CLI version support.
        (home / CC / "pyproject.toml").write_text('[project]\nversion = "0.1.0"\n')
    result = invoke(home)
    assert result.returncode != 0 and "CC Switch" in result.stderr
    assert str(home / CC) in result.stderr
    assert not (home / "ran-init").exists() and not (home / LINK).is_symlink()
    assert not (home / ".zshrc").exists()


def test_installer_and_cli_report_project_version(home):
    install(home / CC)
    result = invoke(home)
    version = json.loads(result.stdout)["version"]
    assert f'version = "{version}"' in (ROOT / "pyproject.toml").read_text().splitlines()
    assert f"owl-delegate {version}" in result.stderr
    assert invoke(home, home / LINK, "--version").stdout.strip() == f"owl-delegate {version}"
