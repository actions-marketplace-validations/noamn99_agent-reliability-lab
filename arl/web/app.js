(() => {
  "use strict";
  const byId = id => document.getElementById(id);
  const bundle = JSON.parse(byId("data").textContent);
  const { clients, source } = bundle.evidence;
  const schema = byId("schema"), target = byId("target"), example = byId("example");
  const findings = byId("findings"), status = byId("status"), counts = byId("counts");
  const maxBytes = 2 * 1024 * 1024;
  const limitMessage = "Use JSON up to 2 MiB or run the CLI for larger inputs.";
  const names = { fastmcp: "FastMCP Python", "fastmcp-ts": "FastMCP TypeScript",
    inspector: "MCP Inspector", mcporter: "mcporter" };
  const display = (client, version) => (names[client] || client) + " " + version;
  const share = byId("share"), note = byId("link-note"), reuse = byId("reuse");
  const intro = byId("intro-text"), defaultIntro = intro.textContent;
  const pin = document.querySelector('meta[name="arl-revision"]').content;
  let checkedFile = null, workflow = null;
  const count = (n, noun) => n + " " + noun + (n === 1 ? "" : "s");
  const capitalize = s => s[0].toUpperCase() + s.slice(1);
  let revision = 0;
  function element(tag, text, cls) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined) node.textContent = text;
    return node;
  }
  function button(text, fn) {
    const node = element("button", text, "tryfix");
    node.type = "button";
    node.addEventListener("click", fn);
    return node;
  }
  function collapsible(label) {
    const box = element("details", undefined, "more");
    box.append(element("summary", label));
    return box;
  }
  function badge(text = "", cls = "") {
    status.textContent = text;
    status.className = cls;
  }
  function message(title, text, cls) {
    const box = element("div", undefined, "message " + cls);
    box.append(element("strong", title), element("p", text));
    findings.replaceChildren(box);
    return box;
  }
  function download(name, text, mime) {
    if (text == null) return;
    const link = element("a");
    const url = URL.createObjectURL(new Blob([text], { type: mime }));
    link.href = url;
    link.download = name;
    document.body.append(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 30000);
  }
  function resetExports() {
    checkedFile = workflow = null;
    reuse.hidden = true;
    note.hidden = true;
    note.replaceChildren();
    share.hidden = true;
  }
  share.addEventListener("click", async () => {
    const url = ARLExport.exampleLink(example.value, target.value, clients);
    if (!url) return;
    const start = revision;
    try {
      await navigator.clipboard.writeText(url);
      if (revision !== start) return;
      note.textContent = "Example link copied.";
    } catch {
      if (revision !== start) return;
      const field = element("input");
      field.readOnly = true;
      field.value = url;
      field.setAttribute("aria-label", "Example link");
      note.replaceChildren("Copy the example link", field);
      note.hidden = false;
      field.select();
    }
    note.hidden = false;
  });
  byId("download").addEventListener("click", () => download("tools.json", checkedFile, "application/json"));
  byId("workflow").addEventListener("click", () => download("mcp-check.yml", workflow, "text/yaml"));
  byId("copy-command").addEventListener("click", async () => {
    const command = byId("list-command");
    try {
      await navigator.clipboard.writeText(command.textContent);
      byId("copy-status").textContent = "Copied.";
    } catch {
      byId("copy-status").textContent = "Select the command above and copy it.";
    }
  });

  // Only measured identifiers go into links. All pasted content remains text.
  function record(client, version, item, label = "Recorded example") {
    const block = element("div", undefined, "record");
    block.append(element("strong", display(client, version) + " · " + label));
    const values = element("div", undefined, "values");
    function column(label, value) {
      const col = element("div");
      col.append(element("span", label, "label"), element("code", value, "value"));
      return col;
    }
    const { sent_call: sent, accepted_alternative } = bundle.evidence.cases[item.case].outcomes[client][version];
    if (sent && item.expected_text === item.received_text) values.classList.add("preserved");
    values.append(column(accepted_alternative ? "Intended list" : "Expected", item.expected_text), element("span", "→"),
      column("Server received", sent ? item.received_text : "No call"));
    const link = element("a", "Inspect recording →");
    const id = ["r", client, version, ...item.case.split("/")].join("-").replaceAll(".", "_");
    link.href = "index.html#" + encodeURIComponent(id);
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    block.append(values, link);
    return block;
  }
  function renderFinding(f, index) {
    const card = element("details", undefined, "card");
    const summary = element("summary");
    const tags = element("span", undefined, "tagline");
    tags.append(element("span", capitalize(f.severity) + " · " + f.rule, f.severity),
      element("code", f.tool + "." + f.parameter));
    summary.append(tags, document.createTextNode(f.title));
    card.append(summary);
    const content = element("div", undefined, "content");
    const countDemo = example.value === "count" && f.rule === "ARL001";
    content.append(element("p", countDemo && target.value === "fastmcp@4.2.9"
      ? "The command succeeded with count=5. The server received a string where it expected an integer."
      : f.summary));
    const records = f.affected.flatMap(a => a.cases.map(item => [a.client, a.version, item]));
    // Prefer the leading-zero example when both directions of conversion were measured.
    const demo = records.findIndex(r => r[2].case.endsWith("/integer-text-first"));
    if (demo > 0) records.unshift(records.splice(demo, 1)[0]);
    const first = records.shift();
    if (f.rule === "ARL009") {
      const [client, version, item] = first;
      content.append(record(...first, "key=value"));
      const pair = bundle.rules.find(r => r.id === f.rule).fix_pairs.find(([id]) => id === item.case);
      const control = pair && bundle.evidence.cases[pair[1]];
      const result = control?.outcomes[client]?.[version];
      if (result?.status === "PASS" && result.sent_call && !result.accepted_alternative)
        content.append(record(client, version, { case: pair[1], expected_text: control.expected_text,
          received_text: result.received_text }, "Explicit JSON"));
    } else content.append(record(...first));
    if (records.length) {
      const rest = collapsible("Show " + count(records.length, "more recording"));
      rest.addEventListener("toggle", () => {
        if (rest.open && rest.childElementCount === 1)
          for (const row of records) rest.append(record(...row));
      });
      content.append(rest);
    }
    content.append(element("p", "Suggested change", "advice"), element("p", countDemo
      ? 'Keep the $ref and add "type": "integer" beside it. The CLI can then read the type directly.'
      : f.recommendation));
    if (example.value === "areas" && first[0] === "fastmcp" && f.rule === "ARL009")
      content.append(element("code", `--input-json '{"area":["finance","marketing"]}'`, "value"));
    if (countDemo)
      content.append(button("Try explicit integer type →", () => load("typed", true)));
    if (f.fix_verification)
      content.append(element("p", capitalize(f.fix_verification.split(" (")[0]) + ".", "note"));
    if (example.value === "codes" && f.rule === "ARL008")
      content.append(button("Try the anyOf fix →", () => load("fixed", true)));
    const scope = collapsible("Scope and affected versions");
    scope.append(element("p", f.scope), element("p", f.affected.map(a => display(a.client, a.version)).join(" · ")));
    content.append(scope);
    card.append(content);
    card.open = index === 0;
    findings.append(card);
  }
  function showUpgrade(tools, report) {
    if (!target.value.includes("@")) return;
    let pair;
    try {
      pair = ARL.upgrade(tools, bundle, report);
    } catch (error) {
      // The other release can exceed a browser limit on a large schema.
      findings.append(element("p", "Comparison unavailable. " + error.message.slice(0, 160), "note"));
      return;
    }
    if (!pair) return;
    const panel = element("section", undefined, "upgrade");
    panel.append(element("strong", display(pair.client, pair.from) + " → " + pair.to));
    if (pair.incomplete) {
      panel.append(element("p", "Comparison incomplete. At least one input lacks a measurement."));
    } else {
      const rows = [...pair.removed.map(f => ["Earlier only", f]), ...pair.added.map(f => ["Later only", f])];
      panel.append(element("p", count(pair.before, "finding") + " → " + count(pair.after, "finding") +
        (rows.length ? "" : " · Same findings")));
      const line = ([label, f]) =>
        element("code", label + " · " + f.rule + " " + f.severity + " · " + f.tool + "." + f.parameter);
      panel.append(...rows.slice(0, 4).map(line));
      if (rows.length > 4) {
        const more = collapsible("Show " + count(rows.length - 4, "more difference"));
        more.addEventListener("toggle", () => {
          if (more.open && more.childElementCount === 1) more.append(...rows.slice(4).map(line));
        });
        panel.append(more);
      }
    }
    panel.append(button("View " + pair.other + " results", () => {
      target.value = pair.client + "@" + pair.other;
      revision++;
      describeVersions();
      run(true);
    }));
    findings.prepend(panel);
  }
  function show(report) {
    const { tools_checked, parameters_checked, summary, inconclusive } = report;
    const versions = Object.values(report.targets).flat().length;
    counts.textContent = [count(tools_checked, "tool"), count(parameters_checked, "parameter"),
      count(versions, "client version")].join(" · ");
    findings.replaceChildren();
    if (report.findings.length) {
      const labels = Object.entries(summary).filter(([, n]) => n)
        .map(([k, n]) => k === "info" ? n + " info" : count(n, k));
      badge(labels.join(" · "), report.findings[0].severity);
      report.findings.forEach(renderFinding);
    } else if (!parameters_checked) {
      badge("Nothing to check", "info");
      message("No top-level parameters", "Include a tool with properties in its inputSchema to check a parameter.", "info");
    } else if (!inconclusive.length) {
      badge("0 findings", "ok");
      const countRecording = example.value === "typed" && target.value === "fastmcp@4.2.9";
      const countVersion = target.value.split("@")[1];
      const observed = example.value === "count" && target.value.startsWith("fastmcp@") &&
        bundle.evidence.cases["schema-refs/ref-integer"]?.outcomes.fastmcp?.[countVersion];
      const box = message(countRecording ? "The server received an integer" : "No matching risks found",
        "No measured compatibility finding matched these parameters for the selected versions.", "ok");
      if (observed && observed.sent_call && observed.status === "PASS")
        box.append(element("p", "Recorded call · FastMCP " + countVersion, "advice"),
          element("code", observed.received_text));
      if (example.value === "fixed") box.append(button("Restore original example", () => load("codes", true)));
      if (example.value === "typed") {
        if (countRecording) {
          box.append(element("p", 'Local comparison · FastMCP 4.2.9', "advice"),
            element("code", '{"count":"5"} → {"count":5}'),
            element("p", "Both commands succeeded. Only the schema changed.", "note"));
        }
        box.append(button("Restore original example", () => load("count", true)));
      }
    }
    if (inconclusive.length) {
      if (!report.findings.length) badge("Incomplete evidence", "info");
      const unknown = collapsible(count(inconclusive.length, "inconclusive measurement"));
      unknown.append(element("p", "These cases lack a usable result for the selected versions."));
      for (const text of inconclusive) unknown.append(element("p", text));
      findings.append(unknown);
    }
  }
  function startOwnCheck() {
    fill("");
    byId("schema-help").open = true;
  }
  function nextStep(report) {
    const comparison = findings.querySelector(".upgrade");
    if (example.value !== "custom") {
      const own = button("Check my own schema", () => {
        startOwnCheck();
        schema.focus();
        schema.scrollIntoView({ block: "center" });
      });
      // Keep the action close to the release switch even on narrow screens.
      if (comparison) comparison.append(own);
      else findings.append(own);
      return;
    }
    if (!report.parameters_checked) return;
    // The form URL is static and never contains any input or result data.
    const prompt = byId("feedback").content.cloneNode(true);
    if (comparison) comparison.after(prompt);
    else if (report.findings.length > 1) findings.firstElementChild.after(prompt);
    else findings.append(prompt);
  }
  function failed(text) {
    resetExports();
    badge("Check input", "error");
    counts.textContent = "";
    message("Could not check the schema", text.slice(0, 360), "error");
  }
  function focusResults() {
    byId("results").focus({ preventScroll: true });
    if (window.matchMedia("(max-width: 780px)").matches) byId("results").scrollIntoView();
  }
  function run(focus = false) {
    resetExports();
    const text = schema.value;
    try {
      if (!text.trim()) throw new Error("Paste JSON or choose an example to get started.");
      if (text.length > maxBytes || new TextEncoder().encode(text).length > maxBytes) throw new Error(limitMessage);
      const { tools, file } = ARLExport.prepare(text);
      const report = ARL.check(tools, bundle, [target.value]);
      show(report);
      showUpgrade(tools, report);
      nextStep(report);
      share.hidden = !ARLExport.exampleLink(example.value, target.value, clients);
      if (report.tools_checked) {
        checkedFile = file;
        workflow = ARLExport.workflow(pin, target.value, clients);
        byId("hosted").hidden = !workflow;
        byId("command").textContent = "arl check-server --schema tools.json --clients " + target.value + " --fail-on none";
        reuse.hidden = false;
      }
    } catch (error) {
      if (error instanceof SyntaxError) {
        const pos = error.message.match(/line (\d+) column (\d+)/i);
        failed("Invalid JSON" + (pos ? " at line " + pos[1] + ", column " + pos[2] : "") +
          ". Check the quotes, commas and brackets.");
      } else if (error instanceof RangeError) failed("This input is too deeply nested for the browser.");
      else failed(error.message);
    }
    if (focus) focusResults();
  }
  function refreshLines() {
    const lines = byId("lines");
    const length = Math.min(10000, schema.value.split("\n", 10000).length);
    lines.textContent = Array.from({ length }, (_, i) => i + 1).join("\n");
    lines.scrollTop = schema.scrollTop;
  }
  function dirty() {
    revision++;
    resetExports();
    reuse.open = false;
    if (example.value !== "custom") {
      example.value = "custom";
      describeVersions();
    }
    refreshLines();
    badge("Ready", "info");
    findings.replaceChildren();
    counts.textContent = "Check your JSON to see results for the selected versions.";
  }
  function fill(text) {
    schema.value = text;
    schema.scrollTop = schema.scrollLeft = 0;
    dirty();
  }
  function load(name, focus = false) {
    const tool = ARLExport.exampleTool(name);
    if (!tool) return;
    fill(JSON.stringify(tool, null, 2).replace(/\[\s*"string",\s*"integer"\s*\]/, '["string", "integer"]'));
    example.value = name;
    describeVersions();
    run(focus);
  }
  function describeVersions() {
    const pair = ARL.releasePair(clients, ...target.value.split("@"));
    intro.textContent = pair && example.value === "custom"
      ? "Compare " + display(pair.client, pair.from) + " → " + pair.to + " on your own tool. Paste its schema or open a JSON file."
      : defaultIntro;
    const current = Object.entries(clients).map(([name, v]) => display(name, v.at(-1)));
    byId("versions").textContent = target.value === "latest" ? current.join(" · ") :
      target.value === "all" ? "Every version in the published matrix" : "Results and exports use the selected release.";
  }
  schema.addEventListener("input", dirty);
  schema.addEventListener("scroll", () => { byId("lines").scrollTop = schema.scrollTop; });
  schema.addEventListener("keydown", event => {
    if ((event.ctrlKey || event.metaKey) && event.key === "Enter") {
      event.preventDefault();
      run(true);
    }
  });
  byId("run").addEventListener("click", () => run(true));
  byId("clear").addEventListener("click", () => { fill(""); schema.focus(); });
  byId("open").addEventListener("click", () => byId("file").click());
  byId("file").addEventListener("change", async event => {
    const file = event.target.files[0];
    event.target.value = "";
    if (!file) return;
    const start = ++revision;
    if (file.size > maxBytes) { failed(limitMessage); focusResults(); return; }
    try {
      const text = await file.text();
      if (revision !== start) return;
      fill(text);
      run(true);
    } catch {
      if (revision === start) { failed("Could not read the file. Paste its JSON instead."); focusResults(); }
    }
  });
  for (const [name, versions] of Object.entries(clients)) {
    const group = element("optgroup");
    group.label = names[name] || name;
    for (const version of versions.slice().reverse())
      group.append(new Option(display(name, version), name + "@" + version));
    target.append(group);
  }
  byId("scope").textContent = count(bundle.rules.length, "rule") + " · " +
    count(Object.values(clients).flat().length, "client version") + " · Measured " +
    source.run_started_at.slice(0, 10) + " UTC";
  target.addEventListener("change", () => {
    revision++;
    describeVersions();
    if (schema.value.trim()) run();
    else dirty();
  });
  example.addEventListener("change", () => load(example.value));
  function openExample(demo) {
    target.value = demo.target;
    if (demo.name === "custom") startOwnCheck();
    else load(demo.name, ["count", "typed", "areas"].includes(demo.name));
    if (demo.expired) {
      note.textContent = "That client version is unavailable. Showing the latest measured versions.";
      note.hidden = false;
    }
  }
  window.addEventListener("hashchange", () => {
    const demo = ARLExport.decodeExample(location.hash, clients);
    if (demo && example.value !== "custom") openExample(demo);
  });
  openExample(ARLExport.decodeExample(location.hash, clients) || { name: "codes", target: "latest" });
})();
