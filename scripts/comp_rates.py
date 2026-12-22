"""Compile all ZZZ data."""

# pyright: reportUnknownVariableType=false, reportMissingTypeStubs=false
from __future__ import annotations

import csv
import json
import time
from itertools import permutations
from os.path import isfile
from statistics import mean
from typing import TYPE_CHECKING

import char_usage as cu
from comp_rates_config import (
    BASE_RESULT_PATH,
    DEFAULT_ROUND,
    ENDGAME_INFO,
    F2P_ONLY,
    GIGA_WHALE_ONLY,
    WHALE_ONLY,
    all_stages,
    as_mode,
    char_infographics,
    el_mode,
    mode_sfx,
    one_stage,
    run_commands,
)
from comp_rates_writers import (
    boo_usages_write,
    char_usages_write,
    comp_usages_write,
    duo_write,
)
from composition import Composition, Stage
from csv_to_pickle import PickleData, load_pickle_data

if TYPE_CHECKING:
    from player_phase import PlayerPhase


start_time = time.time()
print("start")

loaded_data: PickleData = load_pickle_data("../data/pickle/data" + mode_sfx + ".pkl")

all_players: dict[str, PlayerPhase] = loaded_data.all_players
all_comps: list[Composition] = loaded_data.all_comps
avg_round_stage: dict[str, list[int]] = loaded_data.avg_round_stage
sample_size: dict[int | str, dict[str, int | float]] = {}

EL_MAP_IDS: list[str] = (
    list(ENDGAME_INFO.el.maps)
    if el_mode and ENDGAME_INFO and ENDGAME_INFO.el and ENDGAME_INFO.el.maps
    else []
)

if isfile("../../uids.csv"):
    with open("../../uids.csv", encoding="UTF8") as f:
        reader = csv.reader(f, delimiter=",")
        self_uids = set(next(iter(reader)))
    with open("../../access.csv", encoding="UTF8") as f:
        reader = csv.reader(f, delimiter=",")
        random_uids = {item for sublist in list(reader) for item in sublist}
    with open("../../collect/collected_interknot.csv", encoding="UTF8") as f:
        reader = csv.reader(f, delimiter=",")
        interknot_uids = {item for sublist in list(reader) for item in sublist}
    with open("../../collect/collected_stardb.csv", encoding="UTF8") as f:
        reader = csv.reader(f, delimiter=",")
        star_db_uids = {item for sublist in list(reader) for item in sublist}
    with open("../../collect/collected_hoyobuddy.csv", encoding="UTF8") as f:
        reader = csv.reader(f, delimiter=",")
        hoyobuddy_uids = {item for sublist in list(reader) for item in sublist}
else:
    self_uids: set[str] = set()
    random_uids: set[str] = set()
    interknot_uids: set[str] = set()
    star_db_uids: set[str] = set()
    hoyobuddy_uids: set[str] = set()

UID_SOURCES: dict[str, set[str]] = {
    "prydwen": self_uids,
    "random": random_uids,
    "interknot": interknot_uids,
    "star_db": star_db_uids,
    "hoyobuddy": hoyobuddy_uids,
}


def _print_done(label: str) -> None:
    """Print the elapsed time for a completed command."""
    cur_time = time.time()
    print("done " + label + ": ", (cur_time - start_time), "s")


def _run_char_usages_top() -> None:
    """Compile character usages for the current top stages."""
    usage, _boo_usage = char_usages(one_stage, filename="all")
    if not F2P_ONLY:
        duo_write(used_duos(one_stage, usage), usage, "duo_usages")


def _run_char_usages_per_stage() -> None:
    """Compile character usages for every stage."""
    for room in all_stages:
        char_usages([room], filename=room)


def _run_comp_usages_per_stage() -> None:
    """Compile comp usages for every stage."""
    tallies: list[CompTally] = []
    for room in all_stages:
        first_node = Stage.from_string(room).node == 1
        tallies.append(
            comp_usages(
                [room],
                filename=room,
                sample_room=room if (as_mode or first_node) else None,
            ),
        )

    if as_mode:
        all_tally = CompTally(all_stages)
        for tally in tallies:
            all_tally.uids.update(tally.uids)
            for name, source_uids in tally.tracked.items():
                all_tally.tracked[name].update(source_uids)
        all_tally.record_sample_size("all")

    if not WHALE_ONLY and not GIGA_WHALE_ONLY and not F2P_ONLY:
        with open(f"../{BASE_RESULT_PATH}/demographic.json", "w") as out_file:
            out_file.write(json.dumps(sample_size, indent=2))


