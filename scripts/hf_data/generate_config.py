"""Generate a list of configs from a folder of csv files."""

from datetime import datetime
from json import dumps as json_dumps
from json import load as json_load
from pathlib import Path
from sys import path as sys_path

sys_path.append("../")
from utils.csv_data import csv_has_data

KNOWN_SUFFIXES = ["build_char", "char", "da", "as", "el", "build"]

ENDGAME_NAMES = {
    "sd": "Shiyu Defense",
    "da": "Deadly Assault",
    "as": "Annihilation Simulacrum",
    "el": "Enigma of the Labyrinth",
}

IGNORE_SUFFIXES = ["rogue", "nous", "tourn"]
RAW_DATA_DIR = Path("../../data/raw_csvs_real")


def is_empty_local_csv(filename: str) -> bool:
    """Return True if a local raw CSV exists but has no data rows."""
    csv_path = RAW_DATA_DIR / filename
    return csv_path.is_file() and not csv_has_data(csv_path)


def should_include_split(
    version_map: dict[str, dict[str, str | dict[str, str | bool | None] | None]],
    version: str,
    split_name: str,
    filename: str,
) -> bool:
    """Mark empty EL splits as None and return whether to include the split."""
    if split_name not in {"da", "sd", "as", "el"}:
        return False
    if split_name == "el" and is_empty_local_csv(filename):
        version_map[version]["el"] = None
        return False
    return True


def get_version_map(
    filenames: list[str],
) -> dict[str, dict[str, str | dict[str, str | bool | None] | None]]:
    """Group filenames by version and identifies their splits.

    Returns: { "version_str": [{"split": "split_name", "path": "filename.csv"}, ...] }.
    """
    version_map: dict[str, dict[str, str | dict[str, str | bool | None] | None]] = {}

    def get_date(date: str) -> datetime:
        return datetime.strptime(date, "%d/%m/%Y")

    with open("../../data/versions/endgame_versions.json") as f:
        endgame_versions: dict[str, dict[str, dict[str, str]]] = json_load(f)

    def get_ver(split_name: str, collect_date: str) -> str | None:
        collect_datetime = get_date(collect_date)
        for endgame, versions in reversed(
            endgame_versions[ENDGAME_NAMES[split_name]].items(),
        ):
            start_datetime = get_date(versions["time_start"])
            end_datetime = get_date(versions["time_end"])

            if start_datetime <= collect_datetime <= end_datetime:
                return endgame
        return None

    with open("../../data/versions/collect_dates.json") as f:
        collect_dates: dict[str, str] = json_load(f)

    for version, collect_date in collect_dates.items():
        version_map[version] = {
            "collect_date": collect_date,
            "sd": None,
            "da": None,
            "as": None,
        }

    for filename in sorted(filenames):
        # Remove supported extensions
        name_no_ext: str = filename.replace(".csv", "").replace(".json", "")
        if any(name_no_ext.endswith(f"_{suffix}") for suffix in IGNORE_SUFFIXES):
            continue

        version: str = ""
        split_name: str = ""

        # Logic: Check if filename ends with a known suffix
        matched_suffix: bool = False
        for suffix in KNOWN_SUFFIXES:
            if name_no_ext.endswith(f"_{suffix}"):
                split_name = suffix
                version = name_no_ext[: -(len(suffix) + 1)]
                matched_suffix = True
                break

        if not matched_suffix:
            version = name_no_ext
            split_name = "sd"

        if version not in collect_dates:
            print("collect date not found:  ", version)
            continue

        if not should_include_split(version_map, version, split_name, filename):
            continue

        ver_name = get_ver(split_name, collect_dates[version])
        if ver_name:
            endgame = endgame_versions[ENDGAME_NAMES[split_name]][ver_name]
            entry: dict[str, str | bool | None] = {
                "ver": ver_name,
                "start": endgame["time_start"],
                "end": endgame["time_end"],
            }

            entry = entry | {
                "boss_1": endgame.get("boss_1", None),
                "boss_2": endgame.get("boss_2", None),
                "boss_3": endgame.get("boss_3", None),
                "boss_4": endgame.get("boss_4", None),
            }
            if "maps" in endgame:
                entry["maps"] = endgame["maps"]

            version_map[version][split_name] = entry

    return version_map


# Read files from repo_files.csv
repo_files: list[str] = []

with open("../../data/repo_files_real.csv") as f:
    repo_files.extend(line.strip() for line in f)

save_entries = get_version_map(repo_files)

with open("../../data/versions/config.json", "w") as out_file:
    out_file.write(json_dumps(save_entries, indent=2))
