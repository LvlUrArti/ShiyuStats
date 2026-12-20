"""Update endgame version data from nanoka."""

# pyright: reportUnknownVariableType=false
# ruff: noqa: ANN401

import json
import re
from dataclasses import dataclass
from datetime import datetime
from math import floor
from typing import Any

import requests

ENDGAME_VERSIONS_PATH = "../../data/versions/endgame_versions.json"
ENDGAME_VERSION_LABELS_PATH = "../../data/versions/endgame_version_labels.json"

ELEMENT_NAMES = {
    "Physical": "physical",
    "Fire": "fire",
    "Ice": "ice",
    "Electric": "electric",
    "Wind": "wind",
    "Ether": "ether",
}
ELEMENT_ORDER = ("ice", "fire", "electric", "ether", "physical", "wind")

DA_ADJUST_BASE = {1001: 1001, 1002: 1301}
DA_ZONE_TYPE_KEYS = {1001: "1", 1002: "2"}
MAX_ADJUST_LEVELS = 29


@dataclass(frozen=True)
class EndgameSpec:
    """Describe one endgame data source."""

    name: str
    version_path: str
    metadata_path: str


@dataclass
class EndgameContext:
    """Hold shared state for the endgame update."""

    base_url: str
    monsters: dict[str, Any]
    existing: dict[str, Any]
    labels: dict[str, dict[str, str]]


SPECS = (
    EndgameSpec(
        name="Shiyu Defense",
        version_path="en/shiyu/version.json",
        metadata_path="shiyu.json",
    ),
    EndgameSpec(
        name="Deadly Assault",
        version_path="en/boss/version.json",
        metadata_path="boss.json",
    ),
)

# TODO: Add Annihilation Simulacrum support from nanoka
ANNIHILATION_SIMULACRUM_ENTRIES: dict[str, dict[str, Any]] = {
    "3.3.1": {
        "time_start": "21/10/2026",
        "time_end": "13/01/2027",
        "boss_1": "Haytor",
        "boss_2": "Infernal Revenant",
        "boss_3": "Sacrifice - Heretic Jester",
    },
}

# TODO: Add Enigma of the Labyrinth support from nanoka
ENIGMA_OF_THE_LABYRINTH_ENTRIES: dict[str, dict[str, Any]] = {
    "3.4.1": {
        "time_start": "02/12/2026",
        "time_end": "12/01/2027",
        "maps": {
            "101": {"name": "Suburbs Illusion"},
            "102": {"name": "Janus Illusion"},
            "103": {"name": "Darkwater Research Center"},
        },
    },
}


def _load_from_url(url: str) -> Any:
    """Load JSON data from a URL."""
    download = requests.get(url, timeout=20).content.decode("utf-8")
    return json.loads(download)


def format_date(value: str) -> str:
    """Format an ISO date string as DD/MM/YYYY."""
    return datetime.strptime(
        value.split(" ", maxsplit=1)[0],
        "%Y-%m-%d",
    ).strftime("%d/%m/%Y")


def load_existing_versions() -> dict[str, Any]:
    """Load the previously generated endgame versions."""
    try:
        with open(ENDGAME_VERSIONS_PATH) as file:
            return json.load(file)
    except FileNotFoundError:
        return {}


def load_version_labels() -> dict[str, dict[str, str]]:
    """Load the persistent version ID to label mapping."""
    try:
        with open(ENDGAME_VERSION_LABELS_PATH) as file:
            return json.load(file)
    except FileNotFoundError:
        return {}


def save_version_labels(labels: dict[str, dict[str, str]]) -> None:
    """Save the persistent version ID to label mapping."""
    with open(ENDGAME_VERSION_LABELS_PATH, "w") as out_file:
        out_file.write(json.dumps(labels, indent=2))


def resolve_boss_id(raw_id: int, metadata: dict[str, Any]) -> str | None:
    """Resolve a boss version ID, including the 3.1 base-ID fallback."""
    version_id = str(raw_id)
    if version_id in metadata:
        return version_id
    fallback = str(raw_id * 10 + 1)
    if fallback in metadata:
        return fallback
    return None


