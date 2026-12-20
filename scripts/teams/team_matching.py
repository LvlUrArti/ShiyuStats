"""Match clears to team specs and aggregate performance."""

# pyright: reportUnknownVariableType=false, reportMissingTypeStubs=false
from __future__ import annotations

import sys
from collections import defaultdict
from dataclasses import dataclass
from statistics import mean, stdev
from typing import TYPE_CHECKING

sys.path.append("../")

import char_usage as cu
from comp_rates_config import CHARS_INFO, WENGINE, da_mode, score_mode

if TYPE_CHECKING:
    from collections.abc import Callable

    from composition import Composition
    from player_phase import OwnedChars, PlayerPhase
    from team_specs import TeamMember, TeamSpec

METRIC_LABEL = "score" if (score_mode or da_mode) else "round"
HIGHER_IS_BETTER = score_mode or da_mode
# Temporary rule: any Limited-S engine counts as W1, even when it is not the
# character's own signature. Flip this once the rule becomes stricter.
LIMITED_S_COUNTS_AS_W1 = True
MIN_SAMPLE = 20
SORT_MODE = "count"  # "config", "count", or "performance"
CONS_SOURCE = "auto"  # "auto" or "comp"
_PLACEHOLDER_ENGINE_PREFIX = "Item_Weapon"
_TEST_ENGINE_MARKER = "Test W-Engine"


def _is_real_engine_name(name: str) -> bool:
    """Return whether a W-Engine name is real, not a data placeholder."""
    return (
        not name.startswith(_PLACEHOLDER_ENGINE_PREFIX)
        and _TEST_ENGINE_MARKER not in name
    )


def _build_weapon_maps() -> tuple[dict[str, str], dict[str, set[str]]]:
    """Build engine availability and per-character signature aliases."""
    availability: dict[str, str] = {}
    engines_by_id: dict[str, list[str]] = {}
    for engine_name, engine_data in WENGINE.items():
        availability[engine_name] = engine_data.get("availability", "")
        if not _is_real_engine_name(engine_name):
            continue
        engine_id = engine_data.get("id")
        if engine_id:
            engines_by_id.setdefault(engine_id, []).append(engine_name)

    aliases: dict[str, set[str]] = {}
    for char_name, char_info in CHARS_INFO.items():
        stem = char_info.id[:-1]
        char_aliases: set[str] = set()
        for prefix in ("14", "13"):
            char_aliases.update(engines_by_id.get(prefix + stem, ()))
        aliases[char_name] = char_aliases
    return availability, aliases


WEAPON_AVAILABILITY, SIGNATURE_ALIASES = _build_weapon_maps()


@dataclass(frozen=True)
class Match:
    """One clear that matched a team spec."""

    score: int
    uid: str
    stage: str
    third: str | None


@dataclass(frozen=True)
class Summary:
    """Aggregated performance for a group of matching clears."""

    n: int
    unique_uids: int
    app_rate: float
    mean: float
    trimmed_mean: float
    std_dev: float
    low_sample: bool


@dataclass(frozen=True)
class ReportData:
    """All inputs needed to print and write the report."""

    specs: list[TeamSpec]
    overall: dict[str, Summary]
    stage_data: dict[str, dict[str, Summary]]
    breakdown: dict[str, list[tuple[str, Summary]]]
    total_uids: int
    rooms: list[str]


def weapon_level(char: str, owned: OwnedChars | None) -> int | None:
    """Return W1/W0 for an owned character, or None when unowned.

    Any Limited-S engine currently counts as W1, even when it is not the
    character's own signature. Change this rule here if it becomes stricter.
    """
    if owned is None or not owned.weapon:
        return None
    if owned.weapon in SIGNATURE_ALIASES.get(char, set()):
        return 1
    if LIMITED_S_COUNTS_AS_W1 and WEAPON_AVAILABILITY.get(owned.weapon) == "Limited S":
        return 1
    return 0


def _cons_level(
    comp: Composition,
    char: str,
    player: PlayerPhase,
) -> int | None:
    """Return a character's mindscape using the configured source."""
    if CONS_SOURCE in {"auto", "comp"}:
        comp_cons = comp.char_cons.get(char)
        if comp_cons is not None:
            return comp_cons
        if CONS_SOURCE == "comp":
            return None
    owned = player.owned.get(char)
    if owned is None:
        return None
    return owned.cons


