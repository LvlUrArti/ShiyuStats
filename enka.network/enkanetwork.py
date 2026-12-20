"""Collects character data from Enka Network."""

# pyright: reportMissingTypeStubs=false

import _thread
import asyncio
import json
import sys
import traceback
from datetime import datetime
from os import stat as os_stat
from pickle import dump as p_dump
from pickle import load as p_load
from typing import TYPE_CHECKING

import enka
from enka.zzz import AgentSkill, AgentStatType, Element, SkillType
from enka_config import (
    char_filename,
    csv,
    desired_stats_dict,
    desired_stats_keys,
    filename,
    load_uids,
    output_keys,
    skill_dict,
    start_index,
    substat_dict,
    uids,
)

sys.path.append("../scripts/")
from comp_rates_config import offline_collect, save_to_file
from utils.notif import send_notification

if TYPE_CHECKING:
    from enka.zzz import ShowcaseResponse

print(f"\x1b[1K\r{len(uids)}")


class CustomEncoder(json.JSONEncoder):
    """Custom JSON encoder."""

    def default(self, o: datetime | object) -> str | dict[str, str]:
        """Encode custom JSON."""
        if isinstance(o, datetime):
            return o.isoformat()
        if hasattr(o, "__dict__"):
            return o.__dict__
        return super().default(o)


def remove_nbsp(lines: list[str | int | float | None]) -> list[str]:
    """Remove non-breaking spaces."""
    return [str(line).replace("\xa0", " ") for line in lines]


def jprint(obj: dict[str, str]) -> None:
    """Create a formatted string of the Python JSON object."""
    # create a formatted string of the Python JSON object
    text = json.dumps(obj, sort_keys=True, indent=4)
    print(text)


def input_thread(input_list: list[bool]) -> None:
    """Input thread."""
    input()
    input_list.append(True)


def empty_file(path: str) -> bool:
    """Check if file is empty."""
    return os_stat(path).st_size == 0


