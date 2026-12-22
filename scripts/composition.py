"""An object that stores information about a particular composition."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, NamedTuple

from comp_rates_config import (
    CHARS_INFO,
    as_mode,
    da_mode,
    el_mode,
    score_mode,
    star_num_threshold,
)

if TYPE_CHECKING:
    from comp_rates_config import RoleLit

# Set class constants in initialization


class Stage(NamedTuple):
    """A stage in a phase."""

    stage: int
    node: int

    def __str__(self) -> str:
        """Stage string representation."""
        return f"{self.stage}-{self.node}"

    @classmethod
    def from_string(cls, stage_str: str) -> Stage:
        """Stage constructor."""
        room, node = stage_str.split("-")
        return cls(int(room), int(node))


@dataclass
class Composition:
    """An object that stores information about a particular composition."""

    player: str  # UID as string
    comp_chars: list[str]
    round_num: int
    star_num: int
    room: Stage
    bangboo: str
    comp_chars_cons: list[int]
    map_id: str = ""

    def __post_init__(self) -> None:
        """Composition constructor."""
        self.char_structs(self.comp_chars, self.comp_chars_cons)

    def char_structs(self, comp_chars: list[str], comp_chars_cons: list[int]) -> None:
        """Character structure creator."""
        self.char_presence: dict[str, bool] = {}
        self.char_cons: dict[str, int] = {}
        self.dps: list[str] = []
        self.subdps: list[str] = []
        self.stun: list[str] = []
        self.support: list[str] = []
        self._set_cons(comp_chars, comp_chars_cons)
        comp_chars.sort()
        len_role = self._classify_chars(comp_chars)
        self._apply_promotions()
        self.characters = self.dps + self.subdps + self.stun + self.support
        self.flag_cheat = False if el_mode else self.detect_cheat(len_role)
        self.valid_clear = (
            True
            if as_mode or el_mode
            else (
                (self.star_num >= star_num_threshold)
                or (da_mode and self.room.stage == 2 and self.star_num >= 1)
            )
        )

        self.comp_name = "-"
        if self.dps or self.subdps or self.stun:
            self.comp_name = self.characters[0] + self._comp_archetype()
        else:
            self.comp_name = "Full Support"

    def _set_cons(self, comp_chars: list[str], comp_chars_cons: list[int]) -> None:
        """Map each character to its constellation level."""
        if not comp_chars_cons:
            return
        for char_iter, character in enumerate(comp_chars):
            self.char_cons[character] = int(comp_chars_cons[char_iter])

    def _classify_chars(self, comp_chars: list[str]) -> dict[RoleLit, int]:
        """Populate role buckets and return specialty counts."""
        fives: list[str] = []
        len_role: dict[RoleLit, int] = {
            "Attack": 0,
            "Stun": 0,
            "Anomaly": 0,
            "Support": 0,
            "Defense": 0,
            "Rupture": 0,
            "Armorer": 0,
        }

        for character in comp_chars:
            char_data = CHARS_INFO[character]
            self.char_presence[character] = True
            if char_data.availability in {"Limited S", "Standard S"}:
                fives.append(character)

            if char_data.role == "dps":
                self.dps.append(character)
            elif char_data.role == "subdps":
                self.subdps.append(character)
            elif char_data.specialty == "Stun":
                self.stun.append(character)
            elif char_data.specialty == "Support":
                self.support.insert(0, character)
            elif char_data.specialty == "Defense":
                self.support.append(character)

            len_role[char_data.specialty] += 1
        self.fivecount = len(fives)
        return len_role

    def _apply_promotions(self) -> None:
        """Apply special-case character promotions."""
        if "Remielle" in self.dps:
            self.dps.remove("Remielle")
            self.dps.insert(0, "Remielle")

        if not self.dps and not self.subdps and "Soukaku" in self.support:
            self.support.remove("Soukaku")
            self.dps.append("Soukaku")

    def _comp_archetype(self) -> str:
        """Return the archetype suffix for the composition name."""
        carries = len(self.dps) + len(self.subdps)
        if carries > 2:
            return " Triple Carry"
        if carries > 1:
            return " Dual Carry"
        if len(self.support) > 1:
            return " Dual Support"
        if self.stun:
            return " Stun"
        return ""

    def detect_cheat(
        self,
        len_role: dict[RoleLit, int],
    ) -> bool:
        """Return a bool whether this comp is a cheat."""
        da_weak: list[bool] = []

        sd_weak: list[bool] = []

        cheat_conditions: list[bool] = [
            len_role["Anomaly"] > 0 and len_role["Attack"] + len_role["Rupture"] > 0,
            len(self.characters) < 3,
            any(sd_weak) and not da_mode,
            any(da_weak) and da_mode,
        ]

        high_score = self.round_num >= (50000 if da_mode else 45000)
        max_score = self.round_num >= (55000 if da_mode else 49000)

        if not da_mode and not score_mode:
            high_score = self.round_num <= 15
            max_score = self.round_num <= 10

        return (any(cheat_conditions) and high_score) or max_score

    def contains_chars(self, chars: list[str]) -> bool:
        """Return a bool whether this comp contains all the chars in included list."""
        return all(self.char_presence[char] for char in chars)
