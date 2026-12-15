from collections import Counter

import pytest

from arl.compare import strict_equal
from validation.fastmcp_ts_7422 import DATA, cases, check


def test_recorded_changes_match_the_json_union_cases():
    records = DATA["cases"]
    suite = cases()
    assert records.keys() == suite.keys()
    outcomes = Counter()
    for key, (_, case) in suite.items():
        before, after = records[key]["before"], records[key]["after"]
        matches = [any(strict_equal(value, accepted) for accepted in case.acceptable())
                   for value in (before, after)]
        outcomes[tuple(matches)] += 1
        if not strict_equal(before, after):
            assert key.startswith("json-string-unions/")
            assert matches == [False, True]
    assert outcomes == {(True, True): 79, (False, True): 14, (False, False): 6}


@pytest.mark.parametrize("exit_code,count,tool,argument,ok", [
    (0, 1, "boolean_first", False, True),
    (0, 1, "boolean_first", 0, False),
    (0, 1, "other", False, False),
    (0, 2, "boolean_first", False, False),
    (1, 1, "boolean_first", False, False),
])
def test_replay_checks_one_successful_call(exit_code, count, tool, argument, ok):
    _, case = cases()["json-string-unions/boolean-first"]
    wire = {"tools_call_count": count, "tools_call": {"params": {"name": tool}}, "arguments": {"v": argument}}
    assert check({"exit_code": exit_code, "wire": wire}, case, {"v": False}) is ok