def build_labels_from_groups(
    kind: str,
    groups: dict[str, list[int]],
    metadata: dict[str, Any],
) -> dict[str, str]:
    """Build version labels from a version.json group file."""
    labels: dict[str, str] = {}
    for patch, raw_ids in groups.items():
        if kind == "Shiyu Defense" and patch == "static":
            continue
        for index, raw_id in enumerate(raw_ids, start=1):
            version_id = str(raw_id)
            if kind == "Deadly Assault":
                resolved = resolve_boss_id(raw_id, metadata)
                if resolved is None:
                    print(f"{kind}: version ID {raw_id} not found; skipping")
                    continue
                version_id = resolved
            if version_id not in metadata:
                print(f"{kind}: version ID {version_id} not found; skipping")
                continue
            label = f"{patch}.{index}"
            if version_id in labels:
                print(f"{kind}: duplicate version ID {version_id}; skipping {label}")
                continue
            labels[version_id] = label
    return labels


def first_monster(zone: dict[str, Any]) -> dict[str, Any] | None:
    """Return the first monster in a zone, or None."""
    for room in zone.get("layer_room", {}).values():
        monster_list = room.get("monster_list", {})
        if monster_list:
            return next(iter(monster_list.values()))
    return None


def monster_name(monster: dict[str, Any], context: EndgameContext) -> str:
    """Resolve a monster name from monster.json or the detail file."""
    monster_id = str(monster.get("id"))
    name = context.monsters.get(monster_id, {}).get("en")
    if not name:
        name = monster.get("name")
        print(f"monster {monster_id} missing; using {name!r}")
    if not name:
        print(f"monster {monster_id} has no name")
        return "Unknown"
    return str(name)


def collect_stage_monsters(stage: dict[str, Any]) -> list[dict[str, Any]]:
    """Collect monsters from a room or a child zone."""
    if "monster_list" in stage:
        return list(stage.get("monster_list", {}).values())
    monsters: list[dict[str, Any]] = []
    for room in stage.get("layer_room", {}).values():
        monsters.extend(room.get("monster_list", {}).values())
    return monsters


def serialize_buffs(layer_buff: dict[str, Any]) -> list[dict[str, str]]:
    """Convert a layer_buff mapping to an ordered title/description list."""
    return [
        {"title": buff.get("title") or "", "desc": buff.get("desc") or ""}
        for buff in layer_buff.values()
    ]


def derive_room_element(
    weakness: dict[str, Any],
    resistance: dict[str, Any],
) -> dict[str, int]:
    """Build a room-level element map from weakness/resistance entries."""
    element: dict[str, int] = dict.fromkeys(ELEMENT_ORDER, 0)
    for names, value in ((weakness, 1), (resistance, -1)):
        for name in names.values():
            key = ELEMENT_NAMES.get(str(name))
            if key is not None:
                element[key] = value
    return element


def adjust_monster_stats(
    stats: dict[str, Any],
    hp_multiplier: float,
    atk_multiplier: float,
) -> dict[str, Any]:
    """Apply cumulative HP and max-level ATK multipliers to monster stats."""
    adjusted = dict(stats)
    if hp_multiplier != 1.0:
        adjusted["hp"] = floor(float(stats.get("hp") or 0) * hp_multiplier)
    if atk_multiplier != 1.0:
        adjusted["attack"] = floor(float(stats.get("attack") or 0) * atk_multiplier)
    return adjusted


def build_room(
    room: dict[str, Any],
    buffs: dict[str, Any],
    hp_multiplier: float = 1.0,
    atk_multiplier: float = 1.0,
) -> dict[str, Any]:
    """Serialize one room into the enemies schema."""
    monsters = [
        {
            "id": monster.get("id"),
            "name": monster.get("name") or "",
            "image": monster.get("image") or "",
            "element": monster.get("element") or {},
            "stats": adjust_monster_stats(
                monster.get("stats") or {},
                hp_multiplier,
                atk_multiplier,
            ),
        }
        for monster in room.get("monster_list", {}).values()
    ]
    return {
        "buff": serialize_buffs(buffs),
        "monster_icon": room.get("monster_icon", ""),
        "monster_list": monsters,
        "element": derive_room_element(
            room.get("monster_weakness", {}),
            room.get("monster_resistance", {}),
        ),
        "waves_num": room.get("waves_num") or 0,
    }


