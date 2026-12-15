"""Stage 2. Main lines and specialists.

Applies Rules 1 to 3 of the build instructions to the Stage 1 profiles: each bank's main asset
families, the specialist flag, the dominant line, the fee-based flag, and what a candidate must
hold to pass the bank's main-line gate. Writes the main-line table and the specialist summary to
outputs/<asof>_<varset>/stage2/. Stops there: no overlap scores, no matching.

Run as-is: python 02_main_lines.py   (after 01_profile.py)
"""

import numpy as np
import pandas as pd

import common as c

# --------------------------------------------------------------------------- config
REVIEW_QUARTER = c.ASOF                  # quarter of the specialist list and the review tables
PARAMS = c.PARAMS                        # starting values; not tuned
FIRST_BAND = PARAMS["BAND_STEPS"][0]     # the size band every target starts in
WEAK_TOP_SHARE = 0.25                    # review list: no family above this share of assets
SYNCHRONY = 27314

STAGE1 = c.out_dir("stage1")
OUT = c.out_dir("stage2")
KEY = ["cert", "quarter"]


# --------------------------------------------------------------------------- tables
def widen(main: pd.DataFrame, fam: pd.DataFrame) -> pd.DataFrame:
    """Add main_family_1..n and main_share_1..n to the main-line table."""
    m = fam[fam["is_main"]]
    out = main
    for what, col in [("family", "main_family"), ("share", "main_share")]:
        w = m.pivot(index=KEY, columns="rank", values=what).reindex(columns=range(1, PARAMS["MAIN_MAX"] + 1))
        w.columns = [f"{col}_{r}" for r in w.columns]
        out = out.merge(w.reset_index(), on=KEY, how="left")
    return out


def class_list(d: pd.DataFrame, class_cols: list[str]) -> pd.Series:
    names = np.array([x.removeprefix("class_") for x in class_cols], dtype=object)
    flags = d[class_cols].fillna(False).to_numpy(dtype=bool)
    return pd.Series(["|".join(names[r]) for r in flags], index=d.index)


def by_family(d: pd.DataFrame) -> pd.DataFrame:
    """Banks, specialists and dominant lines by top family."""
    g = d.groupby("top_family")
    return pd.DataFrame({
        "banks_with_this_top_family": g.size(), "specialists": g["specialist"].sum(),
        "with_dominant_line": g.apply(lambda x: int((x["specialist"] & (x["dominant_line"] != "")).sum())),
        "also_fee_based": g.apply(lambda x: int((x["specialist"] & x["fee_based"].fillna(False)).sum())),
        "median_top_share_of_specialists": g.apply(lambda x: x.loc[x["specialist"], "top_share"].median()),
    }).reset_index().sort_values("specialists", ascending=False)


def by_size(d: pd.DataFrame) -> pd.DataFrame:
    d = d.assign(size_class=pd.Categorical(d["size_class"], c.SIZE_LABELS))
    g = d.groupby("size_class", observed=True)
    out = pd.DataFrame({
        "banks": g.size(), "specialist": g["specialist"].sum(),
        "fee_based": g.apply(lambda x: int(x["fee_based"].fillna(False).sum())),
        "specialist_or_fee_based": g.apply(lambda x: int((x["group"] != "diversified").sum()))}).reset_index()
    out["share_specialist_or_fee_based"] = out["specialist_or_fee_based"] / out["banks"]
    return out


def n_main_table(main: pd.DataFrame) -> pd.DataFrame:
    g = main.groupby("quarter")
    out = g["n_main"].value_counts().unstack(fill_value=0).add_prefix("main_families_")
    out["banks"] = g.size()
    out["coverage_below_target"] = g.apply(lambda x: int((x["main_coverage"] < PARAMS["MAIN_COVERAGE"]).sum()))
    out["specialist"] = g["specialist"].sum()
    out["with_dominant_line"] = g.apply(lambda x: int((x["dominant_line"] != "").sum()))
    out["fee_based"] = g.apply(lambda x: int(x["fee_based"].fillna(False).sum()))
    out["fee_based_unknown"] = g.apply(lambda x: int(x["fee_based"].isna().sum()))
    out["specialist_or_fee_based"] = g.apply(lambda x: int((x["group"] != "diversified").sum()))
    return out.reset_index()


