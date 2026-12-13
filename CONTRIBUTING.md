# Contributing

Thanks for helping. The most useful contributions are new scenarios that come from real interoperability problems, and
adapters for more MCP clients.

## Development

```bash
uv venv .venv && uv pip install --python .venv/bin/python -r requirements-dev.lock
.venv/bin/python -m arl install --matrix
.venv/bin/python -m pytest -q
```

## Adding a scenario

1. Create `scenarios/<id>.json` with `id`, `title`, `description`, `tools` (MCP tool definitions) and `cases`.
2. Each case needs:
   - `id` and `title`;
   - `style`: `kv` with `args`, or `json` with `payload`;
   - `expect`: optional for `json` cases, where it defaults to the payload;
   - `basis`: one or two sentences explaining why this is the right wire value.
3. Ambiguous inputs use `accept` with every defensible reading, plus `"informational": true`.
4. Link upstream reports in `known_issues` (`{"<client>": ["<url>"]}`) or `related`.
5. `documented` limitations need a `reason` and a `source` link. They also need either `"observed": "rejected"` or `"observed_arguments": {...}`, so that any other deviation still fails.
6. Run `python -m arl run --scenario <id>` and check the captured wire values in `results/latest.json` before opening a PR.

Please don't add expectations reverse-engineered from a client's current output. If a case passes for every
client, that is a valid and useful result.

## Adding a client

Add an install routine and an argv builder in `arl/clients.py`, add the client to `clients.toml`, and add a
command-construction test in `tests/test_clients.py`. The client must be installable without credentials or paid services.

## Ground rules

- Use local fixtures only. Don't probe third-party systems, and don't add real credentials or production data.
- Report suspected bugs to the client's maintainers through their normal channels, and link the issue here.
