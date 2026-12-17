"""Render a self-contained HTML report from results JSON."""
from __future__ import annotations

import html
import json
from collections import OrderedDict
from typing import Any
from urllib.parse import quote

STATUS_CLASS = {
    "PASS": "pass",
    "FAIL": "fail",
    "DOCUMENTED_LIMITATION": "doc",
    "UNSUPPORTED": "unsup",
    "ERROR": "err",
}
STATUS_SHORT = {
    "PASS": "PASS",
    "FAIL": "FAIL",
    "DOCUMENTED_LIMITATION": "DOC",
    "UNSUPPORTED": "N/A",
    "ERROR": "ERR",
}

CSS = """
:root{--bg:#0b0d12;--panel:#131722;--line:#232a3a;--text:#e6e9ef;--muted:#aab4c8;--pass:#67dba2;--fail:#ff898d;
--doc:#f0c16a;--unsup:#b9c3d6;--err:#d6a5ff;--accent:#86afff}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:14px/1.5 -apple-system,BlinkMacSystemFont,
"Segoe UI",Roboto,Helvetica,Arial,sans-serif}a{color:var(--accent)}main{max-width:1280px;margin:0 auto;padding:32px 24px 64px}
h1{font-size:26px;margin:0 0 4px}h2{font-size:19px;margin:40px 0 12px;border-bottom:1px solid var(--line);padding-bottom:6px}
h3{font-size:15px;margin:20px 0 8px}.sub{color:var(--muted);margin:0 0 24px}code,pre{font-family:ui-monospace,SFMono-Regular,
Menlo,Consolas,monospace;font-size:12.5px}pre{background:#0e121b;border:1px solid var(--line);border-radius:6px;padding:10px;
overflow:auto;white-space:pre-wrap;word-break:break-word;margin:6px 0}.cards{display:grid;grid-template-columns:repeat(auto-fit,
minmax(144px,1fr));gap:12px}.card{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:14px 16px}
.card .n{font-size:26px;font-weight:700}.card .l{color:var(--muted);font-size:12px;text-transform:uppercase;letter-spacing:.04em}
.card.pass .n{color:var(--pass)}.card.fail .n{color:var(--fail)}.card.doc .n{color:var(--doc)}.card.err .n{color:var(--err)}
.card.unsup .n{color:var(--unsup)}.card .n,td{font-variant-numeric:tabular-nums}summary,code{overflow-wrap:anywhere}
table{border-collapse:collapse;width:100%;background:var(--panel);border:1px solid var(--line);border-radius:10px;overflow:hidden}
th,td{padding:7px 10px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}th{font-size:12px;color:var(--muted);
font-weight:600;background:#0f131c;position:sticky;top:0}td.c{text-align:center;white-space:nowrap}tr.scen td{background:#0f131c;
font-weight:600}.b{display:inline-block;min-width:44px;text-align:center;padding:1px 8px;border-radius:999px;font-size:11.5px;
font-weight:700;color:var(--bg);text-decoration:none}.b.pass{background:var(--pass)}.b.fail{background:var(--fail)}.b.doc{background:var(--doc)}
.b.unsup{background:var(--unsup)}.b.err{background:var(--err)}.muted{color:var(--muted)}.k{color:var(--muted);font-size:12px}
details{background:var(--panel);border:1px solid var(--line);border-radius:8px;margin:8px 0;padding:8px 12px}summary{cursor:pointer}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:10px}@media(max-width:800px){.grid2{grid-template-columns:1fr}}
.tag{font-size:11px;border:1px solid var(--line);border-radius:4px;padding:0 5px;color:var(--muted);margin-left:6px}
.scroll{overflow-x:auto}.filters{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:0 0 10px}
.filters input[type=search]{background:var(--panel);border:1px solid var(--line);color:var(--text);border-radius:6px;padding:5px 9px;min-width:220px}
.filters label{background:var(--panel);border:1px solid var(--line);border-radius:6px;padding:4px 9px;cursor:pointer;user-select:none}
[hidden]{display:none!important}
:root{color-scheme:dark;--panel:#141d29;--line:#28374b;--bg:#0b121d;--accent:#8dcefc}
main{padding-top:22px}h1{font-size:clamp(25px,3vw,36px);letter-spacing:-.03em;line-height:1.15}
header,nav,.legend{display:flex;align-items:center;gap:15px;flex-wrap:wrap}
nav{margin-left:auto}.brand{color:#7fdac6;font-weight:700;letter-spacing:.13em;font-size:12px}
header{padding:0 0 16px;margin-bottom:26px;border-bottom:1px solid var(--line)}
nav .try{background:#7fdac6;color:#0b121d;padding:7px 12px;border-radius:6px;font-weight:650}
nav a{text-decoration:none;font-size:13px}a:hover{text-decoration:underline}
.sub{margin:8px 0 16px}.cards{grid-template-columns:repeat(6,1fr)}
.card{min-width:0}.card .n{font-size:31px;letter-spacing:-.03em}
tr:hover td{background:#1b2b3d}.bar{display:flex;width:100%;height:8px;border-radius:4px;overflow:hidden}
.bar i{display:block}.bar .pass{background:var(--pass)}.bar .fail{background:var(--fail)}
.bar .doc{background:var(--doc)}.bar .err{background:var(--err)}.bar .unsup{background:var(--unsup)}
.overview td{vertical-align:middle}.overview td:nth-child(2){min-width:110px;width:28%}
#matrix tr.case>td:first-child,.overview td:first-child{position:sticky;left:0;background:#131d2b;z-index:1}
#matrix tr.case>td:first-child{min-width:180px}#matrix th.c{text-align:center}
.scroll table{overflow:visible;border-collapse:separate;border-spacing:0}
.filters select,.filters button,.filters input[type=search]{border:1px solid #465975;background:#111b29;
  font:inherit;color:var(--text);min-height:38px;border-radius:8px;padding:7px 10px}
.filters button{cursor:pointer;color:var(--accent)}.filters button:hover{background:#1c3147}
.filters output{margin-left:auto;font-variant-numeric:tabular-nums;color:var(--muted)}
.back{position:fixed;bottom:12px;right:14px;padding:7px 12px;border:1px solid #456a82;background:#19293b;
  border-radius:8px;text-decoration:none;z-index:5;font-weight:bold}
h2{scroll-margin-top:12px}.grid2>*{min-width:0}details{scroll-margin-top:12px}
@media(max-width:960px){.cards{grid-template-columns:repeat(3,1fr);gap:8px}}
@media(max-width:600px){
 main{padding:16px 14px 58px}header{margin-bottom:20px;gap:10px}nav{margin:0}h2{margin-top:27px}
 .cards{grid-template-columns:repeat(2,1fr)}.card{padding:8px 12px}.card .n{font-size:25px}
 .card .l{font-size:11px}.filters input[type=search]{width:100%}.filters select{max-width:100%}
 .filters{gap:6px}.filters output{margin-left:4px}td,th{padding:6px;font-size:12px}
 #matrix tr.case>td:first-child{min-width:130px;max-width:135px}.k{overflow-wrap:anywhere}
 .overview td:nth-child(2){min-width:80px}pre{font-size:11px}summary{font-size:13px}
}
details:target{border-color:var(--accent)}a.b:hover,a.b:focus-visible{outline:2px solid var(--text)}
"""

