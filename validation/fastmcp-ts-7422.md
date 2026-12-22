# When a valid input changes on the way to a tool

FastMCP TypeScript accepted the string `"007"` and sent the number `7`. The tool allowed either type.
The [CLI patch](https://github.com/PrefectHQ/fastmcp/pull/7422) preserves the caller's choice
when an explicit JSON value already has one of the types listed alongside `string`.

FastMCP [merged the fix](https://github.com/PrefectHQ/fastmcp/commit/6a4e589945f886864433370dc6e6d743e0dcc8f0) on 22 December 2026.
The comparison uses the original pull request revision and its base. The separate [release matrix](../README.md#matrix-results)
includes TypeScript releases through 1.20.0 in the 0.6.0 snapshot. All four of those releases sent `7` for `"007"`.

[Explore the recordings](https://noamn99.github.io/agent-reliability-lab/fastmcp-7422.html) · [Inspect all 99 pairs](fastmcp-ts-7422.json) · [See the 28 union cases](../scenarios/json-string-unions.json) · [Replay script](fastmcp_ts_7422.py)

## What changed

Both local source builds made a single successful call per case. The recorder compared the arguments
sent in `tools/call` against the acceptable values in the scenario. The two informational cases matched
in both builds. These selected cases measure behavior. They cannot establish how often users encounter it.

| Result | Before | With the patch |
| --- | ---: | ---: |
| Matches in the 28 JSON string union cases | 14 | 28 |
| Matches in the other 71 cases | 65 | 65 |
| Total matching calls | 79 | 93 |

All 14 improvements are in `--input-json` calls. The other 85 calls had the same arguments on both builds.
The six remaining differences involve two [large integers](../scenarios/large-numbers.json) and four
[values intended as text](../scenarios/string-edge-cases.json). The patch leaves those paths unchanged.

| JSON input | Allowed types | Before | With patch |
| --- | --- | --- | --- |
| `"007"` | string, integer | `7` | `"007"` |
| `false` | boolean, string | `"false"` | `false` |
| `{"k":1}` | object, string | `"[object Object]"` | `{"k":1}` |
| `null` | string, null | `"null"` | `null` |

## Two additional input schemas

These were checked separately with the local recorder. Neither contributes to the 99-case total.

- With the [agent-browser 0.45.1 input schema](https://noamn99.github.io/agent-reliability-lab/agent-browser-headers.html), an object containing `Accept-Language` arrived as `"[object Object]"` on the base build. The patched build passed the object intact. Both preserved the JSON-encoded string. This checks the recorded arguments only. [A separate test by Pablo-aps](https://github.com/vercel-labs/agent-browser/discussions/2990#discussioncomment-20426809) confirmed the encoded string reached Chrome using the published 1.19.0 client.
- With the [Sequential Thinking schema](CONFIRMATIONS.md#explicit-json-booleans-in-sequential-thinking), three flags arrived as the string `"false"` on the base build and the boolean `false` with the patch. The server recorded the arguments without running the original tool.

## Reproduce the comparison

The recordings use Linux, Node.js 24.24.0 and Python 3.12.16.
The [base](https://github.com/PrefectHQ/fastmcp/tree/e8edbccad826440c4b25731bef9c9fd43b840a8f)
and [pull request revision](https://github.com/noamn99/fastmcp/tree/e898f27b52757d6d1adf7fb5f74609ea50864eb0)
both report version 1.19.0. Use the commit IDs to distinguish them. The lab's published matrix still uses released clients.

From the lab root, use the [scenario set from this run](https://github.com/noamn99/agent-reliability-lab/tree/850674b3fd5acb6324daa1ffcb56b4a7fb66ffce/scenarios).
The commands below build each revision in a separate temporary directory. Review the source before building it.

```bash
(
  set -e
  work=$(mktemp -d)
  git clone https://github.com/PrefectHQ/fastmcp.git "$work/before"
  git -C "$work/before" checkout --detach e8edbccad826440c4b25731bef9c9fd43b840a8f
  git clone https://github.com/noamn99/fastmcp.git "$work/after"
  git -C "$work/after" checkout --detach e898f27b52757d6d1adf7fb5f74609ea50864eb0
  for side in before after
  do
    (cd "$work/$side/ts" && npm ci --ignore-scripts && npm run build)
    python -m validation.fastmcp_ts_7422 "$side" "$work/$side/ts/dist/cli/index.cjs"
  done
)
```

A successful replay means the 99 captured argument objects match that build's recording, including known differences.
The script also checks the tool name, exit code and number of calls. OpenAI Codex assisted with the patch and these checks.
