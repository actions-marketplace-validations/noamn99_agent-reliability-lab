# Agent Reliability Lab

**What does your MCP server actually receive when someone types a tool argument?**

Agent Reliability Lab runs pinned versions of FastMCP for Python and TypeScript, mcporter and the MCP Inspector CLI against a local
stdio server. It records the JSON values in each `tools/call`. The `arl check-server` command uses those
measurements to flag compatibility risks in your tool schemas.

**[Check your own FastMCP schema](https://noamn99.github.io/agent-reliability-lab/check.html#own=1&client=fastmcp%404.2.9)** · [Explore the report](https://noamn99.github.io/agent-reliability-lab/) · [Try it offline](#try-it-offline) · [GitHub Action](#github-action) · [Matrix results](#matrix-results) · [Upgrade examples](#upgrade-examples) · [Methodology](METHODOLOGY.md)

### How a string lost its leading zeros

A tool accepted either a string or an integer. I sent `{"v":"007"}` to two published versions of the
FastMCP TypeScript CLI. Both commands exited successfully. Here is what the server recorded.

| Release | Received by the tool | Cases passed |
| --- | --- | ---: |
| [1.20.0](https://noamn99.github.io/agent-reliability-lab/#r-fastmcp-ts-1_20_0-json-string-unions-integer-text-first) | `{"v":7}` | 97 / 117 |
| [1.21.0](https://noamn99.github.io/agent-reliability-lab/#r-fastmcp-ts-1_21_0-json-string-unions-integer-text-first) | `{"v":"007"}` | 111 / 117 |

All 14 improvements involved explicit JSON input. The six remaining failures were in other scenarios.
FastMCP [merged my fix](https://github.com/PrefectHQ/fastmcp/pull/7422) on 22 December 2026.
[Compare these releases on your own tool](https://noamn99.github.io/agent-reliability-lab/check.html#own=1&client=fastmcp-ts%401.20.0) or [view the full matrix](#matrix-results).

I also tested [two local source builds](validation/fastmcp-ts-7422.md) on an earlier, smaller suite.
[Explore those 99 calls](https://noamn99.github.io/agent-reliability-lab/fastmcp-7422.html) to see the change from 79 to 93 matches.

### Check a client upgrade

[Try the same tool on FastMCP 4.2.9 and 4.2.10](https://noamn99.github.io/agent-reliability-lab/check.html#example=count&client=fastmcp%404.2.9).
Both commands succeeded. The server received `"5"` before the upgrade and `5` after it.
I’m looking for three FastMCP CLI users to compare releases on a tool they maintain.
**[Check your own FastMCP schema](https://noamn99.github.io/agent-reliability-lab/check.html#own=1&client=fastmcp%404.2.9)** opens an empty editor to compare 4.2.9 with the newest measured release.
Open a JSON file or paste a tool's input schema, then choose **Check schema**. Your input stays in your browser.
[Share your decision in three choices](https://github.com/noamn99/agent-reliability-lab/issues/new?template=upgrade-check.yml) or [replay the AWS Pricing example](validation/upgrade-check.md).
The feedback form is public. Please leave out schemas, tool names and logs.

Use [`--baseline`](#compare-two-measured-releases) to fail CI only when a client upgrade introduces or worsens a finding.
[Generate an offline report](validation/client-comparisons.md#generate-the-offline-report) to compare 48 ordered release pairs across 16 saved server packages in the 27 December snapshot.

### Send two filters as a list

[Compare the two recorded calls](https://noamn99.github.io/agent-reliability-lab/check.html#example=areas&client=fastmcp%404.2.10).
FastMCP Python 4.2.9 and 4.2.10 sent different values depending on how the caller supplied the two areas.

| Bash arguments | Value recorded for `area` |
| --- | --- |
| `'area=["finance","marketing"]'` | `"[\"finance\",\"marketing\"]"` (one string) |
| `--input-json '{"area":["finance","marketing"]}'` | `["finance","marketing"]` (two strings in an array) |

Both requests pass this schema. If you mean a list, use `--input-json`. For a single area, `area=finance`
works as written. ARL009 marks the string interpretation as **info**. On its own, this finding passes
both the default `error` threshold and `--fail-on warning`. [Replay the AWS Pricing and LitRadar examples](validation/string-or-list.md)
to see why the difference matters for regions and journal IDs.

### See a value change

Open the [leading zeros example](https://noamn99.github.io/agent-reliability-lab/check.html#example=codes).
The first example accepts a string or an integer. In the [recorded call](https://noamn99.github.io/agent-reliability-lab/#r-fastmcp-ts-1_19_0-json-string-unions-integer-text-first),
FastMCP TypeScript 1.19.0 turned `"007"` into `7`. Both values satisfy the schema.
Choose **Try the anyOf fix** to compare the [equivalent schema](https://noamn99.github.io/agent-reliability-lab/check.html#example=fixed).
You can also try an [object reference](https://noamn99.github.io/agent-reliability-lab/check.html#example=ref)
or a [boolean schema](https://noamn99.github.io/agent-reliability-lab/check.html#example=boolean).
**Copy example link** shares a built-in example and client selection. It disappears when you edit the input.

[Try `count=5` with FastMCP Python 4.2.9](https://noamn99.github.io/agent-reliability-lab/check.html#example=count&client=fastmcp%404.2.9).
With just a local `$ref`, the server received `{"count":"5"}`. Choose **Try explicit integer type**
to add `"type":"integer"` alongside the reference. In a separate local run of the same version
the server received `{"count":5}`. Both commands exited successfully.

[Compare the agent-browser header recordings](https://noamn99.github.io/agent-reliability-lab/agent-browser-headers.html).
Switch between an object and a JSON string for the same language header. Four clients made eight calls to a local
recorder using the input schema from agent-browser 0.45.1. The page shows the exact arguments each client sent.

To repeat these measurements from a checkout, install the four versions shown on the page and save the
[pinned catalog](https://raw.githubusercontent.com/vercel-labs/agent-browser/d0f06133e8e30f699c6ac7d435e4dd04c899beea/packages/@agent-browser/sandbox/mcp-tools.json)
as a local file. Run `python -m validation.replay_agent_browser_headers /path/to/mcp-tools.json`.
The script verifies the input schema and compares all eight calls with the stored results. It starts no browser.

Paste a tool, a standalone object input schema, a list of tools, `{"tools": [...]}` or a JSON-RPC
`tools/list` response. You can also open a local JSON file up to 2 MiB.
The checker matches top-level parameter patterns against bundled measurements. It runs in your browser
without uploading your input, fetching references or calling tools. Open [report/check.html](report/check.html)
from a checkout to use it offline. A clean result covers only the measured patterns.

### Take the check into your project

After a successful check, expand **Use this check in your project**. Download `tools.json`
and review it for private content before committing. The export preserves your input, including
metadata. It wraps a single tool or object schema in the list the CLI accepts.

The [hosted checker](https://noamn99.github.io/agent-reliability-lab/check.html) also offers
`mcp-check.yml`. Place it in `.github/workflows/` and put `tools.json` in the repository root.
The workflow uses the selected clients and pins the Action to the commit behind the page.
It reports findings on pull requests without blocking them. Refresh the saved schema when your
tools change. See [GitHub Action](#github-action) to change the failure threshold.

## Try it offline

From a checkout with Python 3.11+, run the checker on a saved AWS Pricing tool schema.
This needs no third-party packages, network access or AWS credentials.

```bash
python -m arl check-server --schema validation/schemas/awslabs.aws-pricing-mcp-server.json --clients fastmcp@4.2.9
python -m arl check-server --schema validation/schemas/awslabs.aws-pricing-mcp-server.json --clients fastmcp@4.2.10
```

The first check flags `ARL001` on `get_pricing.output_options`. That warning clears on 4.2.10.
Both checks also show `ARL009` for `get_pricing.region`. For two regions, pass an explicit array
in `--input-json`. This informational finding leaves the default exit status unchanged.

We [replayed the input schema](validation/upgrade-check.md#replay-a-real-input-schema) from `awslabs.aws-pricing-mcp-server` 1.1.3
on the recording server and passed `output_options={"pricing_terms":["OnDemand"]}` to both clients.

| Client | JSON value received for `output_options` | Type |
| --- | --- | --- |
| FastMCP 4.2.9 | `"{\"pricing_terms\":[\"OnDemand\"]}"` | String |
| FastMCP 4.2.10 | `{"pricing_terms":["OnDemand"]}` | Object |

A server expecting an object can reject the first call. The replay measured the arguments before
response handling and made no AWS calls.

## Check your MCP server

Use Python 3.11+ and Git in a fresh virtual environment. Save `tools.json` from the
[browser checker](https://noamn99.github.io/agent-reliability-lab/check.html) or use your own snapshot.

```bash
python -m pip install git+https://github.com/noamn99/agent-reliability-lab
arl --version
arl check-server --schema tools.json
```

`--schema` accepts a tool list, an object with a `tools` key or a JSON-RPC `tools/list` response.
To capture a schema from a trusted local server, use `--cmd`. It starts the supplied command,
requests `tools/list` and checks the schema without invoking your tools.

```bash
arl check-server --cmd "python my_server.py" --dump-tools tools.json
arl check-server --schema tools.json --clients fastmcp@4.2.9 --fail-on warning
```

| Option | Meaning |
| --- | --- |
| `--clients latest` | Newest **measured** version of each client (default). Also accepts `all`, `fastmcp@all` or a measured version. |
| `--coverage` | Count fields with comparable recordings and show advisory examples. Does not change the failure policy. |
| `--baseline fastmcp@4.2.9` | Compare one candidate against an explicit measured release. Only regressions count toward the threshold. |
| `--format text\|markdown\|json` | Output format. Add `--json-output FILE` to save a JSON copy. |
| `--fail-on error\|warning\|info\|none` | Exit 1 for findings at or above this severity. Defaults to `error`. |
| `--github-summary`, `--github-annotations` | Write a GitHub Actions job summary and annotations. |

An **error** indicates a measured crash or rejection. A **warning** indicates an unexpected value.
**Info** flags a documented limitation or a valid but ambiguous input. In the list example,
`--fail-on warning` exits 0 and `--fail-on info` exits 1. A clean check means “No matching compatibility findings for the
targeted client versions.” It covers only the top-level parameter patterns in the rules below.

### Compare two measured releases

Run this example from the repository root with Python 3.11 or newer.

```bash
python -m arl check-server --schema validation/schemas/awslabs.aws-pricing-mcp-server.json \
  --baseline fastmcp@4.2.9 --clients fastmcp@4.2.10 --fail-on warning --coverage --json-output upgrade.json
```

With the 21 December measurements, `get_pricing.output_options` changes from a warning to a pass.
The pre-existing advisory on `region` stays in the candidate report. Only regressions generate annotations.
Reverse the versions to see the warning block the step. The JSON report remains available on policy failure.

The baseline must be pinned. With no candidate specified, the checker selects the newest measured
version of that same client. Each matched case is compared separately. Missing measurements are
inconclusive. A successful exit cannot establish compatibility for unmatched or inconclusive inputs.
With `--coverage`, this example has recordings for 27 of 28 fields. Nine match compatibility rules.
The remaining 18 have advisory examples only. Each field counts once, even if several values are available.
See [comparison semantics, examples and reports](validation/client-comparisons.md).

### GitHub Action

Save the workflow below as `.github/workflows/mcp-check.yml` in your project. Commit a
`tools.json` snapshot at the repository root or generate one in an earlier step.
The check reads the saved schemas without starting your server or installing MCP clients.
The default `latest` uses each client's newest measurement **at the pinned commit**.
The example pins an earlier revision with 15 client versions so you can reproduce the warning below.
The [27 December snapshot](#matrix-results) includes FastMCP TypeScript 1.21.0, which preserves the example value.
Updating the Action SHA can therefore change the outcome even if your schema stays the same.

```yaml
name: Check MCP tool schemas
on: [pull_request, workflow_dispatch]
permissions:
  contents: read

jobs:
  compatibility:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7
        with:
          persist-credentials: false
      - uses: noamn99/agent-reliability-lab@bea7511a26f51e76562e6e1380a3fdcd8ede4a49
        with:
          schema: tools.json
          fail-on: warning
```

<details>
<summary>Try a sample tools.json with one warning</summary>

```json
{
  "tools": [{
    "name": "lookup",
    "inputSchema": {
      "type": "object",
      "properties": {"code": {"type": ["string", "integer"]}}
    }
  }]
}
```

The example flags `lookup.code` with `ARL008`. With `fail-on: warning` the step
fails. Set `fail-on: none` for an advisory check. The equivalent `anyOf` form
clears this finding in the pinned version.

</details>

| Input | Default | How to use it |
| --- | --- | --- |
| `schema` | Empty | Path to saved JSON. Takes precedence over `cmd`. |
| `cmd` | Empty | A trusted local stdio server command. Supply either `schema` or `cmd`. |
| `clients` | `latest` | Latest measured versions. Use `all` or a space-separated selection such as `fastmcp@4.2.9 mcporter@all`. |
| `baseline` | Empty | Pin a release such as `fastmcp@4.2.9`. Compare it with one version of the same client. Only regressions count toward the threshold. |
| `coverage` | `"false"` | Include coverage by field. Advisory examples do not affect the threshold. |
| `fail-on` | `error` | Fail on `error`, `warning` or `info` and higher. Use `none` to report findings without failing. Invalid input still fails. |
| `publish-findings` | `"true"` | Write annotations and a job summary. Set to `"false"` to suppress both. |
| `json-report` | `arl-check-server.json` | Write the JSON report to this file in an existing directory. |
| `upload-artifact` | `"false"` | Set to `"true"` to retain the JSON as a workflow artifact. |
| `python-version` | `"3.12"` | Python runtime for the checker. Use Python 3.11 or newer. |

To compare two releases, add these inputs to the Action's `with` block.

```yaml
baseline: fastmcp@4.2.9
clients: fastmcp@4.2.10
coverage: "true"
```

[Comparison outputs](validation/client-comparisons.md#use-the-local-action) include
`regressions`, `resolved`, `inconclusive` and `matched`.
Set `coverage: "true"` to also receive `measured-fields` and `example-fields`.

The [action](action.yml) exposes `errors` and `warnings` as counts and `report` as the JSON file path.
For pull requests from forks, prefer a saved schema. The `cmd` option executes the supplied program
on the runner and needs its dependencies installed.

### Data and support

The checker reads saved schemas on the runner. It does not send them to the project maintainers.
Tool names, parameter names and paths can appear in the runner logs and reports. The
`publish-findings` switch controls annotations and the job summary only. Artifact upload is opt-in.
Review snapshots for private information before committing them. Programs started with `cmd`
can have their own network and logging behavior.

For help, [open an issue](https://github.com/noamn99/agent-reliability-lab/issues) with a minimal
synthetic schema, the Action revision and the client versions you selected. Omit credentials
and private data. The checker is available under the [MIT license](LICENSE).

## Matrix results

The [27 December 2026 snapshot](results/history/2026-12-27T172912Z.json) covers **16 client versions × 117 cases
in 11 scenarios**. Each row represents one release. Cases include deliberately difficult inputs, so these
counts describe the suite and do not estimate how often a client fails in production.

| Client version | Pass | Fail | Documented | Unsupported | Harness errors |
| --- | ---: | ---: | ---: | ---: | ---: |
| FastMCP Python 4.2.11 | 110 | 0 | 7 | 0 | 0 |
| FastMCP Python 4.2.10 | 106 | 4 | 7 | 0 | 0 |
| FastMCP Python 4.2.9 | 100 | 10 | 7 | 0 | 0 |
| FastMCP Python 4.1.8 | 96 | 14 | 7 | 0 | 0 |
| FastMCP TypeScript 1.21.0 | 111 | 6 | 0 | 0 | 0 |
| FastMCP TypeScript 1.20.0 | 97 | 20 | 0 | 0 | 0 |
| FastMCP TypeScript 1.19.1 | 97 | 20 | 0 | 0 | 0 |
| FastMCP TypeScript 1.19.0 | 97 | 20 | 0 | 0 | 0 |
| mcporter 0.20.1 | 115 | 0 | 2 | 0 | 0 |
| mcporter 0.18.0 | 115 | 0 | 2 | 0 | 0 |
| mcporter 0.17.2 | 115 | 2 | 0 | 0 | 0 |
| mcporter 0.16.1 | 109 | 8 | 0 | 0 | 0 |
| MCP Inspector CLI 2.21.0 | 115 | 0 | 2 | 0 | 0 |
| MCP Inspector CLI 2.20.0 | 115 | 0 | 2 | 0 | 0 |
| MCP Inspector CLI 2.19.0 | 115 | 0 | 2 | 0 | 0 |
| MCP Inspector CLI 1.0.9 | 63 | 12 | 0 | 42 | 0 |
| **1,872 results** | **1,676** | **116** | **38** | **42** | **0** |

A **fail** means the observed behavior differed from the case expectation. It does not imply upstream
confirmation. **Documented** counts specific limitations pinned to client documentation or source.
Inspector 1.0.9 lacks a raw JSON argument mode, accounting for all 42 **unsupported** cases.
The [21 December snapshot](results/history/2026-12-21T154203Z.json) covered a different set of releases.
Compare the same client and the same cases when assessing an upgrade.
The [string-or-list cases](scenarios/string-or-list.json) allow a string interpretation for `key=value`.
Those choices are passes in the matrix and informational findings in the checker.

Open the [interactive report](https://noamn99.github.io/agent-reliability-lab/#cases) or view `report/index.html` offline.
Choose a client and select **Different outcomes** to compare statuses across that client’s releases.
Select a status badge to inspect the command, expected arguments and captured arguments.

[Download the report data (JSON)](https://noamn99.github.io/agent-reliability-lab/results.json) · [Snapshot history](results/history/) · [Scoring rules](METHODOLOGY.md#classification)

### When a valid JSON value changes

FastMCP TypeScript 1.19.0, 1.19.1 and 1.20.0 sent `"007"` as `7` for `["string","integer"]` and `{"k":1}` as
`"[object Object]"` for `["object","string"]`. In each case the new value still satisfies the
schema. The CLI changed 14 of the [28 explicit JSON inputs](scenarios/json-string-unions.json).
FastMCP TypeScript 1.21.0, FastMCP Python 4.2.11, mcporter 0.20.1 and MCP Inspector CLI 2.21.0 preserved all 28.

With the [Sequential Thinking input schema](validation/CONFIRMATIONS.md#explicit-json-booleans-in-sequential-thinking),
three boolean flags arrived as `"false"` through the TypeScript CLI in an earlier replay. All four clients preserved
the booleans after changing those type lists to equivalent `anyOf` branches. The recording server
checked the inputs only. [FastMCP #7422](https://github.com/PrefectHQ/fastmcp/pull/7422)
closed [the original issue](https://github.com/PrefectHQ/fastmcp/issues/7386).
On the [patched source build](validation/fastmcp-ts-7422.md), all 28 explicit JSON cases matched.
The fix preserves values that already satisfy the allowed types. Integer-only fields can still convert `"42"` to `42`.

```bash
python -m arl check-server --schema validation/controls/json-string-union.json --clients fastmcp-ts@1.19.0
```

### Upgrade examples

These comparisons use the same test inputs across the releases in the snapshot.

| Input and schema | Earlier release | Later release |
| --- | --- | --- |
| `count=5` for an integer defined via `$ref` | FastMCP 4.2.9 sent `"5"` | FastMCP 4.2.10 sent `5` |
| `maybe_int=null` for a nullable integer | FastMCP 4.1.8 exited without a call | FastMCP 4.2.9 sent JSON `null` |
| `[1]` for an `anyOf` union of array and object | FastMCP 4.1.8 sent the string `"[1]"` | FastMCP 4.2.9 sent the array `[1]` |
| `9007199254740993` as an integer in a JSON payload | mcporter 0.17.2 rounded it to `9007199254740992` | mcporter 0.18.0 rejected the call |
| `id=12345678901234567890` for a string | Inspector 1.0.9 sent the number `12345678901234567000` | Inspector 2.19.0 preserved the string `"12345678901234567890"` |

**Schema choice matters.** Given the same `v=[1]` input, FastMCP 4.2.9 sent
[a string](https://noamn99.github.io/agent-reliability-lab/#r-fastmcp-4_2_9-unions-and-nullables-type-array-array-object-array)
for `{"type":["array","object"]}` and
[an array](https://noamn99.github.io/agent-reliability-lab/#r-fastmcp-4_2_9-unions-and-nullables-anyof-array-object-array)
for the equivalent `anyOf` schema. See the [paired cases](scenarios/unions-and-nullables.json)
and [FastMCP issue #7378](https://github.com/PrefectHQ/fastmcp/issues/7378).

**Large IDs need a round-trip check.** Above `2^53 - 1`, JavaScript numbers cannot represent every integer
exactly. In the [large-number cases](scenarios/large-numbers.json), mcporter 0.14.3, 0.16.1 and 0.17.2
rounded `2^53 + 1` in raw JSON and sent it as a string with `key=value`. mcporter 0.18.0 and Inspector 2.19.0
rejected both inputs. If the API allows it, carry IDs as decimal strings end to end and verify that the
client preserves every digit. The [string ID case](scenarios/string-edge-cases.json) shows why even the
declared string type needs testing on older clients.

### What happens when the input conflicts with the schema?

In a [separate experiment with 39 observations](validation/inspector-3328.md), MCP Inspector 2.19.0
refused the JSON number `9007199254740993` for an integer field. Quoting it produced a string that
conflicted with the schema. The CLI then sent the rounded number `9007199254740992` and exited successfully.
A string field preserved all the digits. The experiment includes the replay script and captured calls.
These cases are separate from the matrix totals.

### Pull request comparisons

**MCPorter sent the discarded value.** In 0.18.0, `--tags=blue --no-coerce --tags=red` sent
`["blue"]` and exited successfully. With the [proposed fix](https://github.com/openclaw/mcporter/pull/554),
the tool received `"red"`, just as it did with the replacement alone.
[Replay the eight calls](validation/mcporter-554.md) and check the 71 other cases that stayed unchanged.

Two separate FastMCP builds were compared with 4.2.9 on the same 71 cases. These builds are excluded from the release totals.

- [#6932](https://github.com/PrefectHQ/fastmcp/pull/6932) at `4c31863` passed the six previously failing
  `$ref` cases. The [recorded run](results/upstream-prs/pr-6932.json) had 60 passes, 4 failures and 7 documented limitations.
- [#6955](https://github.com/PrefectHQ/fastmcp/pull/6955) at `3c4c526` passed the boolean property schema case.
  The [recorded run](results/upstream-prs/pr-6955.json) had 55 passes, 9 failures and 7 documented limitations.

## Checker rules

Each rule maps a top-level parameter pattern to one or more measured cases. The checker predicts how the
targeted clients may handle your schema. The matrix runs the actual clients against test schemas.

| Rule | Parameter pattern | Example from the snapshot |
| --- | --- | --- |
| ARL001 | Local `$ref` without a sibling `type` | FastMCP 4.2.9 sent text for six cases, including a nullable object ([#6929](https://github.com/PrefectHQ/fastmcp/issues/6929)). |
| ARL002 | Boolean `true` as a property schema | FastMCP 4.2.9 crashed before the call ([#6954](https://github.com/PrefectHQ/fastmcp/issues/6954)). |
| ARL003 | `anyOf` or `oneOf` combining a number or integer with a boolean | FastMCP sent the tested scalar values as text. |
| ARL004 | Nullable integer, number, boolean, object or array | FastMCP 4.0.11 sent `"60"` for a nullable integer in the EKS replay. |
| ARL005 | Integer with a potentially unsafe range or ID-like name | mcporter 0.17.2 rounded the raw JSON integer in the example above. |
| ARL006 | `type` array combining a number or integer with a boolean | FastMCP sent the tested scalar values as text. |
| ARL007 | `type` array combining array and object, or integer and array | FastMCP 4.2.9 sent container values as text. |
| ARL008 | Raw JSON for a string and one other type | FastMCP TypeScript 1.18.2 and 1.19.0 sent `"007"` as `7` in a string/integer union. |
| ARL009 | String or list of strings, including a nullable local reference | FastMCP Python sent the list as a single string for key=value. Explicit JSON preserved both entries. |

For a **plain object reference**, adding `"type":"object"` alongside `$ref` passed on all fifteen versions
in [`ref-with-type-sibling`](scenarios/schema-refs.json). The nullable AWS Pricing example has a different
schema. The [input replay](validation/upgrade-check.md) covers both client versions.

### Validation and scope

The [schema corpus](validation/RESULTS.md) covers 16 server packages, 205 tools and 655 top-level parameters.
On 27 December, the latest measured releases produced one informational finding on
`get_pricing.region` and no warnings or errors across the saved schemas. The three Sequential Thinking
warnings from the 21 December check still appear when you include older releases.
The AWS Pricing warning on `output_options` cleared on FastMCP 4.2.10. Both 4.2.9 and 4.2.10
also produced an informational finding on `get_pricing.region` when the example intended two regions.
The [latest generated validation table](validation/RESULTS.md) tracks later refreshes.

[Manual replays](validation/CONFIRMATIONS.md) use the saved input schemas on a local fixture.
The remaining fields lack independent labels, so the corpus cannot establish precision, recall or
prevalence. Coverage is limited to CLI tool arguments over stdio. HTTP, model behavior and production
server-side validation are outside this suite.

## Reproduce the matrix

Use Python 3.11+ and Node.js 24+. The script downloads the pinned client packages and test dependencies.
[uv](https://github.com/astral-sh/uv) is optional.

```bash
./scripts/reproduce.sh
```

The script runs the clients, checks the recorded statuses with an [independent verifier](scripts/verify_results.py),
renders the report, runs the tests and checks the schema corpus. To inspect the existing data without
installing clients, run the verifier or compare two saved snapshots.

```bash
python scripts/verify_results.py --matrix
python -m arl diff results/history/2026-12-14T222346Z.json results/history/2026-12-14T235026Z.json
```

Add `--fail-on-regression` to `arl diff` to exit 1 for regressions in matching cases or in a newly added
release compared with its predecessor. Classification changes can affect this comparison. See
[the snapshot notes](METHODOLOGY.md#source-revision-of-results).

### Refresh and publication

Set the Actions repository variable `ARL_AUTO_REFRESH=true` to check PyPI and npm daily at 06:17 UTC.
The [compatibility workflow](.github/workflows/compatibility-matrix.yml) runs the full matrix only when
it detects a new stable release. It commits measurements and reports after verification.

To test the release check on `main` without changing the repository or site, choose **Run workflow**
and enable **Check releases without running the matrix or publishing**. Leaving this unchecked forces
a full run even if no versions have changed.

For a public repository, configure GitHub Pages to use GitHub Actions. The [report workflow](.github/workflows/pages.yml)
verifies and publishes the committed snapshot when you push report or measurement changes to `main`.
To publish directly from a matrix refresh, also set `ARL_PUBLISH_PAGES=true`. The local report works offline.

## Related projects and contributions

[Model Context Protocol conformance](https://github.com/modelcontextprotocol/conformance) tests protocol behavior.
[canimcp](https://github.com/blues/canimcp) catalogs client features. This project measures how CLI inputs reach tools.

See [CONTRIBUTING.md](CONTRIBUTING.md) to add a client, scenario or rule. The code is MIT licensed.
Redistributed tool schemas retain their [upstream licenses](validation/corpus.json).
See [third-party notices](THIRD_PARTY_NOTICES.md) for attribution.
