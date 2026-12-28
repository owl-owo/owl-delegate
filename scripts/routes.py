"""The deliberately small routes.yaml format. No CLI calls here."""

from __future__ import annotations

import os
import re
import tempfile
from collections.abc import Callable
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
        if line.startswith("default: "):
            if "default" in table or (current and not table[current]):
                raise ValueError(f"line {number}: unexpected default")
            value = line.split(" ", 1)[1].strip()
            split_target(value)
            table["default"] = [value]
            current = None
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


def default_target(path: Path) -> str | None:
    return load(path).get("default", [None])[0]


def available(candidates: dict) -> dict[str, str]:
    targets = {}
    for host, catalog in candidates.items():
        for model in catalog["models"]:
            target = f"{host}/{model}"
            try:
                split_target(target)
            except ValueError:
                continue
            targets[target] = catalog.get("descriptions", {}).get(model, "")
    return targets


def validate(choices: object, targets: dict) -> dict[str, list[str]]:
    if not isinstance(choices, dict) or set(choices) != set(TIERS):
        raise ValueError("expected low, medium and high")
    expected = {split_target(target)[0] for target in targets}
    for tier, items in choices.items():
        if not isinstance(items, list) or any(
            not isinstance(item, str) or item not in targets for item in items
        ):
            raise ValueError(f"invalid or undiscovered target in {tier}")
        hosts = {split_target(item)[0] for item in items}
        if len(hosts) != len(items):
            raise ValueError(f"duplicate host in {tier}; expected one model per host")
        if len(expected) > 1 and hosts != expected:
            missing = ", ".join(sorted(expected - hosts))
            raise ValueError(f"missing cross-host coverage in {tier}: {missing}")
    if not any(choices.values()):
        raise ValueError("agent returned three empty tiers")
    return choices


def render(choices: dict) -> str:
    lines = []
    for tier in TIERS:
        lines.append(f"{tier}:" if choices[tier] else f"{tier}: []")
        lines.extend(f"  - {item}" for item in choices[tier])
    return "\n".join(lines) + "\n"


def initialize(path: Path, targets: dict, suggest: Callable) -> dict:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    original = path.read_text(encoding="utf-8") if path.exists() else None
    text = EMPTY if original is None else original
    table = parse(text)
    legacy = path.with_name("default-model")
    old = legacy.read_text(encoding="utf-8").strip() if legacy.is_file() else ""
    planner = next(iter(targets), None)
    default = table.get("default", [None])[0] or old or planner
    warning = None
    generated = False
    if not any(table[tier] for tier in TIERS):
        if planner:
            try:
                choices = validate(suggest(planner, targets), targets)
            except (ValueError, OSError, RecursionError) as exc:
                warning = f"route generation failed: {exc}"
            else:
                text = render(choices)
                generated = True
                if missing := [tier for tier in TIERS if not choices[tier]]:
                    warning = "unassigned tiers: " + ", ".join(missing)
                elif len({split_target(t)[0] for t in targets}) == 1:
                    warning = "only one host discovered; no cross-host backup"
        else:
            warning = "no models discovered; sign in or configure routes manually"
    if default and (generated or "default" not in table):
        split_target(default)
        text = f"default: {default}\n" + text
    final = parse(text)
    if text != original:
        with tempfile.TemporaryDirectory(dir=path.parent) as folder:
            pending = Path(folder) / path.name
            pending.write_text(text, encoding="utf-8")
            pending.chmod(0o600)
            if original is None:
                os.link(pending, path)
            else:
                if path.is_symlink() or path.read_text(encoding="utf-8") != original:
                    raise ValueError("routes.yaml changed during initialization")
                pending.replace(path)
    if legacy.is_file() and not legacy.is_symlink() and (not old or old == default):
        legacy.unlink()
    return {
        "path": str(path),
        "created": original is None,
        "default": default,
        "routes": {tier: final[tier] for tier in TIERS},
        "warning": warning,
    }
