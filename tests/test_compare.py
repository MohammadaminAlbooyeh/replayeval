"""Tests for comparison, reports and the CLI."""

from pathlib import Path

import pytest
from typer.testing import CliRunner

from replayeval.cli import app
from replayeval.compare import compare, is_blocking
from replayeval.config import Config
from replayeval.report.markdown import generate_markdown_report


def summary(pass_rate=1.0, passed=True, answer="a"):
    return {
        "pass_rate": pass_rate,
        "passed": passed,
        "answers": [answer],
        "seconds": 0.1,
        "cost": None,
        "failures": [] if passed else ["contains: <b> @someone"],
    }


def test_statuses():
    before = {"a": summary(), "b": summary(0, False), "c": summary(), "d": summary()}
    now = {"a": summary(0, False), "b": summary(), "c": summary(0.8, answer="z"), "e": summary()}
    rows = {r["name"]: r for r in compare(now, before)}
    assert {n: r["status"] for n, r in rows.items()} == {
        "a": "regressed",
        "b": "fixed",
        "c": "degraded",
        "d": "removed",
        "e": "new",
    }
    assert rows["c"]["answer_changed"] and not rows["b"]["answer_changed"]
    assert is_blocking(list(rows.values()))
    assert not is_blocking(compare({"a": summary()}, {"a": summary()}))


def test_markdown_report_is_escaped():
    report = generate_markdown_report(compare({"a|b": summary(0, False)}, None))
    assert "a\\|b" in report and "<b>" not in report and "@someone" not in report


def test_cli_baseline_then_regression():
    runner = CliRunner()
    assert runner.invoke(app, ["run"]).exit_code == 2  # nothing to run is not a pass
    assert runner.invoke(app, ["init"]).exit_code == 0
    assert runner.invoke(app, ["baseline"]).exit_code == 0
    assert runner.invoke(app, ["run"]).exit_code == 0

    example = Path("eval_example.py")
    example.write_text(example.read_text().replace("within 14 days", "within 30 days"))
    result = runner.invoke(app, ["run", "--markdown", "report.md"])
    assert result.exit_code == 1, result.output
    assert "regressed" in Path("report.md").read_text()


@pytest.mark.parametrize(
    "before, now, status",
    [
        ((1.0, 1.0), (1.1, 1.0), "ok"),
        ((1.0, 1.0), (1.3, 1.0), "over_limit"),
        ((1.0, 1.0), (None, 1.0), "over_limit"),
        ((None, 1.0), (5.0, 1.0), "ok"),
        ((0.0, 1.0), (0.1, 1.0), "over_limit"),
        ((1.0, 0.01), (1.0, 0.2), "ok"),  # big ratio, tiny difference
        ((1.0, 1.0), (1.0, 2.0), "over_limit"),
    ],
)
def test_cost_and_latency_limits(before, now, status):
    def item(cost, seconds):
        return {**summary(), "cost": cost, "seconds": seconds}

    config = Config(max_cost_increase=0.2, max_latency_increase=0.5)
    (row,) = compare({"c": item(*now)}, {"c": item(*before)}, config)
    assert row["status"] == status
    assert is_blocking([row]) is (status == "over_limit")
    (unlimited,) = compare({"c": item(*now)}, {"c": item(*before)}, Config())
    assert unlimited["status"] == "ok"


def test_cli_fails_on_cost_increase():
    runner = CliRunner()
    template = (
        "from replayeval import case, expect, record_usage\n@case()\ndef t():\n"
        "    record_usage('m', 1, 1, cost_usd={})\n    expect('a').contains('a')\n"
    )
    Path("replayeval.toml").write_text("max_cost_increase = 0.1\n")
    Path("eval_c.py").write_text(template.format(1.0))
    assert runner.invoke(app, ["baseline"]).exit_code == 0
    Path("eval_c.py").write_text(template.format(2.0))
    result = runner.invoke(app, ["run", "--markdown", "r.md", "--html", "r.html"])
    assert result.exit_code == 1, result.output
    assert "cost rose" in result.output
    assert "cost rose" in Path("r.md").read_text() and "cost rose" in Path("r.html").read_text()
