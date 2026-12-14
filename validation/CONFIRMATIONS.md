# Live confirmations on real schemas

Some findings were also checked live. The real tool schema from `validation/schemas/` was served by the
recording fixture (`arl/fixture_server.py <tools.json> <capture.jsonl>`). The client was then invoked as a user would invoke it,
and the `tools/call` arguments were read from the capture. These runs were done on 2026-12-13 and are not part of the automated suite.

| Server / tool.parameter | Rule | Client | Input | Arguments received | Matches prediction |
| --- | --- | --- | --- | --- | --- |
| awslabs.aws-pricing-mcp-server 1.1.3 / get_pricing.output_options | ARL001 | fastmcp 4.2.9 | `output_options={"pricing_terms":["OnDemand"]}` | `"{\"pricing_terms\":[\"OnDemand\"]}"` (string) | yes (predicted affected) |
| awslabs.aws-pricing-mcp-server 1.1.3 / get_pricing.output_options | ARL001 | mcporter 0.18.0 | same | `{"pricing_terms": ["OnDemand"]}` (object) | yes (predicted unaffected) |
| awslabs.eks-mcp-server 0.2.6 / get_pod_logs.since_seconds | ARL004 | fastmcp 4.0.11 | `since_seconds=60` | `"60"` (string) | yes (predicted affected) |
| awslabs.eks-mcp-server 0.2.6 / get_pod_logs.since_seconds | ARL004 | fastmcp 4.1.8 | same | `60` (integer) | yes (predicted unaffected) |
| awslabs.eks-mcp-server 0.2.6 / get_pod_logs.since_seconds | ARL004 | fastmcp 4.2.9 | same | `60` (integer) | yes (predicted unaffected) |

The fastmcp CLI exited 1 after the pricing call. The cause was that the fixture returns no `structuredContent` for tools that declare an
`outputSchema`; this happens after the arguments were sent and does not affect the captured arguments.

Reproduce one row (paths relative to the repository, clients installed with `arl install`):

```bash
python - <<'EOF'
import json
d = json.load(open("validation/schemas/awslabs.aws-pricing-mcp-server.json"))
json.dump([t for t in d["tools"] if t["name"] == "get_pricing"], open("/tmp/tools.json", "w"))
EOF
echo '{"mcpServers":{"s":{"command":"python","args":["arl/fixture_server.py","/tmp/tools.json","/tmp/cap.jsonl"]}}}' > /tmp/mcp.json
.clients/fastmcp-4.2.9/bin/fastmcp call /tmp/mcp.json get_pricing service_code=AmazonEC2 'output_options={"pricing_terms":["OnDemand"]}' --json
grep tools/call /tmp/cap.jsonl
```

## Explicit JSON booleans in Sequential Thinking

The [saved input schema](schemas/modelcontextprotocol__server-sequential-thinking.json) for
`@modelcontextprotocol/server-sequential-thinking` 2.2.1 declares `isRevision`, `needsMoreThoughts`
and `nextThoughtNeeded` as `["boolean","string"]`. Each was sent as the boolean `false`.
A second pass replaced just those type lists with equivalent `anyOf` branches.

| Client | Original schema, each flag | With anyOf, each flag |
| --- | --- | --- |
| FastMCP TypeScript 1.18.2 | `"false"` (string) | `false` (boolean) |
| FastMCP Python 4.2.9 | `false` | `false` |
| mcporter 0.18.0 | `false` | `false` |
| MCP Inspector CLI 2.19.0 | `false` | `false` |

All eight calls passed JSON Schema validation. Only the original TypeScript call changed
the supplied arguments. This confirms ARL008 at the receiving end of the CLI transport.
The fixture uses the saved input schema, echoes the arguments and omits the original output
contract. It does not execute the real server or measure how it handles these strings.

After installing the default clients and test dependencies, run
`python -m validation.replay_string_unions` from the repository root.
These eight calls are separate from the matrix totals.
