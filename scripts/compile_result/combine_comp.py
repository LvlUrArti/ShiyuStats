"""Combine JSON results."""

from __future__ import annotations

import json
from sys import path as sys_path

sys_path.append("../")
from comp_rates_config import COMP_RESULT_PATH, all_stages, as_mode, el_mode
from send2trash import send2trash

file_names = ["top"] if el_mode else ["top", *all_stages]
exclude_value = 0

for file_name in file_names:
    combine_path = f"../../{COMP_RESULT_PATH}/{file_name}"

    # Load the JSON files
    with open(f"{combine_path}.json") as f:
        team_data: list[dict[str, str | float]] = json.load(f)

    if as_mode:
        with open(f"{combine_path}_combined.json", "w") as f:
            json.dump(team_data, f, indent=2)
        send2trash(f"{combine_path}.json")
        continue

    with open(f"{combine_path}_C1.json") as f:
        team_m1_data = json.load(f)

    with open(f"{combine_path}_C6.json") as f:
        team_m6_data = json.load(f)

    # Create a dictionary to store the matched teams
    matched_teams: dict[tuple[str | float, ...], dict[str, str | float]] = {}
    matched_teams_m1: dict[tuple[str | float, ...], dict[str, str | float]] = {}
    matched_teams_m6: dict[tuple[str | float, ...], dict[str, str | float]] = {}
    output_teams: dict[tuple[str | float, ...], dict[str, str | float]] = {}

    # Iterate over the team_data and create a tuple key for each team
    for team in team_data:
        team_key = (
            team["char_one"],
            team["char_two"],
            team["char_three"],
        )
        matched_teams[team_key] = team

    for team in team_m1_data:
        team_key = (
            team["char_one"],
            team["char_two"],
            team["char_three"],
        )
        matched_teams_m1[team_key] = team

    for team in team_m6_data:
        team_key = (
            team["char_one"],
            team["char_two"],
            team["char_three"],
        )
        matched_teams_m6[team_key] = team

    # Iterate over the matched_teams_m1 and add the avg_round to the matched teams
    for team_key, matched_team in matched_teams.items():
        if team_key in matched_teams_m1:
            matched_team["app_rate_m1"] = matched_teams_m1[team_key]["app_rate"]
            matched_team["avg_round_m1"] = matched_teams_m1[team_key]["avg_round"]
        else:
            matched_team["app_rate_m1"] = 0
            matched_team["avg_round_m1"] = exclude_value

        if team_key in matched_teams_m6:
            matched_team["app_rate_m6"] = matched_teams_m6[team_key]["app_rate"]
            matched_team["avg_round_m6"] = matched_teams_m6[team_key]["avg_round"]
        else:
            matched_team["app_rate_m6"] = 0
            matched_team["avg_round_m6"] = exclude_value

        if (
            matched_team["avg_round_m1"] == exclude_value
            and matched_team["avg_round"] == exclude_value
            and matched_team["avg_round_m6"] == exclude_value
        ):
            continue

        output_teams[team_key] = matched_team.copy()

    team_data = list(output_teams.values())

    # Write the updated data back to the json file
    with open(f"{combine_path}_combined.json", "w") as f:
        json.dump(team_data, f, indent=2)

    send2trash(f"{combine_path}.json")
    send2trash(f"{combine_path}_C1.json")
    send2trash(f"{combine_path}_C6.json")