def _cons_matches(cons: int, member: TeamMember) -> bool:
    """Return whether a mindscape falls inside the member's range."""
    return cons >= member.min_cons and (
        member.max_cons is None or cons <= member.max_cons
    )


def _match_spec(
    comp: Composition,
    spec: TeamSpec,
    player: PlayerPhase,
) -> tuple[bool, str | None]:
    """Return whether a clear matches a spec and its free third character."""
    chars = set(comp.characters)
    member_chars = {member.char for member in spec.members}
    if not member_chars.issubset(chars):
        return False, None

    if spec.third is None:
        if chars != member_chars:
            return False, None
        third = None
    else:
        remaining = chars - member_chars
        if len(remaining) != 1:
            return False, None
        third = next(iter(remaining))

    for member in spec.members:
        cons = _cons_level(comp, member.char, player)
        if cons is None or not _cons_matches(cons, member):
            return False, None
        level = weapon_level(member.char, player.owned.get(member.char))
        if level != member.weapon:
            return False, None
    return True, third


def collect_matches(
    all_comps: list[Composition],
    all_players: dict[str, PlayerPhase],
    specs: list[TeamSpec],
    rooms: list[str],
) -> tuple[dict[str, list[Match]], int]:
    """Scan every clear and collect matches plus the sample denominator."""
    room_set = set(rooms)
    matches: dict[str, list[Match]] = {spec.name: [] for spec in specs}
    total_uids: set[str] = set()

    for comp in all_comps:
        if str(comp.room) not in room_set:
            continue
        if not comp.valid_clear or comp.flag_cheat:
            continue
        if len(comp.characters) != 3:
            continue
        player = all_players.get(comp.player)
        if player is None:
            continue
        total_uids.add(comp.player)
        for spec in specs:
            matched, third = _match_spec(comp, spec, player)
            if matched:
                matches[spec.name].append(
                    Match(comp.round_num, comp.player, str(comp.room), third),
                )
    return matches, len(total_uids)


def summarize(
    matches: list[Match],
    total_uids: int,
) -> Summary:
    """Aggregate one group of matching clears."""
    if not matches:
        return Summary(0, 0, 0.0, 0.0, 0.0, 0.0, True)
    scores = [match.score for match in matches]
    plain = mean(scores)
    trimmed = cu.skew_mean(scores) if len(set(scores)) > 1 else plain
    std_dev = stdev(scores) if len(scores) > 1 else 0.0
    unique = len({match.uid for match in matches})
    app_rate = len(scores) / total_uids * 100 if total_uids else 0.0
    return Summary(
        n=len(scores),
        unique_uids=unique,
        app_rate=round(app_rate, 2),
        mean=round(plain, 2),
        trimmed_mean=round(trimmed, 2),
        std_dev=round(std_dev, 2),
        low_sample=len(scores) < MIN_SAMPLE,
    )


def _group_by(
    matches: list[Match],
    key: Callable[[Match], str],
) -> dict[str, list[Match]]:
    """Group matches by a string key."""
    grouped: dict[str, list[Match]] = defaultdict(list)
    for match in matches:
        grouped[key(match)].append(match)
    return dict(grouped)


def stage_summaries(
    matches: list[Match],
    rooms: list[str],
    total_uids: int,
) -> dict[str, Summary]:
    """Summarize matches for every requested stage."""
    by_stage = _group_by(matches, lambda match: match.stage)
    return {stage: summarize(by_stage.get(stage, []), total_uids) for stage in rooms}


def breakdown(
    matches: list[Match],
    total_uids: int,
) -> list[tuple[str, Summary]]:
    """Summarize an any-third spec by third character."""
    by_third = _group_by(matches, lambda match: match.third or "-")
    items = [(third, summarize(group, total_uids)) for third, group in by_third.items()]
    items.sort(key=lambda item: (-item[1].n, item[0]))
    return items


def ordered_specs(
    specs: list[TeamSpec],
    overall: dict[str, Summary],
) -> list[TeamSpec]:
    """Order specs according to the configured sort mode."""
    if SORT_MODE == "config":
        return specs
    if SORT_MODE == "count":
        return sorted(specs, key=lambda spec: overall[spec.name].n, reverse=True)

    def performance_key(spec: TeamSpec) -> tuple[bool, float]:
        summary = overall[spec.name]
        adjusted = summary.trimmed_mean if HIGHER_IS_BETTER else -summary.trimmed_mean
        return (summary.n == 0, -adjusted)

    return sorted(specs, key=performance_key)