def highest_hp_monster(
    monsters: list[dict[str, Any]],
) -> dict[str, Any] | None:
    """Return the monster with the highest HP, or None."""
    if not monsters:
        return None
    return max(monsters, key=lambda monster: monster.get("stats", {}).get("hp", 0))


def get_last_zone(
    zones: dict[str, Any],
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Return the final Shiyu node and its room stages."""
    parents = [zone for zone in zones.values() if zone.get("child")]
    if parents:
        node = max(parents, key=lambda zone: zone.get("stage_num") or 0)
        rooms = [
            zones[str(child)] for child in node.get("child", []) if str(child) in zones
        ]
        return node, rooms
    node = max(zones.values(), key=lambda zone: zone.get("stage_num") or 0)
    return node, list(node.get("layer_room", {}).values())


def get_last_zone_stages(zones: dict[str, Any]) -> list[dict[str, Any]]:
    """Return the stages from the final Shiyu zone."""
    _, rooms = get_last_zone(zones)
    return rooms


def get_shiyu_boss_names(
    version_id: str,
    context: EndgameContext,
    detail: dict[str, Any],
) -> list[str]:
    """Extract one boss per stage from the final Shiyu zone."""
    names: list[str] = []
    for stage in get_last_zone_stages(detail.get("zone", {})):
        monster = highest_hp_monster(collect_stage_monsters(stage))
        if monster is None:
            print(f"{version_id}: no monster found in last-zone stage")
            names.append("Unknown")
            continue
        names.append(monster_name(monster, context))
    return names


def get_boss_names(
    version_id: str,
    context: EndgameContext,
    detail: dict[str, Any],
) -> list[str]:
    """Extract boss names from a boss detail file."""
    names: list[str] = []
    modes = sorted(
        detail.get("modes", []),
        key=lambda mode: mode.get("zone_type", 0),
    )
    for mode in modes:
        zones = sorted(
            mode.get("zone", {}).values(),
            key=lambda zone: zone.get("stage_num") or 0,
        )
        for zone in zones:
            monster = first_monster(zone)
            if monster is None:
                print(f"{version_id}: no monster found in zone; using Unknown")
                names.append("Unknown")
                continue
            names.append(monster_name(monster, context))
    return names


def resolve_sd_room(
    stage: dict[str, Any],
    node_buffs: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Return the room data and buff source for a Shiyu stage."""
    if "monster_list" in stage:
        return stage, stage.get("layer_buff", node_buffs)
    room = next(iter(stage.get("layer_room", {}).values()), dict[str, Any]())
    return room, stage.get("layer_buff", node_buffs)


def build_sd_enemies(detail: dict[str, Any]) -> dict[str, Any]:
    """Build the Shiyu Defense enemies structure."""
    zones = detail.get("zone", {})
    if not zones:
        return {}
    node, stages = get_last_zone(zones)
    key = str(node.get("stage_num") or len(zones))
    node_buffs = node.get("layer_buff", {})
    rooms: dict[str, Any] = {}
    for index, stage in enumerate(stages, start=1):
        room, buffs = resolve_sd_room(stage, node_buffs)
        rooms[str(index)] = build_room(room, buffs)
    return {key: {"rooms": rooms}}


def iter_modes(detail: dict[str, Any]) -> list[dict[str, Any]]:
    """Return boss modes, handling details without a modes list."""
    modes = detail.get("modes")
    if isinstance(modes, list) and modes:
        return [mode for mode in modes if isinstance(mode, dict)]
    return [detail]


def collect_adjusts(
    boss_adjust: dict[str, Any],
    zone_type: int,
) -> list[dict[str, Any]]:
    """Collect consecutive boss_adjust entries for a zone type."""
    base = DA_ADJUST_BASE.get(zone_type, 1001)
    adjusts: list[dict[str, Any]] = []
    for offset in range(MAX_ADJUST_LEVELS):
        entry = boss_adjust.get(str(base + offset))
        if entry is None:
            break
        adjusts.append(entry)
    return adjusts


def build_da_multipliers(
    boss_adjust: dict[str, Any],
    zone_type: int,
) -> tuple[float, float]:
    """Return the cumulative HP multiplier and max-level ATK multiplier."""
    adjusts = collect_adjusts(boss_adjust, zone_type)
    if not adjusts:
        return 1.0, 1.0
    hp_total = sum(int(entry.get("hp") or 0) for entry in adjusts)
    atk_rate = int(adjusts[-1].get("atk") or 0)
    return hp_total / 10000, 1 + atk_rate / 10000


def build_da_enemies(detail: dict[str, Any]) -> dict[str, Any]:
    """Build the Deadly Assault enemies structure."""
    boss_adjust = detail.get("boss_adjust", {})
    default_zone_type = int(detail.get("zone_type") or 0)
    modes = sorted(
        iter_modes(detail),
        key=lambda mode: int(mode.get("zone_type") or default_zone_type),
        reverse=True,
    )
    enemies: dict[str, Any] = {}
    for mode in modes:
        zone_type = int(mode.get("zone_type") or default_zone_type)
        key = DA_ZONE_TYPE_KEYS.get(zone_type, str(zone_type))
        hp_multiplier, atk_multiplier = build_da_multipliers(
            boss_adjust,
            zone_type,
        )
        zones = sorted(
            mode.get("zone", {}).values(),
            key=lambda zone: zone.get("stage_num") or 0,
        )
        rooms: dict[str, Any] = {}
        selectable: list[dict[str, str]] = []
        for zone in zones:
            buffs = zone.get("layer_buff", {})
            if not selectable:
                selectable = serialize_buffs(zone.get("selectable_buff", {}))
            for room in zone.get("layer_room", {}).values():
                rooms[str(len(rooms) + 1)] = build_room(
                    room,
                    buffs,
                    hp_multiplier,
                    atk_multiplier,
                )
        entry: dict[str, Any] = {"rooms": rooms}
        if selectable:
            entry["selectable_buff"] = selectable
        enemies[key] = entry
    return enemies


def build_enemies(spec_name: str, detail: dict[str, Any]) -> dict[str, Any]:
    """Build the enemies structure for the given endgame type."""
    if spec_name == "Shiyu Defense":
        return build_sd_enemies(detail)
    return build_da_enemies(detail)


def load_detail(
    base_url: str,
    version_id: str,
    *,
    kind: str,
) -> dict[str, Any] | None:
    """Load a Shiyu or boss detail file."""
    try:
        data = _load_from_url(f"{base_url}/en/{kind}/{version_id}.json")
    except (requests.RequestException, json.JSONDecodeError) as exc:
        print(f"Failed to load {kind} detail for {version_id}: {exc}")
        return None
    return data if isinstance(data, dict) else None


def build_entry(
    version_id: str,
    metadata: dict[str, Any],
    context: EndgameContext,
    spec: EndgameSpec,
) -> dict[str, Any] | None:
    """Build one version entry with times and optional bosses."""
    info = metadata[version_id]
    detail_kind = "boss" if spec.name == "Deadly Assault" else "shiyu"
    detail: dict[str, Any] | None = None
    if info.get("begin") and info.get("end"):
        time_start = format_date(info["begin"])
        time_end = format_date(info["end"])
    else:
        detail = load_detail(context.base_url, version_id, kind=detail_kind)
        if detail is None or not detail.get("begin_time") or not detail.get("end_time"):
            print(f"{version_id}: missing begin/end times; skipping")
            return None
        time_start = format_date(detail["begin_time"])
        time_end = format_date(detail["end_time"])
    entry: dict[str, Any] = {"time_start": time_start, "time_end": time_end}
    if detail is None:
        detail = load_detail(context.base_url, version_id, kind=detail_kind)
    if detail is None:
        print(f"{version_id}: missing boss detail; skipping")
        return None
    boss_names = (
        get_shiyu_boss_names(version_id, context, detail)
        if spec.name == "Shiyu Defense"
        else get_boss_names(version_id, context, detail)
    )
    for index, name in enumerate(boss_names, start=1):
        entry[f"boss_{index}"] = name
    entry["enemies"] = build_enemies(spec.name, detail)
    return entry


def seed_labels(
    kind: str,
    missing_ids: list[str],
    metadata: dict[str, Any],
    context: EndgameContext,
    used_labels: set[str],
) -> list[str]:
    """Seed labels from the existing output by exact date match."""
    remaining: list[str] = []
    seeded = False
    existing_versions = context.existing.get(kind, {})
    for version_id in missing_ids:
        info = metadata[version_id]
        if not info.get("begin") or not info.get("end"):
            remaining.append(version_id)
            continue
        time_start = format_date(info["begin"])
        time_end = format_date(info["end"])
        matches = [
            label
            for label, entry in existing_versions.items()
            if entry.get("time_start") == time_start
            and entry.get("time_end") == time_end
            and label not in used_labels
        ]
        if len(matches) != 1:
            remaining.append(version_id)
            continue
        label = matches[0]
        context.labels.setdefault(kind, {})[version_id] = label
        used_labels.add(label)
        seeded = True
        print(f"Seeded {kind} {version_id} -> {label} from existing output")
    if seeded:
        save_version_labels(context.labels)
    return remaining


def get_next_phase(patch: str, used_labels: set[str]) -> int:
    """Return the next phase number for a patch."""
    prefix = f"{patch}."
    phases = [
        int(label.removeprefix(prefix))
        for label in used_labels
        if label.startswith(prefix) and label.removeprefix(prefix).isdigit()
    ]
    return max(phases, default=0) + 1


def parse_patch_count(value: str) -> tuple[str, int] | None:
    """Parse a '<major>.<minor> <count>' prompt answer."""
    parts = value.replace(":", " ").replace("=", " ").split()
    if len(parts) != 2:
        return None
    patch, count_text = parts
    if not re.fullmatch(r"\d+\.\d+", patch):
        return None
    if not count_text.isdigit():
        return None
    count = int(count_text)
    if count < 1:
        return None
    return patch, count


def prompt_for_labels(
    kind: str,
    missing_ids: list[str],
    metadata: dict[str, Any],
    context: EndgameContext,
    used_labels: set[str],
) -> None:
    """Prompt for labels of version IDs missing from version.json."""
    remaining = sorted(
        missing_ids,
        key=lambda version_id: metadata[version_id].get("begin", ""),
    )
    mapping = context.labels.setdefault(kind, {})
    while remaining:
        print(f"\n{kind}: unlabeled version IDs:")
        for version_id in remaining:
            info = metadata[version_id]
            print(f"  {version_id}: {info.get('begin', '?')} - {info.get('end', '?')}")
        answer = input(
            "Patch and count for the earliest IDs (e.g. '3.4 2'), or 'skip': ",
        ).strip()
        if answer.lower() == "skip":
            print(f"Skipping {len(remaining)} unlabeled {kind} ID(s).")
            print("They will be asked again next run.")
            break
        parsed = parse_patch_count(answer)
        if parsed is None:
            print("Invalid input. Use '<major>.<minor> <count>' or 'skip'.")
            continue
        patch, count = parsed
        if count > len(remaining):
            print(f"Count {count} exceeds the {len(remaining)} remaining ID(s).")
            continue
        next_phase = get_next_phase(patch, used_labels)
        assignments: list[tuple[str, str]] = []
        for offset in range(count):
            version_id = remaining[offset]
            label = f"{patch}.{next_phase + offset}"
            mapping[version_id] = label
            used_labels.add(label)
            assignments.append((version_id, label))
        save_version_labels(context.labels)
        saved = ", ".join(
            f"{version_id} -> {label}" for version_id, label in assignments
        )
        print("Saved: " + saved)
        remaining = remaining[count:]


def sort_entries(
    entries: dict[str, dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    """Sort entries by version label."""
    return {
        label: entries[label]
        for label in sorted(
            entries,
            key=lambda label: tuple(int(part) for part in label.split(".")),
        )
    }


def warn_date_changes(
    existing: dict[str, Any],
    new_entries: dict[str, dict[str, dict[str, Any]]],
) -> None:
    """Print date changes compared with the previous output."""
    for kind, versions in new_entries.items():
        old_versions = existing.get(kind, {})
        for label, entry in versions.items():
            old_entry = old_versions.get(label)
            if old_entry is None:
                continue
            for key in ("time_start", "time_end"):
                old_value = old_entry.get(key)
                new_value = entry.get(key)
                if old_value != new_value:
                    print(f"{kind} {label} {key}: {old_value} -> {new_value}")


def build_endgame(  # noqa: C901
    spec: EndgameSpec,
    groups: dict[str, list[int]],
    metadata: dict[str, Any],
    context: EndgameContext,
) -> dict[str, dict[str, Any]]:
    """Build all entries for one endgame type."""
    version_labels = build_labels_from_groups(spec.name, groups, metadata)
    used_labels = set(version_labels.values())
    mapping = context.labels.setdefault(spec.name, {})

    relevant_ids = [
        version_id
        for version_id, info in metadata.items()
        if version_id not in version_labels
        and (spec.name != "Shiyu Defense" or info.get("en") == "Critical Node")
    ]

    unlabeled_ids: list[str] = []
    for version_id in relevant_ids:
        label = mapping.get(version_id)
        if label is None:
            unlabeled_ids.append(version_id)
            continue
        if not re.fullmatch(r"\d+\.\d+\.\d+", label):
            print(f"Invalid label for {version_id}: {label!r}; ignoring")
            del mapping[version_id]
            unlabeled_ids.append(version_id)
            continue
        if label in used_labels:
            print(f"Dropping conflicting label for {version_id}: {label}")
            del mapping[version_id]
            unlabeled_ids.append(version_id)
            continue
        used_labels.add(label)

    unlabeled_ids = seed_labels(
        spec.name,
        unlabeled_ids,
        metadata,
        context,
        used_labels,
    )
    if unlabeled_ids:
        prompt_for_labels(
            spec.name,
            unlabeled_ids,
            metadata,
            context,
            used_labels,
        )

    entries: dict[str, dict[str, Any]] = {}
    for version_id, label in version_labels.items():
        entry = build_entry(version_id, metadata, context, spec)
        if entry is not None:
            entries[label] = entry
    for version_id in relevant_ids:
        label = mapping.get(version_id)
        if label is None:
            continue
        entry = build_entry(version_id, metadata, context, spec)
        if entry is not None:
            entries[label] = entry
    return sort_entries(entries)


def update_endgame_versions(
    live_version: str,
) -> dict[str, dict[str, dict[str, Any]]]:
    """Update endgame version data from nanoka."""
    base_url = f"https://static.nanoka.cc/zzz/{live_version}"
    context = EndgameContext(
        base_url=base_url,
        monsters=_load_from_url(f"{base_url}/monster.json"),
        existing=load_existing_versions(),
        labels=load_version_labels(),
    )
    save_entries: dict[str, dict[str, dict[str, Any]]] = {}
    for spec in SPECS:
        groups = _load_from_url(f"{base_url}/{spec.version_path}")
        metadata = _load_from_url(f"{base_url}/{spec.metadata_path}")
        save_entries[spec.name] = build_endgame(spec, groups, metadata, context)
    save_entries["Annihilation Simulacrum"] = dict(ANNIHILATION_SIMULACRUM_ENTRIES)
    save_entries["Enigma of the Labyrinth"] = dict(
        ENIGMA_OF_THE_LABYRINTH_ENTRIES,
    )
    save_version_labels(context.labels)
    warn_date_changes(context.existing, save_entries)
    return save_entries
