"""Compare a run against a baseline."""

from __future__ import annotations

from typing import Any

from replayeval.config import Config

BLOCKING = ("regressed", "failing", "removed", "over_limit")  # "known" failures do not block


def over_limits(now: dict[str, Any], before: dict[str, Any], config: Config) -> list[str]:
    """Why a case costs or takes too much more than in the baseline."""
    reasons = []
    allowed = config.max_cost_increase
    old, new = before.get("cost"), now.get("cost")
    if allowed is not None and old is not None:
        if new is None:
            reasons.append(f"cost is unknown, was ${old:.5f}")
        elif new > old * (1 + allowed) + 1e-12:
            reasons.append(f"cost rose from ${old:.5f} to ${new:.5f}, allowed +{allowed:.0%}")
    allowed = config.max_latency_increase
    old, new = before["seconds"], now["seconds"]
    # Short calls vary a lot in relative terms, so also require an absolute difference.
    if allowed is not None and new > old * (1 + allowed) and new - old >= config.min_latency_delta:
        reasons.append(f"time rose from {old:.2f}s to {new:.2f}s, allowed +{allowed:.0%}")
    return reasons


def compare(
    current: dict[str, Any], baseline: dict[str, Any] | None, config: Config | None = None
) -> list[dict[str, Any]]:
    """Return one row per case. Both arguments map case names to summaries.

    Statuses: regressed (passed before, fails now), failing, removed, degraded
    (still passing, lower pass rate), over_limit (passing, but cost or time rose more than
    config allows), known (marked known_failure), fixed, new, ok.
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
        limits: list[str] = []
        if config and now and before and now["passed"]:
            limits = over_limits(now, before, config)
            if limits:
                status = "over_limit"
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
                "limits": limits,
            }
        )
    return rows


def _distinct(answers: list[Any]) -> set[str]:
    return {repr(a) for a in answers}


def is_blocking(rows: list[dict[str, Any]]) -> bool:
    return any(row["status"] in BLOCKING for row in rows)
