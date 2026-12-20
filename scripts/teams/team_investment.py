"""Compare team performance for specific investment levels."""

from __future__ import annotations

import sys

sys.path.append("../")

from comp_rates_config import mode_sfx, one_stage, relative_path
from csv_to_pickle import PickleData, load_pickle_data
from team_matching import (
    ReportData,
    breakdown,
    collect_matches,
    ordered_specs,
    stage_summaries,
    summarize,
)
from team_report import print_report, write_outputs
from team_specs import load_specs


def main() -> None:
    """Run the team investment analysis."""
    loaded: PickleData = load_pickle_data("../../data/pickle/data" + mode_sfx + ".pkl")
    specs = load_specs(relative_path("teams/team_specs.json"))
    rooms = one_stage

    matches, total_uids = collect_matches(
        loaded.all_comps,
        loaded.all_players,
        specs,
        rooms,
    )
    overall = {spec.name: summarize(matches[spec.name], total_uids) for spec in specs}
    stage_data = {
        spec.name: stage_summaries(matches[spec.name], rooms, total_uids)
        for spec in specs
    }
    breakdown_data = {
        spec.name: breakdown(matches[spec.name], total_uids)
        for spec in specs
        if spec.third == "any"
    }
    data = ReportData(
        specs=ordered_specs(specs, overall),
        overall=overall,
        stage_data=stage_data,
        breakdown=breakdown_data,
        total_uids=total_uids,
        rooms=rooms,
    )
    print_report(data)
    write_outputs(data)


if __name__ == "__main__":
    main()
