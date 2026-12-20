"""Write the compiled ZZZ usage results."""

# pyright: reportUnknownVariableType=false, reportMissingTypeStubs=false
# ruff: noqa: C901, PLR0912, PLR0915
from __future__ import annotations

import csv
import json
from typing import TYPE_CHECKING

from comp_rates_config import (
    BOOS_INFO,
    BOOS_RESULT_PATH,
    CHAR_RESULT_PATH,
    CHARS_INFO,
    COMP_RESULT_PATH,
    DEFAULT_ROUND,
    DUOS_RESULT_PATH,
    F2P_ONLY,
    GIGA_WHALE_ONLY,
    WHALE_ONLY,
    app_rate_threshold,
    app_rate_threshold_round,
    as_mode,
    char_app_rate_threshold,
    da_mode,
    duo_dict_len,
    el_mode,
    score_mode,
)

if TYPE_CHECKING:
    from char_usage import CharUsageData, RoundApp
    from comp_rates import CompUsage

_DUO_CSV_LEN = 10
_DUO_SLUG_LEN = 30
WEAPON_LEN = 10
ARTIFACT_LEN = 10


def _write_json(path: str, payload: object) -> None:
    """Write a JSON payload to a file."""
    with open(path, "w") as out_file:
        out_file.write(json.dumps(payload, indent=2))


def _write_dict_rows_csv(
    path: str,
    rows: list[dict[str, str | int | float]],
) -> None:
    """Write dictionary rows as CSV using the first row as the header."""
    with open(path, "w", newline="") as f:
        csv_writer = csv.writer(f)
        for index, row in enumerate(rows):
            if index == 0:
                csv_writer.writerow(row.keys())
            csv_writer.writerow(row.values())


def _fill_weapons(
    row: dict[str, str | int | float],
    weapons: dict[str, RoundApp],
) -> None:
    """Add weapon usage fields to a character row."""
    weapon_names = list(weapons)
    weapon_values = list(weapons.values())
    for i in range(WEAPON_LEN):
        suffix = str(i + 1)
        if i < len(weapon_names):
            row["weapon_" + suffix] = weapon_names[i]
            row["weapon_" + suffix + "_app"] = str(weapon_values[i].app) + "%"
            row["weapon_" + suffix + "_round"] = str(weapon_values[i].round)
        else:
            row["weapon_" + suffix] = ""
            row["weapon_" + suffix + "_app"] = "0.0"
            row["weapon_" + suffix + "_round"] = str(DEFAULT_ROUND)


def _fill_artifacts(
    row: dict[str, str | int | float],
    artifacts: dict[str, RoundApp],
) -> None:
    """Add artifact usage fields to a character row."""
    artifact_names = list(artifacts)
    artifact_values = list(artifacts.values())
    for i in range(ARTIFACT_LEN):
        suffix = str(i + 1)
        if i >= len(artifact_names):
            row["artifact_" + suffix] = ""
            row["artifact_" + suffix + "_1"] = ""
            row["artifact_" + suffix + "_2"] = ""
            row["artifact_" + suffix + "_3"] = ""
            row["artifact_" + suffix + "_app"] = "0.0"
            row["artifact_" + suffix + "_round"] = str(DEFAULT_ROUND)
            continue

        arti_name = artifact_names[i].replace("4p ", "")
        row["artifact_" + suffix] = arti_name
        arti_parts = arti_name.split(", ")
        row["artifact_" + suffix + "_1"] = arti_parts[0]
        if len(arti_parts) > 1:
            row["artifact_" + suffix + "_2"] = arti_parts[1]
            if len(arti_parts) > 2:
                row["artifact_" + suffix + "_3"] = arti_parts[2]
            else:
                row["artifact_" + suffix + "_3"] = ""
        else:
            row["artifact_" + suffix + "_2"] = ""
        row["artifact_" + suffix + "_app"] = str(artifact_values[i].app) + "%"
        row["artifact_" + suffix + "_round"] = str(artifact_values[i].round)


