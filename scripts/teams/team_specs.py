"""Load and validate team investment specs.

Each spec has ``members`` and an optional ``third``:

- ``char``: a display name from ``characters.json``.
- ``m``: an exact mindscape (``0``, ``1``, ...) or an inclusive range
  ``[min, max]``. Use ``[min, null]`` for an open-ended range.
- ``w``: ``0`` for W0, ``1`` for W1.
- ``third``: ``"any"`` for a 2-member spec, omitted for a 3-member spec.
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass

sys.path.append("../")

from comp_rates_config import CHARS_INFO


@dataclass(frozen=True)
class TeamMember:
    """A character and the investment levels required by a team spec."""

    char: str
    min_cons: int
    max_cons: int | None
    weapon: int


@dataclass(frozen=True)
class TeamSpec:
    """A configured team investment filter."""

    name: str
    members: tuple[TeamMember, ...]
    third: str | None


def _cons_range(
    raw: str | int | list[int | str | None] | None,
    spec_name: str,
    char: str,
) -> tuple[int, int | None]:
    """Parse an exact mindscape or an inclusive [min, max] range."""
    if isinstance(raw, bool):
        msg = f"{spec_name}: invalid mindscape for {char}: {raw!r}"
        raise TypeError(msg)
    if isinstance(raw, int):
        if raw < 0:
            msg = f"{spec_name}: negative mindscape for {char}"
            raise ValueError(msg)
        return raw, raw
    if isinstance(raw, list) and len(raw) == 2:
        low, high = raw
        if isinstance(low, int) and not isinstance(low, bool):
            if high is None:
                if low < 0:
                    msg = f"{spec_name}: negative mindscape for {char}"
                    raise ValueError(msg)
                return low, None
            if isinstance(high, int) and not isinstance(high, bool):
                if low < 0 or high < low:
                    msg = f"{spec_name}: invalid mindscape range for {char}"
                    raise ValueError(msg)
                return low, high
    msg = f"{spec_name}: invalid mindscape for {char}: {raw!r}"
    raise ValueError(msg)


def _load_member(
    raw: dict[str, str | int | list[int | str | None]] | None,
    spec_name: str,
) -> TeamMember:
    """Parse and validate one team member entry."""
    if not isinstance(raw, dict):
        msg = f"{spec_name}: each member must be an object"
        raise TypeError(msg)
    char = raw.get("char")
    if not isinstance(char, str) or char not in CHARS_INFO:
        msg = f"{spec_name}: unknown character {char!r}"
        raise ValueError(msg)
    min_cons, max_cons = _cons_range(raw.get("m"), spec_name, char)
    weapon = raw.get("w")
    if isinstance(weapon, bool) or weapon not in (0, 1):
        msg = f"{spec_name}: weapon for {char} must be 0 or 1"
        raise ValueError(msg)
    return TeamMember(char, min_cons, max_cons, int(weapon))


def _load_spec(
    raw: dict[str, str | list[dict[str, str | int | list[int | str | None]]]] | None,
) -> TeamSpec:
    """Parse and validate one team spec."""
    if not isinstance(raw, dict):
        msg = "each team spec must be an object"
        raise TypeError(msg)
    name = raw.get("name")
    if not isinstance(name, str) or not name:
        msg = "each team spec needs a non-empty name"
        raise ValueError(msg)
    members_raw = raw.get("members")
    if not isinstance(members_raw, list):
        msg = f"{name}: members must be a list"
        raise TypeError(msg)
    members = tuple(_load_member(member, name) for member in members_raw)
    if len(members) not in (2, 3):
        msg = f"{name}: expected 2 or 3 members"
        raise ValueError(msg)
    if len({member.char for member in members}) != len(members):
        msg = f"{name}: duplicate members"
        raise ValueError(msg)

    if len(members) == 2:
        third = raw.get("third")
        if third != "any":
            msg = f'{name}: 2-member specs need "third": "any"'
            raise ValueError(msg)
        return TeamSpec(name, members, "any")
    if "third" in raw:
        msg = f"{name}: 3-member specs must not set third"
        raise ValueError(msg)
    return TeamSpec(name, members, None)


def load_specs(path: str) -> list[TeamSpec]:
    """Load and validate the team spec JSON file."""
    with open(path, encoding="utf-8") as spec_file:
        raw: (
            list[dict[str, str | list[dict[str, str | int | list[int | str | None]]]]]
            | None
        ) = json.load(
            spec_file,
        )
    if not isinstance(raw, list) or not raw:
        msg = "team spec file must contain a non-empty list"
        raise ValueError(msg)
    specs = [_load_spec(item) for item in raw]
    names = [spec.name for spec in specs]
    if len(set(names)) != len(names):
        msg = "team spec names must be unique"
        raise ValueError(msg)
    return specs
