"""The paper's benchmark figures (stage 12): PDF for ``paper/figures``, PNG for ``results/``.

- ``reach_vs_span``: share of shapes the player can reach, by hand span and system
- ``difficulty_by_level``: difficulty at each level per system
- ``example_levels``: the same bars at each level, from the self-recorded golden clip

Drawn at the final print width, text at 8 pt. Needs matplotlib (dev dependency group).
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Any

from tartal.arrange.arranger import arrange
from tartal.paths import REPO_ROOT
from tartal.schema import HandProfile, LeadSheet, TabIR

from .report import SYSTEM_NAMES
from .stats import mean_std

if TYPE_CHECKING:
    from matplotlib.axes import Axes
    from matplotlib.figure import Figure

    from .benchmark import BenchConfig

Row = dict[str, Any]
GOLDEN = REPO_ROOT / "tests" / "golden" / "golden.leadsheet.json"

INK, MUTED, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
# colour and marker follow the system in every figure
STYLE = {
    "full": ("#257de0", "o"),
    "nohand": ("#f47230", "s"),
    "chords": ("#00b894", "^"),
    "naive": ("#f2a600", "D"),
}
RC: Any = {
    "font.size": 8, "axes.titlesize": 8, "axes.labelsize": 8, "legend.fontsize": 8,
    "xtick.labelsize": 8, "ytick.labelsize": 8, "axes.edgecolor": AXIS, "axes.linewidth": 0.8,
    "axes.labelcolor": MUTED, "xtick.color": MUTED, "ytick.color": MUTED, "text.color": INK,
    "xtick.labelcolor": MUTED, "ytick.labelcolor": MUTED, "axes.titlecolor": INK,
    "axes.spines.top": False, "axes.spines.right": False, "axes.titlelocation": "left",
    "axes.grid": True, "axes.grid.axis": "y", "grid.color": GRID, "grid.linewidth": 0.8,
    "axes.axisbelow": True, "legend.frameon": False, "legend.labelcolor": INK,
    "pdf.fonttype": 42, "figure.facecolor": "white", "svg.hashsalt": "tartal",
}  # fmt: skip


def _mean(rows: Sequence[Row], system: str, metric: str, **where: object) -> float:
    return mean_std(
        [
            float(r[metric])
            for r in rows
            if r["system"] == system and all(r[k] == v for k, v in where.items())
        ]
    )[0]


def _line(ax: Axes, system: str, x: Sequence[float], y: Sequence[float]) -> None:
    color, marker = STYLE[system]
    ax.plot(
        x, y, color=color, marker=marker, lw=2, ms=6, mec="white", mew=1, clip_on=False,
        solid_capstyle="round", label=SYSTEM_NAMES[system], zorder=4 if system == "full" else 3,
    )  # fmt: skip


def _legend(fig: Figure, ax: Axes) -> None:
    handles, labels = ax.get_legend_handles_labels()
    fig.legend(handles, labels, loc="outside upper center", ncols=len(labels), handlelength=1.8)


def reach_vs_span(rows: Sequence[Row], cfg: BenchConfig) -> Figure:
    """At the highest level, where shapes are widest. The right panel repeats the two arranger
    variants on their own scale, since they are close together."""
    import matplotlib.pyplot as plt

    level, spans = max(cfg.levels), sorted((*cfg.small_spans, *cfg.spans))
    y: dict[str, list[float]] = {
        s: [100 * _mean(rows, s, "reach_own", level=level, profile_span=x) for x in spans]
         for s in cfg.systems}  # fmt: skip
    close = [s for s in ("full", "nohand") if s in y]
    fig, axes = plt.subplots(1, 2, figsize=(6.8, 2.6), layout="constrained")
    panels: tuple[Sequence[str], ...] = (cfg.systems, close)
    for ax, systems in zip(axes, panels, strict=True):
        for s in systems:
            _line(ax, s, spans, y[s])
        ax.set_xticks(spans, [f"{x:g}" for x in spans])
        ax.set_xlabel("Hand span (mm)")
    axes[0].set_ylim(0, 100)
    axes[0].set_ylabel(f"Shapes in reach (%), level {level}")
    axes[0].set_title("All systems")
    low = min(v for s in close for v in y[s])
    axes[1].set_ylim(min(99.0, low - 0.15 * (100 - low)), 100)
    axes[1].set_title("Millimetres vs frets (zoomed axis)")
    _legend(fig, axes[0])
    return fig


def difficulty_by_level(rows: Sequence[Row], cfg: BenchConfig) -> Figure:
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(4.6, 2.8), layout="constrained")
    for s in cfg.systems:
        y = [_mean(rows, s, "difficulty", level=lv, profile_span=cfg.ablation_span)
             for lv in cfg.levels]  # fmt: skip
        _line(ax, s, cfg.levels, y)
    ax.set_xticks(cfg.levels)
    ax.set_ylim(bottom=0)
    ax.set_xlabel("Requested level")
    ax.set_ylabel("Difficulty score (mean over songs)")
    handles, labels = ax.get_legend_handles_labels()
    fig.legend(handles, labels, loc="outside upper center", ncols=2, handlelength=1.8)
    return fig


def _draw_tab(ax: Axes, tab: TabIR, first: int, last: int) -> None:
    per_bar = tab.time_sig[0] * tab.subdiv
    start, end = first * per_bar, last * per_bar
    for string in range(1, 7):
        ax.plot([start - 1, end], [string, string], color=AXIS, lw=0.8, zorder=1)
    for x in range(start, end + 1, per_bar):
        ax.plot([x - 1, x - 1] if x == start else [x, x], [1, 6], color=MUTED, lw=0.8, zorder=1)
    for bar in tab.bars[first:last]:
        for e in bar.events:
            for n in e.notes:
                ax.text(
                    e.slot + 0.5, n.string, str(n.fret), ha="center", va="center", fontsize=8,
                    color=INK, zorder=3, fontweight="bold" if n.role == "melody" else "normal",
                    bbox={"facecolor": "white", "edgecolor": "none", "pad": 0.8},
                )  # fmt: skip
    ax.set_ylim(6.6, 0.4)
    ax.set_xlim(start - 1.5, end + 0.5)
    ax.set_yticks(range(1, 7), list("eBGDAE"))
    ax.tick_params(length=0)
    ax.set_xticks([])
    ax.grid(False)
    for spine in ax.spines.values():
        spine.set_visible(False)


def example_levels(cfg: BenchConfig, golden: Path = GOLDEN) -> Figure:
    import matplotlib.pyplot as plt

    ls = LeadSheet.model_validate_json(golden.read_text(encoding="utf-8"))
    first, last = cfg.example_bars
    fig, axes = plt.subplots(
        len(cfg.levels), 1, figsize=(6.8, 1.25 * len(cfg.levels)), layout="constrained",
        squeeze=False,
    )  # fmt: skip
    for ax, level in zip(axes[:, 0], cfg.levels, strict=True):
        profile = HandProfile(
            max_span_mm=cfg.ablation_span, scale_length_mm=cfg.scale_length_mm, level=level
        )
        tab = arrange(ls, profile, level)
        _draw_tab(ax, tab, first, last)
        capo = f"capo {tab.capo}" if tab.capo else "no capo"
        ax.set_title(f"Level {level} ({capo})")
    return fig


def write_figures(rows: Sequence[Row], cfg: BenchConfig, png_dir: Path, pdf_dir: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    for d in (png_dir, pdf_dir):
        d.mkdir(parents=True, exist_ok=True)
    with matplotlib.rc_context(RC):
        figures = {
            "reach_vs_span": reach_vs_span(rows, cfg),
            "difficulty_by_level": difficulty_by_level(rows, cfg),
            "example_levels": example_levels(cfg),
        }
        for name, fig in figures.items():
            # no creation date, so a rerun gives the same file
            fig.savefig(pdf_dir / f"{name}.pdf", metadata={"CreationDate": None})
            fig.savefig(png_dir / f"{name}.png", dpi=200)
            plt.close(fig)
