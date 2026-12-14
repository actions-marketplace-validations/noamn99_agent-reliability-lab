"""Integrity checks for the separate mcporter override experiment. No clients required."""
from collections import Counter

import pytest

from arl.runner import Execution
from arl.scenarios import load_scenarios
from tests.conftest import ROOT
from validation.mcporter_554 import DATA, check_call, show_recording


def test_overrides_match_replacement_alone():
    calls = DATA["calls"]
    by_args = {tuple(row["argv"]): row for row in calls}
    assert len(calls) == len(by_args) == 8
    changed = {args for args, r in by_args.items() if r["before"] != r["after"]}
    assert changed == {
        ("--tags=blue", "--no-coerce", "--tags=red"),
        ("--tags=blue", "--raw-strings", "--tags=red"),
        ("--tags=blue", "tags=red"),
    }
    for args in changed:
        row = by_args[args]
        assert row["before"] == {"tags": ["blue"]}
        assert row["after"] == by_args[args[1:]]["before"] == {"tags": "red"}
    assert by_args["--tags=blue", "--tags=red"]["after"] == {"tags": ["red"]}
    assert by_args["--tags=blue", "--args", '{"tags":"red"}']["after"] == {"tags": "red"}
    assert all(r["exit_before"] == r["exit_after"] == 0 for r in calls)


def test_comparison_has_distinct_known_cases():
    rows = DATA["comparison"]["rows"]
    keys = {(r[0], r[1]) for r in rows}
    assert len(keys) == len(rows) == DATA["comparison"]["total"] == 71
    assert keys <= {(s.id, c.id) for s in load_scenarios(ROOT / "scenarios") for c in s.cases}
    assert Counter((r[2], r[3], r[4] is None) for r in rows) == {
        ("PASS", 0, False): 69, ("DOCUMENTED_LIMITATION", 1, True): 2,
    }


def test_offline_summary_only_shows_changes(capsys):
    show_recording()
    output = capsys.readouterr().out
    assert "no client run" in output
    assert output.count('{"tags": ["blue"]} -> {"tags": "red"}') == 3


@pytest.mark.parametrize("count,tool,exit_code", [(0, "echo_raw", 0), (2, "echo_raw", 0),
                                                  (1, "other", 0), (1, "echo_raw", 1)])
def test_replay_rejects_bad_calls(count, tool, exit_code):
    row = DATA["calls"][0]
    message = {"method": "tools/call", "params": {"name": tool, "arguments": row["after"]}}
    run = Execution([], exit_code, 0, "", "", False, [message] * count)
    with pytest.raises(ValueError):
        check_call(row, "after", run)


def test_replay_distinguishes_the_old_value_from_the_new_one():
    row = DATA["calls"][0]
    call = {"method": "tools/call", "params": {"name": DATA["tool"], "arguments": row["before"]}}
    run = Execution([], 0, 0, "", "", False, [call])
    check_call(row, "before", run)
    with pytest.raises(ValueError):
        check_call(row, "after", run)
