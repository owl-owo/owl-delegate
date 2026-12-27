#!/usr/bin/env python3
"""Clear only this checkout's pytest and bytecode caches, optionally run a fresh suite."""

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).absolute().parents[1]
CACHES = (ROOT / ".pytest_cache", ROOT / "scripts/__pycache__", ROOT / "tests/__pycache__")


def clean():
    # Validate the entire fixed list before deleting anything.
    for path in CACHES:
        if path.parent.is_symlink() or path.is_symlink():
            raise ValueError(f"拒绝清理符号链接路径 {path}")
        if path.exists() and not path.is_dir():
            raise ValueError(f"缓存路径不是目录 {path}")
        if path.name == ".pytest_cache" and path.exists() and not (path / "CACHEDIR.TAG").is_file():
            raise ValueError(f"缺少 pytest 缓存标记，保留目录 {path}")
        if path.name == "__pycache__" and path.exists():
            for item in path.iterdir():
                if item.is_symlink() or not item.is_file() or item.suffix != ".pyc":
                    raise ValueError(f"发现非字节码文件，保留目录 {path}")
    for path in CACHES:
        if path.exists():
            shutil.rmtree(path)
            print(f"已清理 {path.relative_to(ROOT)}")
    print("测试缓存已清空。", flush=True)


def main():
    parser = argparse.ArgumentParser(description="清理测试缓存", allow_abbrev=False)
    parser.add_argument("--test", action="store_true", help="清理后全量测试")
    args = parser.parse_args()
    clean()
    if not args.test:
        return 0
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTEST_DISABLE_PLUGIN_AUTOLOAD="1")
    for key in ("PYTEST_ADDOPTS", "PYTEST_PLUGINS", "PYTHONPATH"):
        env.pop(key, None)
    with tempfile.TemporaryDirectory(prefix="owl-tests-") as tmp:
        return subprocess.run(
            [
                "uv",
                "run",
                "--frozen",
                "python",
                "-m",
                "pytest",
                "-p",
                "no:cacheprovider",
                "--basetemp",
                str(Path(tmp) / "pytest"),
            ],
            cwd=ROOT,
            env=env,
        ).returncode


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError) as exc:
        sys.exit(f"清理或运行测试失败。{exc}")