def main() -> None:
    """Compile data."""
    if "Char usages all stages" in run_commands:
        char_usages(all_stages, filename="all")
        _print_done("char")

    if "Char usages 8 - 10" in run_commands:
        _run_char_usages_top()
        _print_done("char 8 - 10")

        if "Char usages for each stage" in run_commands:
            _run_char_usages_per_stage()
            _print_done("char stage")

    if "Comp usage all stages" in run_commands:
        comp_usages(all_stages, filename="all", floor=True)
        _print_done("comp all")

    if "Comp usage 8 - 10" in run_commands:
        comp_usages(one_stage, filename="top", floor=True)
        _print_done("comp 8 - 10")

    if "Comp usages for each stage" in run_commands:
        _run_comp_usages_per_stage()
        _print_done("comp stage")

    if "Character specific infographics" in run_commands:
        comp_usages(
            one_stage,
            filename=char_infographics,
            info_char=True,
            floor=True,
        )
        _print_done("char infographics")


def comp_usages(
    rooms: list[str],
    filename: str = "comp_usages",
    info_char: bool = False,
    floor: bool = False,
    sample_room: str | None = None,
) -> CompTally:
    """Compile composition usage and write both sorted outputs."""
    tally = tally_comps(rooms, sample_room)
    rank_usages(
        tally.comps,
        rooms,
        tally.uids,
        tally.rows if el_mode else None,
    )
    comp_usages_write(tally.comps, filename, floor, info_char, True)
    comp_usages_write(tally.comps, filename, floor, info_char, False)
    return tally


class CompUsage(Composition):
    """Comp usage class."""

    def __init__(self, comp: Composition) -> None:
        """Comp usage constructor."""
        self.__dict__.update(comp.__dict__)
        del self.player
        self.uses = 0
        self.owns = 0
        self.round_num_dict = {i: list[int]() for i in range(1, 13)}
        self.whale_count = set[str]()
        self.players = set[str]()
        self.boo_freq: dict[str, int] = {}
        self.bangboo: str = ""
        self.is_count_round: bool
        self.app_rate: float
        self.round: float
        self.usage_rate: float
        self.own_rate: float
        self.app_rank: int


