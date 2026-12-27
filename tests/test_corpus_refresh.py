"""Exercise control transitions on frozen evidence without installing any clients."""
from copy import deepcopy

import pytest

from arl import evidence
from scripts import validate_corpus as corpus
from tests.conftest import ROOT


RISKY = "controls/risky.json"
REF = ["ARL001", "tree", "warning"]
ORIGINAL = evidence.load(ROOT / "results/history/2026-12-14T235026Z.json")
TRUE_SCHEMA = "boolean-subschemas/true-schema-text"
ARRAY = "unions-and-nullables/type-array-integer-array-array"
INTEGER = "unions-and-nullables/type-array-integer-array-integer"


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


@pytest.fixture
def refreshed():
    # Model 4.2.11 on the last pre-fix snapshot. The integer branch still sends "42".
    ev = evidence.load(ROOT / "results/history/2026-12-21T154203Z.json")
    ev["clients"]["fastmcp"].append("4.2.11")
    for cid, case in ev["cases"].items():
        versions = case["outcomes"]["fastmcp"]
        row = versions["4.2.11"] = dict(versions["4.2.10"])
        if cid in {TRUE_SCHEMA, ARRAY, "unions-and-nullables/type-array-array-object-array",
                   "unions-and-nullables/type-array-array-object-object"}:
            row.update(status="PASS", sent_call=True, received=case["expected"])
    return ev


def test_refresh_distinguishes_resolved_failures_from_documented_limits(refreshed):
    latest = validate(refreshed, "latest")
    assert ["ARL007", "ia", "info"] in latest
    assert not any(param in {"anything", "ao"} for _, param, _ in latest)
    historical = validate(refreshed, "all")
    assert ["ARL002", "anything", "error"] in historical
    assert ["ARL007", "ia", "warning"] in historical
    assert ["ARL007", "ao", "warning"] in historical

    case = refreshed["cases"][INTEGER]
    case["outcomes"]["fastmcp"]["4.2.11"].update(status="PASS", received=case["expected"])
    assert not any(param == "ia" for _, param, _ in validate(refreshed, "latest"))


@pytest.mark.parametrize("cid", [TRUE_SCHEMA, ARRAY, INTEGER])
def test_refresh_checks_every_probe_even_after_an_older_failure(refreshed, cid):
    del refreshed["cases"][cid]["outcomes"]["fastmcp"]["4.2.11"]
    with pytest.raises(ValueError, match=cid):
        validate(refreshed, "all")


def test_refresh_cannot_clear_a_crash_on_a_false_pass(refreshed):
    refreshed["cases"][TRUE_SCHEMA]["outcomes"]["fastmcp"]["4.2.11"]["sent_call"] = False
    with pytest.raises(ValueError, match="Inconsistent passing probe"):
        validate(refreshed, "latest")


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
