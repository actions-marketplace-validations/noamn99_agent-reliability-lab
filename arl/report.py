"""Render a self-contained HTML report from results JSON."""
from __future__ import annotations

import html
import json
from collections import OrderedDict
from typing import Any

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
:root{--bg:#0b0d12;--panel:#131722;--line:#232a3a;--text:#e6e9ef;--muted:#9aa4b8;--pass:#1f9d55;--fail:#e5484d;
--doc:#d29922;--unsup:#5b6475;--err:#a855f7;--accent:#5b8def}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:14px/1.5 -apple-system,BlinkMacSystemFont,
"Segoe UI",Roboto,Helvetica,Arial,sans-serif}a{color:var(--accent)}main{max-width:1280px;margin:0 auto;padding:32px 24px 64px}
h1{font-size:26px;margin:0 0 4px}h2{font-size:19px;margin:40px 0 12px;border-bottom:1px solid var(--line);padding-bottom:6px}
h3{font-size:15px;margin:20px 0 8px}.sub{color:var(--muted);margin:0 0 24px}code,pre{font-family:ui-monospace,SFMono-Regular,
Menlo,Consolas,monospace;font-size:12.5px}pre{background:#0e121b;border:1px solid var(--line);border-radius:6px;padding:10px;
overflow:auto;white-space:pre-wrap;word-break:break-word;margin:6px 0}.cards{display:grid;grid-template-columns:repeat(auto-fit,
minmax(170px,1fr));gap:12px}.card{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:14px 16px}
.card .n{font-size:26px;font-weight:700}.card .l{color:var(--muted);font-size:12px;text-transform:uppercase;letter-spacing:.04em}
.card.pass .n{color:var(--pass)}.card.fail .n{color:var(--fail)}.card.doc .n{color:var(--doc)}.card.err .n{color:var(--err)}
table{border-collapse:collapse;width:100%;background:var(--panel);border:1px solid var(--line);border-radius:10px;overflow:hidden}
th,td{padding:7px 10px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}th{font-size:12px;color:var(--muted);
font-weight:600;background:#0f131c;position:sticky;top:0}td.c{text-align:center;white-space:nowrap}tr.scen td{background:#0f131c;
font-weight:600}.b{display:inline-block;min-width:44px;text-align:center;padding:1px 8px;border-radius:999px;font-size:11.5px;
font-weight:700;color:#fff;text-decoration:none}.b.pass{background:var(--pass)}.b.fail{background:var(--fail)}.b.doc{background:var(--doc)}
.b.unsup{background:var(--unsup)}.b.err{background:var(--err)}.muted{color:var(--muted)}.k{color:var(--muted);font-size:12px}
details{background:var(--panel);border:1px solid var(--line);border-radius:8px;margin:8px 0;padding:8px 12px}summary{cursor:pointer}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:10px}@media(max-width:800px){.grid2{grid-template-columns:1fr}}
.tag{font-size:11px;border:1px solid var(--line);border-radius:4px;padding:0 5px;color:var(--muted);margin-left:6px}
.scroll{overflow-x:auto}.filters{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:0 0 10px}
.filters input[type=search]{background:var(--panel);border:1px solid var(--line);color:var(--text);border-radius:6px;padding:5px 9px;min-width:220px}
.filters label{background:var(--panel);border:1px solid var(--line);border-radius:6px;padding:4px 9px;cursor:pointer;user-select:none}
.hidden{display:none}
"""

FILTER_JS = """
<script>
(function(){
  var q=document.getElementById('f-q'), only=document.getElementById('f-only');
  var boxes=[].slice.call(document.querySelectorAll('.f-st'));
  function apply(){
    var text=q.value.toLowerCase(), want=boxes.filter(function(b){return b.checked}).map(function(b){return b.value});
    var rows=[].slice.call(document.querySelectorAll('#matrix tr.case'));
    rows.forEach(function(r){
      var st=r.getAttribute('data-st').split(' ');
      var okText=!text||r.getAttribute('data-q').indexOf(text)>=0;
      var okSt=!only.checked||st.some(function(s){return want.indexOf(s)>=0});
      r.classList.toggle('hidden',!(okText&&okSt));
    });
    [].slice.call(document.querySelectorAll('#matrix tr.scen')).forEach(function(h){
      var n=h.nextElementSibling, any=false;
      while(n&&!n.classList.contains('scen')){if(!n.classList.contains('hidden'))any=true;n=n.nextElementSibling;}
      h.classList.toggle('hidden',!any);
    });
  }
  [q,only].concat(boxes).forEach(function(e){e.addEventListener('input',apply);e.addEventListener('change',apply);});
})();
</script>
"""


def _e(value: Any) -> str:
    return html.escape(str(value), quote=True)


def _j(value: Any) -> str:
    return html.escape(json.dumps(value, indent=2, ensure_ascii=False, sort_keys=True))


def _anchor(r: dict[str, Any]) -> str:
    return f"r-{r['client']}-{r['client_version']}-{r['scenario']}-{r['case']}".replace(".", "_")


def _badge(r: dict[str, Any]) -> str:
    cls = STATUS_CLASS.get(r["status"], "err")
    return f'<a class="b {cls}" href="#{_anchor(r)}" title="{_e(r["reason"])}">{STATUS_SHORT.get(r["status"], r["status"])}</a>'


def _detail(r: dict[str, Any]) -> str:
    cls = STATUS_CLASS.get(r["status"], "err")
    parts = [f'<details id="{_anchor(r)}"><summary><span class="b {cls}">{STATUS_SHORT.get(r["status"])}</span> '
             f'<b>{_e(r["client"])}@{_e(r["client_version"])}</b> · {_e(r["scenario"])} / {_e(r["case"])} '
             f'<span class="muted">— {_e(r["title"])}</span></summary>']
    parts.append(f'<p>{_e(r["reason"])}</p>')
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
    received = (r.get("wire") or {}).get("arguments")
    parts.append('<div class="grid2"><div><div class="k">Expected arguments on the wire</div><pre>' + _j(expected)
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


def render_html(data: dict[str, Any]) -> str:
    results = data["results"]
    labels = list(OrderedDict.fromkeys(f"{r['client']}@{r['client_version']}" for r in results))
    index = {(f"{r['client']}@{r['client_version']}", r["scenario"], r["case"]): r for r in results}
    totals = data["summary"]["totals"]
    env = data.get("environment", {})

    out = ["<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\"><meta name=\"viewport\" "
           "content=\"width=device-width,initial-scale=1\"><title>Agent Reliability Lab — MCP client interoperability report</title>"
           f"<meta name=\"description\" content=\"Version-pinned, reproducible interoperability tests for MCP CLI clients: "
           f"{_e(', '.join(labels))}.\"><style>{CSS}</style></head><body><main>"]
    out.append("<h1>MCP client interoperability report</h1>")
    out.append(f'<p class="sub">Agent Reliability Lab {_e(data["tool"]["version"])} · run {_e(data["started_at"])} '
               f'({_e(data["duration_s"])} s) · commit <code>{_e((env.get("git_commit") or "unknown")[:12])}</code>'
               f'{" (uncommitted changes)" if env.get("git_dirty") else ""}</p>')

    out.append('<div class="cards">')
    out.append(f'<div class="card"><div class="n">{len(labels)}</div><div class="l">client versions</div></div>')
    out.append(f'<div class="card"><div class="n">{sum(len(s["cases"]) for s in data["scenarios"])}</div><div class="l">'
               f'cases in {len(data["scenarios"])} scenarios</div></div>')
    for status, cls, label in (("PASS", "pass", "pass"), ("FAIL", "fail", "unexpected behavior"),
                               ("DOCUMENTED_LIMITATION", "doc", "documented limitation"), ("ERROR", "err", "harness errors")):
        out.append(f'<div class="card {cls}"><div class="n">{totals.get(status, 0)}</div><div class="l">{label}</div></div>')
    out.append("</div>")

    out.append("<h2>Summary by client version</h2><div class=\"scroll\"><table><tr><th>Client</th><th>Pass</th><th>Fail</th>"
               "<th>Documented</th><th>Unsupported</th><th>Error</th><th>Total</th></tr>")
    for label, c in data["summary"]["by_client"].items():
        out.append(f"<tr><td><b>{_e(label)}</b></td><td>{c['PASS']}</td><td>{c['FAIL']}</td><td>{c['DOCUMENTED_LIMITATION']}</td>"
                   f"<td>{c['UNSUPPORTED']}</td><td>{c['ERROR']}</td><td>{c['total']}</td></tr>")
    out.append("</table></div>")

    out.append("<h2>Compatibility matrix</h2>")
    out.append('<div class="filters"><input type="search" id="f-q" placeholder="Filter cases (e.g. ref, null, 2^53)">'
               '<label><input type="checkbox" id="f-only"> only rows with</label>'
               '<label><input type="checkbox" class="f-st" value="FAIL" checked> FAIL</label>'
               '<label><input type="checkbox" class="f-st" value="DOC" checked> DOC</label>'
               '<label><input type="checkbox" class="f-st" value="ERR" checked> ERR</label></div>')
    out.append("<div class=\"scroll\"><table id=\"matrix\"><tr><th>Scenario / case</th><th>Style</th>")
    out.extend(f'<th class="c">{_e(l)}</th>' for l in labels)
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
        out.append("<p>Every case passed.</p>")
    out.extend(_detail(r) for r in notable)

    out.append("<h2>All results</h2>")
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

    out.append("""<h2>Methodology</h2>
