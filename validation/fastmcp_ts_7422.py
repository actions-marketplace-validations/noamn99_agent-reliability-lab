"""Check a local FastMCP TypeScript CLI build against the before or after recording for #7422."""
from __future__ import annotations

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from arl.clients import ClientInstall
from arl.compare import strict_equal
from arl.runner import run_case
from arl.scenarios import load_scenarios

ROOT = Path(__file__).resolve().parents[1]
DATA = json.loads(Path(__file__).with_name("fastmcp-ts-7422.json").read_text(encoding="utf-8"))


@dataclass(frozen=True)
class LocalBuild(ClientInstall):
    binary: Path

    @property
    def executable(self) -> Path:
        return self.binary


def cases():
    # This historic comparison predates newer scenarios. Keep checking every
    # case in every recorded scenario, including changes to those case lists.
    recorded = sorted({key.split("/")[0] for key in DATA["cases"]})
    return {f"{s.id}/{c.id}": (s, c) for s in load_scenarios(ROOT / "scenarios", recorded) for c in s.cases}


def check(row, case, expected):
    wire = row["wire"]
    return (row["exit_code"] == 0 and wire["tools_call_count"] == 1
            and wire["tools_call"]["params"]["name"] == case.tool
            and strict_equal(wire["arguments"], expected))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("side", choices=["before", "after"])
    parser.add_argument("binary", type=Path, help="Local executable ts/dist/cli/index.cjs")
    args = parser.parse_args()
    client = LocalBuild("fastmcp-ts", args.side, args.binary.resolve(strict=True))
    recordings = DATA["cases"]
    suite = cases()
    if recordings.keys() != suite.keys():
        raise SystemExit("Scenario list changed. Use the lab revision linked in the comparison.")

    def replay(key):
        scenario, case = suite[key]
        row = run_case(client, scenario, case, timeout=90)
        return check(row, case, recordings[key][args.side])

    with ThreadPoolExecutor(max_workers=3) as pool:
        changed = [key for key, same in zip(suite, pool.map(replay, suite)) if not same]
    if changed:
        raise SystemExit("Different from the recording: " + ", ".join(changed))
    print(f"Matched all {len(suite)} {args.side} recordings, including the known mismatches.")


if __name__ == "__main__":
    main()