FILTER_JS = """
<script>
(function(){
  const $ = id => document.getElementById(id);
  const versions = Array.from(document.querySelectorAll('#matrix th.c'));
  const rows = Array.from(document.querySelectorAll('#matrix tr.case'));
  const controls = [$('f-client'), $('f-q'), $('f-status')];
  function apply() {
    const [client, query, status] = controls.map(e => e.value.toLowerCase().trim());
    const show = versions.map(th => !client || th.dataset.client.toLowerCase() === client);
    versions.forEach((th,i) => th.hidden = !show[i]);
    let count = 0;
    for(const row of rows) {
      const outcomes = [];
      row.querySelectorAll('td.c').forEach((td,i) => {
        td.hidden = !show[i];
        if(show[i] && td.textContent) outcomes.push(td.textContent.toLowerCase());
      });
      const match = status === 'changed' ? new Set(outcomes).size > 1 : !status || outcomes.includes(status);
      row.hidden = !(row.dataset.q.includes(query) && match);
      if(!row.hidden) count++;
    }
    for(const h of document.querySelectorAll('#matrix tr.scen')) {
      let n=h.nextElementSibling;
      while(n && n.classList.contains('case') && n.hidden) n=n.nextElementSibling;
      h.hidden=!(n && n.classList.contains('case'));
      h.firstElementChild.colSpan=show.filter(Boolean).length+2;
    }
    $('f-count').textContent=count+' of '+rows.length+' cases';
  }
  for(const ctl of controls) ctl.addEventListener('input',apply);
  $('f-reset').onclick=()=>{controls.forEach(e=>e.value='');apply()};
  apply();
  function showResult(){
    const result=document.getElementById(location.hash.slice(1));
    if(!result || result.tagName!=='DETAILS')return;
    const group=result.parentElement.closest('details');
    if(group) group.open=true;
    result.open=true;
    result.scrollIntoView();
  }
  window.addEventListener('hashchange',showResult);
  showResult();
})();
</script>
"""


