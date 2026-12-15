"""Stage 1. Profile build.

Builds the business-model profile of every bank for the evaluation quarters: asset, funding and
revenue mix plus the activity indicators, from the mapping file. Attaches the existing specialty
classes as labels. Writes the profiles and the coverage report to
outputs/<asof>_<varset>/stage1/. Stops there: no main-line rules, no matching.

Run as-is: python 01_profile.py
"""

import pandas as pd

import common as c

# --------------------------------------------------------------------------- config
EVAL_QUARTERS = [c.quarter_shift(c.ASOF, -4 * k) for k in range(4)]     # latest, and three years back
STABILITY_QUARTERS = [c.quarter_shift(c.ASOF, -k) for k in range(1, 5)]  # the four before the latest
PROFILE_QUARTERS = sorted(set(EVAL_QUARTERS) | set(STABILITY_QUARTERS))
WINDOW = 4                    # quarters averaged; fixed by the build instructions
CLOSURE_TOL = 0.005           # 0.5% of the block total
SYNCHRONY = 27314
SPECGRP_NAMES = {1: "International", 2: "Agricultural", 3: "Credit card", 4: "Commercial lending",
                 5: "Mortgage lending", 6: "Consumer lending", 7: "Other specialized <$1B",
                 8: "All other <$1B", 9: "All other >$1B"}

OUT = c.out_dir("stage1")


# --------------------------------------------------------------------------- labels
def trailing_sums(p: pd.DataFrame, fields: list[str], quarter: str) -> pd.DataFrame:
    """Trailing-four-quarter sums of year-to-date income fields, as <FIELD>_TTM. Blank when
    any of the four quarterly flows is missing."""
    win = [c.quarter_shift(quarter, -k) for k in range(WINDOW)]
    need = win + [c.quarter_shift(quarter, -WINDOW)]
    flows = c.quarterly_flows(p.loc[p["quarter"].isin(need), ["cert", "quarter"] + fields], fields)
    s = flows[flows["quarter"].isin(win)].groupby("cert")[fields].sum(min_count=WINDOW)
    return s.add_suffix("_TTM").reset_index()