def _fill_cons(
    row: dict[str, str | int | float],
    cons_usage: dict[int, dict[str, str]],
) -> None:
    """Add constellation usage fields to a character row."""
    for i in range(7):
        app_value = cons_usage[i]["app"] + "%"
        row["app_" + str(i)] = "-" if app_value == "-%" else app_value
        row["round_" + str(i)] = cons_usage[i]["round"]


def comp_usages_write(
    comps_dict: dict[tuple[str, ...], CompUsage],
    filename: str,
    floor: bool,
    info_char: bool,
    sort_app: bool,
) -> None:
    """Write comp usage."""
    threshold = app_rate_threshold if sort_app else app_rate_threshold_round
    if sort_app:
        comps_dict = dict(
            sorted(comps_dict.items(), key=lambda t: t[1].app_rate, reverse=True),
        )
    else:
        comps_dict = dict(
            sorted(
                comps_dict.items(),
                key=lambda t: t[1].round,
                reverse=da_mode or score_mode,
            ),
        )

    comps: list[dict[str, str | int | float]] = []
    var_comps: list[dict[str, str | int | float]] = []
    comp_names: list[str] = []
    variations: dict[str, int] = {}
    out_json: list[dict[str, str | int | float]] = []

    for comp in comps_dict:
        if info_char and filename not in comp:
            continue
        cur_comp = comps_dict[comp]
        comp_name = cur_comp.comp_name
        is_primary = (
            (
                comp_name not in comp_names
                and (as_mode or cur_comp.round not in {1, 0})
            )
            or comp_name == "-"
            or info_char
        )
        if (
            is_primary
            and cur_comp.is_count_round
            and (
                cur_comp.app_rate >= threshold
                or (info_char and cur_comp.app_rate > char_app_rate_threshold)
            )
        ):
            row: dict[str, str | int | float] = {
                "comp_name": comp_name,
                "char_1": comp[0],
                "char_2": comp[1],
                "char_3": comp[2],
                "app_rate": str(cur_comp.app_rate) + "%",
                "avg_round": str(cur_comp.round),
            }
            if info_char:
                if comp_name not in comp_names:
                    variations[comp_name] = 1
                else:
                    variations[comp_name] += 1
                row["variation"] = variations[comp_name]

            row["whale_count"] = str(len(cur_comp.whale_count))
            row["uses"] = str(cur_comp.uses)

            if info_char and comp_name in comp_names:
                var_comps.append(row)
            else:
                comps.append(row)

            if comp_name != "-":
                comp_names.append(comp_name)

        if not info_char:
            comp_entry: dict[str, str | int | float] = {
                "char_one": CHARS_INFO[comp[0]].slug,
                "char_two": CHARS_INFO[comp[1]].slug,
                "char_three": CHARS_INFO[comp[2]].slug,
            }
            if not as_mode and not el_mode:
                comp_entry["bangboo"] = (
                    BOOS_INFO[cur_comp.bangboo].slug
                    if cur_comp.bangboo in BOOS_INFO
                    else cur_comp.bangboo
                )
            comp_entry["app_rate"] = cur_comp.app_rate
            comp_entry["rank"] = cur_comp.app_rank
            comp_entry["avg_round"] = cur_comp.round
            out_json.append(comp_entry)

    out_comps = comps + var_comps if info_char else comps

    if not sort_app:
        filename = filename + "_rounds"

    if WHALE_ONLY:
        filename = filename + "_C1"
    elif F2P_ONLY:
        filename = filename + "_E0S0"
    elif GIGA_WHALE_ONLY:
        filename = filename + "_C6"

    if floor:
        with open(
            f"../{COMP_RESULT_PATH}/comps_usage_{filename}.csv",
            "w",
            newline="",
        ) as f:
            csv_writer = csv.writer(f)
            for row in out_comps:
                csv_writer.writerow(row.values())

    if not info_char and sort_app:
        _write_json(f"../{COMP_RESULT_PATH}/{filename}.json", out_json)


