# Release notes

## 0.6.0 · 22 December 2026

- [Explore 99 recorded calls](https://noamn99.github.io/agent-reliability-lab/fastmcp-7422.html) from two local FastMCP TypeScript builds. [FastMCP merged #7422](https://github.com/PrefectHQ/fastmcp/pull/7422) after the [patch preserved 14 more JSON inputs](validation/fastmcp-ts-7422.md), including the string `"007"`. These source builds are separate from the 1,755 release measurements.
- Add optional field coverage to the CLI and Action. Show the difference between rule matches and 21 advisory examples. Include a local replay command that uses saved input schemas and an echo server.
- Compare measured versions of one MCP client with `check-server --baseline` or the Action's `baseline` input. Existing findings remain in JSON. Only new or more severe cases count toward the failure policy.
- Keep improvements, resolutions and missing measurements separate. Review each matched case, including two cases for a single parameter that change in opposite directions.
- Generate an offline comparison report and a Markdown table from saved schemas. The existing matrix job produces both when it runs.
- Check that each local replay sent the selected example value, even if the recorder echoed a different input perfectly.
- Bundle 1,755 measurements across 15 versions. MCP Inspector 2.20.0 and FastMCP TypeScript 1.20.0 add 234 observations. All 1,521 shared results retain their status and recorded arguments.

## 0.5.0 · 16 December 2026

- See when a list reaches a tool as one string. [Compare two recordings](https://noamn99.github.io/agent-reliability-lab/check.html#example=areas&client=fastmcp%404.2.10) or [replay the LitRadar filters](validation/string-or-list.md).
- Add ARL009 to the CLI, browser and GitHub Action. It marks an allowed string interpretation as information. Default and warning thresholds continue to pass on that finding alone.
- Measure nine schema forms with both `key=value` and explicit JSON. All 1,287 existing outcomes and captured values stayed the same. The 234 additional measurements bring the total to 1,521 across 13 client versions.
- Include FastMCP Python 4.2.10 and FastMCP TypeScript 1.19.1 in the packaged evidence. Compare adjacent client releases in the browser or open a saved JSON file locally.
- Show the AWS Pricing `region` advisory separately from the `output_options` warning that cleared in 4.2.10.

## 0.4.0 · 15 December 2026

- Check tool schemas in the browser using the same measurements as the CLI. Open a recorded call or try the leading-zero example with an equivalent schema.
- Export a schema for the CLI and download a workflow pinned to the revision behind the hosted checker. The workflow reports findings without blocking a pull request.
- Keep the Action working in repositories that contain their own `arl.py` or `json.py`. Relative input and report paths still resolve in the project directory.
- Refresh the example Action pin to include ARL008 and FastMCP TypeScript 1.19.0.
- Compare FastMCP TypeScript 1.18.2 and 1.19.0 on the same 99 cases. All captured values and statuses matched between the two releases. The v0.3.1 tag predates this client.
- Measure FastMCP TypeScript independently from FastMCP Python, including raw JSON and key/value calls.
- Add 28 explicit JSON cases and ARL008 for type lists containing string. Compare the captured values against equivalent `anyOf` inputs.
- Include a replay of three boolean fields from the Sequential Thinking input schema.

## 0.3.1 · 13 December 2026

- Compare outcomes across versions of a single client in the offline report. The totals now include all five unsupported cases.
- Restrict schema advice to measured patterns. Flag new-release regressions even when an older release drops out of the matrix.
- Check every combination of case and version, raw calls and client subtotals before updating the evidence.
- Validate installed packages and Action outputs against the recorded controls. Keep the matrix job read-only. Scheduled refreshes and Pages deployment require separate opt-ins.
- Document the sources and notices for all 16 schema fixtures.

The checked-in measurements are the 0.3.0 snapshot. This patch changes the checks, reporting and automation around those measurements. The original tags remain intact. Use `@v0.3.1` for the updated Action.

## 0.3.0 · 13 December 2026

Added MCP Inspector CLI, paired union cases and the 710-observation snapshot across ten measured client versions.