def _e(value: Any) -> str:
    return html.escape(str(value), quote=True)


def _j(value: Any) -> str:
    return html.escape(json.dumps(value, indent=2, ensure_ascii=False, sort_keys=True))


def _anchor(r: dict[str, Any]) -> str:
    return _e(f"r-{r['client']}-{r['client_version']}-{r['scenario']}-{r['case']}".replace(".", "_"))


def _badge(r: dict[str, Any]) -> str:
    cls = STATUS_CLASS.get(r["status"], "err")
    return f'<a class="b {cls}" href="#{_anchor(r)}" title="{_e(r["reason"])}">{STATUS_SHORT.get(r["status"], r["status"])}</a>'


def _detail(r: dict[str, Any], *, link_checker: bool = False) -> str:
    cls = STATUS_CLASS.get(r["status"], "err")
    parts = [f'<details id="{_anchor(r)}"><summary><span class="b {cls}">{STATUS_SHORT.get(r["status"])}</span> '
             f'<b>{_e(r["client"])}@{_e(r["client_version"])}</b> · {_e(r["scenario"])} / {_e(r["case"])} '
             f'<span class="muted">— {_e(r["title"])}</span></summary>']
    parts.append(f'<p>{_e(r["reason"])}</p>')
    if (link_checker and r["client"] == "fastmcp" and r["scenario"] == "schema-refs"
            and r["case"] == "ref-integer" and r["status"] == "FAIL"):
        version = quote(str(r["client_version"]), safe="")
        parts.append(f'<p><a href="check.html#example=count&amp;client=fastmcp%40{version}">'
                     'Try count=5 with an explicit integer type →</a></p>')
    if r.get("known_issues"):
        links = ", ".join(f'<a href="{_e(u)}">{_e(u.split("github.com/")[-1])}</a>' for u in r["known_issues"])
        parts.append(f'<p class="k">Known upstream report: {links}</p>')
    if r.get("documented"):
        d = r["documented"]
        parts.append(f'<p class="k">Documented behavior: {_e(d["reason"])} — <a href="{_e(d["source"])}">source</a></p>')
    if r.get("basis"):
        parts.append(f'<p class="k">Expectation basis: {_e(r["basis"])}</p>')
    if r.get("diff"):
        parts.append("<h3>Difference</h3><pre>" + _e("\n".join(r["diff"])) + "</pre>")
    expected = r["expected"] if r.get("expected") is not None else r.get("accepted_alternatives")
    label = "Expected arguments on the wire"
    if r.get("informational") and r.get("expected") is not None and r.get("accepted_alternatives"):
        label = "Accepted arguments (either form)"
        expected = [r["expected"], *r["accepted_alternatives"]]
    received = (r.get("wire") or {}).get("arguments")
    parts.append(f'<div class="grid2"><div><div class="k">{label}</div><pre>' + _j(expected)
                 + '</pre></div><div><div class="k">Received by the server (tools/call params.arguments)</div><pre>'
                 + (_j(received) if (r.get("wire") or {}).get("tools_call_count") else "no tools/call received")
                 + "</pre></div></div>")
    if r.get("command"):
        parts.append('<div class="k">Command</div><pre>' + _e(" ".join(_shq(a) for a in r["command"])) + "</pre>")
    parts.append(f'<div class="k">Exit code {_e(r.get("exit_code"))} · {_e(r.get("duration_s"))} s</div>')
    if r.get("stderr"):
        parts.append('<div class="k">stderr</div><pre>' + _e(r["stderr"]) + "</pre>")
    if r.get("stdout"):
        parts.append('<details><summary class="k">stdout</summary><pre>' + _e(r["stdout"]) + "</pre></details>")
    parts.append("</details>")
    return "".join(parts)


