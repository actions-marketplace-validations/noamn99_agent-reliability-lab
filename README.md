# Agent Reliability Lab

**What actually reaches your MCP server?**

Agent Reliability Lab runs real, version-pinned MCP clients against a synthetic stdio server that records the exact
JSON-RPC traffic it receives. It answers a narrow, practical question that schema conformance alone does not:
when a developer or a shell-capable agent types `count=5` or `tree={"name":"a"}`, what JSON value does the server
actually get, in which client, and since which version?

Every result is backed by the captured wire payload, the exact command line and the client's reported version.
Everything runs locally with one command.

## Current results

Matrix run on 13 December 2026: **8 client versions × 51 cases = 408 results**,
**355 pass, 43 fail, 10 documented limitations, 0 harness errors**. A second run gave identical statuses and wire values for all 408 results.

| Client | PASS | FAIL | Documented | What fails |
| --- | ---: | ---: | ---: | --- |
| fastmcp 4.2.9 (latest) | 45 | 4 | 2 | `$ref` parameters sent as strings ([#6929](https://github.com/PrefectHQ/fastmcp/issues/6929)); `"properties": {"x": true}` crashes the CLI ([#6954](https://github.com/PrefectHQ/fastmcp/issues/6954)) |
| fastmcp 4.1.8 | 44 | 5 | 2 | as above, plus `null` rejected for `integer \| null` ([#6010](https://github.com/PrefectHQ/fastmcp/issues/6010), fixed by #6012; passes in 4.2.9) |
| fastmcp 4.0.11, 3.4.15 | 41 | 8 | 2 | as above, plus JSON not decoded for `X \| None` parameters ([#5594](https://github.com/PrefectHQ/fastmcp/issues/5594), fixed by #5616; passes in 4.1.8) |
| mcporter 0.18.0 (latest) | 49 | 0 | 2 | — (integers above 2^53 are rejected rather than rounded, as documented) |
| mcporter 0.17.2 | 49 | 2 | 0 | 2^53+1 is rounded to 2^53 on the JSON path, or sent as a string via key=value (fixed in 0.18.0, [#515](https://github.com/openclaw/mcporter/issues/515)) |
| mcporter 0.16.1, 0.14.3 | 43 | 8 | 0 | as above, plus `"true"`, `"null"` and JSON-looking text decoded even when the schema says `string`, and padding stripped (fixed in 0.17.0/0.17.1) |

Every historical failure above lines up with a fix in the client's own changelog or merged pull requests. We did not
seed those expectations from the changelogs: the harness found the failures independently, and the changelogs
confirmed them. All four failures in the latest fastmcp are already reported upstream and have open pull requests.

**Testing open pull requests before they merge.** The same suite runs against a locally built pull request:

- fastmcp PR [#6932](https://github.com/PrefectHQ/fastmcp/pull/6932) (head `4c31863`) fixes all three `$ref` cases and causes no regressions: 48 pass, 1 fail (the unrelated #6954), 2 documented.
- fastmcp PR [#6955](https://github.com/PrefectHQ/fastmcp/pull/6955) (head `3c4c526`) fixes the boolean-subschema crash and causes no regressions: 46 pass, 3 fail (the unrelated `$ref` cases), 2 documented.

The full interactive report is [`report/index.html`](report/index.html), and the raw data is [`results/latest.json`](results/latest.json).

## Quick start

Requirements: Python 3.11+, Node.js 24+ (for mcporter), and optionally [uv](https://github.com/astral-sh/uv).

```bash
./scripts/reproduce.sh          # install pinned clients, run the matrix, render the report, run tests
```

Or step by step:

```bash
python -m arl install            # default client versions from clients.toml (--matrix for all)
python -m arl run                # writes results/latest.json (--matrix, --scenario, --client, --target)
python -m arl report             # writes report/index.html
python -m arl list               # scenarios and cases
```

Test a locally built client, for example an open pull request:

```bash
uv venv .clients/fastmcp-pr6932 && uv pip install --python .clients/fastmcp-pr6932/bin/python ./fastmcp_slim .
python -m arl run --target fastmcp@pr6932 --output results/upstream-prs/pr-6932.json
```

## How it works

```
scenarios/*.json ──► runner ──► real client CLI (pinned, isolated prefix) ──stdio──► fixture server
                       ▲                                                              │
                       └──────── captured JSON-RPC (initialize, tools/list, tools/call) ◄┘
                       │
                       ▼
           strict JSON comparison ──► results/latest.json ──► report/index.html
```

- **Fixture server** ([`arl/fixture_server.py`](arl/fixture_server.py)): about 120 lines and no MCP SDK. It never validates
  or coerces input, so what it records is exactly what the client sent.
- **Clients** are installed per version under `.clients/` (a Python venv for fastmcp, a local npm prefix for mcporter) and
  started with a minimal environment and a temporary `HOME`.
- **Comparison** is type-strict: `true` is not `1`, `"42"` is not `42`, and `"null"` is not `null`.
- **Classification:**
  - `PASS`: the expected arguments arrived.
  - `FAIL`: different arguments arrived, or the client failed after contacting the server.
  - `DOCUMENTED_LIMITATION`: the client did exactly what its docs or source say it does. The case names the outcome and links the source.
  - `UNSUPPORTED`: the client doesn't offer that invocation style.
  - `ERROR`: a harness problem, such as a timeout or a client that exited before contacting the server.

See [METHODOLOGY.md](METHODOLOGY.md) for the expectation rules and known limitations.

## Scenarios

| Scenario | Cases | Covers |
| --- | ---: | --- |
| typed-primitives | 12 | booleans, integers, numbers, strings that look like numbers, booleans or `null` |
| nested-objects | 5 | deep and empty objects, `__proto__` / `constructor` / dotted / empty / non-ASCII keys |
| arrays | 7 | primitive and object arrays, empty arrays, `"items": true` |
| schema-refs | 5 | `$ref` / `$defs`, recursive models, `anyOf[$ref, null]`, `$ref` to integer and enum |
| string-edge-cases | 10 | JSON-looking strings, padding, empty strings, URLs, 20-digit IDs, `string \| null` |
| boolean-subschemas | 3 | `"properties": {"x": true}` and `{}` |
| unions-and-nullables | 7 | `["integer","null"]`, `anyOf[object,null]`, `anyOf[number,boolean]`, `anyOf[integer,string]` |
| large-numbers | 2 | 2^53 + 1 through key=value and JSON payloads |

## Scope and limitations

- Only CLI clients are covered today: fastmcp and mcporter. Hosted, LLM-driven clients such as Claude Code, Codex and Cursor need a model in the loop
  and are out of scope for deterministic, free runs. Their `$ref` problems
  ([claude-code#18260](https://github.com/anthropics/claude-code/issues/18260), [codex#3152](https://github.com/openai/codex/issues/3152)) motivated the `schema-refs` scenario but are not measured here.
- Only stdio is covered, and only tool-call arguments. Display problems such as [fastmcp#7238](https://github.com/PrefectHQ/fastmcp/issues/7238) and [#7274](https://github.com/PrefectHQ/fastmcp/issues/7274) are not covered yet.
- Each expectation is a judgment grounded in the schema and the client's own documentation. Disagreements are welcome as issues.
- A `FAIL` here means "the observed behavior differs from the stated expectation". It does not claim that maintainers have confirmed a bug.

## Related projects

- [modelcontextprotocol/conformance](https://github.com/modelcontextprotocol/conformance) is the official protocol conformance suite for SDK clients and servers. Agent Reliability Lab is complementary: it tests how end-user tools turn human or agent input into typed arguments.
- [canimcp](https://github.com/blues/canimcp) is a caniuse-style matrix of MCP client feature support. The results here could feed it as observed evidence.

## Contributing

New clients and scenarios are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

MIT
