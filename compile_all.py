"""Main pipeline script."""

from argparse import ArgumentParser
from os import getcwd, mkdir, path
from subprocess import CalledProcessError, Popen, run
from sys import executable as exe
from sys import exit as sys_exit

from send2trash import send2trash

from scripts.utils.csv_data import csv_has_data
from scripts.utils.notif import send_notification

parser = ArgumentParser(description="Run the full compilation pipeline.")
parser.add_argument(
    "-o",
    "--old",
    action="store_true",
    help="Skip compiling new data",
)
parser.add_argument(
    "-s",
    "--skip",
    action="store_true",
    help="Skip uploading results",
)
args = parser.parse_args()

# Define absolute directory tracks relative to where this script is launched
BASE_DIR = getcwd()
SCRIPTS_DIR = path.join(BASE_DIR, "scripts")
HF_DATA_DIR = path.join(SCRIPTS_DIR, "hf_data")
ENKA_DIR = path.join(BASE_DIR, "enka.network")
COMPILE_RESULT_DIR = path.join(SCRIPTS_DIR, "compile_result")
WEB_RESULTS_DIR = path.join(BASE_DIR, "results", "web_results")
DEFAULT_VERSION = "3.4.3"


def get_version(add_args: list[str]) -> str:
    """Return the version passed in extra arguments or the default version."""
    for index, arg in enumerate(add_args):
        if arg in {"-v", "--version"} and index + 1 < len(add_args):
            return add_args[index + 1]
    return DEFAULT_VERSION


def has_el_data(version: str) -> bool:
    """Return True if the EL raw CSV for the version contains data rows."""
    csv_path = path.join(BASE_DIR, "data", "raw_csvs_real", f"{version}_el.csv")
    return csv_has_data(csv_path)


def run_sequential(cmd: list[str], cwd: str) -> None:
    """Run a single command and blocks until finished."""
    run(cmd, cwd=cwd, check=True)


def run_parallel(cmds: list[list[str]], cwd: str) -> None:
    """Launch a group of commands simultaneously, waits for all to finish.

    Stops the pipeline immediately if any command fails.
    """
    processes: list[tuple[list[str], Popen[bytes]]] = []
    # Launch all commands concurrently
    for cmd in cmds:
        p = Popen(cmd, cwd=cwd)
        processes.append((cmd, p))

    # Wait for all processes to complete and check for errors
    failed_commands: list[str] = []
    for cmd, p in processes:
        exit_code = p.wait()
        if exit_code != 0:
            failed_commands.append(
                f"'{' '.join(cmd)}' failed with exit code {exit_code}",
            )

    if failed_commands:
        print("\n🛑 Pipeline halted due to parallel execution errors:")
        for error in failed_commands:
            print(error)
        sys_exit(1)


