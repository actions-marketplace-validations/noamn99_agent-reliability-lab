# Third-party notices for the validation corpus

The [validation fixtures](validation/schemas/) contain MCP `tools/list` responses used to test interoperability. The [capture manifest](validation/corpus.json) records the package versions, commands and file paths. Each package name below opens the captured JSON. The version links to the corresponding npm or PyPI release.

| Captured schema | Release | Project | License and notices |
| --- | --- | --- | --- |
| [`@modelcontextprotocol/server-everything`](validation/schemas/modelcontextprotocol__server-everything.json) | [2.4.1](https://www.npmjs.com/package/@modelcontextprotocol/server-everything/v/2.4.1) | [Source](https://github.com/modelcontextprotocol/servers) | [MCP transition](licenses/mcp-servers-LICENSE.txt) |
| [`@modelcontextprotocol/server-memory`](validation/schemas/modelcontextprotocol__server-memory.json) | [2.2.3](https://www.npmjs.com/package/@modelcontextprotocol/server-memory/v/2.2.3) | [Source](https://github.com/modelcontextprotocol/servers) | [MCP transition](licenses/mcp-servers-LICENSE.txt) |
| [`@modelcontextprotocol/server-filesystem`](validation/schemas/modelcontextprotocol__server-filesystem.json) | [2.4.3](https://www.npmjs.com/package/@modelcontextprotocol/server-filesystem/v/2.4.3) | [Source](https://github.com/modelcontextprotocol/servers) | [MCP transition](licenses/mcp-servers-LICENSE.txt) |
| [`@modelcontextprotocol/server-sequential-thinking`](validation/schemas/modelcontextprotocol__server-sequential-thinking.json) | [2.2.1](https://www.npmjs.com/package/@modelcontextprotocol/server-sequential-thinking/v/2.2.1) | [Source](https://github.com/modelcontextprotocol/servers) | [MCP transition](licenses/mcp-servers-LICENSE.txt) |
| [`@notionhq/notion-mcp-server`](validation/schemas/notionhq__notion-mcp-server.json) | [2.6.2](https://www.npmjs.com/package/@notionhq/notion-mcp-server/v/2.6.2) | [Source](https://github.com/makenotion/notion-mcp-server) | [MIT](licenses/notion-LICENSE.txt) · [OpenAPI MIT](licenses/notion-openapi-LICENSE.txt) |
| [`@playwright/mcp`](validation/schemas/playwright__mcp.json) | [0.0.87](https://www.npmjs.com/package/@playwright/mcp/v/0.0.87) | [Source](https://github.com/microsoft/playwright-mcp) | [Apache-2.0](licenses/playwright-LICENSE.txt) |
| [`@upstash/context7-mcp`](validation/schemas/upstash__context7-mcp.json) | [4.9.9](https://www.npmjs.com/package/@upstash/context7-mcp/v/4.9.9) | [Source](https://github.com/upstash/context7) | [MIT](licenses/context7-LICENSE.txt) |
| [`chrome-devtools-mcp`](validation/schemas/chrome-devtools-mcp.json) | [1.16.0](https://www.npmjs.com/package/chrome-devtools-mcp/v/1.16.0) | [Source](https://github.com/ChromeDevTools/chrome-devtools-mcp) | [Apache-2.0](licenses/chrome-devtools-LICENSE.txt) |
| [`mcp-server-time`](validation/schemas/mcp-server-time.json) | [2026.12.5](https://pypi.org/project/mcp-server-time/2026.12.5/) | [Source](https://github.com/modelcontextprotocol/servers/tree/main/src/time) | MIT per PyPI¹ |
| [`mcp-server-git`](validation/schemas/mcp-server-git.json) | [2026.12.11](https://pypi.org/project/mcp-server-git/2026.12.11/) | [Source](https://github.com/modelcontextprotocol/servers/tree/main/src/git) | [MIT](licenses/mcp-git-fetch-LICENSE.txt) |
| [`mcp-server-fetch`](validation/schemas/mcp-server-fetch.json) | [2026.12.11](https://pypi.org/project/mcp-server-fetch/2026.12.11/) | [Source](https://github.com/modelcontextprotocol/servers/tree/main/src/fetch) | [MIT](licenses/mcp-git-fetch-LICENSE.txt) |
| [`awslabs.aws-documentation-mcp-server`](validation/schemas/awslabs.aws-documentation-mcp-server.json) | [1.2.8](https://pypi.org/project/awslabs.aws-documentation-mcp-server/1.2.8/) | [Source](https://github.com/awslabs/mcp) | [Apache-2.0](licenses/aws-LICENSE.txt) · [NOTICE](licenses/aws-documentation-NOTICE.txt) |
| [`awslabs.cloudwatch-mcp-server`](validation/schemas/awslabs.cloudwatch-mcp-server.json) | [0.3.2](https://pypi.org/project/awslabs.cloudwatch-mcp-server/0.3.2/) | [Source](https://github.com/awslabs/mcp) | [Apache-2.0](licenses/aws-LICENSE.txt) · [NOTICE](licenses/cloudwatch-NOTICE.txt) |
| [`awslabs.aws-pricing-mcp-server`](validation/schemas/awslabs.aws-pricing-mcp-server.json) | [1.1.3](https://pypi.org/project/awslabs.aws-pricing-mcp-server/1.1.3/) | [Source](https://github.com/awslabs/mcp) | [Apache-2.0](licenses/aws-LICENSE.txt) · [NOTICE](licenses/aws-pricing-NOTICE.txt) |
| [`awslabs.eks-mcp-server`](validation/schemas/awslabs.eks-mcp-server.json) | [0.2.6](https://pypi.org/project/awslabs.eks-mcp-server/0.2.6/) | [Source](https://github.com/awslabs/mcp) | [Apache-2.0](licenses/aws-LICENSE.txt) · [NOTICE](licenses/eks-NOTICE.txt) |
| [`awslabs.dynamodb-mcp-server`](validation/schemas/awslabs.dynamodb-mcp-server.json) | [2.1.12](https://pypi.org/project/awslabs.dynamodb-mcp-server/2.1.12/) | [Source](https://github.com/awslabs/mcp) | [Apache-2.0](licenses/aws-LICENSE.txt) · [NOTICE](licenses/dynamodb-NOTICE.txt) |

## Credits and release details

- **MCP reference servers on npm** — Copyright (c) 2024-2025 Model Context Protocol a Series of LF Projects, LLC. All four releases ship the same [license](licenses/mcp-servers-LICENSE.txt). It describes the transition from MIT to Apache-2.0, identifies contributions that retain MIT terms and includes a separate notice for documentation.
- **MCP Git and Fetch** — Copyright (c) 2024 Anthropic, PBC. Both wheels ship the same [MIT license](licenses/mcp-git-fetch-LICENSE.txt).
- **Notion** — Copyright (c) 2025 Notion Labs, Inc. The package also carries a [separate MIT notice](licenses/notion-openapi-LICENSE.txt) for its vendored fork of [OpenAPI MCP Server](https://github.com/snaggle-ai/openapi-mcp-server), copyright (c) 2025 Jan Wilmake.
- **Playwright MCP** — Copyright (c) Microsoft Corporation.
- **Context7** — Copyright (c) 2021 Upstash, Inc.
- **Chrome DevTools MCP** — The npm release identifies Google LLC as the author.
- **AWS Labs MCP servers** — Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved. The five packages share the same license text and each ships a distinct notice linked above.

¹ **MCP Time** — [PyPI](https://pypi.org/project/mcp-server-time/2026.12.5/) and the [project metadata](https://github.com/modelcontextprotocol/servers/blob/main/src/time/pyproject.toml) list MIT and credit Mariusz “maledorak” Korzekwa. Neither the wheel nor the source archive includes a standalone license file. The release README refers to the [repository license](https://github.com/modelcontextprotocol/servers/blob/main/LICENSE), reproduced [here](licenses/mcp-servers-LICENSE.txt). A separate release-specific copyright notice could not be verified.

The local copies preserve the upstream license and notice texts, with line endings standardized to LF. Identical texts are shared across releases.