def class_agreement(d: pd.DataFrame, fam: pd.DataFrame, classes: pd.DataFrame) -> pd.DataFrame:
    """For each existing class: how often its banks show the expected main line.

    For a class that expects asset families: top family is one of them; one of them is a main
    family; the bank is a specialist in one of them. For a class that expects a revenue line:
    the bank is fee-based on it.
    """
    families = set(fam["family"])
    main_sets = fam[fam["is_main"]].groupby(KEY)["family"].agg(set)
    rows = []
    for (q, k), _ in pd.MultiIndex.from_product([sorted(d["quarter"].unique()), classes["class_id"]]).to_series().items():
        expected = classes.loc[classes["class_id"] == k, "expected_main"].iat[0]
        g = d[(d["quarter"] == q) & d["class_" + k].fillna(False)]
        row = {"quarter": q, "class_id": k, "expected_main": expected, "banks": len(g),
               "specialist_or_fee_based": (g["group"] != "diversified").mean() if len(g) else np.nan}
        want = set(expected.split("|")) if expected else set()
        if want and want <= families:
            sets = main_sets.reindex(pd.MultiIndex.from_frame(g[KEY]))
            row["expected_is_top_family"] = g["top_family"].isin(want).mean()
            row["expected_among_main_families"] = np.mean([bool(want & s) if isinstance(s, set) else False for s in sets])
            row["specialist_in_expected"] = (g["specialist"] & g["top_family"].isin(want)).mean()
        elif want:
            unknown = want - set(d["top_fee_line"].dropna())
            if unknown:
                raise ValueError(f"class {k}: expected_main {unknown} is neither an asset family nor a fee line")
            row["fee_based_on_expected"] = (g["fee_line"].isin(want)).mean()
        rows.append(row)
    return pd.DataFrame(rows)


def flagged_by_class(d: pd.DataFrame, class_cols: list[str]) -> pd.DataFrame:
    """The other direction: of the banks the rules flag, how many sit in an existing class."""
    d = d[d["group"] != "diversified"].copy()
    d["flagged_as"] = np.where(d["group"] == "fee_based", "fee-based: " + d["fee_line"], "specialist: " + d["top_family"])
    g = d.groupby("flagged_as")
    out = pd.DataFrame({"banks": g.size()})
    for col in class_cols:
        out[col.removeprefix("class_")] = g[col].agg(lambda s: int(s.fillna(False).sum()))
    return out.reset_index().sort_values("banks", ascending=False)


def gate_pool(req: pd.DataFrame, feat: pd.DataFrame, d: pd.DataFrame, quarter: str) -> pd.DataFrame:
    """For each bank: how many other banks pass its gate, in the first size band and with no
    size limit. No similarity floor is applied; that is Stage 3."""
    ok = c.gate_matrix(req, feat, quarter).to_numpy().copy()
    np.fill_diagonal(ok, False)
    assets = d.set_index("cert")["assets"].reindex(feat.index).to_numpy(dtype=float)
    lo, hi = FIRST_BAND
    band = (assets[None, :] >= lo * assets[:, None]) & (assets[None, :] <= hi * assets[:, None])
    np.fill_diagonal(band, False)
    nreq = req[req["quarter"] == quarter].groupby("cert").size().reindex(feat.index).fillna(0).astype(int)
    return pd.DataFrame({"cert": feat.index, "n_requirements": nreq.values, "in_band": band.sum(1),
                         "pass_gate_any_size": ok.sum(1), "pass_gate_in_band": (ok & band).sum(1)})


def pool_summary(pool: pd.DataFrame, by: list[str]) -> pd.DataFrame:
    g = pool.groupby(by)
    q = lambda x: (lambda s: s.quantile(x))
    out = g["pass_gate_in_band"].agg(banks="size", p10=q(0.10), median="median")
    out["in_band_fewer_than_min"] = g["pass_gate_in_band"].agg(lambda s: int((s < PARAMS["MIN_PEERS"]).sum()))
    out["any_size_median"] = g["pass_gate_any_size"].median()
    out["any_size_fewer_than_min"] = g["pass_gate_any_size"].agg(lambda s: int((s < PARAMS["MIN_PEERS"]).sum()))
    return out.reset_index().sort_values("banks", ascending=False)


