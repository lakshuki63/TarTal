"""`tartal` command line. Later stages fill in the commands; the same functions back the API."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console

from tartal import __version__

app = typer.Typer(
    name="tartal",
    help="Any song -> guitar tabs fitted to your hand span, scale length and level.",
    no_args_is_help=True,
    add_completion=False,
)
console = Console()


def _version(value: bool) -> None:
    if value:
        console.print(f"tartal {__version__}")
        raise typer.Exit()


@app.callback()
def main(
    version: Annotated[
        bool,
        typer.Option("--version", callback=_version, is_eager=True, help="Show version and exit."),
    ] = False,
) -> None:
    """TarTal command line."""


def _not_yet(stage: str) -> None:
    console.print(f"[yellow]Not built yet: arrives in {stage}.[/yellow]")
    raise typer.Exit(code=1)


@app.command()
def listen(audio: Path) -> None:
    """Audio file -> lead sheet JSON."""
    _not_yet("stage 2 (listen pipeline)")


@app.command()
def arrange(
    leadsheet: Path,
    level: Annotated[int, typer.Option(min=1, max=5)] = 1,
    span: Annotated[float, typer.Option(help="max hand span in mm")] = 100.0,
    scale: Annotated[float, typer.Option(help="scale length in mm")] = 648.0,
) -> None:
    """Lead sheet -> tab JSON for a hand profile and level."""
    _not_yet("stage 4 (arranger v1)")


@app.command()
def render(tab: Path, html: Annotated[Path | None, typer.Option()] = None) -> None:
    """Tab JSON -> alphaTex / HTML viewer."""
    _not_yet("stage 4 (alphaTex render)")


@app.command(name="eval")
def eval_(directory: Path) -> None:
    """Compute metrics for the tabs in a directory."""
    _not_yet("stage 7a (eval metrics)")


@app.command()
def bench(config: Path) -> None:
    """Run the benchmark from a YAML config."""
    _not_yet("stage 12 (benchmark)")


if __name__ == "__main__":
    app()
