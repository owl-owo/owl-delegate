"""Read local model catalogs during init only. Never invoke an inference command."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile


def _catalog(host: str, binary: str, cwd: str) -> dict[str, str]:
    args = ["debug", "models"] if host == "codex" else ["models"]
    raw = subprocess.run(
        [binary, *args],
        cwd=cwd,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=8,
        check=True,
    ).stdout
    if host == "codex":
        rows = json.loads(raw)["models"]
        return {
            row["slug"]: row["description"][:400] if isinstance(row.get("description"), str) else ""
            for row in rows
            if row.get("visibility") == "list" and isinstance(row.get("slug"), str)
        }

    # Only accept machine-like IDs, not localized headers, prices or display names.
    models = {}
    for line in raw.splitlines():
        match = re.match(r"^\s*(?:[*•-]\s+)?([A-Za-z0-9]+[-.][\w.:-]+)(?:\s|$)", line)
        if match:
            models[match[1]] = line[match.end() :].strip()[:400]
    return models


def discover() -> dict[str, dict]:
    found = {}
    with tempfile.TemporaryDirectory() as cwd:
        for host in ("codex", "agy", "claude"):
            binary = shutil.which(host)
            catalog: dict[str, str] = {}
            if not binary:
                status = "not_installed"
            elif host == "claude":
                # No reliable model-list command. Don't guess aliases from help text.
                status = "manual"
            else:
                try:
                    catalog = _catalog(host, binary, cwd)
                    status = "listed" if catalog else "no_ids"
                except subprocess.TimeoutExpired:
                    status = "timeout"
                except (
                    OSError,
                    subprocess.SubprocessError,
                    ValueError,
                    KeyError,
                    TypeError,
                    AttributeError,
                ):
                    status = "unavailable"
            found[host] = {"status": status, "models": list(catalog)}
            if any(catalog.values()):
                found[host]["descriptions"] = catalog
    return found
