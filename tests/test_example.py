"""The shipped example passes, and breaking it makes `replayeval run` exit non-zero."""

import shutil
import subprocess
import sys
from pathlib import Path

EXAMPLE = Path(__file__).parent.parent / "examples" / "fastapi_chatbot"


def replayeval_run(folder):
    command = [sys.executable, "-B", "-m", "replayeval.cli", "run"]
    return subprocess.run(command, cwd=folder, capture_output=True, text=True)


def test_example_passes_then_reports_a_regression(tmp_path):
    folder = tmp_path / "example"
    shutil.copytree(EXAMPLE, folder, ignore=shutil.ignore_patterns("__pycache__", "runs"))
    assert (folder / ".replayeval" / "baseline.json").exists()

    result = replayeval_run(folder)
    assert result.returncode == 0, result.stdout + result.stderr

    app = folder / "app.py"
    app.write_text(app.read_text().replace("within 14 days", "within 30 days"))
    result = replayeval_run(folder)
    assert result.returncode == 1, result.stdout + result.stderr
    assert "regressed" in result.stdout

    app.write_text(app.read_text().replace("within 30 days", "within 14 days"))
    assert replayeval_run(folder).returncode == 0


def test_failure_without_a_baseline_exits_non_zero(tmp_path):
    (tmp_path / "replayeval.toml").write_text("")
    (tmp_path / "eval_bad.py").write_text(
        "from replayeval import case, expect\n@case()\ndef t():\n    expect('a').contains('b')\n"
    )
    assert replayeval_run(tmp_path).returncode == 1
