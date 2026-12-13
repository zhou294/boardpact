"""MCU family knowledge used by the rule engine.

The database is intentionally small and auditable: it contains only rules that
are stable across a chip family and that catch expensive bring-up mistakes.
Everything else is derived from the schematic itself.
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

_DATA = Path(__file__).with_name("data") / "mcus.json"


@lru_cache(maxsize=1)
def load_db() -> dict[str, Any]:
    with _DATA.open(encoding="utf-8") as fh:
        return json.load(fh)


def _norm(text: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", text.upper())


def detect_mcu(part: str | None) -> tuple[str | None, dict[str, Any] | None]:
    """Return (db_key, entry) for a part/device string."""
    if not part:
        return None, None
    text = _norm(part)
    for key, entry in load_db().items():
        for pattern in entry.get("match", []):
            if _norm(pattern) in text:
                return key, entry
    return None, None


def family_of(part: str | None) -> str:
    _, entry = detect_mcu(part)
    return str(entry.get("family")) if entry else "generic"


def normalize_pin_name(raw: str) -> str:
    """Normalise a schematic pin name to a firmware-friendly identifier.

    Examples::

        "PA13/SWDIO" -> "PA13"
        "GPIO0"      -> "GPIO0"
        "1"          -> "1"
    """
    if not raw:
        return ""
    first = re.split(r"[/\s]", str(raw).strip())[0]
    first = first.strip()
    m = re.match(r"^(P[A-Z]\d+)$", first, re.IGNORECASE)
    if m:
        return m.group(1).upper()
    # Some module symbols name ports as A8/B12 instead of PA8/PB12.
    m = re.match(r"^([A-K]\d+)$", first)
    if m:
        return "P" + m.group(1).upper()
    m = re.match(r"^(GPIO\d+)$", first, re.IGNORECASE)
    if m:
        return m.group(1).upper()
    return first.upper()


def pin_aliases(raw: str) -> list[str]:
    if not raw:
        return []
    parts = [str(raw).strip()]
    parts.extend(re.split(r"[/\s]", str(raw).strip()))
    out: list[str] = []
    for item in parts:
        item = item.strip()
        if not item:
            continue
        key = normalize_pin_name(item)
        if key and key not in out:
            out.append(key)
        if item.upper() not in out:
            out.append(item.upper())
    return out


def rules_for(family: str) -> dict[str, Any]:
    for entry in load_db().values():
        if entry.get("family") == family:
            return entry
    return {}
