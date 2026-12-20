"""Config file for enkanetwork.py."""

# pyright: reportMissingTypeStubs=false

from __future__ import annotations

import csv
import os.path
import sqlite3
import sys
import time
from pathlib import Path

sys.path.append("../scripts/")
from comp_rates_config import BASE_RESULT_PATH, RECENT_PHASE, mode_sfx
from enka.zzz import AgentStatType, SkillType, StatType

skip_self = False
skip_random = False
print_chart = False

# stat.py
run_all_chars = True
run_chars_name = ["Miyabi"]

results_mode = "da" if mode_sfx == "_da" else "sd"
state_db_path = Path(__file__).resolve().parents[2] / f"collect_state_{RECENT_PHASE}.db"


uids_csv_path = Path(__file__).resolve().parents[1] / BASE_RESULT_PATH / "uids.csv"


def load_uids_from_db(path: Path, mode: str) -> list[int] | None:
    """Return UIDs with collected results, ordered by when they were inserted."""
    try:
        with sqlite3.connect(
            f"{path.resolve().as_uri()}?mode=ro",
            uri=True,
            timeout=5,
        ) as conn:
            # `results` has no timestamp column, but its implicit rowid increases
            # with each INSERT, so MIN(rowid) per UID approximates insertion time.
            rows = conn.execute(
                """
                SELECT uid FROM results
                WHERE mode = ?
                GROUP BY uid
                ORDER BY MIN(rowid)
                """,
                (mode,),
            ).fetchall()
    except sqlite3.Error:
        # Missing, locked, or older database: caller may fall back to uids.csv.
        return None
    return [int(row[0]) for row in rows]


def load_uids_from_csv(path: Path) -> list[int]:
    """Return UIDs from an exported UID list."""
    if not path.exists():
        return []
    try:
        with open(path, encoding="UTF8") as f:
            return list(
                dict.fromkeys(
                    int(row[0]) for row in csv.reader(f, delimiter=",") if row
                ),
            )
    except (OSError, ValueError):
        return []


def load_uids() -> list[int]:
    """Load current UIDs from the state database, falling back to uids.csv."""
    if state_db_path.exists():
        for attempt in range(3):
            db_uids = load_uids_from_db(state_db_path, results_mode)
            if db_uids is not None:
                if db_uids:
                    return db_uids
                break
            if attempt < 2:
                time.sleep(0.5)
    return load_uids_from_csv(uids_csv_path)


uids: list[int] = load_uids()
if not uids:
    uids = [1301113181]

make_path = "results_real/" + RECENT_PHASE
if not os.path.exists(make_path):
    os.makedirs(make_path)

filename = "../data/raw_csvs_real/" + RECENT_PHASE + "_build"
char_filename = filename + "_char.csv"
filename = filename + ".csv"


def get_start_index(id_list: list[int]) -> int:
    """Determine the index in `id_list` from which to start collecting new data."""
    # If CSV doesn't exist, start from the beginning
    if not Path(filename).exists():
        return 0

    # Read the last row of the CSV
    with open(filename, encoding="utf-8") as f:
        reader = csv.DictReader(f)
        # Get the last row by iterating to the end
        last_row = None
        for row in reader:
            last_row = row
        if last_row is None:  # only header or empty
            return 0

    # Find the index of the last ID in the original list
    try:
        idx = id_list.index(int(last_row["uid"]))
    except ValueError:
        # ID is not in the list
        return 0

    # Resume from the next ID
    return idx + 1


start_index = get_start_index(uids)


def to_snake_case(key: str) -> str:
    """Convert strings to snake_case (handles spaces, camelCase, etc.)."""
    return key.replace(" ", "_").lower()


dmg_bonus_dict: dict[AgentStatType, str] = {
    AgentStatType.ICE_DMG_BONUS: "DMG Bonus",
    AgentStatType.FIRE_DMG_BONUS: "DMG Bonus",
    AgentStatType.ETHER_DMG_BONUS: "DMG Bonus",
    AgentStatType.ELECTRIC_DMG_BONUS: "DMG Bonus",
    AgentStatType.PHYSICAL_DMG_BONUS: "DMG Bonus",
    AgentStatType.WIND_DMG_BONUS: "DMG Bonus",
}


desired_stats_dict: dict[AgentStatType, str] = {
    AgentStatType.MAX_HP: "Base HP",
    AgentStatType.ATK: "Base ATK",
    AgentStatType.DEF: "Base DEF",
    AgentStatType.IMPACT: "Base Impact",
    AgentStatType.CRIT_RATE: "CRIT Rate",
    AgentStatType.CRIT_DMG: "CRIT DMG",
    AgentStatType.ANOMALY_MASTERY: "Anomaly Mastery",
    AgentStatType.ANOMALY_PROFICIENCY: "Anomaly Proficiency",
    AgentStatType.PEN_RATIO: "PEN Ratio",
    AgentStatType.PEN: "PEN",
    AgentStatType.ENERGY_REGEN: "Base Energy Regen",
    AgentStatType.SHEER_FORCE: "Sheer Force",
    **dmg_bonus_dict,
}

desired_stats_keys: list[str] = list(dict.fromkeys(desired_stats_dict.values()))

substat_dict = {
    StatType.HP_PERCENT: "Percent HP",
    StatType.ATK_PERCENT: "Percent ATK",
    StatType.DEF_PERCENT: "Percent DEF",
    StatType.CRIT_RATE_FLAT: "CRIT Rate",
    StatType.CRIT_DMG_FLAT: "CRIT DMG",
    StatType.PEN_RATIO_FLAT: "PEN",
    StatType.ANOMALY_PRO_FLAT: "Anomaly Proficiency",
}

skill_dict = {
    SkillType.BASIC_ATK: "BASIC_ATK",
    SkillType.SPECIAL_ATK: "SPECIAL_ATK",
    SkillType.DASH: "DASH",
    SkillType.ULTIMATE: "ULTIMATE",
    SkillType.CORE_SKILL: "CORE_SKILL",
    SkillType.ASSIST: "ASSIST",
}

output_keys = [
    "uid",
    "player_level",
    "character",
    "char_level",
    "element",
    "w_engine",
    "w_engine_level",
    *[to_snake_case(key) for key in skill_dict.values()],
    *[to_snake_case(key) for key in desired_stats_keys],
    *[f"{to_snake_case(key)}_sub" for key in substat_dict.values()],
    "drive_slot_4",
    "drive_slot_5",
    "drive_slot_6",
    "drive_sets",
]
