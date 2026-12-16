"""Reproduce the FastMCP 4.2.10 control transition without installing any clients."""
from copy import deepcopy

import pytest

from arl import evidence
from scripts import validate_corpus as corpus
from tests.conftest import ROOT


RISKY = "controls/risky.json"
REF = ["ARL001", "tree", "warning"]
ORIGINAL = evidence.load(ROOT / "results/history/2026-12-14T235026Z.json")


@pytest.fixture
def upgrade():
    # Keep the original measured matrix intact. Model the one change relevant
    # to the tree control by adding a release with a successful object call.
    ev = deepcopy(ORIGINAL)
    ev["clients"]["fastmcp"].append("4.2.10")
    for case in ev["cases"].values():
        versions = case["outcomes"]["fastmcp"]
        versions["4.2.10"] = dict(versions["4.2.9"])
    case = ev["cases"]["schema-refs/ref-object"]
    case["outcomes"]["fastmcp"]["4.2.10"].update(
        status="PASS", sent_call=True, received=case["expected"])
    return ev


def validate(ev, selection):
    baseline = corpus.EXPECTED_CONTROLS[RISKY][selection]
    expected = corpus.expected_triples(ev, selection, baseline)
    actual = corpus.triples(corpus.run(corpus.VAL / RISKY, ev, selection))
    assert actual == expected
    return expected


def test_refresh_keeps_the_older_warning_and_other_controls(upgrade):
    old = validate(ORIGINAL, "latest")
    assert REF in old
    assert validate(upgrade, "latest") == [item for item in old if item != REF]
    assert validate(upgrade, "all") == validate(ORIGINAL, "all")


def test_missing_finding_still_fails_the_control(monkeypatch, capsys):
    real_run = corpus.run

    def broken_run(path, ev, selection):
        report = real_run(path, ev, selection)
        report["findings"] = [f for f in report["findings"] if f["rule"] != "ARL001"]
        return report

    # Exercise every current control with its measurements, retaining the pre-fix target.
    complete = evidence.load(ROOT / "results/history/2026-12-16T160327Z.json")
    complete["clients"]["fastmcp"] = ["4.0.11", "4.1.8", "4.2.9"]
    monkeypatch.setattr(corpus.evidence, "load", lambda: complete)
    monkeypatch.setattr(corpus, "run", broken_run)
    monkeypatch.setattr(corpus.sys, "argv", ["validate_corpus.py", "--check"])
    assert corpus.main() == 1
    assert "risky.json [latest]: MISMATCH" in capsys.readouterr().out


@pytest.mark.parametrize("status", ["UNSUPPORTED", "ERROR", "missing"])
def test_incomplete_measurement_cannot_clear_a_warning(upgrade, status):
    versions = upgrade["cases"]["schema-refs/ref-object"]["outcomes"]["fastmcp"]
    if status == "missing":
        del versions["4.2.10"]
    else:
        versions["4.2.10"].update(status=status, sent_call=False)
    with pytest.raises(ValueError, match="schema-refs/ref-object"):
        corpus.expected_triples(upgrade, "latest", corpus.EXPECTED_CONTROLS[RISKY]["latest"])


@pytest.mark.parametrize("bad", [{"sent_call": False}, {"received": {"tree": "wrong"}}])
def test_passing_label_requires_a_matching_call(upgrade, bad):
    upgrade["cases"]["schema-refs/ref-object"]["outcomes"]["fastmcp"]["4.2.10"].update(bad)
    with pytest.raises(ValueError, match="Inconsistent passing probe"):
        validate(upgrade, "latest")


def test_a_partial_union_fix_cannot_clear_the_control(upgrade):
    baseline = corpus.EXPECTED_CONTROLS["controls/json-string-union.json"]["latest"]
    for cid in ("integer-first", "integer-text-first"):
        case = upgrade["cases"]["json-string-unions/" + cid]
        case["outcomes"]["fastmcp-ts"]["1.19.0"].update(
            status="PASS", sent_call=True, received=case["expected"])
        expected = corpus.expected_triples(upgrade, "latest", baseline)
        assert (["ARL008", "code", "warning"] in expected) == (cid == "integer-first")
        assert ["ARL008", "cursor", "warning"] in expected
