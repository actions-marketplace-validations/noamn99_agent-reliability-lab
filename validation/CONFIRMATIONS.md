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
