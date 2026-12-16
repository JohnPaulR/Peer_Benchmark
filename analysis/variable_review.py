"""Variable review: coverage of every variable used and its distribution relative to asset size.

Not a stage of the build. Reads the Stage 1 profiles, the cached RIS panel and the mapping file,
and writes tables and figures to outputs/<asof>_<varset>/review/. Changes nothing upstream.

Two levels:
- the 51 profile variables (mapping-file lines), as they enter matching;
- the RIS source fields those lines are built from, as they are reported.

Run as-is: python analysis/variable_review.py   (after 01_profile.py)
"""

import sys
from pathlib import Path

import matplotlib
import numpy as np
import pandas as pd
from scipy import stats

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import matplotlib.ticker  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import common as c  # noqa: E402

# --------------------------------------------------------------------------- config
QUARTER = c.ASOF
SIZE_BIN_EDGES = [7.5, 8.0, 8.5, 9.0, 9.5, 10.0, 10.5, 11.0]   # log10 of assets in $: half-decade bins
REDUNDANT_RHO = 0.70             # |Spearman rho| above which two variables are listed as overlapping
SYMLOG_Y = {"i_fid_assets", "i_card_lines"}   # ratios to assets that reach far above 1
STAGE0, STAGE1 = c.out_dir("stage0"), c.out_dir("stage1")
OUT = c.out_dir("review")

# reference palette (dataviz skill): one series per panel, so one hue and its light step
INK, INK_2, LINE, BAND, GRID = "#191919", "#666666", "#257de0", "#b6d5f8", "#e6e6e6"


# --------------------------------------------------------------------------- profile variables
def q(x):
    return lambda s: s.quantile(x)


def profile_table(prof: pd.DataFrame, bq: pd.DataFrame, m: pd.DataFrame) -> pd.DataFrame:
    """One row per variable: coverage, status mix, distribution and size dependence."""
    d = prof[prof["quarter"] == QUARTER].merge(bq[["cert", "assets", "size_class"]], on="cert")
    d["log_assets"] = np.log10(d["assets"] * 1000)
    meta = m.drop_duplicates("line_id").set_index("line_id")
    conf = m.groupby("line_id")["confidence"].agg(lambda s: "medium" if (s == "medium").any() else "high")
    rows = []
    for line, g in d.groupby("line_id", sort=False):
        v = g["value"]
        ok = v.notna()
        rho = stats.spearmanr(g.loc[ok, "log_assets"], v[ok]).statistic if ok.sum() > 10 and v[ok].nunique() > 1 else np.nan
        rows.append({
            "line_id": line, "block": g["block"].iat[0], "family": g["family"].iat[0],
            "formula_041": meta.loc[line, "formula"], "confidence": conf.get(line, ""),
            "banks": len(g), "share_with_value": ok.mean(),
            "share_reported": (g["status"] == "reported").mean(), "share_zero": (g["status"] == "zero").mean(),
            "share_rolled_up": (g["status"] == "rolled_up").mean(),
            "share_missing": g["status"].isin(["missing", "short_history"]).mean(),
            "share_nonzero": (v[ok] != 0).mean(), "mean": v.mean(), "p10": v.quantile(0.10), "p25": v.quantile(0.25),
            "median": v.median(), "p75": v.quantile(0.75), "p90": v.quantile(0.90), "p99": v.quantile(0.99),
            "max": v.max(), "spearman_log_assets": rho,
            "share_of_industry": (g["amount"].clip(lower=0).sum() / g.drop_duplicates("cert")["total"].sum())
            if g["block"].iat[0] in ("asset", "funding") else np.nan,
        })
    return pd.DataFrame(rows)


def by_size(prof: pd.DataFrame, bq: pd.DataFrame) -> pd.DataFrame:
    """Coverage and quartiles of each variable within each size class."""
    d = prof[prof["quarter"] == QUARTER].merge(bq[["cert", "size_class"]], on="cert")
    d["size_class"] = pd.Categorical(d["size_class"], c.SIZE_LABELS)
    g = d.groupby(["line_id", "size_class"], observed=True, sort=False)
    out = pd.DataFrame({
        "banks": g.size(),
        "share_with_value": g["value"].apply(lambda s: s.notna().mean()),
        "share_nonzero": g["value"].apply(lambda s: (s.dropna() != 0).mean()),
        "p25": g["value"].quantile(0.25), "median": g["value"].median(), "p75": g["value"].quantile(0.75),
        "mean": g["value"].mean()}).reset_index()
    return out


