"""Render and write the team investment report."""

from __future__ import annotations

import csv
import json
import sys
from collections import Counter
from os import makedirs
from typing import TYPE_CHECKING

sys.path.append("../")

from comp_rates_config import (
    ANALYSIS_RESULT_PATH,
    RECENT_PHASE,
    mode_sfx,
)
from team_matching import METRIC_LABEL, SIGNATURE_ALIASES

if TYPE_CHECKING:
    from player_phase import PlayerPhase
    from team_matching import ReportData, Summary
    from team_specs import TeamSpec

NAME_WIDTH = 54
BREAKDOWN_LIMIT = 15


def print_signatures(
    all_players: dict[str, PlayerPhase],
    specs: list[TeamSpec],
) -> None:
    """Print signature engine aliases and equipped counts for spec characters."""
    chars = sorted({member.char for spec in specs for member in spec.members})
    print("\nSignature engines")
    for char in chars:
        aliases = SIGNATURE_ALIASES.get(char, set())
        counts = Counter(
            player.owned[char].weapon
            for player in all_players.values()
            if char in player.owned
        )
        alias_counts = {alias: counts.get(alias, 0) for alias in sorted(aliases)}
        print(f"{char}: {alias_counts or 'unresolved'}")


def _format_summary_row(name: str, summary: Summary) -> str:
    """Format one summary row for the console."""
    low = "yes" if summary.low_sample else ""
    return (
        f"{name:<{NAME_WIDTH}} {summary.n:>6} {summary.unique_uids:>6} "
        f"{summary.app_rate:>7.2f} {summary.mean:>10.2f} "
        f"{summary.trimmed_mean:>10.2f} {summary.std_dev:>9.2f} {low}"
    )


def _format_breakdown_row(
    third: str,
    share: float,
    summary: Summary,
) -> str:
    """Format one third-character breakdown row for the console."""
    low = "yes" if summary.low_sample else ""
    return (
        f"{third:<20} {summary.n:>6} {summary.app_rate:>7.2f} "
        f"{share:>7.2f} {summary.mean:>10.2f} "
        f"{summary.trimmed_mean:>10.2f} {summary.std_dev:>9.2f} {low}"
    )


def print_report(data: ReportData) -> None:
    """Print the overall, per-stage, and breakdown tables."""
    print(
        f"\nTeam investment analysis | phase {RECENT_PHASE} | "
        f"mode {mode_sfx.lstrip('_')} | stages {', '.join(data.rooms)} | "
        f"UIDs {data.total_uids}",
    )
    print(
        f"\n{'spec':<{NAME_WIDTH}} {'n':>6} {'uids':>6} {'app%':>7} "
        f"{METRIC_LABEL:>10} {'trim':>10} {'std':>9} low",
    )
    print("-" * 112)
    for spec in data.specs:
        print(_format_summary_row(spec.name, data.overall[spec.name]))

    print("\nPer stage")
    for spec in data.specs:
        for stage in data.rooms:
            summary = data.stage_data[spec.name][stage]
            print(_format_summary_row(f"{spec.name} @ {stage}", summary))

    for spec in data.specs:
        if spec.third != "any":
            continue
        spec_n = data.overall[spec.name].n
        rows = data.breakdown.get(spec.name, [])
        print(f"\nThird-character breakdown: {spec.name}")
        print(
            f"{'third':<20} {'n':>6} {'app%':>7} {'share%':>7} "
            f"{METRIC_LABEL:>10} {'trim':>10} {'std':>9} low",
        )
        print("-" * 80)
        for third, summary in rows[:BREAKDOWN_LIMIT]:
            share = summary.n / spec_n * 100 if spec_n else 0.0
            print(_format_breakdown_row(third, round(share, 2), summary))
        if len(rows) > BREAKDOWN_LIMIT:
            print(f"... {len(rows) - BREAKDOWN_LIMIT} more in the files")