def duo_write(
    duos_dict: dict[str, dict[str, RoundApp]],
    usage: dict[str, CharUsageData],
    filename: str,
) -> None:
    """Write duo usage."""
    out_duos: list[dict[str, str | int | float]] = []
    for char, char_duo in duos_dict.items():
        if usage[char].app_flat <= 0:
            continue

        row: dict[str, str | int | float] = {
            "char": char,
            "app": usage[char].app,
        }
        duo_keys = list(char_duo.keys())
        for i in range(duo_dict_len):
            suffix = str(i + 1)
            if i < len(char_duo):
                duo_char = char_duo[duo_keys[i]]
                row["char_" + suffix] = duo_keys[i]
                row["app_rate_" + suffix] = str(duo_char.app) + "%"
                row["avg_round_" + suffix] = duo_char.round
                row["app_flat_" + suffix] = duo_char.app_flat
            else:
                row["char_" + suffix] = "-"
                row["app_rate_" + suffix] = "0.00%"
                row["avg_round_" + suffix] = DEFAULT_ROUND if as_mode else 0.00
                row["app_flat_" + suffix] = 0
        out_duos.append(row)

    out_duos = sorted(out_duos, key=lambda t: t["app"], reverse=True)

    if WHALE_ONLY:
        filename = filename + "_C1"
    elif GIGA_WHALE_ONLY:
        filename = filename + "_C6"

    with open(f"../{DUOS_RESULT_PATH}/{filename}.csv", "w", newline="") as f:
        csv_writer = csv.writer(f)
        if out_duos:
            header = ["char", "app"]
            for i in range(_DUO_CSV_LEN):
                header += [
                    "char_" + str(i + 1),
                    "app_rate_" + str(i + 1),
                    "avg_round_" + str(i + 1),
                ]
            csv_writer.writerow(header)

            for duos in out_duos:
                row_values: list[str | int | float] = [str(duos["char"]), duos["app"]]
                for i in range(_DUO_CSV_LEN):
                    suffix = str(i + 1)
                    row_values += [
                        duos["char_" + suffix],
                        duos["app_rate_" + suffix],
                        duos["avg_round_" + suffix],
                    ]
                csv_writer.writerow(row_values)

    for row in out_duos:
        for duo_value in ["char"] + [f"char_{i}" for i in range(1, _DUO_SLUG_LEN + 1)]:
            if row[duo_value] in CHARS_INFO:
                row[duo_value] = CHARS_INFO[str(row[duo_value])].slug

    _write_json(f"../{DUOS_RESULT_PATH}/{filename}.json", out_duos)


def boo_usages_write(
    chars_dict: dict[str, CharUsageData],
    filename: str,
) -> None:
    """Write bangboos usage."""
    out_chars: list[dict[str, str | int | float]] = []
    out_chars_csv: list[dict[str, str | int | float]] = []
    chars_dict = dict(
        sorted(
            chars_dict.items(),
            key=lambda t: t[1].round,
            reverse=da_mode or score_mode,
        ),
    )
    for char, cur_char in chars_dict.items():
        row: dict[str, str | int | float] = {
            "char": char,
            "app_rate": str(cur_char.app) + "%",
            "avg_round": str(cur_char.round),
            "rarity": cur_char.rarity,
            "diff": str(cur_char.diff) + "%",
            "diff_rounds": str(cur_char.diff_rounds),
        }
        for value in ["app_rate", "diff", "diff_rounds"]:
            if row[value] == "-%":
                row[value] = "-"
        out_chars.append(row)
        out_chars_csv.append(row.copy())
        if char == filename:
            break

    for row in out_chars:
        row["char"] = BOOS_INFO[str(row["char"])].slug
        for value in ["app_rate", "diff"]:
            text = str(row[value])
            if text[:-1].replace(".", "").replace("-", "").isnumeric():
                row[value] = float(text[:-1])
            else:
                row[value] = 0.00
        for value in ["avg_round", "diff_rounds"]:
            text = str(row[value])
            if text.replace(".", "").replace("-", "").isnumeric():
                row[value] = round(float(text))
            else:
                row[value] = DEFAULT_ROUND

    _write_json(f"../{BOOS_RESULT_PATH}/{filename}.json", out_chars)
    _write_dict_rows_csv(f"../{BOOS_RESULT_PATH}/{filename}.csv", out_chars_csv)


