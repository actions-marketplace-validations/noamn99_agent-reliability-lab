# Methodology

## Question

When a developer types an argument into an MCP command-line client, which JSON value reaches the tool?
The suite compares the captured `tools/call` arguments with the expectations in [scenarios](scenarios/).
It measures input conversion separately from [protocol conformance](https://github.com/modelcontextprotocol/conformance)
and server-side validation.

## Setup

1. **Fixture.** [The recording server](arl/fixture_server.py) speaks newline-delimited JSON-RPC over stdio
   without an MCP SDK. It records incoming messages, responds to `initialize`, `ping` and `tools/list`, and
   echoes `tools/call` arguments. It returns empty resource and prompt lists and `-32601` for unknown methods.
2. **Clients.** Each [pinned release](clients.toml) has its own installation prefix under `.clients/`.
   Results include the client-reported version. Inspector 1.x has no `--version` flag, so the runner
   reads the installed package version. Client pins do not lock every transitive dependency.
3. **Invocation.** Each supported case runs in a temporary directory with a fresh `HOME`, a minimal
   environment, no stdin and a default 90-second timeout. The fixture takes its configuration as arguments
   because the MCP Python SDK passes a limited environment to stdio servers.
4. **Evidence.** A full result records the command, exit code, duration, truncated stdout and stderr,
   methods received, negotiated protocol version, `clientInfo` and the last `tools/call` message, if present.
   The compact snapshots in `results/history/` retain the data used for comparisons.

| Client | Key/value mode | Raw JSON mode |
| --- | --- | --- |
| FastMCP Python | `fastmcp call <mcp.json> <tool> key=value ... --json` | `--input-json` |
| FastMCP TypeScript | `fastmcp --quiet call <tool> --command "<cmd> <args>" key=value ...` | `--input-json` |
| mcporter | `mcporter call --stdio <cmd> --stdio-arg ... <tool> key=value ... --output json` | `--args` |
| MCP Inspector CLI | `mcp-inspector --cli <cmd> <args...> --method tools/call --tool-name <tool> --tool-arg key=value ...` | `--tool-args-json` on 2.x |

The FastMCP Python tests use a config file because releases before 4.2 parse `--command` differently.
Inspector 1.x lacks a raw JSON mode, so those cases are unsupported.

The two FastMCP adapters use separate installation directories because both publish a
`fastmcp` executable. The TypeScript package is `@prefecthq/fastmcp-ts`. Its command flag
splits on whitespace, so fixture paths containing spaces use relative aliases inside the
temporary working directory.

[Explicit JSON in string unions](scenarios/json-string-unions.json) tests six non-string values
against four shapes each. The two orders in a type list are compared with an equivalent
`anyOf` and a single-type control. Two numeric-looking strings each add one type-list case
and one `anyOf` control. All 28 payloads satisfy their input schemas. A changed value can
still validate, which is why the fixture compares arguments to the supplied payload.

### String or list inputs

The [18 cases](scenarios/string-or-list.json) pair two invocation styles for each of nine schema forms.
Eight use `anyOf` with a string and an array of strings, varying the branch order, the presence of
`null` and the placement of a local reference. One uses `oneOf` with string, number, boolean and an
array of strings. The input is the same pair of areas in every case.

For `key=value`, the intended array and the literal text containing that array are both accepted.
For explicit JSON, the caller has chosen an array. The suite expects that exact array. The checker
compares a measured alternative with the intended list and emits ARL009 at `info` severity when they
differ. The matrix still counts the valid alternative as a pass. Four FastMCP Python releases chose
the string in all nine ambiguous cases, for 36 such passes. The paired JSON cases preserved the array.

The detector matches recorded branch order, shape and reference placement. It ignores descriptive
annotations and skips additional constraints. The [AWS Pricing and LitRadar replays](validation/string-or-list.md)
use the original input schemas separately from these reduced scenarios.

## Expectations

Each case gives its input and the basis for the expected value. Expectations reflect the project's reading of
JSON Schema and the client documentation. They are separate from MCP protocol requirements.

- **Declared types.** For a `string` property, text such as `123`, `true`, `null` or `{}` should arrive
  unchanged as a string. For an integer, boolean, array or object, the client should decode valid input.
- **Equivalent schemas.** A local `$ref` has the expectation of the referenced schema.
  `{"type":["array","object"]}` and `{"anyOf":[{"type":"array"},{"type":"object"}]}` accept the same values,
  so paired cases use the same expected arguments.
- **Ambiguous unions.** For `null` with `string | null` or `42` with `integer | string`, multiple interpretations
  can be valid. Informational cases explicitly list the alternatives and record which one arrived.
- **Scalar unions.** FastMCP's `test_non_string_union_parses_json` expects raw text for scalar inputs such as
  `42` in an `integer | array` union. The suite applies that documented behavior to equivalent `anyOf` and
  `type` array forms. This extension is a scoring decision.
- **Raw JSON.** The expected value is the supplied JSON payload. A rounded integer differs from the original.
  A rejection can count as a documented limitation if the case explicitly records it.

## Classification

| Status | Rule |
| --- | --- |
| PASS | A `tools/call` arrived with the expected arguments or an accepted alternative. |
| FAIL | The arguments differed, the client contacted the fixture and exited without a call, or it rejected valid arguments before connecting in a case linked to a known issue. |
| DOCUMENTED_LIMITATION | The outcome matched the specific documented rejection or argument values recorded for that client. Other deviations remain subject to the normal rules. |
| UNSUPPORTED | The client has no equivalent invocation style. |
| ERROR | A timeout, startup problem or unexplained exit without contacting the fixture prevented a reliable measurement. |

The comparison distinguishes booleans from numbers and strings from all other types. Numerically equal
integers and floats compare equal. Once a call arrives, the comparison scores its arguments independently
of how the CLI handles the server's response.

## Verification performed

- [The verifier](scripts/verify_results.py) reads scenario expectations, recorded arguments and invocation
  metadata independently of the runner's comparison code. It reproduced all 1,755 statuses in the
  21 December 2026 snapshot from recorded data. A separate rerun of the 13 versions in the
  16 December snapshot reproduced every status and captured value.
- [The test suite](tests/) covers fixture behavior, strict comparison, classification, checker rules,
  evidence, report rendering, the CLI and the GitHub Action. Client integration tests require installed clients.
- [The reproduction script](scripts/reproduce.sh) runs the clients and compares case identities, statuses
  and captured arguments against the newest snapshot. Timing and other environment metadata can vary.
- Historical cases link relevant upstream reports. Examples include FastMCP [#5594](https://github.com/PrefectHQ/fastmcp/issues/5594)
  and [#6010](https://github.com/PrefectHQ/fastmcp/issues/6010), mcporter [#515](https://github.com/openclaw/mcporter/issues/515)
  and Inspector [#3075](https://github.com/modelcontextprotocol/inspector/issues/3075).
  Some observed failures have no matching upstream report.

### Browser checker

The browser checker embeds rule descriptions, measured cases and full-precision JSON text from the same
matrix as the CLI. Its [parity tests](tests/test_web_engine.py) compare the JavaScript and Python reports
across the saved corpus, controls, type combinations and individual version selections. The checker
matches top-level patterns locally. Only the original matrix runs execute clients. External references
are never fetched. Older browsers without JSON source context can round very large schema bounds.
Use the Python CLI when exact numeric constraints matter on those browsers.

## Known limitations

- The suite covers CLI tool arguments over stdio. It excludes HTTP, model behavior, server-side validation,
  signature display and other MCP features.
- The cases deliberately exercise edge conditions. Pass and failure counts depend on the chosen inputs.
  Documentation citations can refer to a newer release than the version under test.
- A single invalid tool definition can affect a whole `tools/list` response. Inspector 1.0.9 failed on a
  boolean `true` property and also failed the adjacent empty-schema case. A separate [isolated control](scenarios/empty-subschemas.json)
  measures the empty schema on its own.
- `check-server` matches top-level parameter patterns against packaged evidence. The [corpus check](validation/RESULTS.md)
  counts predictions on saved schemas. Separate examples cover [AWS, EKS and Sequential Thinking](validation/CONFIRMATIONS.md)
  and [LitRadar filters](validation/string-or-list.md). There is no independent label for every field, so the checks
  cannot establish precision, recall or population prevalence.

## Source revision of results

`environment.git_commit` records the lab checkout's HEAD at run time. `environment.git_dirty` records whether
`git status --porcelain` listed changes. For a dirty run, HEAD alone cannot reconstruct the working tree.
Reports and packaged evidence can be rebuilt later from the saved measurements.

| Snapshot | Lab revision | Notes |
| --- | --- | --- |
| [408 results](results/history/2026-12-13T123431Z.json) | `ec7192b` | Clean run before publication. The snapshot's `git_commit_note` records an author and path rewrite and the corresponding revised commit. |
| [496 results](results/history/2026-12-13T132409Z.json) | `8080a7d` | Clean run, version 0.2.0. |
| [710 results](results/history/2026-12-13T135528Z.json) | `5a76cd1` | Clean run, version 0.3.0. |
| [1,089 results](results/history/2026-12-14T222346Z.json) | `63c5977` | Clean run with FastMCP TypeScript and 28 new explicit JSON cases. |
| [1,188 results](results/history/2026-12-14T235026Z.json) | `64bfcd8` | Clean runner checkout with the [12-version configuration](https://github.com/noamn99/agent-reliability-lab/blob/278d790a4ab05abe015f857ac054810d4138b8f6/clients.toml) passed via `--config`. Normalized the linked installation path in mcporter diagnostics to `<repo>`. |
| [1,287 results](results/history/2026-12-16T092357Z.json) | `fe5204b` | Client refresh with FastMCP Python 4.2.10 and FastMCP TypeScript 1.19.1. The checkout included updated pins. |
| [1,521 results](results/history/2026-12-16T160327Z.json) | `779a1e5` | Working tree with the new string-or-list scenario. Use the 0.5.0 files to reproduce the additional 234 measurements. |
| [1,638 results](results/history/2026-12-18T125757Z.json) | `9344031` | Added MCP Inspector 2.20.0. |
| [1,755 results](results/history/2026-12-21T154203Z.json) | `744985c` | Added FastMCP TypeScript 1.20.0. This is the 0.6.0 snapshot. |

Between the 496- and 710-result snapshots, the eight entries labeled fixes in `arl diff` reflect a scoring
change. Two scalar `type` array cases on four FastMCP releases moved from FAIL to DOCUMENTED_LIMITATION
with unchanged arguments.

The [two FastMCP pull request runs](results/upstream-prs/) record `git_dirty: true` at lab revision
`5a76cd1`. The tested FastMCP builds reported revisions `4c31863` (#6932) and `3c4c526` (#6955).
Their captures are separate from the release matrix.