def stability(main: pd.DataFrame, quarters: list[str]) -> pd.DataFrame:
    """Share of banks whose flags change between two quarters, one quarter and one year apart."""
    have = set(quarters)
    pairs = [(c.quarter_shift(q, -lag), q, lag) for q in quarters for lag in (1, 4) if c.quarter_shift(q, -lag) in have]
    cols = ["specialist", "top_family", "group", "dominant_line", "main_families", "fee_based"]
    rows = []
    for q0, q1, lag in sorted(pairs, key=lambda x: (x[2], x[1])):
        a = main[main["quarter"] == q0].set_index("cert")[cols]
        b = main[main["quarter"] == q1].set_index("cert")[cols]
        both = a.index.intersection(b.index)
        a, b = a.loc[both], b.loc[both]
        row = {"from": q0, "to": q1, "quarters_apart": lag, "banks_in_both": len(both)}
        for col in cols:
            x, y = a[col].astype(object).where(a[col].notna(), "unknown"), b[col].astype(object).where(b[col].notna(), "unknown")
            row[col + "_changed"] = (x != y).mean()
        row["main_family_set_changed"] = (a["main_families"].map(lambda s: frozenset(s.split("|")))
                                          != b["main_families"].map(lambda s: frozenset(s.split("|")))).mean()
        row["specialists_at_start"] = int(a["specialist"].sum())
        row["of_which_still_specialist"] = (b.loc[a["specialist"], "specialist"]).mean()
        row["became_specialist"] = int((~a["specialist"] & b["specialist"]).sum())
        row["stopped_being_specialist"] = int((a["specialist"] & ~b["specialist"]).sum())
        rows.append(row)
    return pd.DataFrame(rows).drop(columns="main_families_changed")


def near_thresholds(d: pd.DataFrame, width: float = 0.05) -> pd.DataFrame:
    """Banks within `width` of a threshold: the ones whose flag can flip from quarter to quarter."""
    return pd.DataFrame([
        {"threshold": "SPECIALIST_SHARE", "value": PARAMS["SPECIALIST_SHARE"],
         "just_below": int(d["top_share"].between(PARAMS["SPECIALIST_SHARE"] - width, PARAMS["SPECIALIST_SHARE"], inclusive="left").sum()),
         "just_above": int(d["top_share"].between(PARAMS["SPECIALIST_SHARE"], PARAMS["SPECIALIST_SHARE"] + width, inclusive="left").sum())},
        {"threshold": "FEE_SHARE", "value": PARAMS["FEE_SHARE"],
         "just_below": int(d["top_fee_share"].between(PARAMS["FEE_SHARE"] - width, PARAMS["FEE_SHARE"], inclusive="left").sum()),
         "just_above": int(d["top_fee_share"].between(PARAMS["FEE_SHARE"], PARAMS["FEE_SHARE"] + width, inclusive="left").sum())}])


def write_summary(parts: dict):
    out = [f"# Stage 2 summary: main lines and specialists, {c.ASOF}, variable set {c.VARSET_ID}\n",
           "Generated by `02_main_lines.py` from the Stage 1 profiles. Regenerated on every run; do not edit "
           "by hand. The reviewed summary is `docs/stage2_specialists.md`.\n",
           "Parameters (starting values, not tuned): "
           + ", ".join(f"{k} {v}" for k, v in PARAMS.items() if not isinstance(v, list)) + ".\n"]
    for title, body in parts.items():
        out.append(f"\n## {title}\n\n{body}")
    (OUT / "summary.md").write_text("\n".join(out))


