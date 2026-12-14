# When the last argument loses

A user sets `--tags=blue`, then overrides it with `--no-coerce --tags=red`.
MCPorter 0.18.0 exits successfully, but the tool receives `{"tags":["blue"]}`.
The earlier value comes back when the CLI converts the input to match the tool's array schema.

[Proposed fix in MCPorter #554](https://github.com/openclaw/mcporter/pull/554) · [Recorded inputs and outputs](mcporter-554.json) · [Replay script](mcporter_554.py)

## What should the tool receive?

Try each replacement on its own. If the first flag has been overwritten, removing it
should leave the call unchanged. The recorder captures the arguments in JSON-RPC
`tools/call` before the server validates them.

| Input after the tool name | Original `tags` | Patched `tags` |
| --- | --- | --- |
| `--tags=blue --no-coerce --tags=red` | `["blue"]` | `"red"` |
| `--tags=blue --raw-strings --tags=red` | `["blue"]` | `"red"` |
| `--tags=blue tags=red` | `["blue"]` | `"red"` |
| `--no-coerce --tags=red` | `"red"` | `"red"` |
| `--raw-strings --tags=red` | `"red"` | `"red"` |
| `tags=red` | `"red"` | `"red"` |
| `--tags=blue --tags=red` | `["red"]` | `["red"]` |
| `--tags=blue --args '{"tags":"red"}'` | `"red"` | `"red"` |

**If the server requires an array**, a raw string can still fail validation.
For the array in this example, pass `--tags=red` once or use `--args '{"tags":["red"]}'`.
The patch clears the earlier conversion hint when the key is overwritten. It preserves
the ordinary repeated-flag behavior.

## Check the recording offline

From the lab root with Python 3.11 or later, print the three differences. This reads the
saved file and requires no packages or network access.

```bash
python -m validation.mcporter_554
```

## Reproduce with the published package

On Linux with Node.js 24 and Python 3.11+, install the one client and compare it with the original capture.
After installation, all calls run against a temporary local stdio server.

```bash
npm_config_ignore_scripts=true python -m arl install --target mcporter@0.18.0
python -m validation.mcporter_554 --client .clients/mcporter-0.18.0/node_modules/.bin/mcporter --expect before
```

A successful `--expect before` run **reproduces the bug**. Use `--expect after` to check a candidate fix.
The script fails if the client calls the wrong tool, skips or duplicates a call, changes the
arguments, or returns an unexpected exit code.

## Compare the two source builds

Both builds report version 0.18.0. The comparison pins [base 8d15349](https://github.com/openclaw/mcporter/commit/8d1534952e4ce93cc2e9a3cc87a59b4bff2cc685)
and [patch 21dc1f5](https://github.com/openclaw/mcporter/pull/554/commits/21dc1f5612a5c32a3cb4be1bdd599ebf53f47a3d).
Run from the lab root with Git, Node.js 24 and pnpm 10.34.6 installed.

```bash
set -e
work=$(mktemp -d)
git clone --no-checkout https://github.com/openclaw/mcporter.git "$work/src"
git -C "$work/src" fetch origin refs/pull/554/head
git -C "$work/src" worktree add --detach "$work/before" 8d1534952e4ce93cc2e9a3cc87a59b4bff2cc685
git -C "$work/src" worktree add --detach "$work/after" 21dc1f5612a5c32a3cb4be1bdd599ebf53f47a3d
for side in before after; do
  (cd "$work/$side" && pnpm install --frozen-lockfile --ignore-scripts && pnpm build)
  python -m validation.mcporter_554 --client "$work/$side/dist/cli.js" --expect "$side" --matrix
done
```

The two local builds differed on three of eight focused calls. With `--matrix`, both matched
the same 71 additional cases, including 69 passes and two documented refusals of oversized
integers. The shared rows are stored once. This comparison uses the [lab scenarios at 8377678](https://github.com/noamn99/agent-reliability-lab/tree/837767834b33dfba02d57ff750b1a7621c9e6e5f/scenarios).
These runs are separate from the 710 observations in the release report.
