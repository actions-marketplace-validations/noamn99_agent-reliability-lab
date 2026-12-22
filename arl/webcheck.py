"""Generate the self-contained schema checker from the same measurements as the CLI."""
from __future__ import annotations

import base64
import hashlib
import json
from copy import deepcopy
from importlib import resources
from typing import Any

from . import __version__, check
from .rules import RULES, _LIST_CASES


def bundle(evidence_dict: dict[str, Any]) -> dict[str, Any]:
    """Supply rule wording and exact JSON strings, including integers unsafe in JS."""
    evidence = deepcopy(evidence_dict)
    evidence.pop("probes", None)  # Only the CLI and the offline upgrade report use advisory examples.
    if evidence.get("missing_cases"):
        raise ValueError("The schema checker requires a complete evidence matrix.")
    for case in evidence["cases"].values():
        case["expected_text"] = json.dumps(case["expected"], ensure_ascii=False, sort_keys=True)
        for versions in case["outcomes"].values():
            for o in versions.values():
                o["received_text"] = json.dumps(o["received"], ensure_ascii=False, sort_keys=True)
                if o["status"] != "PASS" or o.get("accepted_alternative"):
                    o["behavior"] = check._behavior(case, o)
    fields = ("id", "title", "summary", "cases", "recommendation", "fix_pairs", "scope")
    return {"version": __version__, "evidence": evidence, "list_cases": _LIST_CASES,
            "rules": [{k: getattr(rule, k) for k in fields} for rule in RULES]}


def render_checker(evidence: dict[str, Any]) -> str:
    """Embed all assets. The checker never needs to retrieve evidence at runtime."""
    web = resources.files("arl").joinpath("web")
    template = web.joinpath("index.html").read_text(encoding="utf-8")
    code = "\n".join(web.joinpath(name).read_text(encoding="utf-8") for name in ("engine.js", "export.js", "app.js"))
    digest = base64.b64encode(hashlib.sha256(code.encode()).digest()).decode("ascii")
    payload = json.dumps(bundle(evidence), ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    return (template.replace("{{SCRIPT_HASH}}", digest)
            .replace("{{CSS}}", web.joinpath("checker.css").read_text(encoding="utf-8"))
            .replace("{{SCRIPT}}", code)
            .replace("{{BUNDLE}}", payload.replace("<", r"\u003c")))
