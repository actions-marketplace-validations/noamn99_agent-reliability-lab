# Does a client upgrade change what your tool receives?

[Compare the same input in two FastMCP releases](https://noamn99.github.io/agent-reliability-lab/check.html#example=count&client=fastmcp%404.2.9)

Both commands succeeded. With the same tool schema and `count=5`, the recording server
got `{"count":"5"}` in [4.2.9](https://noamn99.github.io/agent-reliability-lab/#r-fastmcp-4_2_9-schema-refs-ref-integer)
and `{"count":5}` in [4.2.10](https://noamn99.github.io/agent-reliability-lab/#r-fastmcp-4_2_10-schema-refs-ref-integer).
The tool expected an integer. The only change was the client version.

## Try it on your own tool

1. Open the example and select **View 4.2.10 results**. The warning disappears with the same input.
2. Select **Check my own schema**. Paste a tool or a full `tools/list` response, or select **Open JSON file**.
   To get the response with FastMCP Python 4.2.9 or 4.2.10, run `fastmcp list ./mcp.json --json` in your
   terminal with the path to a trusted server configuration. The CLI may start or contact that server.
   Paste only the JSON output. Keep the configuration and credentials private. The checker runs in your browser.
3. Under **Client versions**, choose one measured release of the CLI you use. Select **Check schema**.
   An older release is compared with the newest measured one. The newest is compared with its predecessor.
4. Look for an affected field. Switch between releases and inspect the recordings before deciding whether
   to change the client or the schema. The recordings use lab inputs. A clean check covers only measured
   patterns. The browser does not invoke your tools.
5. On your next upgrade, repeat with the same file. For an advisory pull request check, expand
   **Use this check in your project**. Review any downloaded file for private content before committing it.
   The exported check uses the selected target and pins the lab revision. Refresh that pin for new measurements.

**Did the comparison change your decision?** [Share feedback on GitHub](https://github.com/noamn99/agent-reliability-lab/issues/new?template=upgrade-check.yml).

The form asks what you tried, which client you used and what you decided. An unchanged plan helps too.
If you check another upgrade or add the check to CI, a short comment on your original issue is enough.
Your GitHub username and answers will be public. Leave out schemas, tool names, logs and private project details.
The checker never attaches your input or results to the form.

## When changing the client leaves a finding in place

[Try two areas in one search](https://noamn99.github.io/agent-reliability-lab/check.html#example=areas&client=fastmcp%404.2.10).
Both versions sent one string for a list written as `key=value`. Both preserved the array with
`--input-json`. ARL009 describes that choice. [See the two LitRadar fields](string-or-list.md).

## Replay a real input schema

The [AWS Pricing 1.1.3 tool listing](schemas/awslabs.aws-pricing-mcp-server.json) defines the optional
`get_pricing.output_options` field as a reference to an object or null. Both versions ran locally against
a recorder serving the saved input schema. Neither called AWS. The recorder echoes arguments and omits the original
output contract. A separate JSON Schema check validated each captured request.

| FastMCP Python | Input | Value received | Valid request | CLI exit |
| --- | --- | --- | --- | --- |
| 4.2.9 | Filter by OnDemand | `"{\"pricing_terms\":[\"OnDemand\"]}"` (string) | No | 0 |
| 4.2.10 | Filter by OnDemand | `{"pricing_terms":["OnDemand"]}` (object) | Yes | 0 |
| 4.2.9 | Omit the filter | Field absent | Yes | 0 |
| 4.2.10 | Omit the filter | Field absent | Yes | 0 |

All four calls used `service_code=AmazonEC2`. The two filtered calls added
`output_options={"pricing_terms":["OnDemand"]}`. These four observations are separate from the matrix.
The upstream change is [FastMCP #6932](https://github.com/PrefectHQ/fastmcp/pull/6932).

The full saved schema also includes `region`, which allows a string or an array of strings.
Both versions show an informational ARL009 there. In a separate replay, both clients sent
`region=["us-east-1","us-west-2"]` as a single string and preserved both regions with
`--input-json '{"service_code":"AmazonEC2","region":["us-east-1","us-west-2"]}'`.

From a checkout with Python 3.11+ and uv, the first two commands use the bundled data offline.
The remaining commands install the pinned clients and repeat the local calls.

```bash
schema=validation/schemas/awslabs.aws-pricing-mcp-server.json
python -m arl check-server --schema "$schema" --clients fastmcp@4.2.9
python -m arl check-server --schema "$schema" --clients fastmcp@4.2.10

uv venv .venv
uv pip install --python .venv/bin/python -r requirements-dev.lock
.venv/bin/python -m arl install --target fastmcp@4.2.9 --target fastmcp@4.2.10
.venv/bin/python -m validation.replay_pricing_upgrade
```
