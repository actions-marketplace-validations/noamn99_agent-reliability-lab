from arl.clients import ClientInstall
from arl.runner import DOCUMENTED, ERROR, FAIL, PASS, UNSUPPORTED, Execution, _wire, classify
from arl.scenarios import Case

CLIENT = ClientInstall("fastmcp", "0.0.0")


def _run(arguments=None, exit_code=0, command=("fastmcp",), timed_out=False, called=True):
    messages = [{"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
                {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}]
    if called:
        messages.append({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "t", "arguments": arguments}})
    run = Execution(list(command) if command else None, exit_code, 0.1, "", "", timed_out, messages)
    return run, _wire(messages)


def _case(**kw):
    base = dict(id="c", title="c", tool="t", style="kv", args=("a=1",), expect={"a": 1})
    base.update(kw)
    return Case(**base)


def test_pass():
    run, wire = _run({"a": 1})
    assert classify(CLIENT, _case(), run, wire)[0] == PASS


def test_type_mismatch_fails_with_diff():
    run, wire = _run({"a": "1"})
    status, _, delta = classify(CLIENT, _case(), run, wire)
    assert status == FAIL
    assert "expected integer 1, received string" in delta[0]


def test_exit_before_contacting_server_is_error():
    run = Execution(["fastmcp"], 2, 0.1, "", "usage error", False, [])
    assert classify(CLIENT, _case(), run, _wire([]))[0] == ERROR


def test_known_issue_rejection_before_connecting_fails():
    # Linked upstream issue: the client rejected valid input in its argument parser, so it is a client failure.
    case = _case(known_issues={"fastmcp": ("https://example.invalid/issue/1",)})
    run = Execution(["fastmcp"], 1, 0.1, "", "Invalid parameter format", False, [])
    assert classify(CLIENT, case, run, _wire([]))[0] == FAIL
    ok = Execution(["fastmcp"], 0, 0.1, "", "", False, [])
    assert classify(CLIENT, case, ok, _wire([]))[0] == ERROR


def test_crash_without_call_fails():
    run, wire = _run(exit_code=1, called=False)
    assert classify(CLIENT, _case(), run, wire)[0] == FAIL


def test_documented_rejection():
    case = _case(documented={"fastmcp": {"reason": "r", "source": "s", "observed": "rejected"}})
    run, wire = _run(exit_code=1, called=False)
    assert classify(CLIENT, case, run, wire)[0] == DOCUMENTED


def test_documented_rejection_does_not_excuse_wrong_arguments():
    case = _case(documented={"fastmcp": {"reason": "r", "source": "s", "observed": "rejected"}})
    run, wire = _run({"a": 2})
    assert classify(CLIENT, case, run, wire)[0] == FAIL


def test_documented_arguments_must_match_exactly():
    case = _case(documented={"fastmcp": {"reason": "r", "source": "s", "observed_arguments": {"a": "1"}}})
    assert classify(CLIENT, case, *_run({"a": "1"}))[0] == DOCUMENTED
    assert classify(CLIENT, case, *_run({"a": 1.5}))[0] == FAIL


def test_informational_accepts_alternatives():
    case = _case(expect=None, accept=({"a": None}, {"a": "null"}), informational=True)
    assert classify(CLIENT, case, *_run({"a": "null"}))[0] == PASS
    assert classify(CLIENT, case, *_run({"a": None}))[0] == PASS
    assert classify(CLIENT, case, *_run({"a": 0}))[0] == FAIL


def test_unsupported_and_timeout():
    run, wire = _run(command=None, called=False)
    assert classify(CLIENT, _case(), run, wire)[0] == UNSUPPORTED
    run, wire = _run(timed_out=True, exit_code=None, called=False)
    assert classify(CLIENT, _case(), run, wire)[0] == ERROR


def test_harness_start_failure_is_error():
    run, wire = _run(exit_code=None, called=False)
    assert classify(CLIENT, _case(), run, wire)[0] == ERROR
