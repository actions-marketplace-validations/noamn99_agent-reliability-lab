# Compare two releases of one MCP client

Use a saved MCP tool list to check a proposed upgrade locally. All examples run from this checkout.
The schema checker and the corpus report use only the Python 3.11+ standard library and bundled observations.

## Run a check

```bash
python -m arl check-server --schema validation/schemas/awslabs.aws-pricing-mcp-server.json \
  --baseline fastmcp@4.2.9 --clients fastmcp@4.2.10 --fail-on info --coverage --json-output upgrade.json
```

With the December 21, 2026 measurements, this check exits 0 despite the pre-existing ARL009 advisory.
Use your own `tools.json` in place of the sample file. To test a rollback, exchange the two versions.
You can also compare different measured releases of `inspector`, `fastmcp-ts` or `mcporter`.

The CLI accepts one pinned baseline and one other measured version of the same client. Omit
`--clients` or select `latest` for the latest version in the bundled evidence for that client.
Pin both versions for a stable comparison. `--evidence results/history/2026-12-21T154203Z.json` replays the
historical pair even after the rolling matrix changes. Invalid input or an unmeasured release exits 2.

## Read the result

- A comparison is one tool parameter, one matching rule and one recorded case. Each parameter can match several cases.
- A regression moves to a higher severity. The order is pass, info, warning, error. A new advisory can block only at the info threshold.
- A resolution returns to a pass. Improvement lowers severity but leaves a finding. Unchanged means equal severity. The two recorded values may still differ.
- Missing, unsupported and errored measurements are inconclusive. The checker reports them separately. No matched cases means no assessment.
- Exit 1 requires at least one regression at or above the chosen threshold. The default is error. Use `--fail-on none` for an advisory run. An exit of 0 on its own makes no claim about coverage.
- The JSON root keeps all candidate findings. The `upgrade` object adds the two releases, a summary and per-case observations. Each side includes outcome, severity, measurement status, whether a call was sent and the lab arguments. The lab parameter names and values can differ from your server's.
- Treat JSON outputs and job summaries as project data. They can contain tool and field names, input paths and excerpts from schema descriptions. Avoid sharing private logs.

## Use the local Action

Use this step after checking out the Lab. In a separate repository, use the [pinned Action](../README.md#github-action) and point `schema` at a saved tool list in that repository.

```yaml
- name: Compare FastMCP releases
  id: compat
  uses: ./
  with:
    schema: validation/schemas/awslabs.aws-pricing-mcp-server.json
    baseline: fastmcp@4.2.9
    clients: fastmcp@4.2.10
    coverage: "true"
    fail-on: warning
    json-report: upgrade.json
    upload-artifact: "false"
```

The existing errors and warnings outputs count all candidate findings. In comparison mode, matched,
regressions, resolved and inconclusive count parameter and case combinations. Regressions includes
every severity. The threshold controls the exit code. Choose `publish-findings: "false"` to suppress
the job summary and annotations. On policy failure the JSON and counts are still written.

## Measure field coverage separately

Use `--coverage` with a single target, several measured clients or a baseline and candidate. This is opt-in.
In the Action, set `coverage: "true"` to receive `measured-fields` and `example-fields`. The latter is a subset
of the former. These fields are independent of the regression policy.

Each parameter counts once. Rule coverage takes precedence. For a field with no rule, the checker considers
21 advisory examples from the typed primitives, string edge cases and arrays scenarios. It requires an exact
supported shape after ignoring descriptive annotations. Integer and number bounds must allow the measured
value. String arrays must allow its length. Formats, enums, patterns, extra validation keywords and other
unmeasured shapes are excluded. The nullable string example accepts either null or the string "null".

The coverage summary counts a field only if at least one of its cases has a known result for every selected
release. This includes a known wrong value. An unmeasured release or unsupported input cannot substantiate
a comparison. Read the `coverage.fields` array for the matching and measured case IDs on each field.
The `coverage.examples` array groups observations by input, including sample values and any changes.
Examples are advisory because a matching schema cannot tell us which values a real caller supplies.

## Generate the offline report

```bash
python scripts/upgrade_report.py --html upgrades.html --summary upgrades.md
```

Open the HTML locally. The two selectors cover every ordered pair of measured releases within each client.
The severity control simulates the check across the saved corpus. The list filter changes the visible rows.
The export button saves all matches for the chosen pair. The Markdown report lists adjacent measured releases only.
The existing compatibility matrix workflow creates a seven-day HTML artifact and appends the table to its job summary
when the matrix runs. Its existing schedule and opt-in settings are unchanged.

The December 21 corpus has 16 server packages, 205 tools and 655 top-level parameters. Of those parameters,
33 match 10 rule cases in 59 combinations. Another 519 match advisory examples. For the two most recent
recorded FastMCP Python versions, 552 of 655 fields have comparable evidence. The 103 remaining fields have
no matching example. The number can be lower for other pairs. For example, Inspector 1.0.9 lacks a JSON
input mode used in three fields. Use the normal check without a baseline to view all findings.

## Replay the matched advisory fields on a local recorder

With the development dependencies and default client versions installed, run

```bash
python -m validation.replay_field_coverage --output field-replays.jsonl
python scripts/upgrade_report.py --replays field-replays.jsonl --html upgrades.html --summary upgrades.md
```

This optional validation selects one synthetic value per eligible field. It supplies other required arguments
to validate the complete input, then presents the original tool name and input schema to a local recorder.
It never imports the original server or calls the original tool. The report verifies that each sent value
matches its selected example before comparing it with the recorded value. It checks types and keeps
whole-call results separate from the selected fields. Replays are independent of the version
pair chosen in the report. The generated HTML contains the supplied values and recordings. Only include
the synthetic replay output intended for the report.

In the 21 December 2026 run, 519 selected fields on 176 tools reached the recorder as intended on each of
four clients. Two of 704 complete calls differed on one additional required argument. FastMCP Python 4.2.10
and TypeScript 1.20.0 passed text for the Sequential Thinking flag `nextThoughtNeeded=false`. The schema
allows both boolean and text. In a separate explicit JSON test, the Python client preserved false and the
TypeScript client sent text. Both preserved the boolean with an equivalent `anyOf` schema. Repeat that
control with `python -m validation.replay_string_unions`. No original service received the test values.

## Reproduce the two examples with real clients

The checker itself requires no installed client. The optional replays use four pinned FastMCP Python clients,
the development dependencies and a local recording server. They use synthetic inputs. The pricing example
uses a saved AWS Pricing input schema and makes no AWS requests.

```bash
python -m arl install --client fastmcp --matrix
python -m validation.replay_pricing_upgrade
python -m validation.replay_nullable_upgrade
```

In this checkout the matrix includes all four required releases. With 4.2.9, the pricing filter arrived as text.
With 4.2.10, it arrived as the expected object. Omitting the optional filter succeeded in both versions.
For a parameter typed as integer or null, 4.0.11 sent both inputs as strings. In 4.1.8 the integer arrived correctly,
while the client exited before sending the null case. Checking those cases separately preserves both observations.
