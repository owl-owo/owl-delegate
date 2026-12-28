"""The deliberately small routes.yaml format. No CLI calls here."""

from __future__ import annotations

import os
import re
import tempfile
from pathlib import Path

TIERS = ("low", "medium", "high")
HOSTS = ("claude", "agy", "codex")
EMPTY = "".join(f"{tier}: []\n" for tier in TIERS)


def config_path() -> Path:
    base = Path(os.environ.get("XDG_CONFIG_HOME", ""))
    if not base.is_absolute():
        base = Path.home() / ".config"
    return base / "owl-delegate" / "routes.yaml"


def split_target(target: str) -> tuple[str, str]:
    host, _, model = target.partition("/")
    if host not in HOSTS or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:+/-]{0,159}", model):
        raise ValueError("expected claude/model, agy/model or codex/model")
    return host, model


def parse(text: str) -> dict[str, list[str]]:
    table: dict[str, list[str]] = {}
    current = None
    lines = text.splitlines()
    for number, raw in enumerate(lines, 1):
        line = re.sub(r"(?<!\S)#.*$", "", raw).rstrip()
        if not line:
            continue
        heading = re.fullmatch(r"(low|medium|high): *(\[\])?", line)
        if heading:
            if current and not table[current]:
                raise ValueError(f"line {number}: missing list for {current}, use []")
            tier = heading[1]
            if tier in table:
                raise ValueError(f"line {number}: duplicate tier {tier}")
            table[tier] = []
            current = None if heading[2] else tier
        elif current and line.startswith("  - "):
            target = line[4:].strip()
            try:
                split_target(target)
            except ValueError as exc:
                raise ValueError(f"line {number}: {exc}") from exc
            if target in table[current]:
                raise ValueError(f"line {number}: duplicate target")
            table[current].append(target)
        else:
            raise ValueError(f"line {number}: expected tier or two-space list item")
    if current and not table[current]:
        raise ValueError(f"line {len(lines)}: {current} needs a list or []")
    missing = [tier for tier in TIERS if tier not in table]
    if missing:
        raise ValueError(f"line {len(lines) + 1}: missing {', '.join(missing)}")
    return table


def load(path: Path) -> dict[str, list[str]]:
    try:
        return parse(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return parse(EMPTY)
    except ValueError as exc:
        raise ValueError(f"{path}: {exc}") from exc


def initialize(path: Path) -> bool:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        load(path)
        return False
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        stream.write(EMPTY)
    return True


def first_target(candidates: dict) -> str | None:
    for host, catalog in candidates.items():
        for model in catalog["models"]:
            target = f"{host}/{model}"
            try:
                split_target(target)
            except ValueError:
                continue
            return target
    return None


def save_default(path: Path, candidates: dict) -> str | None:
    target = first_target(candidates)
    with tempfile.TemporaryDirectory(dir=path.parent) as folder:
        pending = Path(folder) / "default-model"
        pending.write_text(target or "", encoding="utf-8")
        pending.replace(path.with_name("default-model"))
    return target


def default_target(path: Path) -> str | None:
    try:
        target = path.with_name("default-model").read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return None
    if target:
        split_target(target)
    return target or None
