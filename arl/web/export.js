// Only built-in examples and known client selections can travel in a link.
// An own-schema link starts with an empty editor and never supplies JSON.
// The schema itself is only used for the user's local tools.json download.
const ARLExport = (() => {
  "use strict";
  const examples = {
    areas: { area: { anyOf: [{ $ref: "#/$defs/Areas" }, { type: "null" }] } },
    codes: { code: { type: ["string", "integer"] } },
    fixed: { code: { anyOf: [{ type: "string" }, { type: "integer" }] } },
    ref: { options: { $ref: "#/$defs/Options" } },
    count: { count: { $ref: "#/$defs/Count" } },
    typed: { count: { $ref: "#/$defs/Count", type: "integer" } },
    boolean: { value: true },
    clean: { code: { type: "string" } }
  };
  const hasExample = name => Object.prototype.hasOwnProperty.call(examples, name);
  function exampleTool(name) {
    if (!hasExample(name)) return null;
    const inputSchema = { type: "object", properties: examples[name] };
    if (name === "areas") {
      inputSchema.$defs = { Areas: { anyOf: [{ type: "string" }, { type: "array", items: { type: "string" } }] } };
      return { name: "search_articles", inputSchema };
    }
    if (name === "ref") inputSchema.$defs = { Options: { type: "object" } };
    if (name === "count" || name === "typed") {
      inputSchema.$defs = { Count: { type: "integer", minimum: 0 } };
      return { name: "tree_ops", inputSchema };
    }
    return { name: "lookup", inputSchema };
  }
  function knownTarget(value, clients) {
    if (value === "all" || value === "latest") return true;
    if (!/^[a-z][a-z0-9-]*@[0-9]+(?:\.[0-9]+)*$/.test(value)) return false;
    const [name, version] = value.split("@");
    return Object.prototype.hasOwnProperty.call(clients, name) && clients[name].includes(version);
  }
  function exampleLink(name, target, clients) {
    if (!hasExample(name) || !knownTarget(target, clients)) return null;
    const fragment = new URLSearchParams({ example: name });
    if (target !== "latest") fragment.set("client", target);
    return "https://noamn99.github.io/agent-reliability-lab/check.html#" + fragment;
  }
  function decodeExample(hash, clients) {
    const params = new URLSearchParams(hash.slice(1));
    const blank = params.get("own") === "1";
    const name = blank ? "custom" : params.get("example"), target = params.get("client") || "latest";
    if (!blank && !hasExample(name)) return null;
    return { name, target: knownTarget(target, clients) ? target : "latest", expired: !knownTarget(target, clients) };
  }

  // Wrap the original text to preserve large integers and the spelling of 1.0.
  function prepare(text) {
    const data = ARL.parse(text);
    if (data && typeof data === "object" && !Array.isArray(data)) {
      if ("inputSchema" in data) return { tools: [data], file: "[" + text + "]" };
      if (data.type === "object" && !("tools" in data) && !("result" in data))
        return { tools: [{ name: "tool", inputSchema: data }], file: '[{"name":"tool","inputSchema":' + text + '}]' };
    }
    return { tools: data, file: text };
  }

  function workflow(sha, target, clients) {
    if (!/^[0-9a-f]{40}$/.test(sha) || !knownTarget(target, clients)) return null;
    return `name: Check MCP tool schemas
on: [pull_request, workflow_dispatch]
permissions:
  contents: read

jobs:
  compatibility:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1
        with:
          persist-credentials: false
      - uses: noamn99/agent-reliability-lab@${sha}
        with:
          schema: tools.json
          clients: "${target}"
          fail-on: none
`;
  }
  return Object.freeze({ examples, exampleTool, exampleLink, decodeExample, prepare, workflow });
})();
