"""Inspect MCPorter #554 offline, or compare a local executable with either recording."""
from __future__ import annotations

import argparse
import json
import shlex
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from arl.clients import ClientInstall
from arl.compare import strict_equal
from arl.runner import execute, run_case
from arl.scenarios import Case, Scenario, load_scenarios

ROOT = Path(__file__).resolve().parents[1]
DATA = json.loads(Path(__file__).with_name("mcporter-554.json").read_text(encoding="utf-8"))


def show_recording():
    print("Saved observations only (no client run)")
    for row in DATA["calls"]:
        if not strict_equal(row["before"], row["after"]):
            print(f"{shlex.join(row['argv'])}   {json.dumps(row['before'])} -> {json.dumps(row['after'])}")


def check_call(row, side, result):
    calls = [msg["params"] for msg in result.messages if msg.get("method") == "tools/call"]
    if (result.exit_code != row["exit_" + side] or len(calls) != 1
            or calls[0].get("name") != DATA["tool"]
            or not strict_equal(calls[0].get("arguments"), row[side])):
        raise ValueError(f"{shlex.join(row['argv'])} expected {row[side]}, "
                         f"got exit={result.exit_code}, calls={calls}. {result.stderr[:300]}")


def check_matrix(client, workers):
    pairs = {(s.id, c.id): (s, c) for s in load_scenarios(ROOT / "scenarios") for c in s.cases}

    def check(saved):
        key = tuple(saved[:2])
        if key not in pairs:
            raise ValueError(f"Missing scenario or case {key}. Check the lab revision.")
        result = run_case(client, *pairs[key], timeout=60)
        wire = result["wire"]
        actual = [result["status"], result["exit_code"], wire["arguments"]]
        expected_calls = 0 if saved[4] is None else 1
        if not strict_equal(actual, saved[2:]) or wire["tools_call_count"] != expected_calls:
            raise ValueError(f"{key} expected {saved[2:]} in {expected_calls} call(s), "
                             f"got {actual} in {wire['tools_call_count']} call(s)")

    rows = DATA["comparison"]["rows"]
    list(workers.map(check, rows))
    print(f"{len(rows)} additional cases matched the recorded statuses, exits, call counts and arguments.")


def replay(executable: Path, side: str, matrix: bool):
    path = executable.resolve(strict=True)

    class LocalClient(ClientInstall):
        @property
        def executable(self):
            return path

    client = LocalClient("mcporter", "0.18.0")
    tool = {"name": DATA["tool"], "description": "Echo inputs.", "inputSchema": DATA["schema"]}
    scenario = Scenario("overrides", "Argument replacement", "", [tool], ())

    def probe(row):
        case = Case("repeat", "Repeated flag", tool["name"], "kv", args=tuple(row["argv"]))
        check_call(row, side, execute(client, scenario, case, timeout=60))

    with ThreadPoolExecutor(max_workers=4) as workers:
        list(workers.map(probe, DATA["calls"]))
        print(f"{len(DATA['calls'])} focused calls matched the {side} recording.")
        if matrix:
            check_matrix(client, workers)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--client", type=Path, help="Local mcporter executable, e.g. dist/cli.js")
    parser.add_argument("--expect", choices=("before", "after"), help="Recording to compare with")
    parser.add_argument("--matrix", action="store_true", help="Also replay the 71 reference cases")
    args = parser.parse_args()
    if args.client is None and not args.expect and not args.matrix:
        return show_recording()
    if args.client is None or not args.expect:
        parser.error("Live replay requires both --client and --expect")
    try:
        replay(args.client, args.expect, args.matrix)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Replay failed: {exc}\n")


if __name__ == "__main__":
    main()