<p>Each case starts a synthetic MCP server over stdio. The server uses no MCP SDK, so it never validates or rewrites input;
it records every JSON-RPC message it receives and echoes the arguments of <code>tools/call</code>. The client under test is the
real, pinned CLI (installed in an isolated prefix) invoked the way a developer or a shell-capable agent would invoke it.
The arguments that reached the server are compared with the expected wire values using strict JSON typing
(<code>true</code> is not <code>1</code>, <code>"42"</code> is not <code>42</code>).</p>
<ul><li><b>PASS</b> — the server received the expected arguments (or one of the explicitly accepted readings for ambiguous cases).</li>
<li><b>FAIL</b> — the server received different arguments, or the client failed without sending a valid call. Each expectation
states its basis (schema plus the client's own documentation). Known upstream reports are linked; a FAIL is not a claim that
maintainers have confirmed a bug.</li>
<li><b>DOC</b> — the deviation matches behavior the client documents, with a link to the source.</li>
<li><b>N/A</b> — the client does not offer the invocation style. <b>ERR</b> — a harness problem such as a timeout.</li></ul>
<p>Results are generated from <code>results/latest.json</code>; run <code>./scripts/reproduce.sh</code> to regenerate them.</p>""")
    out.append("</main>" + FILTER_JS + "</body></html>")
    return "\n".join(out)
