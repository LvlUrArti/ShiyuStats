"""Compile all ZZZ character data."""

# pyright: reportUnknownVariableType=false, reportMissingTypeStubs=false
from __future__ import annotations

import warnings
from itertools import chain
from statistics import mean, stdev
from typing import TYPE_CHECKING

from comp_rates_config import (
    BOOS_INFO,
    CHARS_INFO,
    CONS_LIMIT,
    DEFAULT_ROUND,
    F2P_ONLY,
    GIGA_WHALE_ONLY,
    WHALE_ONLY,
    one_stage,
    sig_weaps,
)
from scipy.stats import skew, trim_mean

if TYPE_CHECKING:
    from composition import Composition, Stage
    from player_phase import OwnedChars, PlayerPhase

warnings.filterwarnings("ignore", category=RuntimeWarning)
SKEW_LIMIT = 0.8
SKEW_APP_LIMIT = 10
gear_app_threshold = 0


class RoundApp:
    """Class for storing appearance data for each round."""

    def __init__(self) -> None:
        """Initialize RoundApp class."""
        self.app_flat: int = 0
        self.app_flat_all: int = 0
        self.app: float = 0
        self.round_list = {i: list[int]() for i in range(1, 13)}
        self.round: float = 0


class CharApp(RoundApp):
    """Class for storing appearance data for each character."""

    def __init__(self) -> None:
        """Initialize CharApp class."""
        super().__init__()
        self.app_flat_exclude: int = 0
        self.app_exclude: float = 0
        self.owned: int = 0
        self.std_dev_round: float = 0
        self.weap_freq: dict[str, RoundApp] = {}
        self.arti_freq: dict[str, RoundApp] = {}
        self.cons_avg: float = 0
        self.sample: int = 0
        self.sample_app_flat: int = 0
        self.cons_freq = {i: RoundApp() for i in range(7)}


def classify_comp(
    characters: list[str] | tuple[str, ...],
    char_cons: dict[str, int] | None,
    owned: dict[str, OwnedChars],
) -> tuple[bool, bool, bool]:
    """Return whether a comp is whale, giga-whale, and F2P."""
    whale_comp = False
    giga_whale = False
    f2p_comp = True
    for char in characters:
        if (
            CHARS_INFO[char].availability == "Limited S"
            and char_cons
            and char_cons[char] > 0
        ):
            whale_comp = True
            if char_cons[char] > CONS_LIMIT:
                giga_whale = True
        if (
            f2p_comp and char in owned and owned[char].weapon in sig_weaps
        ) or whale_comp:
            f2p_comp = False
    return whale_comp, giga_whale, f2p_comp


def appearances(
    users: dict[str, PlayerPhase],
    chambers: list[str],
    info_char: bool = False,
) -> tuple[dict[str, CharApp], dict[str, CharApp]]:
    """Calculate appearance data for each character."""
    tally = AppearanceTally(chambers, info_char)
    for user in users.values():
        for chamber, cur_user in user.chambers.items():
            if str(chamber) in chambers and cur_user.valid_clear:
                tally.record_chamber(user, cur_user, chamber)
    tally.finalize()
    return (tally.app, tally.app_boos)


