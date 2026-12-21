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
def listen(
    audio: Path,
    force: Annotated[
        list[str] | None,
        typer.Option("--force", help="recompute a step (repeatable), or 'all'"),
    ] = None,
    out: Annotated[Path | None, typer.Option(help="also copy the lead sheet here")] = None,
    device: Annotated[str, typer.Option(help="auto, cuda or cpu")] = "auto",
    beats_per_bar: Annotated[
        int | None,
        typer.Option(min=2, max=12, help="the song's meter when the detected one is wrong"),
    ] = None,
    indian: Annotated[
        str, typer.Option(help="Indian features (Sa, drone, raga, gamak): auto, on or off")
    ] = "auto",
    tala: Annotated[
        str | None, typer.Option(help="dadra, rupak, keherwa or teentaal (bars follow the vibhag)")
    ] = None,
    sam_beat: Annotated[
        int, typer.Option(min=0, help="beat index of sam (in the lead sheet without a tala)")
    ] = 0,
) -> None:
    """Audio file -> lead sheet JSON (cached by audio hash)."""
    import shutil

    from rich.table import Table

    from tartal.listen.audio import AudioTooLarge, AudioTooLong, UnsupportedAudio
    from tartal.listen.pipeline import listen as run_listen

    try:
        result = run_listen(
            audio,
            force=force or (),
            device=device,
            beats_per_bar=beats_per_bar,
            indian_mode=indian,  # type: ignore[arg-type]
            tala=tala,
            sam_beat=sam_beat,
        )
    except (FileNotFoundError, UnsupportedAudio, AudioTooLong, AudioTooLarge, ValueError) as e:
        console.print(f"[red]{type(e).__name__}: {e}[/red]")
        raise typer.Exit(code=2) from e
    table = Table("step", "seconds", "peak VRAM (MB)", "cached")
    for t in result.timings:
        table.add_row(t.name, f"{t.seconds:.2f}", f"{t.peak_mb:.0f}", "yes" if t.cached else "")
    console.print(table)
    for w in result.leadsheet.warnings:
        console.print(f"[yellow]warning:[/yellow] {w}")
    if out is not None:
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(result.path, out)
    console.print(str(out or result.path))


@app.command()
def arrange(
    leadsheet: Path,
    level: Annotated[int, typer.Option(min=1, max=5)] = 1,
    span: Annotated[float, typer.Option(help="max hand span in mm")] = 100.0,
    scale: Annotated[float, typer.Option(help="scale length in mm")] = 648.0,
    capo: Annotated[str, typer.Option(help="'auto' (search capo 0-7) or 0-7")] = "auto",
    texture: Annotated[
        str,
        typer.Option(
            help="auto (the level's), melody, melody_open_bass, melody_bass_13, arpeggio, "
            "fingerstyle_alt_bass, fingerstyle_full"
        ),
    ] = "auto",
    indian: Annotated[
        str, typer.Option(help="use the lead sheet's Indian features: auto (if present) or off")
    ] = "auto",
    out: Annotated[Path | None, typer.Option(help="tab JSON path (default: next to input)")] = None,
) -> None:
    """Lead sheet -> tab JSON for a hand profile and level."""
    import time

    from pydantic import ValidationError

    from tartal.arrange.arranger import arrange as run_arrange
    from tartal.schema import ArrangeOptions, HandProfile, LeadSheet

    try:
        ls = LeadSheet.model_validate_json(leadsheet.read_text(encoding="utf-8"))
        options = ArrangeOptions.model_validate(
            {
                "capo": capo if capo == "auto" else int(capo),
                "texture": texture,
                "indian_mode": indian,
            }
        )
        profile = HandProfile(max_span_mm=span, scale_length_mm=scale, level=level)
    except (OSError, ValueError, ValidationError) as e:
        console.print(f"[red]{type(e).__name__}: {e}[/red]")
        raise typer.Exit(code=2) from e
    t0 = time.perf_counter()
    tab = run_arrange(ls, profile, level, options)
    elapsed = time.perf_counter() - t0
    if out is None:
        stem = leadsheet.name.split(".")[0]
        out = leadsheet.with_name(f"{stem}.level{level}.tab.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(tab.model_dump_json(indent=1), encoding="utf-8")
    s = tab.summary
    n_events = sum(len(b.events) for b in tab.bars)
    console.print(
        f"level {level} · capo {tab.capo} · {len(tab.bars)} bars · {n_events} events · "
        f"melody {s.melody_coverage:.0%} · max span {s.max_span_mm:.1f} mm · "
        f"fast moves {s.fast_moves} · difficulty {s.difficulty:.2f} · {elapsed:.2f} s"
    )
    if s.capo_costs:
        costs = " ".join(f"{c}:{v:.1f}" for c, v in sorted(s.capo_costs.items()))
        console.print(f"capo search (total cost per capo): {costs}")
    for w in tab.warnings:
        console.print(f"[yellow]warning:[/yellow] {w}")
    console.print(str(out))


@app.command()
def render(
    tab: Path,
    html: Annotated[Path | None, typer.Option(help="write a self-contained viewer page")] = None,
    alphatex: Annotated[Path | None, typer.Option(help="write the alphaTex text")] = None,
    title: Annotated[str | None, typer.Option(help="title (default: file name)")] = None,
) -> None:
    """Tab JSON -> alphaTex (printed, or --alphatex FILE) and/or an HTML viewer (--html FILE)."""
    from pydantic import ValidationError

    from tartal.render.alphatex import render_alphatex
    from tartal.render.html import viewer_page
    from tartal.schema import TabIR

    try:
        tab_ir = TabIR.model_validate_json(tab.read_text(encoding="utf-8"))
    except (OSError, ValueError, ValidationError) as e:
        console.print(f"[red]{type(e).__name__}: {e}[/red]")
        raise typer.Exit(code=2) from e
    name = title or tab.name.split(".")[0]
    text = render_alphatex(tab_ir, title=name)
    for path, content in ((alphatex, text), (html, None)):
        if path is None:
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            content if content is not None else viewer_page(text, name),
            encoding="utf-8",
            newline="\n",
        )
        console.print(str(path))
    if html is None and alphatex is None:
        typer.echo(text, nl=False)


