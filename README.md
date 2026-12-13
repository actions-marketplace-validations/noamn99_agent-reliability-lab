# Agent Reliability Lab

**Will MCP clients send your tool the arguments your schema asks for?**

Agent Reliability Lab runs real, version-pinned MCP clients against a recording stdio server and captures the exact
JSON-RPC arguments that arrive. When a developer or a shell-capable agent types `count=5` or `tree={"name":"a"}`, the
lab shows which JSON value the server actually gets, in which client, and since which version.

It ships two things:

- **`arl check-server`** reads your server's tool schemas and warns about parameters that measured client releases are
  known to mishandle. Each warning cites the client version, the test case and the measured behavior. It needs no network
  and no paid API.
- **A reproducible compatibility matrix**: 10 client versions of three CLI clients (fastmcp, mcporter and the MCP Inspector
  CLI) × 71 cases, re-run automatically when one of them ships a release.

## Check your MCP server

```bash
pip install git+https://github.com/noamn99/agent-reliability-lab
arl check-server --cmd "python my_server.py"        # live: starts your server over stdio and calls tools/list
arl check-server --schema tools.json                 # offline: a tools/list dump
```

This is real output for [awslabs.aws-pricing-mcp-server](https://github.com/awslabs/mcp) 1.1.3:

```text
$ arl check-server --cmd "uvx awslabs.aws-pricing-mcp-server@1.1.3"
arl check-server: 9 tools, 28 parameters, targets fastmcp@4.2.9, inspector@2.19.0, mcporter@0.18.0
0 error(s), 1 warning(s), 0 info

WARNING ARL001 get_pricing.output_options: Top-level parameter defined only by a local $ref (#/$defs/OutputOptions resolves to object)
        fastmcp@4.2.9: sent a string ("{\"name\":\"x\"}") where the schema needs an object (measured: schema-refs/ref-nullable-object)
        fix: Inline the referenced definition for top-level parameters, or add an explicit sibling 'type' next to the $ref (for example {"$ref": "#/$defs/Node", "type": "object"}). Nested $ref inside the parameter are not affected.
        (recommended form verified on 3/3 targeted client versions (schema-refs/ref-with-type-sibling))
```

We then served that exact schema to fastmcp 4.2.9 and mcporter 0.18.0 by hand. fastmcp sent `output_options` as the string
`"{\"pricing_terms\":[\"OnDemand\"]}"` and mcporter sent the object. Both match the prediction
(see [validation/CONFIRMATIONS.md](validation/CONFIRMATIONS.md)).

Options:

| Option | Meaning |
| --- | --- |
| `--clients latest` (default) | newest measured release of each client; also `all`, `fastmcp@all`, `inspector@1.0.9`, `mcporter@0.17.2` |
| `--format text\|markdown\|json` | human or machine-readable output; `--json-output FILE` writes JSON alongside |
| `--fail-on error\|warning\|none` | exit code policy (default `error`: the client crashes on your schema) |
| `--github-summary`, `--github-annotations` | job summary and inline annotations in GitHub Actions |
| `--dump-tools FILE` | save what `tools/list` returned, to check offline later |

Severities: **error** means the client crashes or rejects valid input. **warning** means the server receives a different value
than the schema implies. **info** means a deviation the client documents as intentional.

### GitHub Action

```yaml
- uses: actions/checkout@v4
- uses: noamn99/agent-reliability-lab@v0
  with:
    cmd: python my_server.py        # or: schema: tools.json
    fail-on: warning
```

The action writes a Markdown summary to the job page, annotates findings and exposes `errors` and `warnings` outputs.
Set `upload-artifact: "true"` to keep the JSON report. Inputs: `schema`, `cmd`, `clients`, `fail-on`, `json-report`,
`upload-artifact` and `python-version`.

### Rules

Each rule fires only for schema shapes that have their own measured test case. Unmeasured shapes are not reported.

| Rule | Schema shape (top-level parameter) | Measured effect, latest releases |
| --- | --- | --- |
| ARL001 | `$ref` to an object, array, integer, number or boolean, with no sibling `type` | fastmcp 4.2.9 sends the value as a string ([#6929](https://github.com/PrefectHQ/fastmcp/issues/6929)) |
| ARL002 | property schema is the boolean `true` | fastmcp 4.2.9 CLI crashes ([#6954](https://github.com/PrefectHQ/fastmcp/issues/6954)) |
| ARL003 | `anyOf`/`oneOf` of number\|boolean or integer\|boolean | fastmcp passes the raw string by design (info) |
| ARL004 | nullable integer, number, boolean, object or array | fastmcp ≤ 4.0.11 sends strings; 4.1.8 rejects `null` (older releases only) |
| ARL005 | integer that may exceed 2^53 (`int64`, large `maximum`, id-like names) | mcporter ≤ 0.17.2 rounds or stringifies; 0.18.0 rejects (documented) |
| ARL006 | `type` array of non-string scalars such as `["number","boolean"]` | fastmcp passes the raw string, consistent with its tested union design (info) |
| ARL007 | `type` array that includes `array` or `object`, such as `["array","object"]` or `["integer","array"]` | fastmcp 4.2.9 sends `[1]` or `{"a":1}` as a string, although it decodes the equivalent `anyOf` form |

### Validation

[validation/RESULTS.md](validation/RESULTS.md) is generated by `python scripts/validate_corpus.py`:

- **Corpus**: 16 openly licensed servers (the official reference servers, Notion, Playwright, Chrome DevTools, Context7 and five
  AWS Labs servers), with 205 tools and 655 top-level parameters.
- **Against the latest client releases**: 1 finding, the ARL001 warning above, confirmed live. No finding on the other 15
  servers.
- **Against every measured version**: the extra findings are older-release ARL004 issues in all five AWS Labs servers. One of them,
  `eks get_pod_logs.since_seconds`, was confirmed live: fastmcp 4.0.11 sent `"60"`, while 4.1.8 and 4.2.9 sent `60`.
- **Controls**: a clean schema gives 0 findings for all versions, and a risky schema gives exactly the expected 7 findings
  for the latest releases and 8 for every version.
- **Third client**: adding the MCP Inspector CLI changed no corpus finding. None of the 16 servers uses a `type` array with
  `array` or `object`, so ARL007 does not fire on the corpus.

The corpus measures precision. It is not a prevalence estimate: most popular servers turned out clean.

## Current matrix results

Matrix run on 13 December 2026: **10 client versions × 71 cases = 710 results**: 577 pass, 96 fail,
32 documented limitations, 5 unsupported, 0 harness errors.

| Client | PASS | FAIL | DOC | What fails |
| --- | ---: | ---: | ---: | --- |
| fastmcp 4.2.9 (latest) | 54 | 10 | 7 | 6 `$ref` shapes sent as strings ([#6929](https://github.com/PrefectHQ/fastmcp/issues/6929)); `"x": true` crashes ([#6954](https://github.com/PrefectHQ/fastmcp/issues/6954)); `[1]` and `{"a":1}` sent as strings for `type` arrays that include `array` or `object`, while the equivalent `anyOf` is decoded (3 cases, not reported upstream as far as we found) |
| fastmcp 4.1.8 | 50 | 14 | 7 | as above, plus `null` rejected for `integer \| null` ([#6010](https://github.com/PrefectHQ/fastmcp/issues/6010), fixed in 4.2) and `anyOf` arrays and objects not decoded |
| fastmcp 4.0.11, 3.4.15 | 43 | 21 | 7 | as above, plus JSON and `null` not decoded for nullable parameters ([#5594](https://github.com/PrefectHQ/fastmcp/issues/5594), fixed in 4.1) |
| mcporter 0.18.0 (latest) | 69 | 0 | 2 | none (integers above 2^53 are rejected rather than rounded, as documented) |
| mcporter 0.17.2 | 69 | 2 | 0 | 2^53+1 rounded on the JSON path or sent as a string via key=value (fixed in 0.18.0, [#515](https://github.com/openclaw/mcporter/issues/515)) |
| mcporter 0.16.1, 0.14.3 | 63 | 8 | 0 | as above, plus `"true"`, `"null"` and JSON-looking text decoded even when the schema says `string`, and padding stripped (fixed in 0.17.0/0.17.1) |
| MCP Inspector CLI 2.19.0 (latest) | 69 | 0 | 2 | none (integers above 2^53 are rejected with a request to quote them, the fix for [#3068](https://github.com/modelcontextprotocol/inspector/issues/3068)) |
| MCP Inspector CLI 1.0.9 (v1, end of life 2027-01-01) | 54 | 12 | 0 | numeric- and JSON-looking text decoded for `string` parameters ([#3075](https://github.com/modelcontextprotocol/inspector/issues/3075)); empty `k=` rejected ([#3069](https://github.com/modelcontextprotocol/inspector/issues/3069)); a boolean `true` property schema fails `tools/list`; 2^53+1 rounded. It has no raw JSON argument option, so 5 JSON-payload cases are UNSUPPORTED |

The DOC count for fastmcp includes 4 cases where a scalar value in a non-string union (`anyOf` or `type` array) reaches the
server as the raw string. FastMCP's own tests require this for `anyOf` unions, so these are pinned as documented behavior,
not failures.

How these results are checked:

- **Independent re-check**: [`scripts/verify_results.py`](scripts/verify_results.py) re-derives all 710 statuses from the raw
  wire captures without the runner's comparison code. It found 0 disagreements.
- **Clean-room reproduction**: the earlier 51-case suite was reproduced from a fresh clone and gave identical status and wire
  arguments for all 408 results.
- **Changelog cross-check**: every historical failure matches a fix in the client's changelog or merged pull requests. The
  harness found each failure first; the changelogs confirmed them afterwards.

**Open pull requests**: the same suite runs against locally built pull requests (pinned heads):

- fastmcp [#6932](https://github.com/PrefectHQ/fastmcp/pull/6932) at `4c31863` fixes all six `$ref` cases with no
  regressions: 60 pass, 4 fail, 7 documented. The 4 failures are the unrelated #6954 crash and the 3 `type`-array cases.
- fastmcp [#6955](https://github.com/PrefectHQ/fastmcp/pull/6955) at `3c4c526` fixes the boolean-subschema crash with no
  regressions: 55 pass, 9 fail, 7 documented.

**Reports and data:**

- Interactive report with filters: [`report/index.html`](report/index.html)
- Raw data: [`results/latest.json`](results/latest.json)
- History: [`results/history/`](results/history/)

## Reproduce everything

Requirements: Python 3.11+, Node.js 24+ (for mcporter and the MCP Inspector CLI), and optionally [uv](https://github.com/astral-sh/uv).

```bash
./scripts/reproduce.sh
```

The script does the following:

1. Installs the pinned clients and runs the full matrix.
2. Re-checks every status from the wire captures.
3. Renders the report.
4. Runs the tests. They require the fresh run to match the newest committed snapshot exactly.
5. Re-validates the corpus.

Step by step:

```bash
python -m arl install --matrix   # client versions from clients.toml
python -m arl run --matrix       # writes results/latest.json
python -m arl report             # writes report/index.html
python -m arl diff results/history/<old>.json results/latest.json   # regressions, fixes, wire changes
```

## Automatic regression tracking

[`compatibility-matrix.yml`](.github/workflows/compatibility-matrix.yml) runs once a day:

1. A one-minute job asks PyPI (fastmcp) and npm (mcporter, `@modelcontextprotocol/inspector`) for the newest stable release.
2. When a new release appears, or the workflow is started by hand, it adds the release to `clients.toml` and keeps the newest
   4 per client.
3. It runs the matrix, verifies the results and writes the `arl diff` against the previous snapshot to the job summary.
4. It snapshots the results, rebuilds the packaged evidence and the report, and commits them.
5. It publishes the report to GitHub Pages.

On days without a release, the cost is the one-minute check.

## How it works

```
scenarios/*.json ──► runner ──► real client CLI (pinned, isolated prefix) ──stdio──► fixture server
                       ▲                                                              │
                       └──────── captured JSON-RPC (initialize, tools/list, tools/call) ◄┘
                       ▼
     strict JSON comparison ──► results/latest.json ──► report, arl/data/evidence.json ──► arl check-server
```

- **Fixture server** ([`arl/fixture_server.py`](arl/fixture_server.py)): no MCP SDK, so it never validates or coerces
  input. What it records is exactly what the client sent.
- **Comparison** is type-strict: `true` is not `1`, `"42"` is not `42`, and `"null"` is not `null`.
- **Statuses**:
  - **PASS**: the expected arguments arrived.
  - **FAIL**: different arguments arrived, or the client failed after contacting the server.
  - **DOCUMENTED_LIMITATION**: the client did what its own docs or source say, with a link.
  - **UNSUPPORTED**: the client doesn't offer that invocation style.
  - **ERROR**: a harness problem.

See [METHODOLOGY.md](METHODOLOGY.md) for the expectation rules.

## Scope and limitations

- **Clients**: only the CLI clients fastmcp, mcporter and the MCP Inspector CLI are covered. LLM-driven clients such as Claude Code, Codex and
  Cursor need a model in the loop and are out of scope for deterministic, free runs.
- **Transport and coverage**: only stdio and tool-call arguments.
- **Parameter depth**: `check-server` looks at top-level parameters, because that is where CLI clients coerce typed text.
  Full JSON payloads (`--input-json`, `--args`, `--tool-args-json`) were forwarded unchanged in every measured release,
  except that mcporter 0.18.0 and Inspector 2.19.0 reject integers above 2^53 instead of rounding them.
- **What FAIL means**: the observed behavior differs from the stated expectation. It does not claim that maintainers have
  confirmed a bug.

## Related projects

- [modelcontextprotocol/conformance](https://github.com/modelcontextprotocol/conformance) is the official protocol conformance
  suite. This lab is complementary: it measures how end-user tools turn typed input into arguments.
- [canimcp](https://github.com/blues/canimcp) is a caniuse-style matrix of MCP client features. These results could serve
  there as observed evidence.

## Contributing and license

New clients, scenarios and rules are welcome; see [CONTRIBUTING.md](CONTRIBUTING.md). A new rule needs a scenario case that
measures it. MIT licensed. The tool schemas in `validation/schemas/` belong to their authors and are redistributed under their
own licenses (listed in [validation/corpus.json](validation/corpus.json)).