def _shq(arg: str) -> str:
    import shlex
    return shlex.quote(arg)


def render_html(data: dict[str, Any], *, link_checker: bool = False) -> str:
    results = data["results"]
    labels = list(OrderedDict.fromkeys(f"{r['client']}@{r['client_version']}" for r in results))
    index = {(f"{r['client']}@{r['client_version']}", r["scenario"], r["case"]): r for r in results}
    totals = data["summary"]["totals"]
    env = data.get("environment", {})

    out = ["<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\"><meta name=\"viewport\" "
           "content=\"width=device-width,initial-scale=1\"><title>Agent Reliability Lab — MCP client interoperability report</title>"
           f"<meta name=\"description\" content=\"Version-pinned, reproducible interoperability tests for MCP CLI clients: "
           f"{_e(', '.join(labels))}.\"><style>{CSS}</style></head><body><main>"]
    checker = '<a class="try" href="check.html">Check a schema →</a>' if link_checker else ""
    out.append('<header><span class="brand">AGENT RELIABILITY LAB</span><nav aria-label="Report sections">'
               f'{checker}<a href="#summary">Summary</a><a href="#cases">Explore cases</a>'
               '<a href="#method">Methodology</a></nav></header>')
    out.append("<h1>MCP client interoperability report</h1>")
    out.append(f'<p class="sub">Agent Reliability Lab {_e(data["tool"]["version"])} · run {_e(data["started_at"])} '
               f'({_e(data["duration_s"])} s) · commit <code>{_e((env.get("git_commit") or "unknown")[:12])}</code>'
               f'{" (uncommitted changes)" if env.get("git_dirty") else ""}</p>')

    case_count = sum(len(s["cases"]) for s in data["scenarios"])
    out.append(f'<p>Client versions <b>{len(labels)}</b> · Cases <b>{case_count}</b> · '
               f'Scenarios <b>{len(data["scenarios"])}</b></p>')
    out.append('<div class="cards">')
    out.append(f'<div class="card"><div class="n">{len(results)}</div><div class="l">Total results</div></div>')
    for status, label in (("PASS", "Passed"), ("FAIL", "Failed"), ("DOCUMENTED_LIMITATION", "Documented"),
                          ("UNSUPPORTED", "Unsupported"), ("ERROR", "Harness errors")):
        cls = STATUS_CLASS[status]
        out.append(f'<div class="card {cls}"><div class="n">{totals.get(status, 0)}</div><div class="l">{label}</div></div>')
    out.append("</div>")

    out.append("<h2 id='summary'>Summary by client version</h2><div class=\"scroll\"><table class='overview'><tr><th>Client</th><th>Outcome mix</th><th>Pass</th><th>Fail</th>"
               "<th>Documented</th><th>Unsupported</th><th>Error</th><th>Total</th></tr>")
    for label, c in data["summary"]["by_client"].items():
        bar = "".join(f'<i class="{cls}" style="width:{c.get(key, 0) * 100 / max(1, c["total"]):.3f}%"></i>'
                      for key, cls in STATUS_CLASS.items())
        out.append(f"<tr><td><b>{_e(label)}</b></td><td><span class='bar' aria-hidden='true'>{bar}</span></td><td>{c['PASS']}</td><td>{c['FAIL']}</td><td>{c['DOCUMENTED_LIMITATION']}</td>"
                   f"<td>{c['UNSUPPORTED']}</td><td>{c['ERROR']}</td><td>{c['total']}</td></tr>")
    out.append("</table></div>")

    out.append("<h2 id='cases'>Compatibility matrix</h2>")
    out.append('<p>Select a badge to compare expected and received arguments. DOC marks a documented limitation. '
               'N/A means the client lacks that input mode.</p>')
    out.append('<div class="filters"><input type="search" id="f-q" aria-label="Filter cases" placeholder="Search cases…">'
               '<select id="f-client" aria-label="Client"><option value="">All clients</option>')
    for client in dict.fromkeys(r["client"] for r in results):
        out.append(f'<option value="{_e(client)}">{_e(client)}</option>')
    out.append('</select><select id="f-status" aria-label="Status filter"><option value="">All outcomes</option>'
               '<option value="changed">Different outcomes</option><option value="fail">Failures</option>'
               '<option value="pass">Passes</option><option value="doc">Documented</option>'
               '<option value="n/a">Unsupported</option><option value="err">Harness errors</option></select>'
               '<button type="button" id="f-reset">Reset</button><output id="f-count"></output></div>')
    out.append("<div class=\"scroll\"><table id=\"matrix\"><tr><th>Scenario / case</th><th>Style</th>")
    out.extend(f'<th class="c" data-client="{_e(l.rsplit("@", 1)[0])}">{_e(l)}</th>' for l in labels)
    out.append("</tr>")
    for s in data["scenarios"]:
        out.append(f'<tr class="scen"><td colspan="{len(labels) + 2}">{_e(s["title"])} <span class="tag">{_e(s["id"])}</span></td></tr>')
        for cid in s["cases"]:
            any_r = next((index[(l, s["id"], cid)] for l in labels if (l, s["id"], cid) in index), None)
            title = any_r["title"] if any_r else cid
            info = ' <span class="tag">either reading passes</span>' if any_r and any_r.get("informational") else ""
            row_st = sorted({STATUS_SHORT.get(index[(l, s["id"], cid)]["status"], "ERR") for l in labels if (l, s["id"], cid) in index})
            search = f"{s['id']} {cid} {title}".lower()
            out.append(f'<tr class="case" data-st="{_e(" ".join(row_st))}" data-q="{_e(search)}"><td>{_e(title)}{info}'
                       f'<div class="k">{_e(cid)}</div></td><td>{_e(any_r["style"] if any_r else "")}</td>')
            for l in labels:
                r = index.get((l, s["id"], cid))
                out.append(f'<td class="c">{_badge(r) if r else ""}</td>')
            out.append("</tr>")
    out.append("</table></div>")

    notable = [r for r in results if r["status"] in ("FAIL", "DOCUMENTED_LIMITATION", "ERROR")]
    out.append(f"<h2>Findings ({len(notable)})</h2>")
    if not notable:
        out.append("<p>No failures, documented limitations or harness errors.</p>")
    out.extend(_detail(r, link_checker=link_checker) for r in notable)

    out.append("<h2>Passing and unsupported cases</h2>")
    for l in labels:
        rs = [r for r in results if f"{r['client']}@{r['client_version']}" == l and r["status"] not in ("FAIL", "DOCUMENTED_LIMITATION", "ERROR")]
        out.append(f"<details><summary><b>{_e(l)}</b> — {len(rs)} passing or unsupported results</summary>")
        out.extend(_detail(r) for r in rs)
        out.append("</details>")

    out.append("<h2>Environment</h2><table>")
    for k, v in env.items():
        out.append(f"<tr><th>{_e(k)}</th><td><code>{_e(v)}</code></td></tr>")
    out.append("</table><h3>Clients</h3><table><tr><th>Client</th><th>Version detail</th></tr>")
    for c in data["clients"]:
        detail = ", ".join(f"{k}={v}" for k, v in c.items() if k not in ("name", "version"))
        out.append(f"<tr><td><b>{_e(c['name'])}@{_e(c['version'])}</b></td><td><code>{_e(detail)}</code></td></tr>")
    out.append("</table>")

    out.append("""<h2 id="method">Methodology</h2>
<p>Each supported case runs a pinned CLI against a local stdio server. The server records JSON-RPC messages
and echoes <code>tools/call</code> arguments without validating or converting them. The comparison distinguishes
JSON types, so <code>true</code>, <code>1</code> and <code>"1"</code> are three different values.</p>
<ul><li><b>PASS</b> — the server received the expected arguments (or one of the explicitly accepted readings for ambiguous cases).</li>
<li><b>FAIL</b> — the server received different arguments, or the client failed without sending a valid call. Each expectation
states its basis. A mismatch alone does not establish an upstream bug.</li>
<li><b>DOC</b> — the result matches a limitation this suite records with a link to client documentation or source.</li>
<li><b>N/A</b> — the client does not offer the invocation style. <b>ERR</b> — a harness problem such as a timeout.</li></ul>
<p>Run <code>./scripts/reproduce.sh</code> in a checkout to repeat the release matrix and rebuild the report.</p>""")
    out.append('<a class="back" href="#cases">↑ Cases</a></main>' + FILTER_JS + "</body></html>")
    return "\n".join(out)
