# Methodology

## Question

Given a tool's JSON Schema and a value typed by a person or an agent, does the client send the JSON value the schema
calls for? This is the layer between "the client speaks MCP correctly" (covered by
[conformance](https://github.com/modelcontextprotocol/conformance)) and "the server validates what it receives".

## Setup

1. **Fixture.** `arl/fixture_server.py` speaks newline-delimited JSON-RPC over stdio without any MCP SDK:
   - It answers `initialize`, `ping`, `tools/list` and `tools/call`.
   - It returns empty lists for resources and prompts, and `-32601` for anything else (for example the `server/discover` probe that mcporter 0.18 sends first).
   - It appends every received message to a capture file.
   - `tools/call` echoes the arguments.
   - Its configuration comes from argv rather than environment variables, because the MCP Python SDK's stdio transport starts servers with a reduced environment.
2. **Clients.** Each `name@version` is installed into its own prefix under `.clients/`. Versions are pinned in `clients.toml`. The installed client is asked for its version, and that reported version is stored with the results.
3. **Invocation.** Clients are run the way a developer would run them:
   - fastmcp: `fastmcp call <mcp.json> <tool> key=value ... --json`, or `--input-json`. An MCPConfig file is used because releases before 4.2 parse `--command` differently.
   - mcporter: `mcporter call --stdio <cmd> --stdio-arg ... <tool> key=value ... --output json`, or `--args`.
   - MCP Inspector CLI: `mcp-inspector --cli <cmd> <args...> --method tools/call --tool-name <tool> --tool-arg key=value ...`, or `--tool-args-json` (2.x only; 1.x has no raw JSON option, so those cases are UNSUPPORTED). Inspector 1.x has no `--version` flag, so its version is read from the installed package.
   - Each case runs in a fresh temporary directory, with a fresh `HOME`, a minimal environment, no stdin and a 90-second timeout.
4. **Evidence.** For each case the runner stores:
   - the command line, exit code, duration, and truncated stdout and stderr;
   - the methods the server received;
   - the negotiated protocol version and `clientInfo`;
   - the full `tools/call` message.

## Expectations

Each case states an `expect` value and a `basis`. The rules:

- **The schema type wins.** If a property is `string`, the text `123`, `true`, `null` or `{}` must arrive as a string. If it is `integer`, `boolean`, `array` or `object`, the text must be decoded.
- **All three clients document schema-driven coercion.**
  - FastMCP: "Type coercion is schema-driven", and "Arrays and objects are parsed as JSON".
  - mcporter: numbers and booleans are coerced, and values are restored to strings when the schema declares a string.
  - MCP Inspector CLI 2.x: `--tool-arg` is "typed by the tool's inputSchema: a string property keeps the text as typed, others are JSON-parsed".
  - So these expectations hold the clients to their own documentation.
- **Equivalent schemas get equivalent expectations.** `{"type": ["array", "object"]}` and `{"anyOf": [{"type": "array"}, {"type": "object"}]}` accept the same values, so paired cases expect the same wire value for both.
- **Scalars in non-string unions.** FastMCP intentionally passes a scalar such as `42` for `integer | array` through as the raw string for the server to validate (asserted in its `test_non_string_union_parses_json`). Those cases are pinned as documented behavior for both the `anyOf` and the `type`-array form.
- **`$ref` is transparent.** A local `$ref` is treated as the schema it points to.
- **Ambiguous cases** accept several readings and are marked `informational`. Examples are `null` for `string | null` and `42` for `integer | string`. The observed choice is still recorded.
- **JSON payloads** (`--input-json`, `--args`) must be forwarded unchanged.

## Classification

| Status | Rule |
| --- | --- |
| PASS | A `tools/call` arrived, and its arguments strictly equal `expect` or an accepted alternative. |
| FAIL | The arguments differ, or the client contacted the server and then exited without a `tools/call`, or it rejected valid arguments before connecting and the case links the upstream issue for that rejection. |
| DOCUMENTED_LIMITATION | The client did exactly what its documentation or source says. The case pins that outcome (`observed: rejected` or `observed_arguments`) and links the source. Any other deviation is still a FAIL. |
| UNSUPPORTED | The client has no equivalent invocation style. |
| ERROR | A timeout, a client that could not start, or a client that exited without contacting the server. Most likely the harness is at fault, so the client isn't blamed. |

Comparison is type-strict. Booleans are never numbers, and integers equal floats only when they are numerically equal, because JSON doesn't distinguish `10` from `10.0`.

## Verification performed

- **Tests (124):** these cover several areas.
  - The harness: the fixture protocol, strict comparison, scenario validation, classification including documented-limitation pinning, command construction, the results schema and HTML escaping.
  - `check-server`: every rule, positive and negative, including shapes that are deliberately not reported because they were never measured. Also targets, exit codes, every output format, annotation escaping and a live stdio round trip.
  - `diff`, history snapshots, release detection, and `action.yml`, whose step is executed as a script for every `fail-on` policy, a live `cmd` server and an unknown target.
  - One real round trip per installed client.
- **Independent verifier:** `scripts/verify_results.py` re-derives every status from the raw wire capture without using the runner's comparison code. All 710 current results, both pull-request runs and a run of FastMCP `main` agree. It also recognizes UNSUPPORTED results and known-issue rejections.
- **Clean-room reproduction:** a fresh clone with fresh client installs reproduced all 408 results of the 51-case suite, with identical status, wire arguments and diff. A second run in place was also identical.
- **Snapshot reproducibility:** the tests require a fresh matrix run to match the newest snapshot in `results/history/` exactly. `scripts/reproduce.sh` enforces this.
- **Cross-check against upstream history:**
  - Every historical failure matches a fix in the client's changelog or merged pull requests: fastmcp #5616 and #6012; mcporter #477, #504 and #515.
  - Every failure in a latest release matches an open upstream issue (fastmcp #6929 and #6954), except the three `type`-array cases added in 0.3.0, for which no upstream issue was found.
  - Every MCP Inspector 1.0.9 failure matches an issue fixed in 2.x (#3068, #3069, #3075), except the `tools/list` failure on a boolean `true` property schema.
- **Harness bugs found and fixed during development, before any result was reported:**
  - fastmcp's stdio transport dropped the fixture's environment variables.
  - JavaScript-generated expectations lost the `__proto__` key.
  - Releases before 4.2 parse `--command` differently, which first showed up as 51 false failures per version.
  - Invocation errors are now classified ERROR rather than FAIL.
  - Inspector 1.0.9 rejects the whole `tools/list` when one property is the boolean schema `true`, which also failed the empty-schema control in the same tool. The empty-schema fix evidence for ARL002 now has its own scenario (`empty-subschemas`).

## Known limitations

- There are three CLI clients, one transport (stdio) and only tool-call arguments. Listing and signature display, resources, prompts, elicitation and HTTP transports aren't covered.
- Documented-limitation citations point at current documentation, so an older release may not have documented the same behavior.
- The expectations are this project's reading of the schema and the client docs. They aren't spec requirements.

## Source revision of results

Each results file records `environment.git_commit`, the output of `git rev-parse HEAD` when the run started, and
`environment.git_dirty`, which is true when tracked files had uncommitted changes. A results file is committed after the run that
produced it, so `git_commit` names the parent revision: the exact code, scenarios and client pins that generated the data.
To reproduce a file, check out that commit and run the same command.

- **Current results:** `results/latest.json`, the newest snapshot, both `results/upstream-prs/*.json` files, and
  `arl/data/evidence.json` and `report/*.html` (which derive from them) come from clean runs (`git_dirty: false`) at
  `5a76cd1`.
- **The 408-result snapshot** (`2026-12-13T123431Z`) was produced from a clean clone before publication. The repository history was
  then rewritten to change the author name and absolute paths only. Its `git_commit` has been updated to the rewritten revision of the
  same source, `ec7192b`, and the snapshot notes this.
- **The 496-result snapshot** (`2026-12-13T132409Z`) is the clean run at `8080a7d` (0.2.0). The 710-result snapshot
  (`2026-12-13T135528Z`) is the clean run at `5a76cd1` (0.3.0). Between them, `arl diff` shows 0 regressions; its 8 "fixes"
  are the reclassification of scalar `type`-array cases from FAIL to documented behavior, not client changes.