@app.command(name="eval")
def eval_(
    directory: Path,
    out: Annotated[Path, typer.Option(help="metrics CSV (one row per tab)")] = Path("results.csv"),
    system: Annotated[str, typer.Option(help="system name written in every row")] = "tartal",
    levels: Annotated[str | None, typer.Option(help="comma list, e.g. 1,3,5")] = None,
    songs: Annotated[str | None, typer.Option(help="comma list of song ids, e.g. S01,S02")] = None,
    sa_csv: Annotated[Path | None, typer.Option(help="CSV with columns song,sa_hz")] = None,
    cache: Annotated[
        Path | None, typer.Option(help="lead-sheet cache (default data/cache)")
    ] = None,
) -> None:
    """Six metrics for the <song>.level<N>.tab.json files in a directory -> CSV.

    Also writes <out>.monotonicity.csv (one row per song)."""
    from pydantic import ValidationError

    from tartal.eval.run import COLUMNS, MONO_COLUMNS, evaluate_dir, load_sa_csv, write_csv
    from tartal.paths import data_dir

    if not directory.is_dir():
        console.print(f"[red]not a directory: {directory}[/red]")
        raise typer.Exit(code=2)
    try:
        rows, mono = evaluate_dir(
            directory,
            cache or data_dir() / "cache",
            system=system,
            songs=songs.split(",") if songs else None,
            levels=[int(x) for x in levels.split(",")] if levels else None,
            sa_by_song=load_sa_csv(sa_csv),
        )
    except (OSError, ValueError, ValidationError) as e:
        console.print(f"[red]{type(e).__name__}: {e}[/red]")
        raise typer.Exit(code=2) from e
    if not rows:
        console.print(f"[red]no <song>.level<N>.tab.json files in {directory}[/red]")
        raise typer.Exit(code=1)
    mono_out = out.with_name(out.stem + ".monotonicity.csv")
    write_csv(out, rows, COLUMNS)
    write_csv(mono_out, mono, MONO_COLUMNS)
    console.print(f"{len(rows)} tabs, {len(mono)} songs")
    console.print(str(out))
    console.print(str(mono_out))


@app.command()
def bench(config: Path) -> None:
    """Run the benchmark from a YAML config."""
    _not_yet("stage 12 (benchmark)")


if __name__ == "__main__":
    app()
