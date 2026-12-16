// Browser counterpart to schema_util.py, rules.py and check.py. The release
// bundle supplies rule metadata and measured outcomes, never executable code.
const ARL = (() => {
  "use strict";
  const isObject = x => x !== null && typeof x === "object" && !Array.isArray(x);
  const own = (obj, key) => Object.prototype.hasOwnProperty.call(obj, key);
  const types = new Set(["integer", "number", "boolean", "array", "object", "string", "null"]);
  const branches = s => isObject(s) && Array.isArray(s.anyOf ?? s.oneOf) ? s.anyOf ?? s.oneOf : null;
  const nonNull = b => b.filter(s => s?.type !== "null");
  const MAX_HOPS = 16;

  // The optional JSON.parse reviver context preserves the original spelling
  // of bounds above 2^53 and distinguishes enum values like 1.0 from 1.
  // Symbols survive $ref sibling merges, but stay out of JSON and rule keys.
  const bounds = new Map(["minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum"]
    .map(key => [key, Symbol(key)]));
  const floats = Symbol("floating-point enum indices");
  function parse(text) {
    return JSON.parse(text, function (key, value, context) {
      if (typeof value !== "number" || !context?.source) return value;
      const decimal = /[.eE]/.test(context.source);
      if (bounds.has(key)) this[bounds.get(key)] = decimal ? null : context.source;
      if (Array.isArray(this) && decimal && Number.isInteger(value)) {
        if (!this[floats]) this[floats] = new Set();
        this[floats].add(Number(key));
      }
      return value;
    });
  }

  function validate(s, path, spend, depth = 0) {
    spend();
    if (depth > 64) throw new Error("Browser limit: 64 levels of schema nesting");
    if (typeof s === "boolean") return;
    if (!isObject(s)) throw new Error(path + " must be a schema object or boolean");
    if (own(s, "type")) {
      const t = Array.isArray(s.type) ? s.type : [s.type];
      if (!t.length || t.some(k => !types.has(k)) || new Set(t).size !== t.length)
        throw new Error(path + ".type must be a JSON type or a nonempty list of distinct JSON types");
    }
    if (own(s, "$ref") && typeof s.$ref !== "string") throw new Error(path + ".$ref must be a string");
    if (own(s, "enum") && !Array.isArray(s.enum)) throw new Error(path + ".enum must be a list");
    for (const k of ["properties", "$defs", "definitions"]) {
      if (!own(s, k)) continue;
      if (!isObject(s[k])) throw new Error(path + "." + k + " must be an object");
      for (const [name, child] of Object.entries(s[k]))
        validate(child, path + "." + k + "." + name, spend, depth + 1);
    }
    for (const k of ["anyOf", "oneOf"]) {
      if (!own(s, k)) continue;
      if (!Array.isArray(s[k]) || !s[k].length)
        throw new Error(path + "." + k + " must be a nonempty list of schemas");
      s[k].forEach((child, i) => validate(child, path + "." + k + "[" + i + "]", spend, depth + 1));
    }
  }

  function normalize(data, spend) {
    if (isObject(data?.result)) data = data.result;
    if (Array.isArray(data?.tools)) data = data.tools;
    if (!Array.isArray(data))
      throw new Error("expected a list of tools, an object with a 'tools' list, or a tools/list response");
    if (data.length > 500) throw new Error("Browser limit: 500 tools");
    let count = 0;
    data.forEach((tool, i) => {
      if (typeof tool?.name !== "string" || !tool.name.trim()) throw new Error("tool #" + i + " has no name");
      const path = "tool #" + i + " (" + tool.name + ").inputSchema";
      if (!isObject(tool.inputSchema) || tool.inputSchema.type !== "object")
        throw new Error(path + " must be an object schema with type 'object'");
      validate(tool.inputSchema, path, spend);
      count += Object.keys(tool.inputSchema.properties ?? {}).length;
      if (count > 5000) throw new Error("Browser limit: 5000 top-level parameters");
    });
    return data;
  }

  // Local pointers only. Never read a prototype, even for an explicit pointer
  // to a property named "__proto__" or "constructor".
  function pointer(root, ref, spend) {
    if (ref === "#") return root;
    if (!ref.startsWith("#/")) return;
    spend(Math.ceil(ref.length / 64));
    let node = root;
    for (const raw of ref.slice(2).split("/")) {
      let key = raw.replace(/~1/g, "/").replace(/~0/g, "~");
      if (Array.isArray(node) && /^\d+$/.test(key) && Number(key) < node.length) key = Number(key);
      else if (!isObject(node) || !own(node, key)) return;
      node = node[key];
    }
    return node;
  }

  function inspector(root, spend) {
    function deref(s) {
      const seen = new Set();
      while (isObject(s) && typeof s.$ref === "string" && seen.size < MAX_HOPS && !seen.has(s.$ref)) {
        const target = pointer(root, s.$ref, spend);
        if (target === undefined) break;
        seen.add(s.$ref);
        if (!isObject(target)) return target;
        spend(Object.keys(s).length + Object.keys(target).length);
        const { $ref, ...siblings } = s;
        s = { ...target, ...siblings };
      }
      return s;
    }

    function mayBeString(s, depth = 0) {
      spend();
      if (depth > MAX_HOPS) return true;
      if (s === false) return false;
      const x = deref(s);
      if (!isObject(x) || own(x, "$ref")) return true;
      const b = branches(x);
      if (b) {
        spend(b.length);
        return b.some(v => v?.type !== "null" && mayBeString(v, depth + 1));
      }
      if (Array.isArray(x.type)) {
        spend(x.type.length);
        return x.type.includes("string");
      }
      if (x.type != null) return x.type === "string";
      if (Array.isArray(x.enum)) {
        spend(x.enum.length);
        return x.enum.some(v => typeof v === "string");
      }
      return !own(x, "const") || typeof x.const === "string";
    }

    function declared(s) {
      const x = deref(s);
      if (!isObject(x)) return [];
      if (typeof x.type === "string") return [x.type];
      if (Array.isArray(x.type)) {
        spend(x.type.length);
        return x.type.filter(t => types.has(t));
      }
      if (!Array.isArray(x.enum)) return [];
      spend(x.enum.length);
      return [...new Set(x.enum.map((v, i) => v === null ? "null" : Array.isArray(v) ? "array"
        : Number.isInteger(v) && !x.enum[floats]?.has(i) ? "integer" : typeof v))];
    }
    return { deref, declared, mayBeString, resolve: ref => pointer(root, ref, spend) };
  }

  const prefix = "unions-and-nullables/";
  const nullable = new Map([
    ["integer", ["nullable-int-value", "nullable-int-null"]],
    ["object", ["object-or-null-object", "object-or-null-null"]],
    ["array", ["array-or-null-array", "array-or-null-null"]],
    ["number", ["nullable-number-value"]], ["boolean", ["nullable-boolean-value"]]
  ]);
  const scalar = new Set(["integer", "number", "boolean"]);
  const simple = new Set(["type", "title", "description", "default", "examples", "deprecated"]);

  function largeInteger(name, schema, { deref, declared }, spend) {
    let x = deref(schema);
    const b = branches(x);
    if (b) {
      spend(b.length);
      const rest = nonNull(b);
      if (rest.length !== 1) return;
      x = deref(rest[0]);
    }
    if (!isObject(x) || declared(x).filter(t => t !== "null").join() !== "integer") return;
    const lower = own(x, "minimum") ? "minimum" : "exclusiveMinimum";
    const upper = own(x, "maximum") ? "maximum" : "exclusiveMaximum";
    const min = x[lower], max = x[upper];
    if (typeof min === "number" && min < Number.MIN_SAFE_INTEGER)
      return "integer with minimum " + (x[bounds.get(lower)] ?? min) + " outside the safe integer range";
    if (typeof max === "number" && max <= Number.MAX_SAFE_INTEGER) return;
    if (x.format === "int64" || x.format === "uint64") return "integer with format " + x.format;
    if (typeof max === "number" && max > Number.MAX_SAFE_INTEGER)
      return "integer with maximum " + (x[bounds.get(upper)] ?? max) + " above 2^53";
    if (/^id$|_id$|^ids?_|snowflake|_ts$|timestamp_ns/i.test(name) || /(?:Id|ID)$/.test(name))
      return "integer parameter named like an identifier";
  }

  // Match only the shapes with measured cases. Cases are selected by name,
  // so changing the order of the evidence or rule metadata cannot change a hit.
  const annotations = new Set(["title", "description", "default", "examples", "deprecated"]);
  function listSignature(s, ctx, spend, depth = 0, allowRef = true) {
    if (depth > 4 || !isObject(s)) return "";
    const keys = Object.keys(s).filter(k => !annotations.has(k));
    spend(keys.length + 1);
    const child = b => listSignature(b, ctx, spend, depth + 1, allowRef);
    if (keys.length === 2 && s.type === "array" && own(s, "items"))
      return "array(" + child(s.items) + ")";
    if (keys.length !== 1) return "";
    const k = keys[0];
    if (k === "type" && ["string", "null", "number", "boolean"].includes(s.type)) return s.type;
    if (k === "$ref" && allowRef && typeof s.$ref === "string" && /^#\/\$defs\/[^/]+$/.test(s.$ref))
      return "ref(" + listSignature(ctx.resolve(s.$ref), ctx, spend, depth + 1, false) + ")";
    if ((k === "anyOf" || k === "oneOf") && Array.isArray(s[k]) && s[k].length >= 2 && s[k].length <= 4)
      return k + "(" + s[k].map(child).join(",") + ")";
    return "";
  }

  function detect(name, s, ctx, spend, listCases, emit) {
    const signature = listSignature(s, ctx, spend);
    if (own(listCases, signature)) emit("ARL009", signature, [listCases[signature]]);
    if (s === true) emit("ARL002", "property schema is the boolean 'true'");
    if (!isObject(s)) return;
    const { deref, declared, mayBeString } = ctx;
    const b = branches(s);
    const rest = b ? nonNull(b) : [s];
    const candidate = rest[0];
    const refOnly = isObject(candidate) && own(candidate, "$ref") && !own(candidate, "type");
    if (rest.length === 1 && refOnly && candidate.$ref.startsWith("#")) {
      const x = deref(candidate);
      if (x !== candidate && !mayBeString(x)) {
        const kinds = declared(x).filter(t => t !== "null");
        if (kinds.length === 1 && nullable.has(kinds[0])) {
          const key = b && kinds[0] === "object" ? "nullable-object" : kinds[0];
          emit("ARL001", candidate.$ref + " resolves to " + kinds[0], ["schema-refs/ref-" + key]);
        }
      }
    }

    if (b && !own(s, "type") && rest.length >= 2 && !rest.some(v => mayBeString(v))) {
      const groups = rest.map(declared);
      if (groups.every(group => group.length && group.every(t => scalar.has(t)))) {
        const pair = [...new Set(groups.flat())].sort().join(" | ");
        const ids = pair === "boolean | number" ? ["number-or-boolean-true", "number-or-boolean-number"]
          : pair === "boolean | integer" ? ["integer-or-boolean-int"] : [];
        if (ids.length) emit("ARL003", "union of " + pair, ids.map(id => prefix + id));
      }
    }
    const t = Array.isArray(s.type) ? s.type : [];
    const others = t.filter(k => k !== "null");
    if (t.includes("null") && others.length === 1 && nullable.has(others[0]))
      emit("ARL004", "type [" + others[0] + ", null]", nullable.get(others[0]).map(id => prefix + id));
    if (b && !own(s, "type") && rest.length === 1 && b.length > 1 && !refOnly && !mayBeString(candidate)) {
      const kinds = declared(candidate);
      if (kinds.length === 1 && nullable.has(kinds[0]))
        emit("ARL004", "anyOf [" + kinds[0] + ", null]", nullable.get(kinds[0]).map(id => prefix + id));
    }
    const integer = largeInteger(name, s, ctx, spend);
    if (integer) emit("ARL005", integer);

    const detail = "type [" + t.join(", ") + "]";
    if (others.length === 2 && others.includes("boolean") && others.every(k => scalar.has(k))) {
      const kind = others.find(k => k !== "boolean");
      emit("ARL006", detail, [prefix + "type-array-" + kind + "-boolean"]);
    }
    if (t.length !== 2) return;
    if (t.includes("array") && (t.includes("object") || t.includes("integer"))) {
      const pair = t.includes("object") ? "array-object-" : "integer-array-";
      const base = prefix + "type-array-" + pair;
      emit("ARL007", detail, [base + "array", base + (t.includes("object") ? "object" : "integer")]);
    }
    if (t.includes("string") && Object.keys(s).every(k => simple.has(k))) {
      const first = t[0] === "string";
      const kind = t[first ? 1 : 0];
      const base = "json-string-unions/" + kind;
      const ids = [base + (first ? "-first" : "-last")];
      if (first && (kind === "integer" || kind === "number")) ids.push(base + "-text-first");
      emit("ARL008", detail, ids);
    }
  }

  function parseTargets(specs, known) {
    const chosen = new Map();
    function add(name, version) {
      if (!own(known, name))
        throw new Error("unknown client '" + name + "' (known: " + Object.keys(known).sort().join(", ") + ")");
      const versions = known[name];
      if (!chosen.has(name)) chosen.set(name, new Set());
      const set = chosen.get(name);
      if (version === "all") versions.forEach(v => set.add(v));
      else if (!version || version === "latest") set.add(versions[versions.length - 1]);
      else if (versions.includes(version)) set.add(version);
      else throw new Error(name + "@" + version + " has no measured evidence (measured: " + versions.join(", ") + ")");
    }
    for (const raw of specs?.length ? specs : ["latest"]) {
      for (const part of raw.split(",")) {
        const spec = part.trim();
        if (!spec) continue;
        if (spec === "latest" || spec === "all") Object.keys(known).forEach(name => add(name, spec));
        else {
          const [name, ...tail] = spec.split("@");
          add(name, tail.join("@"));
        }
      }
    }
    // evidence.build has already sorted each client's versions by version_key.
    const targets = Object.fromEntries([...chosen].map(([name, set]) => [name, known[name].filter(v => set.has(v))]));
    if (!chosen.size || Object.values(targets).some(v => !v.length))
      throw new Error("select at least one measured client version");
    return targets;
  }

  const severity = new Map([["crash", "error"], ["wrong-value", "warning"], ["documented", "info"], ["ambiguous", "info"]]);
  const order = ["error", "warning", "info"];
  const label = row => row.client + "@" + row.version;
  const pairs = clients => Object.entries(clients).flatMap(([c, versions]) => versions.map(v => [c, v]));

  function kind(o) {
    if (o?.status === "PASS") return o.accepted_alternative ? "ambiguous" : "pass";
    if (o?.status === "DOCUMENTED_LIMITATION") return "documented";
    if (o?.status === "FAIL") return o.sent_call ? "wrong-value" : "crash";
    return "unknown";
  }

  function impact(evidence, ids, client, version) {
    const cases = [], inconclusive = [], kinds = new Set();
    for (const id of ids) {
      const row = evidence.cases[id];
      const o = row?.outcomes[client]?.[version];
      const k = kind(o);
      kinds.add(k);
      if (k === "unknown")
        inconclusive.push(client + "@" + version + " " + id + " (" + (o?.status ?? "MISSING") + ")");
      else if (k !== "pass") cases.push({
        case: id, status: o.status, behavior: o.behavior, expected: row.expected, received: o.received,
        expected_text: row.expected_text, received_text: o.received_text,
        known_issues: o.known_issues, documented_source: o.documented_source
      });
    }
    const outcome = ["crash", "wrong-value", "documented", "ambiguous", "unknown"].find(k => kinds.has(k)) || "pass";
    return { client, version, outcome, cases, inconclusive };
  }

  function verification(rule, ids, evidence, versions) {
    const fixes = rule.fix_pairs.filter(([id]) => ids.includes(id)).map(([, fix]) => fix);
    if (!fixes.length) return null;
    let ok = 0, unknown = 0;
    for (const [client, version] of versions) {
      const outcomes = fixes.map(id => kind(evidence.cases[id]?.outcomes[client]?.[version]));
      if (outcomes.includes("unknown")) unknown++;
      else if (outcomes.every(k => k === "pass")) ok++;
    }
    if (unknown === versions.length) return null;
    const extra = unknown ? ", " + unknown + " inconclusive" : "";
    return "recommended form verified on " + ok + "/" + versions.length + " targeted client versions" +
      extra + " (" + fixes.join(", ") + ")";
  }

  // Python sorts by Unicode code point, JS by UTF-16 code unit.
  function compare(a, b) {
    if (a === b) return 0;
    for (let i = 0; i < a.length && i < b.length; i++) {
      const diff = a.codePointAt(i) - b.codePointAt(i);
      if (diff) return diff;
    }
    return a.length - b.length;
  }

  function check(data, bundle, specs = ["latest"]) {
    const { evidence } = bundle;
    const rules = new Map(bundle.rules.map(rule => [rule.id, rule]));
    const targets = parseTargets(specs, evidence.clients);
    const selected = pairs(targets);
    const others = pairs(evidence.clients).filter(([c, v]) => !targets[c]?.includes(v));
    let budget = 100000;
    function spend(n = 1) {
      budget -= n;
      if (budget < 0) throw new Error("Browser limit: schema or local references too complex");
    }
    const tools = normalize(data, spend);
    const summary = { error: 0, warning: 0, info: 0 };
    const findings = [], unknown = new Set();
    let parameters = 0;
    for (const tool of tools) {
      const ctx = inspector(tool.inputSchema, spend);
      for (const [parameter, s] of Object.entries(tool.inputSchema.properties ?? {})) {
        parameters++;
        detect(parameter, s, ctx, spend, bundle.list_cases, (id, detail, ids = rules.get(id).cases) => {
          const rule = rules.get(id);
          const impacts = selected.map(([c, v]) => impact(evidence, ids, c, v));
          for (const row of impacts) row.inconclusive.forEach(msg => unknown.add(msg));
          const affected = impacts.filter(row => severity.has(row.outcome));
          if (!affected.length) return;
          if (findings.length >= 500) throw new Error("Browser limit: 500 findings");
          // A long tool name or bound may be reused by hundreds of findings.
          spend(Math.ceil((tool.name.length + parameter.length + detail.length) / 64));
          const worst = order.find(level => affected.some(row => severity.get(row.outcome) === level));
          summary[worst]++;
          findings.push({
            rule: id, severity: worst, title: rule.title, tool: tool.name, parameter, detail,
            summary: rule.summary, scope: rule.scope, recommendation: rule.recommendation,
            fix_verification: verification(rule, ids, evidence, selected), affected,
            unaffected: impacts.filter(row => row.outcome === "pass").map(label),
            other_affected_versions: others.map(([c, v]) => impact(evidence, ids, c, v))
              .filter(row => severity.has(row.outcome)).map(label),
            evidence_cases: ids
          });
        });
      }
    }
    findings.sort((a, b) => order.indexOf(a.severity) - order.indexOf(b.severity) ||
      compare(a.tool, b.tool) || compare(a.parameter, b.parameter) || compare(a.rule, b.rule));
    return {
      schema_version: "1.0", tool: { name: "arl check-server", version: bundle.version },
      source: {}, targets, evidence: evidence.source, tools_checked: tools.length,
      parameters_checked: parameters, summary, inconclusive: [...unknown].sort(compare), findings
    };
  }
  // The empty editor and the results must describe the same release pair.
  function releasePair(clients, client, version) {
    if (!own(clients, client)) return null;
    const versions = clients[client];
    if (versions.length < 2 || !versions.includes(version)) return null;
    const to = versions.at(-1), from = version === to ? versions.at(-2) : version;
    const other = version === to ? from : to;
    return { client, from, to, other };
  }
  // Compare findings on the same input. A missing measurement must never
  // look like a fix. Keep the selected report separate for downloads and CI.
  function upgrade(data, bundle, selected) {
    const entries = pairs(selected.targets);
    if (entries.length !== 1 || !selected.parameters_checked) return null;
    const [[client, version]] = entries;
    const pair = releasePair(bundle.evidence.clients, client, version);
    if (!pair) return null;
    const alternate = check(data, bundle, [client + "@" + pair.other]);
    const [before, after] = version === pair.from ? [selected, alternate] : [alternate, selected];
    if (before.inconclusive.length || after.inconclusive.length)
      return { ...pair, incomplete: true };

    // Schema lists can repeat a tool name. Match occurrences instead of
    // collapsing repeated findings into a single entry.
    function minus(left, right) {
      const key = f => JSON.stringify([f.tool, f.parameter, f.rule, f.severity]);
      const counts = new Map();
      for (const f of right) counts.set(key(f), (counts.get(key(f)) || 0) + 1);
      return left.filter(f => {
        const k = key(f), n = counts.get(k);
        if (!n) return true;
        counts.set(k, n - 1);
        return false;
      });
    }
    return { ...pair, before: before.findings.length, after: after.findings.length,
      removed: minus(before.findings, after.findings), added: minus(after.findings, before.findings) };
  }
  return Object.freeze({ check, parse, upgrade, releasePair });
})();