class CompTally:
    """Accumulate composition usage while scanning every valid clear."""

    def __init__(self, rooms: list[str]) -> None:
        """Create an empty tally for the requested rooms."""
        self.rooms = rooms
        self.comps: dict[tuple[str, ...], CompUsage] = {}
        self.uids = set[str]()
        self.tracked = {name: set[str]() for name in UID_SOURCES}
        self.rows = 0
        self.source_rows = dict.fromkeys(UID_SOURCES, 0)
        self.map_rows = dict.fromkeys(EL_MAP_IDS, 0)
        self.map_source_rows = {
            map_id: dict.fromkeys(UID_SOURCES, 0) for map_id in EL_MAP_IDS
        }
        self.whale_count = 0

    def record(self, comp: Composition) -> None:
        """Record one composition clear if it belongs to the requested rooms."""
        comp_tuple = tuple(comp.characters)
        if str(comp.room) not in self.rooms or not comp.valid_clear:
            return

        if len(comp_tuple) < 3:
            return

        self.uids.add(comp.player)
        self.rows += 1
        map_id = getattr(comp, "map_id", "") if el_mode else ""
        if map_id:
            if map_id not in self.map_rows:
                self.map_rows[map_id] = 0
                self.map_source_rows[map_id] = dict.fromkeys(UID_SOURCES, 0)
            self.map_rows[map_id] += 1
        for name, source_uids in UID_SOURCES.items():
            if comp.player in source_uids:
                self.tracked[name].add(comp.player)
                self.source_rows[name] += 1
                if map_id:
                    self.map_source_rows[map_id][name] += 1

        whale_comp, giga_whale, f2p_comp = cu.classify_comp(
            list(comp_tuple[:3]),
            comp.char_cons,
            all_players[comp.player].owned,
        )
        if whale_comp:
            self.whale_count += 1

        if (
            (WHALE_ONLY and not whale_comp)
            or (GIGA_WHALE_ONLY and not giga_whale)
            or (F2P_ONLY and (not f2p_comp or whale_comp))
            or comp.flag_cheat
        ):
            return

        self._record_use(comp, comp_tuple, whale_comp, giga_whale, f2p_comp)

    def _record_use(
        self,
        comp: Composition,
        comp_tuple: tuple[str, ...],
        whale_comp: bool,
        giga_whale: bool,
        f2p_comp: bool,
    ) -> None:
        """Add one use, its bangboo, and its round data to the tally."""
        if comp_tuple not in self.comps:
            self.comps[comp_tuple] = CompUsage(comp)
        usage = self.comps[comp_tuple]
        usage.players.add(comp.player)

        if comp.bangboo:
            usage.boo_freq[comp.bangboo] = usage.boo_freq.get(comp.bangboo, 0) + 1

        if whale_comp:
            usage.whale_count.add(comp.player)
        if (
            whale_comp == (WHALE_ONLY or GIGA_WHALE_ONLY)
            and giga_whale == GIGA_WHALE_ONLY
        ) and (not F2P_ONLY or f2p_comp):
            usage.uses += 1
            usage.round_num_dict[comp.room.stage].append(comp.round_num)
            avg_round_key = (
                str(comp.room.node) if as_mode else str(comp.room.stage)
            )
            avg_round_stage[avg_round_key].append(comp.round_num)
            if as_mode or el_mode:
                avg_round_stage.setdefault("all", []).append(comp.round_num)
            if el_mode:
                map_id = getattr(comp, "map_id", "")
                if map_id:
                    avg_round_stage.setdefault(map_id, []).append(comp.round_num)

    def _sample_entry(
        self,
        stage: str,
        total: int,
        source_counts: dict[str, int],
    ) -> dict[str, int | float]:
        """Build one demographic entry."""
        default_round = DEFAULT_ROUND if (as_mode or el_mode) else 0
        return {
            "total": total,
            "prydwen": source_counts["prydwen"],
            "random": source_counts["random"],
            "interknot": source_counts["interknot"],
            "star_db": source_counts["star_db"],
            "hoyobuddy": source_counts["hoyobuddy"],
            "avg_round": (
                round(mean(avg_round_stage[stage] or [default_round]), 2)
                if stage in avg_round_stage
                else default_round
            ),
        }

    def record_sample_size(self, room: str) -> None:
        """Store the demographic sample size for one stage."""
        if room == "all" or el_mode:
            stage = "all"
        else:
            stage_obj = Stage.from_string(room)
            stage = str(stage_obj.node) if as_mode else str(stage_obj.stage)
        if el_mode:
            total = self.rows
            source_counts = self.source_rows
        else:
            total = len(self.uids)
            source_counts = {
                name: len(source_uids)
                for name, source_uids in self.tracked.items()
            }
        sample_size[stage] = self._sample_entry(stage, total, source_counts)
        if el_mode:
            for map_id, map_total in self.map_rows.items():
                sample_size[map_id] = self._sample_entry(
                    map_id,
                    map_total,
                    self.map_source_rows[map_id],
                )


def tally_comps(
    rooms: list[str],
    sample_room: str | None = None,
) -> CompTally:
    """Scan every composition and return the accumulated usage."""
    tally = CompTally(rooms)
    for comp in all_comps:
        tally.record(comp)
    if sample_room is not None:
        tally.record_sample_size(sample_room)
    if WHALE_ONLY:
        print("Whale percentage: " + str(tally.whale_count / len(tally.uids)))
    return tally


def _comp_round(cur_comp: CompUsage) -> tuple[float, dict[int, int]]:
    """Return a comp's average round and its per-room usage counts."""
    avg_round: list[float] = []
    uses_room: dict[int, int] = {}

    for room_num in range(1, 8):
        cur_round = cur_comp.round_num_dict[room_num]
        if cur_round:
            uses_room[room_num] = len(cur_round)
            if cur_comp.uses >= 10:
                avg_round.append(cu.skew_mean(cur_round))
            else:
                avg_round.append(mean(cur_round))

    rounded_avg_round: float = round(mean(avg_round)) if avg_round else DEFAULT_ROUND
    return rounded_avg_round, uses_room


def rank_usages(
    comps_dict: dict[tuple[str, ...], CompUsage],
    rooms: list[str],
    uids: set[str],
    row_count: int | None = None,
) -> None:
    """Calculate each comp's usage rate, average round, and rank."""
    total = (row_count if row_count is not None else len(uids)) / 100.0
    rates: list[float] = []
    for cur_comp in comps_dict.values():
        if total == 0:
            print(cur_comp.uses)
        cur_comp.app_rate = round(cur_comp.uses / total, 2)
        cur_comp.usage_rate = 0
        cur_comp.own_rate = 0
        rates.append(cur_comp.app_rate)

        cur_comp.round, uses_room = _comp_round(cur_comp)
        if rooms == one_stage:
            cur_comp.is_count_round = all(uses >= 20 for uses in uses_room.values())
        else:
            cur_comp.is_count_round = not (len(rooms) == 1 and cur_comp.uses < 15)
        boo_freq = cur_comp.boo_freq
        if boo_freq:
            cur_comp.bangboo = max(boo_freq, key=lambda k: boo_freq.get(k, 0))

    rates.sort(reverse=True)
    for comp, cur_comp in comps_dict.items():
        comps_dict[comp].app_rank = rates.index(cur_comp.app_rate) + 1


