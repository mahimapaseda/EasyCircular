#!/usr/bin/env python3
"""Render print-quality figures for the ICISAS 2026 camera-ready paper.

Usage (from repo root; needs matplotlib):
    python scripts/render_paper_figures.py

Reads docs/evaluation/rouge-report.json, so the figure always matches Table VI.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
ROUGE = ROOT / "docs" / "evaluation" / "rouge-report.json"
OUT = ROOT / "docs" / "conference" / "figures"

IEEE_COLUMN_INCHES = 3.5
SERIES = [
    ("rouge1", "rouge1_f1", "ROUGE-1", "#1f4e9c"),
    ("rouge2", "rouge2_f1", "ROUGE-2", "#6fa8dc"),
    ("rougeL", "rougeL_f1", "ROUGE-L", "#b4b4b4"),
]


def render_rouge() -> Path:
    data = json.loads(ROUGE.read_text(encoding="utf-8"))
    docs = data["docs"]
    labels = [re.sub(r"(\d)([a-z]+)$", r"\1(\2)", d["id"].replace("-", "/")) for d in docs]
    labels.append("Macro")

    plt.rcParams.update({"font.family": "serif", "font.serif": ["Times New Roman", "DejaVu Serif"]})
    fig, ax = plt.subplots(figsize=(IEEE_COLUMN_INCHES, 2.0), dpi=600)
    width = 0.26
    for offset, (key, macro_key, name, color) in enumerate(SERIES):
        values = [d[key]["f1"] for d in docs] + [data["macro"][macro_key]]
        xs = [i + (offset - 1) * width for i in range(len(labels))]
        ax.bar(xs, values, width, label=name, color=color, edgecolor="black", linewidth=0.3)

    ax.axvline(len(docs) - 0.5, color="black", linewidth=0.4, linestyle=":")
    ax.set_xticks(range(len(labels)))
    ax.set_xticklabels(labels, fontsize=6.5)
    ax.set_ylabel("F1", fontsize=7.5)
    ax.set_ylim(0, 0.6)
    ax.tick_params(axis="y", labelsize=6.5)
    ax.yaxis.grid(True, linewidth=0.3, color="#d0d0d0")
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.legend(fontsize=6.5, ncol=3, frameon=False, loc="upper center", bbox_to_anchor=(0.5, 1.13))
    fig.tight_layout(pad=0.2)

    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / "fig3-rouge-extractive.png"
    fig.savefig(path, dpi=600)
    plt.close(fig)
    return path


if __name__ == "__main__":
    print("Wrote", render_rouge())