# --------------------------------------------------------------------------- main
def main():
    prof = pd.read_parquet(STAGE1 / "profiles.parquet")
    bq = pd.read_parquet(STAGE1 / "bank_quarter.parquet")
    classes = c.load_classes()
    quarters = sorted(prof["quarter"].unique())
    c.log(f"profiles: {len(prof)} rows, {len(bq)} bank-quarters, quarters {quarters}")

    main_t, fam = c.main_lines(prof, PARAMS)
    req = c.gate_requirements(main_t, fam, PARAMS)
    main_t = widen(main_t, fam)
    if len(main_t) != len(bq) or main_t.duplicated(KEY).any():
        raise ValueError("main-line table is not one row per bank and quarter")
    c.log(f"main lines: {len(main_t)} rows; groups {main_t['group'].value_counts().to_dict()}; "
          f"{len(req)} gate requirements")
    main_t.to_parquet(OUT / "main_lines.parquet", index=False)
    fam.to_parquet(OUT / "family_shares.parquet", index=False)
    req.to_parquet(OUT / "gate_requirements.parquet", index=False)

    class_cols = [x for x in bq.columns if x.startswith("class_")]
    d = main_t.merge(bq[KEY + ["name", "state", "form", "assets", "size_class", "specgrp", "no_revenue_mix"]
                        + class_cols], on=KEY, how="left", validate="one_to_one")
    d["classes"] = class_list(d, class_cols)
    r_other = prof.loc[prof["line_id"] == c.BLOCK_RESIDUAL["revenue"], KEY + ["value"]].rename(
        columns={"value": "other_income_share"})
    d = d.merge(r_other, on=KEY, how="left")
    now = d[d["quarter"] == REVIEW_QUARTER]

    # ---- the list JP reviews
    show = ["cert", "name", "state", "assets", "size_class", "group", "top_family", "top_share", "dominant_line",
            "dominant_share", "fee_line", "fee_share", "main_families", "main_coverage", "classes"]
    spec = now[now["group"] != "diversified"].sort_values(
        ["group", "top_family", "assets"], ascending=[True, True, False])[show]
    spec.to_csv(OUT / f"specialists_{REVIEW_QUARTER}.csv", index=False, float_format="%.4f")
    c.log(f"specialists {REVIEW_QUARTER}: {len(spec)} banks of {len(now)}")

    # ---- summary tables
    fam_t, size_t, nmain_t = by_family(now), by_size(now), n_main_table(main_t)
    dom = (now[now["specialist"]].assign(dominant_line=lambda x: x["dominant_line"].replace("", "(none)"))
           .groupby(["top_family", "dominant_line"]).size().rename("specialists").reset_index())
    fee_t = (now[now["fee_based"].fillna(False)].groupby("fee_line").agg(
        banks=("cert", "size"), also_asset_specialist=("specialist", "sum"),
        median_fee_share=("fee_share", "median"), median_assets=("assets", "median")).reset_index())
    agree = class_agreement(d, fam, classes)
    flagged = flagged_by_class(now, class_cols)

    feat = c.gate_features(prof, fam, REVIEW_QUARTER)
    pool = gate_pool(req, feat, now, REVIEW_QUARTER).merge(
        now[["cert", "name", "assets", "size_class", "group", "top_family", "dominant_line", "fee_line"]], on="cert")
    if (pool["pass_gate_any_size"] > len(pool) - 1).any():
        raise ValueError("gate pool larger than the universe")
    pool["flagged_as"] = np.where(pool["group"] == "fee_based", "fee-based: " + pool["fee_line"],
                                  np.where(pool["group"] == "specialist", "specialist: " + pool["top_family"],
                                           "diversified"))
    pool_group = pool_summary(pool, ["group"])
    pool_flag = pool_summary(pool[pool["group"] != "diversified"], ["flagged_as"])
    pool_size = pool_summary(pool.assign(size_class=pd.Categorical(pool["size_class"], c.SIZE_LABELS)),
                             ["size_class"]).sort_values("size_class")
    stab = stability(main_t, quarters)
    near = near_thresholds(now)

    # ---- cases for review
    other = now[(now["other_income_share"] >= PARAMS["FEE_SHARE"]) & ~now["fee_based"].fillna(False)].sort_values(
        "assets", ascending=False)[["cert", "name", "assets", "other_income_share", "group", "top_family", "top_share",
                                    "top_fee_line", "top_fee_share", "classes"]]
    low_cov = now[now["main_coverage"] < PARAMS["MAIN_COVERAGE"]].sort_values("assets", ascending=False)[
        ["cert", "name", "assets", "group", "n_main", "main_families", "main_coverage", "top_share"]]
    weak = now[(now["top_share"] < WEAK_TOP_SHARE) & (now["group"] != "fee_based")].sort_values(
        "assets", ascending=False)[["cert", "name", "assets", "n_main", "main_families", "main_coverage", "top_share"]]
    bankers = now[now["class_bankers_bank"].fillna(False)].sort_values("assets", ascending=False)[
        ["cert", "name", "assets", "group", "main_families", "main_coverage", "top_share", "top_fee_line",
         "top_fee_share"]].merge(pool[["cert", "pass_gate_in_band", "pass_gate_any_size"]], on="cert")
    no_mix = now[now["fee_based"].isna()].sort_values("assets", ascending=False)[
        ["cert", "name", "assets", "group", "top_family", "top_share", "main_families"]]
    both = now[now["specialist"] & now["fee_based"].fillna(False)].sort_values(
        ["fee_line", "assets"], ascending=[True, False])[
        ["cert", "name", "assets", "top_family", "top_share", "dominant_line", "fee_line", "fee_share", "classes"]].merge(
        pool[["cert", "pass_gate_in_band", "pass_gate_any_size"]], on="cert")
    wide_gate = now[now["specialist"] & (now["group"] == "specialist") & (now["n_main"] > 1)].sort_values(
        "assets", ascending=False)[["cert", "name", "assets", "main_families", "top_share", "main_coverage",
                                    "dominant_line"]].merge(
        pool[["cert", "pass_gate_in_band", "pass_gate_any_size"]], on="cert")
    syn_cols = ["quarter", "group", "main_families", "main_coverage", "top_family", "top_share", "dominant_line",
                "dominant_share", "top_fee_line", "top_fee_share"]
    syn = d.loc[d["cert"] == SYNCHRONY, syn_cols]
    syn_req = req[(req["cert"] == SYNCHRONY) & (req["quarter"] == REVIEW_QUARTER)].drop(columns=KEY)
    syn_pool = pool.loc[pool["cert"] == SYNCHRONY, ["in_band", "pass_gate_in_band", "pass_gate_any_size"]]

    tables = {"specialists_by_family": fam_t, "specialists_by_size": size_t, "main_families_by_quarter": nmain_t,
              "dominant_lines": dom, "fee_based_by_line": fee_t, "class_agreement": agree,
              "flagged_by_class": flagged, "gate_pool": pool.drop(columns=["flagged_as"]),
              "gate_pool_by_group": pool_group, "gate_pool_by_flag": pool_flag, "gate_pool_by_size": pool_size,
              "flag_stability": stab, "near_thresholds": near, "review_other_income": other,
              "review_low_coverage": low_cov, "review_no_strong_family": weak, "review_bankers_banks": bankers,
              "review_no_revenue_mix": no_mix, "review_specialist_and_fee_based": both,
              "review_specialist_with_several_families": wide_gate, "synchrony": syn}
    for name, df in tables.items():
        df.to_csv(OUT / f"{name}.csv", index=False)

    top = lambda df, n=25: c.md_table(df.head(n)) + (f"\n{len(df)} banks in all; first {n} shown, by assets. "
                                                     "Full list in the CSV.\n" if len(df) > n else "")
    write_summary({
        "Main families, specialists and fee-based banks by quarter": c.md_table(nmain_t),
        f"Specialists by top family, {REVIEW_QUARTER}": c.md_table(fam_t),
        f"Dominant lines of specialists, {REVIEW_QUARTER}": c.md_table(dom),
        f"Fee-based banks by revenue line, {REVIEW_QUARTER}": c.md_table(fee_t),
        f"Specialists and fee-based banks by size class, {REVIEW_QUARTER}": c.md_table(size_t),
        "Agreement with the existing classes: share of each class showing its expected main line":
            c.md_table(agree[agree["quarter"] == REVIEW_QUARTER].drop(columns="quarter")),
        f"Flagged banks by existing class, {REVIEW_QUARTER} (a bank can sit in more than one class)":
            c.md_table(flagged),
        f"Gate pool, {REVIEW_QUARTER}: other banks passing each bank's gate, size band "
        f"{FIRST_BAND[0]} to {FIRST_BAND[1]} x assets and any size, before any similarity floor":
            c.md_table(pool_group) + "\nBy flag:\n\n" + c.md_table(pool_flag) + "\nBy size class:\n\n"
            + c.md_table(pool_size),
        "Flag stability between quarters": c.md_table(stab),
        f"Banks within 5 points of a threshold, {REVIEW_QUARTER}": c.md_table(near),
        f"Review: other income at or above FEE_SHARE, not fee-based, {REVIEW_QUARTER}": top(other, 60),
        f"Review: main families cover less than MAIN_COVERAGE, {REVIEW_QUARTER}": top(low_cov),
        f"Review: no family above {WEAK_TOP_SHARE:.0%} of assets, not fee-based, {REVIEW_QUARTER}": top(weak),
        f"Review: asset specialist and fee-based at once (gated on the revenue line only), {REVIEW_QUARTER}":
            c.md_table(both[both["fee_line"] != "r_fid"]) + f"\n{len(both)} banks in all; the "
            f"{int((both['fee_line'] == 'r_fid').sum())} on `r_fid` are in the CSV.\n",
        f"Review: specialists gated on more than one family, {REVIEW_QUARTER}": top(wide_gate),
        f"Review: bankers' banks, {REVIEW_QUARTER}": c.md_table(bankers),
        f"Review: no revenue mix, fee-based flag unknown, {REVIEW_QUARTER}": c.md_table(no_mix),
        "Synchrony Bank": c.md_table(syn) + f"\nGate, {REVIEW_QUARTER}:\n\n" + c.md_table(syn_req)
                          + "\nPool:\n\n" + c.md_table(syn_pool),
    })
    c.log(f"stage 2 outputs written to {OUT}")


if __name__ == "__main__":
    main()
