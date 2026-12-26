"""Self-contained HTML report with old and new answers and run history."""

from __future__ import annotations

import json
from html import escape
from typing import Any

from replayeval.compare import BLOCKING
from replayeval.report.console import format_cost, judge_total

_STYLE = """
body{font-family:system-ui,sans-serif;margin:2rem;color:#1d1d1f;background:#fff}
table{border-collapse:collapse;width:100%;margin:1rem 0}
th,td{border:1px solid #d2d2d7;padding:.4rem .6rem;text-align:left;vertical-align:top}
pre{white-space:pre-wrap;word-break:break-word;margin:0}
.bad{color:#b00020;font-weight:600}
"""


def _text(value: Any) -> str:
    return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, indent=2)


def _answers(summary: dict[str, Any] | None) -> str:
    if summary is None:
        return "-"
    distinct = list(dict.fromkeys(_text(a) for a in summary["answers"]))
    return "<hr>".join(f"<pre>{escape(a)}</pre>" for a in distinct)


def _table(head: list[str], rows: list[list[str]]) -> str:
    header = "".join(f"<th>{h}</th>" for h in head)
    body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in row) + "</tr>" for row in rows)
    return f"<table><tr>{header}</tr>{body}</table>"


def generate_html_report(
    rows: list[dict[str, Any]], history: list[dict[str, Any]] | None = None
) -> str:
    blocking = sum(r["status"] in BLOCKING for r in rows)
    verdict = f'<span class="bad">{blocking} blocking</span>' if blocking else "passed"
    total = judge_total(rows)
    parts = [
        '<!doctype html><html lang="en"><head><meta charset="utf-8">',
        f"<title>replayeval report</title><style>{_STYLE}</style></head><body>",
        f"<h1>replayeval report</h1><p>{verdict}, {len(rows)} cases",
        f", judge cost {format_cost(total)}</p>" if total is not None else "</p>",
    ]
    for row in sorted(rows, key=lambda r: r["status"] not in BLOCKING):
        now, before = row["now"], row["before"]
        status = row["status"]
        css = ' class="bad"' if status in BLOCKING else ""
        parts.append(f"<h2>{escape(row['name'])} <span{css}>{status}</span></h2>")
        if now and now.get("known_failure"):
            parts.append(f"<p>Known failure: {escape(now['known_failure'])}</p>")
        values = []
        for label, item in (("baseline", before), ("now", now)):
            if item:
                values.append(
                    [
                        label,
                        f"{item['pass_rate']:.0%}",
                        f"{item['seconds']:.2f}",
                        format_cost(item["cost"]),
                    ]
                )
        parts.append(_table(["", "pass rate", "seconds", "cost"], values))
        if now and now["input"] is not None:
            parts.append(f"<p>Input</p><pre>{escape(_text(now['input']))}</pre>")
        parts.append(_table(["baseline answer", "new answer"], [[_answers(before), _answers(now)]]))
        if row["limits"]:
            parts.append("<ul>" + "".join(f"<li>{escape(x)}</li>" for x in row["limits"]))
            parts.append("</ul>")
        if now and not now["passed"]:
            parts.append("<ul>" + "".join(f"<li>{escape(f)}</li>" for f in now["failures"]))
            parts.append("</ul>")
    if history:
        parts.append("<h2>History</h2>")
        parts.append(
            _table(
                ["time (UTC)", "model", "passed", "cost per case"],
                [[escape(c) for c in history_row(run)] for run in history],
            )
        )
    parts.append("</body></html>")
    return "".join(parts)


def history_row(run: dict[str, Any]) -> list[str]:
    cases = list(run["cases"].values())
    costs = [c["cost"] for c in cases if c["cost"] is not None]
    cost = sum(costs) / len(costs) if costs and len(costs) == len(cases) else None
    return [
        run.get("created", "?"),
        run.get("model") or "default",
        f"{sum(c['passed'] for c in cases)}/{len(cases)}",
        format_cost(cost),
    ]
