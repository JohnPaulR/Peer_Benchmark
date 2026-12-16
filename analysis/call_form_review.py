"""Should peers be segmented by Call Report form (031, 041, 051)?

Not a stage of the build. Reads the Stage 1 profiles and the Stage 2 main-line table and asks
four questions of the as-of quarter. Writes tables to outputs/<asof>_<varset>/review/.
Changes nothing upstream; no parameter is tuned here.

1. Overlap: how the forms line up with size, and where two forms meet at the same size.
2. Information: does the form say anything about a bank's business model that its size does
   not? (Cross-validated AUC of telling 041 from 051 by size alone, and by size plus mix.)
   Do the nearest banks by business mix, inside the size band, already share the target's form?
3. Cost: how many gate-passing candidates in the first size band a hard split would remove,
   for a split by form and for a split of 031 from 041 and 051 together.
4. Outcomes: does the form add to the explained variance of pre-tax ROA and the efficiency
   ratio once size and category are known?

Run as-is: python analysis/call_form_review.py   (after 02_main_lines.py)
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats
from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor
from sklearn.linear_model import LinearRegression
from sklearn.metrics import r2_score, roc_auc_score
from sklearn.model_selection import KFold, StratifiedKFold, cross_val_predict

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import common as c  # noqa: E402

# --------------------------------------------------------------------------- config
QUARTER = c.ASOF
SEED = c.SEED
FOLDS = 5
NEIGHBOURS = 10                          # nearest banks by business mix, inside the size band
BAND = c.PARAMS["BAND_STEPS"][0]         # the first size band of Rule 5 (0.5 to 1.5)
MIN_PEERS = c.PARAMS["MIN_PEERS"]
AUC_RANGE = (1e5, 5e6)                   # $100M to $5B (thousands): where 041 and 051 both file
# Lines collected on one form only are left out or merged, so the mix means the same on every form
MERGE_INTO_OTHER = ["r_trade", "r_secz"]  # rolled up into r_other on the 051
SIZE_BINS = [0, 1e5, 3e5, 1e6, 3e6, 5e6, 1e7, 1e8, np.inf]
SIZE_BIN_LABELS = ["<100M", "100M-300M", "300M-1B", "1B-3B", "3B-5B", "5B-10B", "10B-100B", ">=100B"]

STAGE1, STAGE2 = c.out_dir("stage1"), c.out_dir("stage2")
OUT = c.out_dir("review")


# --------------------------------------------------------------------------- data
def load():
    prof = pd.read_parquet(STAGE1 / "profiles.parquet")
    prof = prof[prof["quarter"] == QUARTER]
    bq = pd.read_parquet(STAGE1 / "bank_quarter.parquet")
    main = pd.read_parquet(STAGE2 / "main_lines.parquet")
    fam = pd.read_parquet(STAGE2 / "family_shares.parquet")
    req = pd.read_parquet(STAGE2 / "gate_requirements.parquet")
    now = main[main["quarter"] == QUARTER].merge(
        bq.loc[bq["quarter"] == QUARTER, ["cert", "name", "form", "assets", "size_class", "roa_pretax",
                                          "efficiency_ratio"]], on="cert", how="left", validate="one_to_one")
    now["category"] = np.where(now["group"] == "fee_based", "Fee: " + now["fee_line"],
                               np.where(now["group"] == "specialist", "Spec: " + now["top_family"], "Diversified"))
    now["size_bin"] = pd.cut(now["assets"], SIZE_BINS, labels=SIZE_BIN_LABELS, right=False)
    return prof, now.set_index("cert"), fam, req


def mix(prof: pd.DataFrame, certs: pd.Index) -> pd.DataFrame:
    """Asset, funding and revenue shares, comparable across forms: lines rolled up on the 051 are
    merged into the revenue residual for every bank. Square roots, so Euclidean distance within a
    block is the Hellinger distance. A bank without a revenue mix gets zeros in that block."""
    p = prof[prof["block"].isin(["asset", "funding", "revenue"])].copy()
    rev = p["block"] == "revenue"
    p.loc[rev & p["line_id"].isin(MERGE_INTO_OTHER), "line_id"] = c.BLOCK_RESIDUAL["revenue"]
    w = p.groupby(["cert", "line_id"])["value"].sum(min_count=1).unstack()
    return np.sqrt(w.reindex(certs).fillna(0.0).clip(lower=0))


# --------------------------------------------------------------------------- 1. overlap
def overlap(now: pd.DataFrame) -> pd.DataFrame:
    t = pd.crosstab(now["size_bin"], now["form"]).reindex(SIZE_BIN_LABELS).fillna(0).astype(int)
    t["banks"] = t.sum(axis=1)
    return t.reset_index()


def composition(now: pd.DataFrame) -> pd.DataFrame:
    """Category by form, banks under $5 billion only (where 041 and 051 overlap)."""
    small = now[now["assets"] < AUC_RANGE[1]]
    t = pd.crosstab(small["category"], small["form"])
    shares = t / t.sum()
    return t.join(shares.add_suffix("_share")).sort_values("051", ascending=False).reset_index()


# --------------------------------------------------------------------------- 2. information
def form_auc(now: pd.DataFrame, X: pd.DataFrame) -> pd.DataFrame:
    """How well 041 is told from 051 among banks of $100M-$5B: by size alone, and by size plus mix."""
    d = now[now["form"].isin(["041", "051"]) & now["assets"].between(*AUC_RANGE)]
    y = (d["form"] == "041").astype(int).to_numpy()
    logA = np.log(d[["assets"]].astype(float))
    cv = StratifiedKFold(FOLDS, shuffle=True, random_state=SEED)
    clf = lambda: HistGradientBoostingClassifier(random_state=SEED, max_iter=200, learning_rate=0.05)
    rows = []
    for name, Z in [("size only", logA), ("size + business mix", logA.join(X.reindex(d.index)))]:
        p = cross_val_predict(clf(), Z.to_numpy(), y, cv=cv, method="predict_proba")[:, 1]
        rows.append({"model": name, "banks": len(d), "on_041": int(y.sum()), "cv_auc": roc_auc_score(y, p)})
    return pd.DataFrame(rows)


def mix_gap(now: pd.DataFrame, prof: pd.DataFrame) -> pd.DataFrame:
    """Lines whose median share differs most between 041 and 051 banks of the same size class."""
    d = now[now["form"].isin(["041", "051"]) & now["assets"].between(*AUC_RANGE)]
    p = prof[prof["block"].isin(["asset", "funding", "revenue"]) & prof["cert"].isin(d.index)]
    w = p.pivot(index="cert", columns="line_id", values="value")
    rows = []
    for sb, g in d.groupby("size_bin", observed=True):
        f41, f51 = g.index[g["form"] == "041"], g.index[g["form"] == "051"]
        if min(len(f41), len(f51)) < 20:
            continue
        for line in w.columns:
            a, b = w.loc[f41, line].dropna(), w.loc[f51, line].dropna()
            if len(a) < 20 or len(b) < 20:
                continue
            rows.append({"size_bin": sb, "line_id": line, "banks_041": len(a), "banks_051": len(b),
                         "mean_041": a.mean(), "mean_051": b.mean(), "gap": a.mean() - b.mean(),
                         "mann_whitney_p": stats.mannwhitneyu(a, b).pvalue})
    out = pd.DataFrame(rows)
    out = out[~out["line_id"].isin(MERGE_INTO_OTHER + [c.BLOCK_RESIDUAL["revenue"]])]
    return out.reindex(out["gap"].abs().sort_values(ascending=False).index).groupby("size_bin", observed=True).head(6)


def neighbours(now: pd.DataFrame, X: pd.DataFrame) -> pd.DataFrame:
    """For each bank: among its NEIGHBOURS nearest banks by mix inside the size band, the share on
    its own form, against the share on its own form among all banks in the band."""
    certs = X.index
    A = now.loc[certs, "assets"].to_numpy(dtype=float)
    F = now.loc[certs, "form"].to_numpy()
    Z = X.to_numpy()
    sq = (Z ** 2).sum(1)
    D = np.sqrt(np.maximum(sq[:, None] + sq[None, :] - 2 * Z @ Z.T, 0))
    lo, hi = BAND
    band = (A[None, :] >= lo * A[:, None]) & (A[None, :] <= hi * A[:, None])
    np.fill_diagonal(band, False)
    same = F[None, :] == F[:, None]
    rows = []
    for i in range(len(certs)):
        idx = np.flatnonzero(band[i])
        if len(idx) < NEIGHBOURS or same[i, idx].all():
            continue                     # no choice of form to make in this band
        nn = idx[np.argsort(D[i, idx])[:NEIGHBOURS]]
        rows.append({"cert": certs[i], "form": F[i], "in_band": len(idx), "same_form_in_band": same[i, idx].mean(),
                     "same_form_in_neighbours": same[i, nn].mean()})
    d = pd.DataFrame(rows).set_index("cert").join(now[["size_bin", "group"]])
    out = d.groupby(["form", "size_bin"], observed=True).agg(
        banks=("in_band", "size"), same_form_in_band=("same_form_in_band", "mean"),
        same_form_in_neighbours=("same_form_in_neighbours", "mean")).reset_index()
    out["lift"] = out["same_form_in_neighbours"] / out["same_form_in_band"]
    tot = d.groupby("form").agg(banks=("in_band", "size"), same_form_in_band=("same_form_in_band", "mean"),
                                same_form_in_neighbours=("same_form_in_neighbours", "mean")).reset_index()
    tot["size_bin"], tot["lift"] = "all sizes", tot["same_form_in_neighbours"] / tot["same_form_in_band"]
    return pd.concat([out, tot[out.columns]], ignore_index=True)


# --------------------------------------------------------------------------- 3. cost
def pool_cost(now: pd.DataFrame, fam: pd.DataFrame, prof: pd.DataFrame, req: pd.DataFrame):
    """Gate-passing banks in the first size band: no split, split by form, 031 apart from 041+051."""
    feat = c.gate_features(prof, fam, QUARTER)
    ok = c.gate_matrix(req, feat, QUARTER).to_numpy().copy()
    np.fill_diagonal(ok, False)
    certs = feat.index
    A = now["assets"].reindex(certs).to_numpy(dtype=float)
    F = now["form"].reindex(certs).to_numpy()
    lo, hi = BAND
    band = (A[None, :] >= lo * A[:, None]) & (A[None, :] <= hi * A[:, None])
    pool = ok & band
    big = np.isin(F, ["031"])
    splits = {"no split": np.ones_like(pool), "by form": F[None, :] == F[:, None],
              "031 apart, 041 and 051 together": big[None, :] == big[:, None]}
    per = pd.DataFrame({k: (pool & m).sum(1) for k, m in splits.items()}, index=certs)
    per = per.join(now[["form", "size_class", "group", "category", "name", "assets"]])
    rows = []
    for (form, sc), g in per.groupby(["form", "size_class"]):
        r = {"form": form, "size_class": sc, "banks": len(g)}
        for k in splits:
            r[f"median: {k}"] = g[k].median()
            r[f"under {MIN_PEERS}: {k}"] = int((g[k] < MIN_PEERS).sum())
        rows.append(r)
    r = {"form": "all", "size_class": "all", "banks": len(per)}
    for k in splits:
        r[f"median: {k}"] = per[k].median()
        r[f"under {MIN_PEERS}: {k}"] = int((per[k] < MIN_PEERS).sum())
    rows.append(r)
    lost = per[(per["by form"] < MIN_PEERS) & (per["no split"] >= MIN_PEERS)]
    return pd.DataFrame(rows), lost.sort_values("assets", ascending=False)


# --------------------------------------------------------------------------- 4. outcomes
def outcomes(now: pd.DataFrame, X: pd.DataFrame) -> pd.DataFrame:
    """Cross-validated R2 with and without form, normal-score outcomes, fee-based banks left out
    (as in the validity report)."""
    d = now[now["group"] != "fee_based"]
    dummies = lambda s, p: pd.get_dummies(s.astype(str), prefix=p, dtype=float, drop_first=True)
    size = pd.get_dummies(d["size_class"], prefix="size", dtype=float)
    base = size.join(dummies(d["category"], "c"))
    logA = np.log(d[["assets"]].astype(float))
    full = logA.join(X.reindex(d.index))
    form = dummies(d["form"], "form")
    designs = {"size + category": (base, LinearRegression()),
               "size + category + form": (base.join(form), LinearRegression()),
               "gradient boosting, log assets + mix": (full, None),
               "gradient boosting, log assets + mix + form": (full.join(form), None)}
    cv = KFold(FOLDS, shuffle=True, random_state=SEED)
    rows = []
    for outcome in ["roa_pretax", "efficiency_ratio"]:
        raw = d[outcome].astype(float)
        y = pd.Series(stats.norm.ppf((raw.rank() - 0.5) / raw.notna().sum()), index=raw.index)
        okm = y.notna()
        for name, (Z, est) in designs.items():
            est = est or HistGradientBoostingRegressor(random_state=SEED, max_iter=300, learning_rate=0.05)
            pred = cross_val_predict(est, Z[okm].to_numpy(), y[okm].to_numpy(), cv=cv)
            rows.append({"outcome": outcome, "model": name, "banks": int(okm.sum()),
                         "cv_r2": r2_score(y[okm], pred)})
    return pd.DataFrame(rows)


# --------------------------------------------------------------------------- run
def main():
    prof, now, fam, req = load()
    X = mix(prof, now.index)
    c.log(f"{len(now)} banks in {QUARTER}; forms {now['form'].value_counts().to_dict()}")
    tables = {"form_overlap": overlap(now), "form_composition": composition(now),
              "form_auc": form_auc(now, X), "form_mix_gap": mix_gap(now, prof),
              "form_neighbours": neighbours(now, X)}
    tables["form_pool_cost"], tables["form_pool_lost"] = pool_cost(now, fam, prof, req)
    tables["form_outcomes"] = outcomes(now, X)
    for name, t in tables.items():
        t.to_csv(OUT / f"{name}.csv", index=False, float_format="%.4f")
    c.log(f"call-form outputs written to {OUT}")


if __name__ == "__main__":
    main()