def coverage_over_time(prof: pd.DataFrame) -> pd.DataFrame:
    g = prof.groupby(["line_id", "quarter"])["value"]
    return g.apply(lambda s: s.notna().mean()).unstack("quarter").reset_index()


def overlap_pairs(prof: pd.DataFrame) -> pd.DataFrame:
    """Pairs of variables that rank banks alike (|Spearman rho| above REDUNDANT_RHO)."""
    w = prof[(prof["quarter"] == QUARTER) & ~prof["block"].isin(["flag"])].pivot(
        index="cert", columns="line_id", values="value")
    w = w.loc[:, w.notna().mean() > 0.5]
    w = w.loc[:, w.nunique() > 1]
    r = w.rank().corr()
    iu = np.triu_indices(len(r), 1)
    pairs = pd.DataFrame({"a": r.index[iu[0]], "b": r.columns[iu[1]], "rho": r.values[iu]})
    return pairs[pairs["rho"].abs() >= REDUNDANT_RHO].sort_values("rho", key=abs, ascending=False)


# --------------------------------------------------------------------------- source fields
def source_fields(m: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for r in m.itertuples():
        for f in c.formula_fields(r.formula):
            rows.append({"field": f, "line_id": r.line_id, "form": r.form})
    s = pd.DataFrame(rows)
    return s.groupby("field").agg(lines=("line_id", lambda x: ", ".join(sorted(set(x)))),
                                  forms=("form", lambda x: ", ".join(sorted(set(x))))).reset_index()


def source_table(p: pd.DataFrame, fields: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Coverage of each source field in the as-of quarter: by form and by size class."""
    d = p[p["quarter"] == QUARTER].copy()
    d["size_class"] = pd.Categorical(d["size_class"].astype(str), c.SIZE_LABELS)
    labels = pd.read_csv(STAGE0 / "field_catalog.csv").drop_duplicates("field").set_index("field")["label"]
    by_form, by_sz = [], []
    for f in fields["field"]:
        if f not in d.columns:
            continue
        x = pd.to_numeric(d[f], errors="coerce")
        for form, g in x.groupby(d["form"]):
            by_form.append({"field": f, "form": form, "share_nonblank": g.notna().mean(),
                            "share_nonzero": (g.dropna() != 0).mean() if g.notna().any() else np.nan})
        for sz, g in x.groupby(d["size_class"], observed=True):
            by_sz.append({"field": f, "size_class": sz, "share_nonblank": g.notna().mean(),
                          "share_nonzero": (g.dropna() != 0).mean() if g.notna().any() else np.nan})
    bf = pd.DataFrame(by_form).pivot(index="field", columns="form", values=["share_nonblank", "share_nonzero"])
    bf.columns = [f"{a.replace('share_', '')}_{b}" for a, b in bf.columns]
    bs = pd.DataFrame(by_sz).pivot(index="field", columns="size_class", values="share_nonzero")
    bs.columns = [f"nonzero_{x}" for x in bs.columns]
    out = fields.set_index("field").join(labels).join(bf).join(bs).reset_index()
    return out, pd.DataFrame(by_sz)


# --------------------------------------------------------------------------- figures
def figure(prof: pd.DataFrame, bq: pd.DataFrame, block_lines: list[str], title: str, path: Path, log_y=()):
    d = prof[(prof["quarter"] == QUARTER) & prof["line_id"].isin(block_lines)].merge(bq[["cert", "assets"]], on="cert")
    d["log_assets"] = np.log10(d["assets"] * 1000)
    d["bin"] = np.digitize(d["log_assets"], SIZE_BIN_EDGES)
    banks = d.drop_duplicates("cert")
    centre = banks.groupby("bin")["log_assets"].median()
    counts = banks.groupby("bin").size()
    n = len(block_lines)
    cols = 4
    rows = int(np.ceil(n / cols))
    fig, axes = plt.subplots(rows, cols, figsize=(cols * 3.1, rows * 2.35), sharex=True, squeeze=False)
    for ax, line in zip(axes.flat, block_lines):
        g = d[d["line_id"] == line].groupby("bin")["value"]
        s = pd.DataFrame({"p25": g.quantile(0.25), "p50": g.median(), "p75": g.quantile(0.75),
                          "p90": g.quantile(0.90), "cov": g.apply(lambda v: v.notna().mean())}).join(centre)
        ax.fill_between(s["log_assets"], s["p25"], s["p75"], color=BAND, linewidth=0, label="25th–75th percentile")
        ax.plot(s["log_assets"], s["p90"], color=LINE, linewidth=1, linestyle=(0, (2, 2)), label="90th percentile")
        ax.plot(s["log_assets"], s["p50"], color=LINE, linewidth=2, label="median")
        low = s["cov"] < 0.95
        if low.any():
            ax.scatter(s.loc[low, "log_assets"], s.loc[low, "p50"], s=14, facecolor="white", edgecolor=INK, zorder=3,
                       linewidth=1, label="under 95% of banks have a value")
        if line in log_y:
            ax.set_yscale("log")
        elif line in SYMLOG_Y:
            ax.set_yscale("symlog", linthresh=0.1)
        ax.set_title(line, fontsize=9, color=INK, loc="left")
        if line not in log_y and line.split("_")[0] in ("a", "f", "r"):
            ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0, decimals=None))
        ax.grid(axis="y", color=GRID, linewidth=0.6)
        ax.tick_params(labelsize=7, colors=INK_2)
        for sp in ("top", "right"):
            ax.spines[sp].set_visible(False)
        for sp in ("left", "bottom"):
            ax.spines[sp].set_color(GRID)
        ax.set_xticks([7, 8, 9, 10, 11, 12])
        ax.set_xticklabels(["$10M", "$100M", "$1B", "$10B", "$100B", "$1T"])
    for ax in list(axes.flat)[n:]:
        ax.set_visible(False)
    handles, labels = axes.flat[0].get_legend_handles_labels()
    for ax in axes.flat[1:n]:
        h, lab = ax.get_legend_handles_labels()
        for hh, ll in zip(h, lab):
            if ll not in labels:
                handles.append(hh)
                labels.append(ll)
    fig.legend(handles, labels, loc="upper right", ncol=len(labels), fontsize=8, frameon=False)
    fig.suptitle(title, x=0.01, ha="left", fontsize=11, color=INK)
    fig.text(0.01, 0.005, f"Banks in {QUARTER} grouped into half-decade bins of total assets (log scale); each point "
             "sits at the bin's median assets. Banks per bin, smallest to largest: "
             + ", ".join(str(int(x)) for x in counts) + ". Source: FDIC RIS, four-quarter profiles.",
             fontsize=7, color=INK_2)
    fig.tight_layout(rect=(0, 0.02, 1, 0.95))
    fig.savefig(path, dpi=200)
    plt.close(fig)


# --------------------------------------------------------------------------- main
def main():
    prof = pd.read_parquet(STAGE1 / "profiles.parquet")
    bq = pd.read_parquet(STAGE1 / "bank_quarter.parquet")
    bq = bq[bq["quarter"] == QUARTER]
    m = c.load_map()
    m = m[~m["line_id"].isin(c.BLOCK_TOTAL_ID.values())]
    p = c.universe(pd.read_parquet(c.PANEL_FILE))

    var = profile_table(prof, bq, m)
    sz = by_size(prof, bq)
    cov_t = coverage_over_time(prof)
    pairs = overlap_pairs(prof)
    fields = source_fields(m)
    src, src_sz = source_table(p, fields)
    c.log(f"{len(var)} profile variables, {len(src)} source fields, {len(pairs)} overlapping pairs")

    for name, df in {"variables": var, "variables_by_size": sz, "variable_coverage_by_quarter": cov_t,
                     "variable_overlap_pairs": pairs, "source_fields": src}.items():
        df.to_csv(OUT / f"{name}.csv", index=False)

    order = [x for x in m["line_id"].drop_duplicates() if x in set(var["line_id"])]
    always_zero = set(var.loc[var["share_nonzero"] == 0, "line_id"])
    blocks = {"asset": "Asset mix: share of gross assets", "funding": "Funding mix: share of total assets",
              "revenue": "Revenue mix: share of trailing-four-quarter revenue",
              "indicator": "Activity indicators"}
    for block, title in blocks.items():
        lines = [x for x in order if var.set_index("line_id").loc[x, "block"] == block and x not in always_zero]
        figure(prof, bq, lines, f"{title}, by bank size, {QUARTER}", OUT / f"distribution_{block}.png",
               log_y={"i_dep_per_office", "i_offices"})
    c.log(f"review outputs written to {OUT}")


if __name__ == "__main__":
    main()