def bank_table(p: pd.DataFrame, prof: pd.DataFrame, classes: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """One row per bank and profile quarter: identity, size, flags, outcomes, class labels.

    Also returns the banks that answer yes to the banker's bank certification, for the report.
    """
    ffiec_items = [i for items in c.FFIEC_ITEMS.values() for i in items]
    ttm_fields = sorted({f.removesuffix("_TTM") for s in classes["rule"] for f in c.formula_fields(s)
                         if f.endswith("_TTM")})
    rev = prof[prof["agg"] == "ttm"]
    flags = pd.DataFrame({
        "short_history": rev.groupby(["cert", "quarter"])["status"].agg(lambda s: (s == "short_history").any()),
        "revenue_ttm": rev.groupby(["cert", "quarter"])["total"].first(),
        "n_floored": rev.groupby(["cert", "quarter"])["floored"].sum(),
        "no_revenue_mix": rev.groupby(["cert", "quarter"])["value"].agg(lambda s: s.isna().all()),
        "n_floored_balance": prof[prof["block"].isin(["asset", "funding"])].groupby(
            ["cert", "quarter"])["floored"].sum()}).reset_index()
    basis = prof.loc[prof["line_id"] == "i_uninsured_reported", ["cert", "quarter", "value"]].rename(
        columns={"value": "uninsured_reported"})
    present = p.loc[p["quarter"].isin({c.quarter_shift(t, -k) for t in PROFILE_QUARTERS for k in range(WINDOW)}),
                    ["cert", "quarter"]]
    out, yes = [], []
    for t in PROFILE_QUARTERS:
        g = p[p["quarter"] == t]
        b = pd.DataFrame({
            "cert": g["cert"], "quarter": t, "name": g["NAMEFULL"], "state": g["STALP"], "form": g["form"],
            "assets": g["ASSET"], "gross_assets": g["ASSET"] + g["LNATRES"] + g["UNINC"],
            "size_class": g["size_class"].astype(str), "specgrp": pd.to_numeric(g["SPECGRP"]),
            "roa_pretax": g["ROAPTX"], "efficiency_ratio": g["EEFFR"]})
        win = [c.quarter_shift(t, -k) for k in range(WINDOW)]
        b["n_quarters"] = b["cert"].map(present[present["quarter"].isin(win)].groupby("cert").size()).astype(int)

        # the frame the class rules are evaluated on
        f = g[["cert"] + [x for x in c.needed_fields() if x in g.columns and x not in c.TEXT_FIELDS]].copy()
        for x in ["SPECGRP", "TREXER", "TRACT", "TRPOWER"]:
            if x in g.columns:
                f[x] = pd.to_numeric(g[x])
        if ttm_fields:
            f = f.merge(trailing_sums(p, ttm_fields, t), on="cert", how="left")
        ff = c.read_ffiec(t, "RCO", c.FFIEC_ITEMS["RCO"])
        f = f.merge(ff[["cert", "ffiec_name"] + ffiec_items], on="cert", how="left")
        c.log(f"labels {t}: {len(f)} banks, {int(f['ffiec_name'].isna().sum())} not in the FFIEC file")
        for k in classes.itertuples():
            b["class_" + k.class_id] = c.eval_formula(f, k.rule).astype("boolean").values
        y = f.loc[f["K656"] == 1, ["cert", "K656", "K657", "K658", "AVBBKDED", "AVBBKDLM"]].merge(
            b[["cert", "quarter", "name", "state", "assets", "class_bankers_bank"]], on="cert")
        yes.append(y)
        out.append(b)
    bq = pd.concat(out, ignore_index=True).merge(flags, on=["cert", "quarter"], how="left").merge(
        basis, on=["cert", "quarter"], how="left")
    bq["revenue_nonpositive"] = bq["revenue_ttm"] <= 0
    if bq.duplicated(["cert", "quarter"]).any():
        raise ValueError("bank table is not unique on cert x quarter")
    return bq, pd.concat(yes, ignore_index=True)


# --------------------------------------------------------------------------- coverage
def status_shares(d: pd.DataFrame, by: list[str]) -> pd.DataFrame:
    s = d.groupby(by)["status"].value_counts(normalize=True).unstack(fill_value=0.0)
    for k in ["reported", "zero", "rolled_up", "missing", "short_history", "residual"]:
        if k not in s:
            s[k] = 0.0
    s = s[["reported", "zero", "rolled_up", "missing", "short_history", "residual"]].add_prefix("share_")
    return s.join(d.groupby(by).size().rename("n")).reset_index()


def reconciliation(lines: pd.DataFrame, prof: pd.DataFrame, p: pd.DataFrame) -> pd.DataFrame:
    """Do the lines add up? Quarter-end amounts against the block total, profile shares against
    1, and each residual against the Call Report items it should consist of."""
    rows = []
    comp = lines[lines["block"].isin(c.COMPOSITION_BLOCKS)]
    t = comp.groupby(["block", "cert", "quarter"]).agg(s=("amount", "sum"), t=("total", "first")).reset_index()
    t["gap"] = (t["s"] - t["t"]).abs() / t["t"].abs()
    for block, g in t.groupby("block"):
        rows.append({"check": "quarter-end line amounts sum to the block total", "block": block, "n": len(g),
                     "share_within_tol": (g["gap"] <= CLOSURE_TOL).mean(), "max_gap": g["gap"].max()})
    pc = prof[prof["block"].isin(c.COMPOSITION_BLOCKS) & (prof["status"] != "short_history")]
    s = pc.groupby(["block", "cert", "quarter"])["value"].sum(min_count=1).reset_index()
    s["gap"] = (s["value"] - 1).abs()
    for block, g in s.groupby("block"):
        g = g.dropna(subset=["value"])
        rows.append({"check": "profile shares sum to 1", "block": block, "n": len(g),
                     "share_within_tol": (g["gap"] <= CLOSURE_TOL).mean(), "max_gap": g["gap"].max()})
    # residuals against their named components (independent of how the residual is computed)
    r = lines[lines["status"] == "residual"].merge(p, on=["cert", "quarter"], how="left", suffixes=("", "_p"))
    parts = {"asset": "BKPREM + ORE + INVSUB + INVSUORE + INTAN + OA + nz(LNREFOR)",
             "funding": "nz(TRADEL) + OL"}
    for block, formula in parts.items():
        g = r[r["block"] == block]
        gap = (g["amount"] - c.eval_formula(g, formula, allow_nz=True)).abs() / g["total"]
        rows.append({"check": f"residual equals {formula}", "block": block, "n": len(g),
                     "share_within_tol": (gap <= CLOSURE_TOL).mean(), "max_gap": gap.max()})
    g = p[["ASSET", "LNATRES", "UNINC", "LNLSNET", "LNLS"]]
    gap = ((g["LNLS"] - g["LNATRES"] - g["UNINC"]) - g["LNLSNET"]).abs() / g["ASSET"]
    rows.append({"check": "gross loans less allowance and unearned income equal net loans", "block": "asset",
                 "n": len(g), "share_within_tol": (gap <= CLOSURE_TOL).mean(), "max_gap": gap.max()})
    return pd.DataFrame(rows)


def residuals(prof: pd.DataFrame) -> pd.DataFrame:
    r = prof[(prof["status"] == "residual") & prof["value"].notna()]
    q = lambda x: (lambda s: s.quantile(x))
    return r.groupby(["line_id", "form"])["value"].agg(
        n="size", p01=q(0.01), p50="median", p90=q(0.90), p99=q(0.99), max="max",
        share_above_25pct=lambda s: (s > 0.25).mean()).reset_index()


def out_of_range(prof: pd.DataFrame) -> pd.DataFrame:
    d = prof[prof["block"].isin(c.COMPOSITION_BLOCKS) & prof["value"].notna()]
    bad = d[(d["value"] < -1e-9) | (d["value"] > 1 + 1e-9)]
    n = d.groupby(["block", "line_id"]).size().rename("n_rows")
    out = bad.groupby(["block", "line_id"]).agg(n_outside=("value", "size"), n_banks=("cert", "nunique"),
                                                min_value=("value", "min"), max_value=("value", "max"))
    return out.join(n).assign(share_outside=lambda x: x["n_outside"] / x["n_rows"]).reset_index()


def indicator_coverage(prof: pd.DataFrame, bq: pd.DataFrame, quarter: str) -> pd.DataFrame:
    d = prof[(prof["quarter"] == quarter) & prof["block"].isin(c.VALUE_BLOCKS)].merge(
        bq[["cert", "quarter", "size_class"]], on=["cert", "quarter"])
    d["size_class"] = pd.Categorical(d["size_class"], c.SIZE_LABELS)
    g = d.groupby(["line_id", "size_class"], observed=True)["value"]
    return pd.DataFrame({"n": g.size(), "share_with_value": g.apply(lambda s: s.notna().mean()),
                         "share_nonzero": g.apply(lambda s: (s.fillna(0) != 0).mean()),
                         "median": g.median()}).reset_index()


def revenue_flags(prof: pd.DataFrame, bq: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    by_q = bq.groupby("quarter").agg(
        banks=("cert", "size"), fewer_than_4_quarters=("n_quarters", lambda s: (s < WINDOW).sum()),
        short_history=("short_history", "sum"), no_revenue_mix=("no_revenue_mix", "sum"),
        revenue_nonpositive=("revenue_nonpositive", "sum"),
        banks_with_a_floored_revenue_line=("n_floored", lambda s: (s > 0).sum()),
        banks_with_a_floored_balance_line=("n_floored_balance", lambda s: (s > 0).sum())).reset_index()
    rev = prof[prof["block"].isin(c.COMPOSITION_BLOCKS) & prof["amount"].notna()]
    by_line = rev.groupby("line_id").agg(n=("floored", "size"), n_floored=("floored", "sum"),
                                         share_floored=("floored", "mean")).reset_index()
    return by_q, by_line


def line_breaks(lines: pd.DataFrame, p: pd.DataFrame) -> pd.DataFrame:
    comp = lines.loc[lines["block"].isin(c.COMPOSITION_BLOCKS), ["line_id", "quarter", "amount"]].rename(
        columns={"line_id": "name"})
    ytd = set(lines.loc[lines["block"] == "revenue", "line_id"])
    series = c.industry_series(comp, p.groupby("quarter")["ASSET"].sum(), ytd)
    return c.check_breaks(series)


def write_report(parts: dict):
    out = [f"# Stage 1 coverage report: {c.ASOF}, variable set {c.VARSET_ID}\n",
           "Generated by `01_profile.py` from `config/business_model_map.csv`. Regenerated on every change to "
           "the mapping file; do not edit by hand. The reviewed summary is `docs/stage1_coverage.md`.\n"]
    for title, body in parts.items():
        out.append(f"\n## {title}\n\n{body}")
    (OUT / "coverage_report.md").write_text("\n".join(out))


# --------------------------------------------------------------------------- main
def main():
    c.get_ris()
    m, classes = c.load_map(), c.load_classes()
    p = c.universe(c.build_panel(c.ris_members(), c.needed_fields()))

    lines = c.build_lines(p, m)
    c.log(f"lines: {len(lines)} quarter-end rows, {lines['quarter'].nunique()} quarters")
    source = sorted({c.quarter_shift(t, -k) for t in PROFILE_QUARTERS for k in range(WINDOW + 1)})
    src = lines[lines["quarter"].isin(source)]
    c.log(f"profile quarters {PROFILE_QUARTERS}; source quarters {source[0]} to {source[-1]}; {len(src)} rows")

    prof = c.build_profiles(src, PROFILE_QUARTERS, WINDOW)
    if prof.duplicated(["cert", "quarter", "line_id"]).any():
        raise ValueError("profiles are not unique on cert x quarter x line")
    c.log(f"profiles: {len(prof)} rows; {prof.groupby('quarter')['cert'].nunique().to_dict()} banks; "
          f"status {prof['status'].value_counts().to_dict()}")

    bq, bb_yes = bank_table(p, prof, classes)
    c.log(f"bank table: {len(bq)} rows")
    prof.to_parquet(OUT / "profiles.parquet", index=False)
    bq.to_parquet(OUT / "bank_quarter.parquet", index=False)

    # ---- coverage tables
    src_y = src.assign(year=src["quarter"].str[:4])
    built = lambda d: d[~d["line_id"].isin(c.BLOCK_RESIDUAL.values())]      # residual lines are always built
    cov_qe = status_shares(built(src_y), ["block", "line_id", "form", "year"]).drop(columns="share_residual")
    cov_prof = status_shares(built(prof), ["block", "line_id", "form", "quarter"]).drop(columns="share_residual")
    rec = reconciliation(src, prof, p)
    res = residuals(prof)
    oor = out_of_range(prof)
    ind = indicator_coverage(prof, bq, c.ASOF)
    rev_q, rev_line = revenue_flags(prof, bq)
    brk = line_breaks(lines, p)
    class_cols = [x for x in bq.columns if x.startswith("class_")]
    cls = bq.groupby("quarter")[class_cols].agg(lambda s: int(s.fillna(False).sum())).reset_index()
    cls_unknown = bq.groupby("quarter")[class_cols].agg(lambda s: int(s.isna().sum())).reset_index()
    basis = (bq[bq["quarter"] == c.ASOF].assign(size_class=lambda d: pd.Categorical(d["size_class"], c.SIZE_LABELS))
             .groupby("size_class", observed=True)["uninsured_reported"].agg(n="size", share_reported="mean").reset_index())
    syn = prof[(prof["cert"] == SYNCHRONY) & prof["value"].notna() & (prof["value"] != 0)].pivot_table(
        index=["block", "line_id"], columns="quarter", values="value").reset_index()
    spec = (bq[bq["quarter"] == c.ASOF].assign(specgrp_name=lambda d: d["specgrp"].map(SPECGRP_NAMES))
            .groupby(["specgrp", "specgrp_name"]).size().rename("n_banks").reset_index())

    for name, df in {"coverage_quarter_end": cov_qe, "coverage_profile": cov_prof, "reconciliation": rec,
                     "residuals": res, "out_of_range": oor, "indicator_coverage": ind,
                     "revenue_flags_by_quarter": rev_q, "floored_by_line": rev_line, "breaks": brk,
                     "class_counts": cls, "class_unknown": cls_unknown, "bankers_bank_certification": bb_yes,
                     "uninsured_basis": basis, "synchrony_profile": syn}.items():
        df.to_csv(OUT / f"{name}.csv", index=False)

    latest = cov_prof[cov_prof["quarter"] == c.ASOF]
    cov_w = latest.pivot_table(index=["block", "line_id"], columns="form",
                               values=["share_reported", "share_zero", "share_rolled_up", "share_missing",
                                       "share_short_history"])
    cov_w.columns = [f"{a.replace('share_', '')}_{b}" for a, b in cov_w.columns]
    never_full = cov_qe[(cov_qe["share_rolled_up"] > 0) | (cov_qe["share_missing"] > 0)]
    write_report({
        "Scope": f"Profile quarters: {', '.join(PROFILE_QUARTERS)}. Evaluation quarters: "
                 f"{', '.join(sorted(EVAL_QUARTERS))}. Source quarters: {source[0]} to {source[-1]}.\n\n"
                 + c.md_table(bq.groupby(["quarter", "form"]).size().unstack(fill_value=0).reset_index()),
        "Coverage by line and form, profiles at " + c.ASOF: c.md_table(cov_w.reset_index()),
        "Lines rolled up or missing, quarter-end basis, by form and year":
            c.md_table(never_full[["block", "line_id", "form", "year", "n", "share_reported", "share_zero",
                                   "share_rolled_up", "share_missing"]]),
        "Reconciliation": c.md_table(rec, "{:.6f}"),
        "Residual lines (profile share of the block total)": c.md_table(res, "{:.4f}"),
        "Composition shares outside 0 to 1": c.md_table(oor, "{:.5f}"),
        "History and revenue flags by profile quarter": c.md_table(rev_q),
        "Lines floored at zero (asset and funding: any quarter-end in the window; revenue: trailing four "
        "quarters)": c.md_table(rev_line[rev_line["n_floored"] > 0], "{:.5f}"),
        "Indicators: share of banks with a value, by size class, " + c.ASOF: c.md_table(ind),
        "Uninsured deposits: share of banks on the reported basis, " + c.ASOF: c.md_table(basis),
        "Breaks in industry share between adjacent quarters (full history)": c.md_table(brk),
        "Specialty classes: banks in each class": c.md_table(cls),
        "Specialty classes: banks whose class cannot be determined": c.md_table(cls_unknown),
        "FDIC asset concentration groups, " + c.ASOF: c.md_table(spec),
        "Banker's bank certification: banks answering yes": c.md_table(
            bb_yes[bb_yes["quarter"] == c.ASOF].drop(columns=["quarter"]), "{:.0f}"),
        "Synchrony Bank profile (non-zero lines)": c.md_table(syn),
    })
    c.log(f"stage 1 outputs written to {OUT}")


if __name__ == "__main__":
    main()
