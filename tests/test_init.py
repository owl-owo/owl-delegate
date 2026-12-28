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
    """模拟管道安装，确认不同全局目录中的完整 Skill 都能被找到。

    命令链接应指向对应入口。无宿主时创建空表，新终端能查到配置路径。
    """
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
    """多份安装并存时，防止选错来源或重复初始化覆盖用户设置。

    优先使用 CC Switch。再次运行不重复添加路径，也不改写自定义路由。
    """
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
    """从本地脚本安装时，防止误选全局副本或多写启动配置。

    命令应指向本地目录。命令目录已在 PATH 时无需新建 .zshrc。
    """
    install(home / CC)
    root = home / "custom folder"
    entry = install(root)
    path = os.pathsep.join([str(home / ".local/bin"), str(home / "tools")])
    result = invoke(home, script=root / "init.sh", PATH=path)
    assert result.returncode == 0, result.stderr
    assert (home / LINK).readlink() == entry
    assert not (home / ".zshrc").exists()


def test_xdg_data_and_config_with_linked_profile(home):
    """自定义安装与配置目录时，防止改写由外部管理的启动文件。

    使用指定目录，保留链接指向的文件内容，并提示命令位置。
    """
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
    """命令位置冲突或同名命令抢先匹配时，防止覆盖现有内容。

    遇到文件、目录、失效链接、其他链接或同名命令都应停止，不写配置或启动文件。
    """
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
    """管道安装时，防止执行当前目录的代码或残缺的全局副本。

    全局副本缺少路由模块时应提示找不到 Skill，不创建命令目录或配置。
    """
    (home / "SKILL.md").write_text("local")
    shutil.copytree(ROOT / "scripts", home / "scripts")
    entry = install(home / CC)
    (entry.parent / "routes.py").unlink()
    result = invoke(home)
    assert result.returncode != 0 and "Skill not found" in result.stderr
    assert not (home / ".local").exists() and not (home / ".config").exists()


@pytest.mark.parametrize("missing", [True, False])
def test_requires_python_before_making_changes(home, missing):
    """先检查 Python 是否可用，避免环境不满足时留下半套安装。

    解释器缺失或检查失败时应提示版本要求，不创建命令目录或配置。
    """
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
    """检查不同系统和 Shell 的启动文件，避免新终端找不到命令或重复添加路径。

    模拟 Bash 或 Zsh 连读两次对应配置，应找到安装命令，路径只追加一次。
    """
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
    """已有路由表损坏时，防止安装过程覆盖用户配置。

    应以退出码 2 提示首行错误，保留原表且不新建 .zshrc。
    """
    install(home / CC)
    config = home / ".config/owl-delegate/routes.yaml"
    config.parent.mkdir(parents=True)
    config.write_text("invalid")
    result = invoke(home)
    assert result.returncode == 2 and "line 1" in result.stderr
    assert config.read_text() == "invalid" and not (home / ".zshrc").exists()


def newer_version():
    current = json.loads((ROOT / ".release-please-manifest.json").read_text())["."]
    major, minor, _ = current.split(".")
    return f"{major}.{int(minor) + 1}.0"


@pytest.mark.parametrize("old_version", [None, "0.0.9", newer_version()])
def test_piped_installer_stops_before_running_stale_skill(home, old_version):
    """管道安装时先核对版本，避免执行不匹配的本地入口。

    版本不可查、过旧或过新均应提示更新位置，不运行初始化、不建链接或启动文件。
    """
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
    """核对安装后显示的版本，避免不同入口给出矛盾信息。

    初始化结果、项目元数据、安装提示和命令行版本应一致。
    """
    install(home / CC)
    result = invoke(home)
    version = json.loads(result.stdout)["version"]
    assert f'version = "{version}"' in (ROOT / "pyproject.toml").read_text().splitlines()
    assert f"owl-delegate {version}" in result.stderr
    assert invoke(home, home / LINK, "--version").stdout.strip() == f"owl-delegate {version}"
