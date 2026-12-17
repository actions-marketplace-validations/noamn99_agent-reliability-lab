# When a list arrives as one string

[Compare two recorded calls in the browser](https://noamn99.github.io/agent-reliability-lab/check.html#example=areas&client=fastmcp%404.2.10).

If the tool accepts a string or an array of strings, both requests below can pass validation.
FastMCP Python 4.2.9 and 4.2.10 made the same choice on a local recording server.

| Intended input | With key=value | With an explicit JSON object |
| --- | --- | --- |
| Two regions in [AWS Pricing](schemas/awslabs.aws-pricing-mcp-server.json) | `"[\"us-east-1\",\"us-west-2\"]"` | `["us-east-1","us-west-2"]` |
| Two areas in [LitRadar](https://github.com/QianFuv/LitRadar/blob/e17107762be863227baff019e0db4c1c1da5cedb/apps/server/internal/mcp/tools.json) | `"[\"finance\",\"marketing\"]"` | `["finance","marketing"]` |
| Two journal IDs in LitRadar | `"[\"12\",\"34\"]"` | `["12","34"]` |

The server received one string in the middle column and two array elements on the right.
All 12 calls exited successfully. The examples used saved input schemas and a local recorder.
No AWS service, LitRadar installation or database was contacted.

### Example for a user who wants a list

In Bash, pass the full argument object to `--input-json`. Replace the configuration path and the
example database name with local values. The `--json` flag controls output.

```bash
fastmcp call mcp.json search_articles db=example limit=5 'area=["finance","marketing"]' --json
fastmcp call mcp.json search_articles --input-json '{"db":"example","limit":5,"area":["finance","marketing"]}' --json
fastmcp call mcp.json search_articles --input-json '{"db":"example","limit":5,"journal_id":["12","34"]}' --json
```

For a single value, `area=finance` or `journal_id=12` works as written. The
[documentation proposal](https://github.com/QianFuv/LitRadar/issues/1) includes the complete calls.

[LitRadar's input helpers](https://github.com/QianFuv/LitRadar/blob/e17107762be863227baff019e0db4c1c1da5cedb/apps/server/internal/mcp/input.go#L264-L285)
wrap a string as a single item. The [search parameter code](https://github.com/QianFuv/LitRadar/blob/e17107762be863227baff019e0db4c1c1da5cedb/apps/server/internal/mcp/input.go#L315-L333)
then checks each ID separately. In an isolated check of these helpers the literal list of IDs
failed the positive integer check. Two separate decimal strings passed.

### Replay with a local recorder

From the repository root, install the pinned clients once. Then run the AWS example or save the
linked LitRadar listing as a raw file and give its path to the optional second command.
The replay checks the Git blob ID before reading the LitRadar schema.

```bash
uv venv .venv
uv pip install --python .venv/bin/python -r requirements-dev.lock
.venv/bin/python -m arl install --target fastmcp@4.2.9 --target fastmcp@4.2.10
.venv/bin/python -m validation.replay_string_lists
.venv/bin/python -m validation.replay_string_lists --litradar /path/to/tools.json
```

### Interpretation

[ARL009](../scenarios/string-or-list.json) covers nine measured forms, including both orders of
the string and array branches, nullable and local-reference variants, and one mixed `oneOf`.
A literal string is allowed. The checker reports an informational finding when a recorded client
chose that reading. The separate JSON control requires the original array, including order.
The rule makes no claim about a live application or whether a particular user intended a list.
