"""Check the version Release Please will use against the installed CLI."""

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_manifest_matches_cli():
    """发布清单里的根项目版本必须和用户实际运行的 CLI 一致。"""
    manifest = json.loads((ROOT / ".release-please-manifest.json").read_text(encoding="utf-8"))
    output = subprocess.check_output(
        [sys.executable, ROOT / "scripts/owl_delegate.py", "--version"], text=True
    )
    assert output.strip() == f"owl-delegate {manifest['.']}"
