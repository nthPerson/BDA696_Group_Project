"""Draw the two result charts of the final report from the generated tables under reports/.

Run from the repository root:  uv run python docs/report/figures/make_result_figures.py

Writes, next to this file:

- ``gate_models.png``: macro-F1 of the four gate models on held-out RecoFit subjects.
- ``gated_vs_always_on.png``: frames processed and repetitions kept, gated against always-on
  vision on whole MM-Fit workouts with held-out subjects.

No number is typed in here: every value is read from a report, and the script stops if a row
it needs is missing, so a regenerated report cannot disagree with the figure unnoticed.
One model or setting is drawn in the accent colour (what the wearable and the live app run);
the others are grey. Every bar carries its value, so the figures also read in greyscale.
"""

from __future__ import annotations

import re
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT / "reports"
OUT = Path(__file__).resolve().parent

ACCENT = "#257de0"
GREY = "#b4b9c0"
INK = "#191919"
MUTED = "#666666"
GRID = "#e6e8eb"

plt.rcParams.update(
    {
        "font.size": 9,
        "axes.edgecolor": GRID,
        "axes.labelcolor": MUTED,
        "xtick.color": MUTED,
        "ytick.color": INK,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "savefig.dpi": 300,
        "savefig.bbox": "tight",
        "savefig.facecolor": "white",
    }
)


def macro_f1(report: str) -> float:
    """Pooled macro-F1 from a ``reports/loso_*.md`` header line (unitless, 0 to 1)."""
    text = (REPORTS / report).read_text(encoding="utf-8")
    found = re.search(r"macro-F1 \*\*([0-9.]+)\*\*", text)
    if not found:
        raise SystemExit(f"{report}: no pooled macro-F1 line")
    return float(found.group(1))


def table_row(text: str, start: str) -> list[str]:
    """Cells of the first Markdown table row that begins with ``start``."""
    for line in text.splitlines():
        if line.startswith(start):
            return [cell.strip() for cell in line.strip().strip("|").split("|")]
    raise SystemExit(f"reports/gating_heldout.md: no row starting with {start!r}")


def gate_models() -> None:
    """Horizontal bars: macro-F1 per gate model, the deployed model in the accent colour."""
    rows = [
        ("Energy threshold (baseline)", macro_f1("loso_energy_active_recofit_5fold.md"), GREY),
        ("Random forest (comparison)", macro_f1("loso_rf_active_recofit_5fold.md"), GREY),
        ("CNN, as trained", macro_f1("loso_cnn_active_recofit.md"), GREY),
        ("CNN, 8-bit, on the wearable", macro_f1("loso_cnn-int8_active_recofit.md"), ACCENT),
    ]
    fig, ax = plt.subplots(figsize=(5.6, 1.9))
    names = [r[0] for r in rows][::-1]
    values = [r[1] for r in rows][::-1]
    colors = [r[2] for r in rows][::-1]
    bars = ax.barh(names, values, color=colors, height=0.62)
    for bar, value in zip(bars, values, strict=True):
        ax.text(
            value + 0.012,
            bar.get_y() + bar.get_height() / 2,
            f"{value:.3f}",
            va="center",
            color=INK,
        )
    ax.set_xlim(0, 1)
    ax.set_xticks([0, 0.25, 0.5, 0.75, 1.0])
    ax.set_xlabel("Macro-F1 on held-out subjects (RecoFit, 5 subject-grouped folds)")
    ax.xaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    ax.tick_params(length=0)
    ax.spines["left"].set_visible(False)
    fig.savefig(OUT / "gate_models.png")
    plt.close(fig)


def gated_vs_always_on() -> None:
    """Two panels on one percentage scale: frames processed and repetitions kept, per gate."""
    text = (REPORTS / "gating_heldout.md").read_text(encoding="utf-8")
    # Table "All sessions, firmware constants": frames_pct is cell 4, rep_recall_pct cell 8.
    ideal = table_row(text, "| labels |  | 81 |")
    gate = table_row(text, "| cnn_int8 | held out | 81 | 5.08 |")
    # Table "Operating points" (on_windows 2, hold 6 s, preroll 2 s): frames_pct is cell 6,
    # rep_recall_pct cell 8.
    buffered = table_row(text, "| cnn_int8 | held out | 2 | 6.00 | 2.00 |")
    rows = [
        ("Always-on (baseline)", 100.0, 100.0, GREY),
        ("Ideal gate (labelled sets)", float(ideal[4]), float(ideal[8]), GREY),
        ("CNN gate", float(gate[4]), float(gate[8]), GREY),
        ("CNN gate + 2 s frame buffer", float(buffered[6]), float(buffered[8]), ACCENT),
    ][::-1]
    fig, axes = plt.subplots(1, 2, figsize=(6.4, 1.9), sharey=True)
    panels = [("Camera frames processed (%)", 1), ("Always-on repetitions kept (%)", 2)]
    for ax, (label, col) in zip(axes, panels, strict=True):
        values = [r[col] for r in rows]
        bars = ax.barh([r[0] for r in rows], values, color=[r[3] for r in rows], height=0.62)
        for bar, value in zip(bars, values, strict=True):
            ax.text(
                value + 1.5,
                bar.get_y() + bar.get_height() / 2,
                f"{value:.1f}",
                va="center",
                color=INK,
            )
        ax.set_xlim(0, 118)
        ax.set_xticks([0, 25, 50, 75, 100])
        ax.set_xlabel(label)
        ax.xaxis.grid(True, color=GRID, linewidth=0.8)
        ax.set_axisbelow(True)
        ax.tick_params(length=0)
        ax.spines["left"].set_visible(False)
    fig.subplots_adjust(wspace=0.08)
    fig.savefig(OUT / "gated_vs_always_on.png")
    plt.close(fig)


if __name__ == "__main__":
    gate_models()
    gated_vs_always_on()
    print("wrote", OUT / "gate_models.png", "and", OUT / "gated_vs_always_on.png")