class AppearanceTally:
    """Accumulate appearance data for characters and bangboos."""

    def __init__(self, chambers: list[str], info_char: bool) -> None:
        """Create the empty containers and remember the report scope."""
        self.one_stage_mode = chambers == one_stage
        self.info_char = info_char
        self.app = {character: CharApp() for character in CHARS_INFO}
        self.user_chars = {character: set[str]() for character in CHARS_INFO}
        self.app_boos = {boo: CharApp() for boo in BOOS_INFO}
        self.user_boos = {boo: set[str]() for boo in BOOS_INFO}
        self.uids = set[str]()

    def record_chamber(  # noqa: C901
        self,
        user: PlayerPhase,
        comp: Composition,
        chamber: Stage,
    ) -> None:
        """Record every character and bangboo in one valid chamber clear."""
        if comp.flag_cheat:
            return
        self.uids.add(user.player)

        whale_comp, giga_whale, f2p_comp = classify_comp(
            comp.characters,
            comp.char_cons,
            user.owned,
        )
        # >E2 clears should still be included to calculate
        # characters' average score for all eidolons
        if (
            (WHALE_ONLY and (giga_whale or not whale_comp))
            or (GIGA_WHALE_ONLY and not giga_whale)
            or (F2P_ONLY and (not f2p_comp or whale_comp))
        ):
            return
        track_rounds = (
            whale_comp == (WHALE_ONLY or GIGA_WHALE_ONLY)
            and giga_whale == GIGA_WHALE_ONLY
            and (not F2P_ONLY or f2p_comp)
        )

        for char in comp.characters:
            app_char = self.app[char]
            user_round = comp.round_num
            app_char.app_flat_all += 1
            if comp.char_cons and self.one_stage_mode:
                char_con = comp.char_cons[char]
                app_char.cons_freq[char_con].app_flat += 1
                app_char.cons_freq[char_con].round_list[chamber.stage].append(
                    user_round,
                )
                app_char.cons_avg += char_con

            if self.one_stage_mode:
                self.user_chars[char].add(user.player)
            app_char.app_flat += 1

            if track_rounds:
                app_char.app_flat_exclude += 1
                if CHARS_INFO[char].availability == "Limited S":
                    app_char.cons_freq[0].round_list[chamber.stage].append(user_round)
                app_char.round_list[chamber.stage].append(user_round)

            if not self.one_stage_mode or char not in user.owned:
                continue

            app_char.owned += 1
            _record_gear(
                app_char,
                user.owned[char],
                chamber.stage,
                user_round,
                whale_comp,
            )

        boo = comp.bangboo
        if not boo:
            return
        if self.one_stage_mode:
            self.user_boos[boo].add(user.player)
        self.app_boos[boo].app_flat += 1
        if track_rounds:
            self.app_boos[boo].round_list[chamber.stage].append(comp.round_num)

    def finalize(self) -> None:
        """Derive appearance rates and average rounds for every entity."""
        total = len(self.uids) / 100.0
        sample_stage = int(one_stage[0].split("-")[0]) if self.one_stage_mode else 0
        for char, char_item in chain(self.app.items(), self.app_boos.items()):
            sample = len(
                self.user_chars[char]
                if char in self.user_chars
                else self.user_boos[char],
            )
            char_item.sample = sample

            if total > 0:
                char_item.app = round(char_item.app_flat / total, 2)
                char_item.app_exclude = round(char_item.app_flat_exclude / total, 2)

            char_item.round = DEFAULT_ROUND
            if char_item.app_flat >= 20:
                avg_round, std_dev, uses_room = _round_stats(char_item.round_list)
                if uses_room:
                    if self.one_stage_mode:
                        char_item.sample_app_flat = uses_room[sample_stage]
                    if all(uses >= 10 for uses in uses_room.values()):
                        char_item.round = round(mean(avg_round))
                        char_item.std_dev_round = round(mean(std_dev))

            if not self.one_stage_mode:
                continue
            _finalize_cons(char_item)
            _finalize_weapon_freq(char_item, self.info_char)
            _finalize_artifact_freq(char_item, self.info_char)


def _record_gear(
    app_char: CharApp,
    owned: OwnedChars,
    chamber: int,
    user_round: int,
    whale_comp: bool,
) -> None:
    """Record a character's weapon and artifact usage."""
    weapon = owned.weapon
    if weapon != "":
        if weapon not in app_char.weap_freq:
            app_char.weap_freq[weapon] = RoundApp()
        app_char.weap_freq[weapon].app_flat += 1
        if not whale_comp:
            app_char.weap_freq[weapon].round_list[chamber].append(user_round)

    artifact = owned.artifacts
    if artifact != "":
        if artifact not in app_char.arti_freq:
            app_char.arti_freq[artifact] = RoundApp()
        app_char.arti_freq[artifact].app_flat += 1
        if not whale_comp:
            app_char.arti_freq[artifact].round_list[chamber].append(user_round)


def skew_mean(values: list[int]) -> float:
    """Return the mean of a sample, trimming outliers when it is skewed."""
    skewness = skew(values, axis=0, bias=True)
    if abs(skewness) > SKEW_LIMIT:
        return trim_mean(values, 0.25)
    return mean(values)


def _freq_round(freq: RoundApp) -> float:
    """Return the average round of a weapon, artifact, or cons frequency."""
    avg_round: list[float] = []
    for room_num in range(1, 8):
        round_list = freq.round_list[room_num]
        if round_list:
            if freq.app_flat > SKEW_APP_LIMIT:
                avg_round.append(skew_mean(round_list))
            else:
                avg_round.append(mean(round_list))
    return round(mean(avg_round)) if avg_round else DEFAULT_ROUND


def _round_stats(
    round_lists: dict[int, list[int]],
) -> tuple[list[float], list[float], dict[int, int]]:
    """Return the per-room averages, standard deviations, and room usage counts."""
    avg_round: list[float] = []
    std_dev_round: list[float] = []
    uses_room: dict[int, int] = {}
    for room_num in range(1, 8):
        round_list = round_lists[room_num]
        if round_list:
            uses_room[room_num] = len(round_list)
            if len(round_list) > 1:
                std_dev_round.append(stdev(round_list))
                avg_round.append(skew_mean(round_list))
            else:
                std_dev_round.append(0)
                avg_round.append(mean(round_list))
    return avg_round, std_dev_round, uses_room


