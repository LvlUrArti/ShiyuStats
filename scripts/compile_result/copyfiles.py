"""Copy files to web directory."""

import shutil
from os import mkdir
from pathlib import Path
from sys import path as sys_path

sys_path.append("../")
from comp_rates_config import (
    BASE_RESULT_PATH,
    BOOS_RESULT_PATH,
    COMP_RESULT_PATH,
    DUOS_RESULT_PATH,
    as_mode,
    el_mode,
    mode_sfx,
)
from utils.copy_json_files import copy_json_files

mode_sfx = mode_sfx.replace("_", "")

mkdir("../../results/web_results/" + mode_sfx)

demographic_path = Path(f"../../{BASE_RESULT_PATH}/demographic.json")

if el_mode:
    char_dir = Path(f"../../results/web_results/{mode_sfx}/chars")
    comp_dir = Path(f"../../results/web_results/{mode_sfx}/comps")
    char_dir.mkdir(parents=True, exist_ok=True)
    comp_dir.mkdir(parents=True, exist_ok=True)

    if demographic_path.exists():
        shutil.copyfile(demographic_path, char_dir / "demographic.json")
    shutil.copyfile(
        f"../../{DUOS_RESULT_PATH}/duo_usages.json",
        char_dir / "duo_usages.json",
    )
    shutil.copyfile(
        f"../../{COMP_RESULT_PATH}/top_combined.json",
        comp_dir / "top_combined.json",
    )
else:
    source_dirs = {
        "": "/chars",
        "/duos": "/chars",
        "/comps": "/comps",
    }

    for source, target in source_dirs.items():
        source_dir = Path(f"../../{BASE_RESULT_PATH}{source}")
        target_dir = Path(f"../../results/web_results/{mode_sfx}{target}")
        copy_json_files(source_dir, target_dir)

    if demographic_path.exists():
        shutil.copyfile(
            demographic_path,
            f"../../results/web_results/{mode_sfx}/chars/demographic.json",
        )

    if not as_mode:
        shutil.copyfile(
            f"../../{BOOS_RESULT_PATH}/bangboo_all.json",
            f"../../results/web_results/{mode_sfx}/chars/bangboo_all.json",
        )
