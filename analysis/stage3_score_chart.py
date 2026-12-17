"""Score distributions behind the SIM_FLOOR proposal (Stage 3 gate).

Not a stage. Reads the Stage 3 score histograms and peers and draws one figure: the combined
score and its three overlaps, for three sets of pairs in the as-of quarter:
  - every pair of banks in the first size band (similar size),
  - those that also pass the Rule 3 gate,
  - the peers M4 would pick with no floor (M4nf).
Each curve is a share of its own pairs per 0.01 of score. Vertical lines mark the starting floor
(0.60), the equal-error proposal (0.72) and the 95th percentile of similar-size pairs (0.80).

Run as-is: python analysis/stage3_score_chart.py   (after 03_match.py)
"""

import sys
from pathlib import Path

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import common as c  # noqa: E402

# --------------------------------------------------------------------------- config
QUARTER = c.ASOF
STAGE3 = c.out_dir("stage3")
OUT = c.out_dir("review") / "stage3_score_distribution.png"
BIN = 0.01
FLOORS = [(0.60, "0.60"), (0.72, "0.72"), (0.80, "0.80")]
MEASURES = [("s", "Combined score S"), ("o_asset", "Asset overlap"), ("o_fund", "Funding overlap"),
            ("o_rev", "Revenue overlap")]
SERIES = [("same_band", "Similar-size pairs", "#257de0"),
          ("same_band_gate", "…that pass the gate", "#f47230"),
          ("M4nf", "M4 peers, no floor", "#00b894")]
LABEL_AT = {"same_band": (0.55, -6, "right"), "same_band_gate": (0.765, -8, "right"),
            "M4nf": (0.86, 6, "left")}  # where each direct label sits on the combined-score panel
INK, INK_2, GRID = "#191919", "#666666", "#e6e6e6"


def shares(values, weights=None):
    edges = np.arange(0, 1 + BIN, BIN)
    h, _ = np.histogram(np.clip(values, 0, 1 - 1e-9), bins=edges, weights=weights)
    return edges[:-1] + BIN / 2, h / h.sum()


def main():
    hist = pd.read_parquet(STAGE3 / "score_histograms.parquet")
    hist = hist[hist["quarter"] == QUARTER]
    peers = pd.read_parquet(STAGE3 / "peers.parquet", filters=[("quarter", "==", QUARTER), ("arm", "==", "M4nf")])
    peers = peers.rename(columns={"s_combined": "s"})
    print(f"histogram rows {len(hist)}, M4nf peer rows {len(peers)}")

    fig, axes = plt.subplots(2, 2, figsize=(10, 6.4), sharex=True)
    for ax, (m, title) in zip(axes.flat, MEASURES):
        for key, label, color in SERIES:
            if key == "M4nf":
                x, y = shares(peers[m].to_numpy())
                n = len(peers)
            else:
                h = hist[(hist["measure"] == m) & (hist["pairs"] == key)]
                x, y = shares(h["bin_low"].to_numpy() + 1e-6, h["count"].to_numpy())
                n = int(h["count"].sum())
            ax.plot(x, y, color=color, linewidth=2, label=f"{label} ({n:,})" if m == "s" else label)
            if m == "s":
                at, dx, ha = LABEL_AT[key]
                i = int(np.argmin(np.abs(x - at)))
                ax.annotate(label, (x[i], y[i]), xytext=(dx, 0), textcoords="offset points", fontsize=7.5,
                            color=INK, ha=ha, va="center", bbox=dict(facecolor="white", edgecolor="none", pad=0.3))
        if m == "s":
            top = ax.get_ylim()[1]
            for f, lab in FLOORS:
                ax.axvline(f, color=INK_2, linewidth=0.8, linestyle=(0, (3, 3)))
                ax.text(f + 0.005, top * 1.01, lab, va="bottom", ha="left", fontsize=7, color=INK_2)
        ax.set_title(title, fontsize=9.5, color=INK, loc="left")
        ax.set_xlim(0.2, 1.0)
        ax.grid(axis="y", color=GRID, linewidth=0.6)
        ax.tick_params(colors=INK_2, labelsize=8)
        for sp in ("top", "right"):
            ax.spines[sp].set_visible(False)
        for sp in ("left", "bottom"):
            ax.spines[sp].set_color(GRID)
        ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0, decimals=0))
    handles, labels = axes.flat[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper right", ncol=3, fontsize=8, frameon=False)
    fig.suptitle(f"Similarity scores, {QUARTER}", x=0.01, ha="left", fontsize=11, color=INK)
    fig.text(0.01, 0.005, "Share of each set's pairs per 0.01 of score. Similar size: candidate assets 0.5 to 1.5 times "
             "the target's. Dashed lines: the starting floor (0.60), the equal-error\nproposal (0.72) and the 95th percentile of similar-size pairs (0.80). Gate: Rule 3 (main families and dominant line, or the fee line). Source: FDIC RIS, "
             "four-quarter profiles; outputs/2026Q3_v2/stage3.", fontsize=7, color=INK_2)
    fig.tight_layout(rect=(0, 0.05, 1, 0.94))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT, dpi=200)
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
