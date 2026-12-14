# Release notes

## Unreleased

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
