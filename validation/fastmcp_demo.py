"""Refresh the embedded #7422 recordings with python -m validation.fastmcp_demo."""
import base64
import hashlib
import json
from pathlib import Path
import shlex

from arl.compare import strict_equal
from validation.fastmcp_ts_7422 import DATA, cases

PAGE = Path(__file__).resolve().parents[1] / "report" / "fastmcp-7422.html"


def compact(value):
    # Store wire JSON as text. Parsing an unsafe integer in the browser would change it.
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def recordings():
    rows = []
    for key, (_, case) in cases().items():
        pair = DATA["cases"][key]
        before, after = pair["before"], pair["after"]
        old, new = (any(strict_equal(x, allowed) for allowed in case.acceptable())
                    for x in (before, after))
        if old and not new:
            raise ValueError(f"Unexpected regression in archived comparison: {key}")
        status = "same" if old else "fixed" if new else "miss"
        args = ["--input-json", compact(case.payload)] if case.style == "json" else case.args
        rows.append(dict(key=key, title=case.title, status=status, sent=shlex.join(args),
                         before=compact(before), after=compact(after), expected=compact(case.expect)))
    rows.sort(key=lambda row: row["key"] != "json-string-unions/integer-text-first")
    return rows


def refresh(page):
    start, end = '<script type="application/json" id="records">', '</script>'
    prefix, data = page.split(start)
    _, scripts = data.split(end, 1)
    script = scripts.split("<script>")[1].split(end)[0]
    digest = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    before, policy = prefix.split("script-src 'sha256-")
    prefix = before + "script-src 'sha256-" + digest + "'" + policy.split("'", 1)[1]
    encoded = ",\n".join(compact(row).replace("<", "\\u003c") for row in recordings())
    return prefix + start + "\n[\n" + encoded + "\n]\n" + end + scripts


if __name__ == "__main__":
    PAGE.write_text(refresh(PAGE.read_text(encoding="utf-8")), encoding="utf-8")