async def main() -> None:
    """Compile character builds."""
    async with enka.ZZZClient(enka.zzz.Language.ENGLISH) as client:
        await client.start()
        is_update = input("Update assets? (y/n) ")
        if is_update == "y":
            await client.update_assets()

        with open(filename, "a", encoding="UTF8", newline="") as f:
            writer = csv.writer(f)
            if empty_file(filename):
                writer.writerow(output_keys)

        header = [
            "uid",
            "name",
            "level",
            "cons",
            "weapon",
            "refinement",
            "element",
            "artifacts",
            "potential",
        ]

        with open(char_filename, "a", encoding="UTF8", newline="") as f:
            writer_chars = csv.writer(f)
            if empty_file(char_filename):
                writer_chars.writerow(header)

        input_list: list[bool] = []
        _thread.start_new_thread(input_thread, (input_list,))
        all_uids = list(uids)
        attempted: set[int] = set(all_uids[:start_index])
        uid_iter = -1 + start_index
        while not input_list:
            uid_iter += 1
            if uid_iter >= len(all_uids):
                print("\nWaiting 30 seconds before checking for new UIDs...")
                await asyncio.sleep(30)
                fresh_uids = load_uids()
                new_uids = [
                    fresh_uid for fresh_uid in fresh_uids if fresh_uid not in attempted
                ]
                if not new_uids:
                    break
                print(f"\nDetected {len(new_uids)} new UID(s), continuing...")
                all_uids.extend(new_uids)
            uid = all_uids[uid_iter]
            attempted.add(uid)

            i: int = -1
            while i < 5:
                i += 1
                if i == 5:
                    print("error")
                try:
                    print(
                        f"\x1b[1K\r{uid_iter + 1} / {len(all_uids)} : {uid}, {i}",
                        end=" ",
                    )
                    if offline_collect:
                        with open("data.pkl", "rb") as f:
                            data = p_load(f)
                    else:
                        data: ShowcaseResponse = await client.fetch_showcase(uid)
                        if save_to_file:
                            with open("data.pkl", "wb") as f:
                                p_dump(data, f)
                            with open("data.json", "w") as f:
                                f.write(
                                    json.dumps(
                                        data.__dict__,
                                        cls=CustomEncoder,
                                        indent=2,
                                    ),
                                )

                    for character in data.agents:
                        element_name = character.elements[-1]
                        dmg_bonus: AgentStatType = AgentStatType.PHYSICAL_DMG_BONUS
                        match element_name:
                            case Element.WIND:
                                dmg_bonus = AgentStatType.WIND_DMG_BONUS
                            case Element.PHYSICAL:
                                dmg_bonus = AgentStatType.PHYSICAL_DMG_BONUS
                            case Element.FIRE | Element.GENESIS_FLARE:
                                dmg_bonus = AgentStatType.FIRE_DMG_BONUS
                            case Element.ICE | Element.FIRE_FROST:
                                dmg_bonus = AgentStatType.ICE_DMG_BONUS
                            case Element.ELECTRIC:
                                dmg_bonus = AgentStatType.ELECTRIC_DMG_BONUS
                            case Element.ETHER | Element.AURIC_ETHER:
                                dmg_bonus = AgentStatType.ETHER_DMG_BONUS
                            case Element.LUMIFLUX | _:
                                dmg_bonus = AgentStatType.ETHER_DMG_BONUS

                        if element_name == "Elec":
                            element_name = "Electric"
                        if element_name == "Physics":
                            element_name = "Physical"
                        line: list[str | int | float | None] = []
                        line_chars: list[str | int | float | None] = []
                        w_engine = character.w_engine
                        line.extend(
                            [
                                uid,
                                data.player.level,
                                character.name,
                                character.level,
                                element_name,
                                w_engine.name if w_engine else "",
                                w_engine.level if w_engine else "",
                            ],
                        )
                        line_chars.extend(
                            [
                                uid,
                                character.name,
                                character.level,
                                character.mindscape,
                                w_engine.name if w_engine else "",
                                w_engine.phase if w_engine else "",
                                element_name,
                            ],
                        )

                        def find_skill(
                            skill_type: SkillType,
                            skills: list[AgentSkill],
                        ) -> int:
                            return next(
                                skill.level
                                for skill in skills
                                if skill.type == skill_type
                            )

                        skill_array = [
                            find_skill(skill_type, character.skills)
                            for skill_type in skill_dict
                        ]
                        line.extend(skill_array)

                        desired_stats: dict[str, float] = dict.fromkeys(
                            desired_stats_keys,
                            0,
                        )

                        for stat in character.stats.values():
                            if stat.type in desired_stats_dict and (
                                "Bonus" not in stat.name or dmg_bonus == stat.type
                            ):
                                desired_stats[desired_stats_dict[stat.type]] = (
                                    stat.value / 100
                                    if "%" in stat.format
                                    else stat.value
                                )

                        line.extend(round(stat, 3) for stat in desired_stats.values())

                        mainstats = {
                            4: "",
                            5: "",
                            6: "",
                        }
                        substats: dict[str, float] = dict.fromkeys(
                            substat_dict.values(),
                            0,
                        )

                        artifacts: dict[str, int] = {}
                        for relic in character.discs:
                            relic_name = relic.set_name
                            if relic.slot in mainstats:
                                mainstats[relic.slot] = relic.main_stat.name
                            if relic_name not in artifacts:
                                artifacts[relic_name] = 1
                            else:
                                artifacts[relic_name] += 1
                            for stat in relic.sub_stats:
                                if stat.type in substat_dict:
                                    substats[substat_dict[stat.type]] += (
                                        stat.value / 100
                                        if "%" in stat.format
                                        else stat.value
                                    )

                        line.extend(
                            round(substats[stat_key], 3)
                            for stat_key in list(substats.keys())
                        )

                        line.extend(
                            mainstats[stat_key] for stat_key in list(mainstats.keys())
                        )

                        char_set: str | None = None
                        len_artifacts = 0
                        for arti_set, arti_set_value in artifacts.items():
                            if arti_set_value >= 2:
                                char_set_name = arti_set
                                len_artifacts += 2
                                if arti_set_value >= 4:
                                    len_artifacts += 2
                                    char_set_name = "4p " + char_set_name
                                if char_set is not None:
                                    if char_set_name < char_set:
                                        char_set = char_set_name + ", " + char_set
                                    else:
                                        char_set += ", " + char_set_name
                                else:
                                    char_set = char_set_name
                        if len_artifacts < 6:
                            if char_set is not None:
                                char_set += ", Flex"
                            else:
                                char_set = "Flex"

                        line.append(char_set)
                        line_chars.append(char_set)
                        line_chars.append(character.potential)

                        with open(filename, "a", encoding="UTF8", newline="") as f:
                            writer = csv.writer(f)
                            writer.writerow(remove_nbsp(line))
                        with open(char_filename, "a", encoding="UTF8", newline="") as f:
                            writer_chars = csv.writer(f)
                            writer_chars.writerow(remove_nbsp(line_chars))
                    break

                except enka.errors.PlayerDoesNotExistError:
                    print("Player does not exist.")
                    break

                except (
                    enka.errors.APIRequestTimeoutError,
                    enka.errors.EnkaAPIError,
                ):
                    print("timeout")
                    await asyncio.sleep(10)

                except asyncio.exceptions.TimeoutError:
                    print("timeout")
                    await asyncio.sleep(10)

                except AttributeError:
                    print(f"{uid}: {traceback.format_exc()}")
                    await asyncio.sleep(1)

                except Exception as e:
                    if str(e) == "[429] Too Many Requests":
                        print("[429] Too Many Requests")
                        await asyncio.sleep(3)
                    elif "Cannot connect" in str(e):
                        print("Cannot connect")
                        i = 0
                        await asyncio.sleep(1)
                    elif str(e) == "User not found.":
                        print("User not found.")
                        break
                    else:
                        print(f"{uid}: {traceback.format_exc()}")
                        break

        print("\nFinished")
        send_notification("Data Collect Done", "Data Collect Done")
        await client.close()


if __name__ == "__main__":
    asyncio.run(main())