def char_usages_write(
    chars_dict: dict[str, CharUsageData],
    filename: str,
) -> None:
    """Write character usage."""
    out_chars: list[dict[str, str | int | float]] = []
    out_chars_csv: list[dict[str, str | int | float]] = []
    chars_dict = dict(
        sorted(
            chars_dict.items(),
            key=lambda t: t[1].round,
            reverse=da_mode or score_mode,
        ),
    )
    for char, cur_char in chars_dict.items():
        row: dict[str, str | int | float] = {
            "char": char,
            "app_rate": str(cur_char.app) + "%",
            "app_rate_m0": str(cur_char.app_exclude) + "%",
            "avg_round": str(cur_char.round),
            "std_dev_round": str(cur_char.std_dev_round),
            "role": cur_char.role,
            "rarity": cur_char.rarity,
            "diff": str(cur_char.diff) + "%",
            "diff_rounds": str(cur_char.diff_rounds),
        }
        for value in ["app_rate", "app_rate_m0", "diff", "diff_rounds"]:
            if row[value] == "-%":
                row[value] = "-"

        if list(cur_char.weapons):
            _fill_weapons(row, cur_char.weapons)
            _fill_artifacts(row, cur_char.artifacts)
            _fill_cons(row, cur_char.cons_usage)
        else:
            _fill_weapons(row, {})
            _fill_artifacts(row, {})
            for i in range(7):
                row["app_" + str(i)] = "0.0%"
                row["round_" + str(i)] = str(DEFAULT_ROUND)

        row["cons_avg"] = cur_char.cons_avg
        row["sample"] = cur_char.sample
        row["sample_app_flat"] = cur_char.sample_app_flat
        out_chars.append(row)
        out_chars_csv.append(row.copy())
        if char == filename:
            break

    if WHALE_ONLY:
        filename = filename + "_C1"
    elif F2P_ONLY:
        filename = filename + "_E0S0"
    elif GIGA_WHALE_ONLY:
        filename = filename + "_C6"

    app_fields = (
        ["app_rate", "app_rate_m0", "diff"]
        + [f"weapon_{i + 1}_app" for i in range(WEAPON_LEN)]
        + [f"artifact_{i + 1}_app" for i in range(ARTIFACT_LEN)]
        + [f"app_{i}" for i in range(7)]
    )
    round_fields = (
        ["avg_round", "std_dev_round", "diff_rounds"]
        + [f"weapon_{i + 1}_round" for i in range(WEAPON_LEN)]
        + [f"artifact_{i + 1}_round" for i in range(ARTIFACT_LEN)]
        + [f"round_{i}" for i in range(7)]
    )
    for row in out_chars:
        row["char"] = CHARS_INFO[str(row["char"])].slug
        for value in app_fields:
            text = str(row[value])
            if text[:-1].replace(".", "").replace("-", "").isnumeric():
                row[value] = float(text[:-1])
            else:
                row[value] = 0.00
        for value in round_fields:
            text = str(row[value])
            if text.replace(".", "").replace("-", "").isnumeric():
                row[value] = round(float(text))
            else:
                row[value] = DEFAULT_ROUND

    _write_json(f"../{CHAR_RESULT_PATH}/{filename}.json", out_chars)

    if filename.startswith("all"):
        _write_dict_rows_csv(
            f"../{CHAR_RESULT_PATH}/{filename}.csv",
            out_chars_csv,
        )
