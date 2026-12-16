# Release notes

## 0.5.0 · 16 December 2026

- Show when a CLI turns a list of strings into one valid string. ARL009 gives information for a measured alternative and preserves the passing result.
- Compare key=value with explicit JSON on nine schema shapes in the CLI and the offline browser checker.
- Add 234 measurements across 13 client versions. The existing 1,287 results retain their statuses and received arguments.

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
