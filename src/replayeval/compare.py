"""Compare a run against a baseline."""

from __future__ import annotations

from typing import Any

BLOCKING = ("regressed", "failing", "removed")  # "known" failures do not block


def compare(current: dict[str, Any], baseline: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Return one row per case. Both arguments map case names to summaries.

    Statuses: regressed (passed before, fails now), failing, removed, degraded
    (still passing, lower pass rate), known (marked known_failure), fixed, new, ok.
    """
    before_all = baseline or {}
    rows = []
    for name in sorted(set(current) | set(before_all)):
        now, before = current.get(name), before_all.get(name)
        if now is None:
            status = "removed"
        elif not now["passed"] and now.get("known_failure"):
            status = "known"
        elif not now["passed"]:
            status = "regressed" if before and before["passed"] else "failing"
        elif before is None:
            status = "new"
        elif not before["passed"]:
            status = "fixed"
        elif now["pass_rate"] < before["pass_rate"]:
            status = "degraded"
        else:
            status = "ok"
        changed = False
        if now is not None and before is not None:
            changed = _distinct(now["answers"]) != _distinct(before["answers"])
        rows.append(
            {
                "name": name,
                "status": status,
                "now": now,
                "before": before,
                "answer_changed": changed,
            }
        )
    return rows


def _distinct(answers: list[Any]) -> set[str]:
    return {repr(a) for a in answers}


def is_blocking(rows: list[dict[str, Any]]) -> bool:
    return any(row["status"] in BLOCKING for row in rows)
