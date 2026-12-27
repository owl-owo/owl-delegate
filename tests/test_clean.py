import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "project"
    (root / "scripts").mkdir(parents=True)
    (root / "tests").mkdir()
    shutil.copyfile(Path(__file__).with_name("clean.py"), root / "tests/clean.py")
    return root


def clean(root, *args, **env):
    return subprocess.run(
        [sys.executable, "-B", str(root / "tests/clean.py"), *args],
        cwd=root.parent,
        env={**os.environ, **env},
        capture_output=True,
        text=True,
        timeout=10,
    )


def test_clean_twice_only_local_caches(repo):
    for folder in (".pytest_cache", "scripts/__pycache__", "tests/__pycache__"):
        dest = repo / folder
        dest.mkdir()
        (dest / ("CACHEDIR.TAG" if folder == ".pytest_cache" else "x.pyc")).touch()
    keep = [
        "tests/local.txt",
        "scripts/main.py",
        ".venv/data",
        "../.pytest_cache/untouched",
        "../.config/owl-delegate/routes.yaml",
        "../.cache/owl-delegate/empty/leftover",
    ]
    for name in keep:
        f = repo / name
        f.parent.mkdir(exist_ok=True, parents=True)
        f.write_text("keep")
    for _ in range(2):
        assert clean(repo, HOME=str(repo.parent)).returncode == 0
        assert not (repo / ".pytest_cache").exists()
        assert not list(repo.rglob("__pycache__"))
        assert all((repo / name).read_text() == "keep" for name in keep)


@pytest.mark.parametrize("target", [".pytest_cache", "scripts", "tests/__pycache__"])
def test_refuse_link_before_cleaning(repo, target):
    external = repo.parent / "external"
    external.mkdir()
    (external / "__pycache__").mkdir()
    (external / "CACHEDIR.TAG").touch()
    (external / "__pycache__/x.pyc").touch()
    path = repo / target
    if path.exists():
        path.rmdir()
    path.symlink_to(external, target_is_directory=True)
    assert clean(repo).returncode != 0
    assert path.is_symlink() and (external / "__pycache__/x.pyc").exists()


def test_new_run_uses_private_temporary_directory_and_returns_test_status(repo):
    uv = repo.parent / "uv"
    uv.write_text(
        f"#!{sys.executable} -S\n"
        + """
import os,sys
from pathlib import Path
assert 'PYTEST_ADDOPTS' not in os.environ
assert 'pytest' in sys.argv and '--frozen' in sys.argv
base=Path(sys.argv[sys.argv.index('--basetemp')+1])
base.mkdir()
Path("observed").write_text(str(base))
sys.exit(7)
"""
    )
    uv.chmod(0o755)
    result = clean(repo, "--test", PATH=str(repo.parent), PYTEST_ADDOPTS="-k nothing")
    assert result.returncode == 7
    assert not Path((repo / "observed").read_text()).exists()


def test_unknown_files_are_preserved(repo):
    path = repo / "scripts/__pycache__"
    path.mkdir()
    (path / "manual.txt").write_text("keep")
    assert clean(repo).returncode != 0
    assert (path / "manual.txt").read_text() == "keep"
