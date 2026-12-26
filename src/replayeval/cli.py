"""CLI commands: init, run, baseline."""

from __future__ import annotations

import typer

app = typer.Typer(help="replayeval - replay, evaluate, and compare LLM test cases")


@app.command()
def init():
    """Initialize a new replayeval project in the current directory."""
    typer.echo("Initialized replayeval project.")


@app.command()
def run():
    """Run registered test cases."""
    typer.echo("Running test cases...")


@app.command()
def baseline():
    """Create or update a baseline for comparison."""
    typer.echo("Baseline created.")


def main():
    app()


if __name__ == "__main__":
    main()