def _summary_dict(summary: Summary) -> dict[str, int | float | bool]:
    """Convert a summary to a JSON-serializable dict."""
    return {
        "n": summary.n,
        "unique_uids": summary.unique_uids,
        "app_rate": summary.app_rate,
        "mean": summary.mean,
        "trimmed_mean": summary.trimmed_mean,
        "std": summary.std_dev,
        "low_sample": summary.low_sample,
    }


def _summary_row(
    spec_name: str,
    scope: str,
    summary: Summary,
) -> list[str | int | float | bool]:
    """Build one long-format CSV row."""
    return [
        spec_name,
        scope,
        summary.n,
        summary.unique_uids,
        summary.app_rate,
        summary.mean,
        summary.trimmed_mean,
        summary.std_dev,
        summary.low_sample,
    ]


def _breakdown_row(
    spec: TeamSpec,
    third: str,
    summary: Summary,
    spec_n: int,
) -> list[str | int | float | bool]:
    """Build one breakdown CSV row."""
    share = round(summary.n / spec_n * 100, 2) if spec_n else 0.0
    return [
        spec.name,
        third,
        summary.n,
        summary.unique_uids,
        summary.app_rate,
        share,
        summary.mean,
        summary.trimmed_mean,
        summary.std_dev,
        summary.low_sample,
    ]


def _write_rows(
    path: str,
    header: list[str],
    rows: list[list[str | int | float | bool]],
) -> None:
    """Write rows as CSV."""
    with open(path, "w", newline="", encoding="utf-8") as out_file:
        writer = csv.writer(out_file)
        writer.writerow(header)
        writer.writerows(rows)


def write_outputs(data: ReportData) -> None:
    """Write the long-format CSV, breakdown CSV, and JSON report."""
    out_dir = f"../../{ANALYSIS_RESULT_PATH}"
    makedirs(out_dir, exist_ok=True)

    overall_rows = [
        _summary_row(spec.name, "overall", data.overall[spec.name])
        for spec in data.specs
    ]
    stage_rows = [
        _summary_row(spec.name, stage, data.stage_data[spec.name][stage])
        for spec in data.specs
        for stage in data.rooms
    ]
    _write_rows(
        f"{out_dir}/team_investment.csv",
        [
            "spec",
            "scope",
            "n",
            "unique_uids",
            "app_rate",
            "mean",
            "trimmed_mean",
            "std",
            "low_sample",
        ],
        [*overall_rows, *stage_rows],
    )

    breakdown_rows = [
        _breakdown_row(spec, third, summary, data.overall[spec.name].n)
        for spec in data.specs
        if spec.third == "any"
        for third, summary in data.breakdown.get(spec.name, [])
    ]
    _write_rows(
        f"{out_dir}/team_investment_breakdown.csv",
        [
            "spec",
            "third_char",
            "n",
            "unique_uids",
            "app_rate",
            "share_of_spec",
            "mean",
            "trimmed_mean",
            "std",
            "low_sample",
        ],
        breakdown_rows,
    )

    payload = {
        "phase": RECENT_PHASE,
        "mode": mode_sfx.lstrip("_"),
        "rooms": data.rooms,
        "total_uids": data.total_uids,
        "metric": METRIC_LABEL,
        "specs": [
            {
                "name": spec.name,
                "members": [
                    {
                        "char": member.char,
                        "min_cons": member.min_cons,
                        "max_cons": member.max_cons,
                        "weapon": member.weapon,
                    }
                    for member in spec.members
                ],
                "third": spec.third,
                "overall": _summary_dict(data.overall[spec.name]),
                "per_stage": {
                    stage: _summary_dict(data.stage_data[spec.name][stage])
                    for stage in data.rooms
                },
                "breakdown": [
                    {"char": third, **_summary_dict(summary)}
                    for third, summary in data.breakdown.get(spec.name, [])
                ]
                if spec.third == "any"
                else [],
            }
            for spec in data.specs
        ],
    }
    with open(f"{out_dir}/team_investment.json", "w", encoding="utf-8") as out_file:
        json.dump(payload, out_file, indent=2)