def _finalize_cons(char_item: CharApp) -> None:
    """Calculate constellation appearance rates and average rounds."""
    if char_item.app_flat_all > 0:
        char_item.cons_avg = round(char_item.cons_avg / char_item.app_flat_all, 2)
    for cons_freq in char_item.cons_freq.values():
        if cons_freq.app_flat > 0:
            cons_freq.app = round(
                cons_freq.app_flat / char_item.app_flat_all * 100,
                2,
            )
            cons_freq.round = _freq_round(cons_freq)
        else:
            cons_freq.app = 0.00
            cons_freq.round = DEFAULT_ROUND


def _finalize_weapon_freq(char_item: CharApp, info_char: bool) -> None:
    """Calculate weapon appearance rates and average rounds."""
    owned = char_item.owned / 100.0
    sorted_weapons = sorted(
        char_item.weap_freq.items(),
        key=lambda t: t[1].app_flat,
        reverse=True,
    )
    char_item.weap_freq = dict(sorted_weapons)
    for weap_freq in char_item.weap_freq.values():
        # If a gear appears >15 times, include it
        # Because there might be 1* gears
        # If it's for character infographic, include all gears
        if (
            weap_freq.app_flat > gear_app_threshold
            or info_char
            or (weap_freq.app_flat / owned) > 20
        ):
            weap_freq.app = round(weap_freq.app_flat / owned, 2)
            weap_freq.round = _freq_round(weap_freq)
        else:
            weap_freq.app = 0
            weap_freq.round = DEFAULT_ROUND


def _finalize_artifact_freq(char_item: CharApp, info_char: bool) -> None:
    """Calculate artifact appearance rates and average rounds."""
    owned = char_item.owned / 100.0
    # Remove flex artifacts
    if "Flex" in char_item.arti_freq:
        del char_item.arti_freq["Flex"]
    sorted_arti = sorted(
        char_item.arti_freq.items(),
        key=lambda t: t[1].app_flat,
        reverse=True,
    )
    char_item.arti_freq = dict(sorted_arti)
    for arti_freq in char_item.arti_freq.values():
        # If a gear appears >15 times, include it
        # Because there might be 1* gears
        # If it's for character infographic, include all gears
        if arti_freq.app_flat > gear_app_threshold or info_char:
            arti_freq.app = round(arti_freq.app_flat / owned, 2)
            arti_freq.round = _freq_round(arti_freq)
        else:
            arti_freq.app = 0
            arti_freq.round = DEFAULT_ROUND


class CharUsageData(CharApp):
    """Class for storing usage data for each character."""

    def __init__(self, char_app: CharApp, char: str) -> None:
        """Initialize CharUsageData class."""
        if "solo-" in char:
            char = char.replace("solo-", "")
        if "supp-" in char:
            char = char.replace("supp-", "")
        super().__init__()
        self.__dict__.update(char_app.__dict__)
        self.usage = 0
        self.diff: str | int = "-"
        self.diff_rounds = "-"
        self.role = str(CHARS_INFO[char].role if char in CHARS_INFO else "")
        self.rarity = str(
            CHARS_INFO[char].availability
            if char in CHARS_INFO
            else BOOS_INFO[char].availability,
        )
        self.weapons: dict[str, RoundApp] = {}
        self.weapons_round: dict[str, RoundApp] = {}
        self.artifacts: dict[str, RoundApp] = {}
        self.artifacts_round: dict[str, RoundApp] = {}
        self.cons_usage = {i: dict[str, str]() for i in range(7)}
        self.rank: int


def usages(
    app: tuple[dict[str, CharApp], dict[str, CharApp]],
    chambers: list[str],
) -> tuple[dict[str, CharUsageData], dict[str, CharUsageData]]:
    """Calculate usage data for each character."""
    uses: dict[str, CharUsageData] = {}
    uses_boos: dict[str, CharUsageData] = {}
    rates: list[float] = []
    rates_boos: list[float] = []

    app_chars, app_boos = app

    for boo, app_boo in app_boos.items():
        uses_boos[boo] = CharUsageData(app_boo, boo)
        rates_boos.append(uses_boos[boo].app)

    rates_boos.sort(reverse=True)
    for uses_boo in uses_boos.values():
        uses_boo.rank = rates_boos.index(uses_boo.app) + 1

    for char, app_char in app_chars.items():
        char_use = CharUsageData(app_char, char)
        uses[char] = char_use
        rates.append(char_use.app)

        for i in range(7):
            char_use.cons_usage[i] = {"app": "-", "own": "-", "usage": "-"}

        if chambers == one_stage:
            char_use.weapons = dict(app_char.weap_freq)
            char_use.artifacts = dict(app_char.arti_freq)
            for i in range(7):
                char_use.cons_usage[i]["app"] = str(app_char.cons_freq[i].app)
                char_use.cons_usage[i]["round"] = str(app_char.cons_freq[i].round)

    rates.sort(reverse=True)
    for char, char_use in uses.items():
        uses[char].rank = rates.index(char_use.app) + 1

    return uses, uses_boos