def _record_duos(
    duos_dict: dict[tuple[str, str], cu.RoundApp],
    comp: Composition,
    whale_comp: bool,
    giga_whale: bool,
) -> None:
    """Record every ordered pair in a composition."""
    # Permutate the duos, for example if Ganyu and Xiangling are used,
    # two duos are used, Ganyu/Xiangling and Xiangling/Ganyu
    for duo in permutations(comp.characters, 2):
        if duo not in duos_dict:
            duos_dict[duo] = cu.RoundApp()
        if (
            whale_comp == (WHALE_ONLY or GIGA_WHALE_ONLY)
            and giga_whale == GIGA_WHALE_ONLY
        ):
            duos_dict[duo].app_flat += 1
            duos_dict[duo].round_list[comp.room.stage].append(comp.round_num)


def _finalize_duo_rates(
    duos_dict: dict[tuple[str, str], cu.RoundApp],
    usage: dict[str, cu.CharUsageData],
) -> dict[str, dict[str, cu.RoundApp]]:
    """Calculate each duo's appearance rate and average round."""
    return_duos: dict[str, dict[str, cu.RoundApp]] = {}
    for duo, cur_duo in duos_dict.items():
        first_char_app = usage[duo[0]].app_flat_exclude
        if first_char_app <= 0:
            continue

        if first_char_app >= 10:
            # Calculate the appearance rate of the duo by dividing the appearance count
            # of the duo with the appearance count of the first character
            cur_duo.app = round(cur_duo.app_flat * 100 / first_char_app, 2)

        cur_duo.app_flat = 0
        avg_round: list[float] = []
        for room_num in range(1, 8):
            duo_round = cur_duo.round_list[room_num]
            if duo_round:
                cur_duo.app_flat += len(duo_round)
                if len(duo_round) > 1:
                    avg_round.append(cu.skew_mean(duo_round))
                else:
                    avg_round.append(mean(duo_round))
        cur_duo.round = (
            round(mean(avg_round))
            if (avg_round and cur_duo.app_flat >= 10)
            else DEFAULT_ROUND
        )
        if duo[0] not in return_duos:
            return_duos[duo[0]] = {}
        return_duos[duo[0]][duo[1]] = cur_duo

    return return_duos


def used_duos(
    rooms: list[str],
    usage: dict[str, cu.CharUsageData],
) -> dict[str, dict[str, cu.RoundApp]]:
    """Return dictionary of all the duos used and how many times they were used."""
    duos_dict: dict[tuple[str, str], cu.RoundApp] = {}

    for comp in all_comps:
        if (
            len(comp.characters) < 2
            or str(comp.room) not in rooms
            or not comp.valid_clear
            or comp.flag_cheat
        ):
            continue

        whale_comp, giga_whale, _ = cu.classify_comp(
            comp.characters,
            comp.char_cons,
            all_players[comp.player].owned,
        )
        if (WHALE_ONLY and not whale_comp) or (GIGA_WHALE_ONLY and not giga_whale):
            continue

        _record_duos(duos_dict, comp, whale_comp, giga_whale)

    sorted_duos = dict(
        sorted(duos_dict.items(), key=lambda t: t[1].app_flat, reverse=True),
    )
    return _finalize_duo_rates(sorted_duos, usage)


def char_usages(
    rooms: list[str],
    filename: str = "char_usages",
    info_char: bool = False,
) -> tuple[
    dict[str, cu.CharUsageData],
    dict[str, cu.CharUsageData],
]:
    """Calculate character usage."""
    app = cu.appearances(
        all_players,
        chambers=rooms,
        info_char=info_char,
        compositions=all_comps if el_mode else None,
    )
    chars_dict, boos_dict = cu.usages(app, chambers=rooms)
    char_usages_write(chars_dict, filename)
    if (
        rooms == one_stage
        and not (WHALE_ONLY or F2P_ONLY)
        and not as_mode
        and not el_mode
    ):
        boo_usages_write(boos_dict, "bangboo_" + filename)
    return (chars_dict, boos_dict)


main()
