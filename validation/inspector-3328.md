# What reaches an MCP tool when a JSON string looks like a number?

[Inspector issue #3328](https://github.com/modelcontextprotocol/inspector/issues/3328) reports that MCP Inspector 2.19.0 rewrites some strings passed via `--tool-args-json`. This independent reproduction adds a precision check and a comparison of three equivalent nullable schemas.

**The same field refused a large JSON number but silently rounded the quoted text.** Inspector's [CLI reference](https://github.com/modelcontextprotocol/inspector/blob/dc851bb7bbddcc0d156059fc68a421f3b6d5d56c/clients/cli/README.md#L139-L140) describes the raw JSON flag as preserving values and recommends quoting oversized integers. The field type matters.

| Schema for v | Raw JSON input | Inspector 2.19.0 sent |
| --- | --- | --- |
| integer | `{"v":9007199254740993}` | No call, exit 1 |
| integer | `{"v":"9007199254740993"}` | `{"v":9007199254740992}`, exit 0 |
| string | `{"v":"9007199254740993"}` | `{"v":"9007199254740993"}` |
| integer or string, type list | `{"v":"9007199254740993"}` | `{"v":"9007199254740993"}` |
| integer or null, anyOf | `{"v":"abc"}` | `{"v":null}` |
| integer or null, type list | `{"v":"abc"}` | `{"v":null}` |
| integer or null, oneOf | `{"v":"abc"}` | `{"v":"abc"}` |

A quoted integer is a string. The six changed inputs deliberately conflict with their field schemas. This tests whether the raw JSON option transmits the supplied value, refuses it, or changes it. It does not imply the server should accept an invalid input. In the nullable example, changing the string to `null` can turn an invalid request into a valid one.

For large identifiers, when you control the schema, use a string field and send a string. When the schema requires an integer beyond the safe range, check the exact received value with the client you intend to use.

## Recorded outcomes

On 14 December 2026 the lab ran 13 cases on each of three CLI versions against the same local stdio recorder on Linux with Node 24.24.0 and Python 3.12.16. Results were stable on repeat. Each invocation uses the same tool and property name. Only the schema and JSON value vary across cases.

| Client | Raw JSON option | Preserved | Changed | Refused |
| --- | --- | ---: | ---: | ---: |
| MCP Inspector 2.19.0 | `--tool-args-json` | 6 | 6 | 1 |
| mcporter 0.18.0 | `--args` | 12 | 0 | 1 |
| FastMCP 4.2.9 | `--input-json` | 13 | 0 | 0 |

These are transport outcomes in one focused experiment, separate from the 710 observations in the main report. The two refusals occurred on the unquoted oversized integer. The recorder captures the JSON-RPC call before schema validation. A preserved input can still fail validation at a real server.

## Reproduce

Run these commands from the root of this repository with Python 3.11+ and Node.js 24+ on Linux or macOS.
The recorded run used Agent Reliability Lab 0.3.1. The installer downloads the three pinned clients.

```bash
python -m arl install --target inspector@2.19.0 --target mcporter@0.18.0 --target fastmcp@4.2.9
PYTHONPATH=. python validation/inspector_3328.py > observed.json
```

[Runner](inspector_3328.py) · [39 observations and 37 captured calls](inspector-3328.json)

Use a JSON reader that preserves integer precision. The exact digits in the file can differ from what a JavaScript-based viewer shows.