def main(add_args: list[str] | None = None) -> None:
    """Entrypoint of pipeline.

    add_args: Additional arguments to pass.
    """
    if add_args is None:
        add_args = []

    compile_el = has_el_data(get_version(add_args))
    if not compile_el:
        print("\nNo EL data found. Skipping EL compilation.")

    if not args.old:
        run_sequential([exe, "combine_raw_chars.py", *add_args], cwd=SCRIPTS_DIR)
        run_sequential([exe, "hash.py", *add_args], cwd=SCRIPTS_DIR)
        run_sequential([exe, "up_data.py", "-y", *add_args], cwd=HF_DATA_DIR)
        run_sequential([exe, "up_data.py", "-n", *add_args], cwd=HF_DATA_DIR)
        run_sequential([exe, "generate_config.py", *add_args], cwd=HF_DATA_DIR)

    pickle_cmds = [
        [exe, "csv_to_pickle.py", "-m", "sd", *add_args],
        [exe, "csv_to_pickle.py", "-m", "da", *add_args],
        [exe, "csv_to_pickle.py", "-m", "as", *add_args],
    ]
    if compile_el:
        pickle_cmds.append([exe, "csv_to_pickle.py", "-m", "el", *add_args])
    run_parallel(pickle_cmds, cwd=SCRIPTS_DIR)

    # --- Compile Section ---
    print("\nCompile")
    run_parallel(
        [
            [exe, "comp_rates.py", "-w", "-m", "sd", *add_args],
            [exe, "comp_rates.py", "-gw", "-m", "sd", *add_args],
            [exe, "comp_rates.py", "-f", "-m", "sd", *add_args],
            [exe, "comp_rates.py", "-a", "-m", "sd", *add_args],
        ],
        cwd=SCRIPTS_DIR,
    )

    run_parallel(
        [
            [exe, "comp_rates.py", "-w", "-m", "da", *add_args],
            [exe, "comp_rates.py", "-gw", "-m", "da", *add_args],
            [exe, "comp_rates.py", "-f", "-m", "da", *add_args],
            [exe, "comp_rates.py", "-a", "-m", "da", *add_args],
        ],
        cwd=SCRIPTS_DIR,
    )

    run_parallel([[exe, "comp_rates.py", "-a", "-m", "as", *add_args]], cwd=SCRIPTS_DIR)

    if compile_el:
        run_parallel(
            [
                [exe, "comp_rates.py", "-w", "-m", "el", *add_args],
                [exe, "comp_rates.py", "-gw", "-m", "el", *add_args],
                [exe, "comp_rates.py", "-f", "-m", "el", *add_args],
                [exe, "comp_rates.py", "-a", "-m", "el", *add_args],
            ],
            cwd=SCRIPTS_DIR,
        )

    # --- Stats Section ---
    print("\nStats")
    run_parallel(
        [
            [exe, "stats.py", "-m", "sd", *add_args],
            [exe, "stats.py", "-m", "da", *add_args],
        ],
        cwd=ENKA_DIR,
    )

    # --- Compile Results Section ---
    print("\nProcessing Compile Results")
    compile_result_cmds = [
        [exe, "combine_char.py", *add_args],
        [exe, "histograph.py", *add_args],
        [exe, "combine_comp.py", "-m", "sd", *add_args],
        [exe, "combine_comp.py", "-m", "da", *add_args],
        [exe, "combine_comp.py", "-m", "as", *add_args],
        [exe, "combine_duo.py", "-m", "sd", *add_args],
        [exe, "combine_duo.py", "-m", "da", *add_args],
        [exe, "combine_duo.py", "-m", "as", *add_args],
    ]
    if compile_el:
        compile_result_cmds.extend(
            [
                [exe, "combine_comp.py", "-m", "el", *add_args],
                [exe, "combine_duo.py", "-m", "el", *add_args],
            ],
        )
    run_parallel(compile_result_cmds, cwd=COMPILE_RESULT_DIR)

    # --- Optional Web Results Deployment ---
    if path.isdir(WEB_RESULTS_DIR):
        send2trash(WEB_RESULTS_DIR)
        mkdir(WEB_RESULTS_DIR)

        copy_cmds = [
            [exe, "copyfiles.py", "-m", "sd", *add_args],
            [exe, "copyfiles.py", "-m", "da", *add_args],
            [exe, "copyfiles.py", "-m", "as", *add_args],
        ]
        if compile_el:
            copy_cmds.append([exe, "copyfiles.py", "-m", "el", *add_args])
        run_parallel(copy_cmds, cwd=COMPILE_RESULT_DIR)
        run_sequential([exe, "copy_common.py", *add_args], cwd=COMPILE_RESULT_DIR)

        if not args.skip:
            run_sequential([exe, "up_results.py", *add_args], cwd=HF_DATA_DIR)
    else:
        print("\nWeb results directory not found. Skipping copy and upload.")


if __name__ == "__main__":
    versions_to_process: list[str] = []

    try:
        if len(versions_to_process) == 0:
            print("\nNo versions specified. Processing default version")
            main()
        else:
            for ver in versions_to_process:
                print(f"\nProcessing {ver}")
                main(["-v", ver])

        print("\n🎉 Full pipeline executed successfully!")
        send_notification(
            "🎉 Pipeline Complete",
            "All compilation and stats tasks have finished successfully.",
        )
    except CalledProcessError as e:
        print(f"\n🛑 Pipeline halted. Sequential command failed: {e.cmd}")
        send_notification(
            "❌ Pipeline Stopped",
            f"Sequential process failed: {e.cmd[1]}",
        )
        sys_exit(1)
