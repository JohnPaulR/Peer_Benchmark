"""Stage 0. Discovery and mapping.

Finds the RIS fields behind each business-model line, checks whether each is valid to
use, and evaluates the draft mapping file. Writes evidence to outputs/<asof>_<varset>/stage0/.
The gate report is docs/stage0_inventory.md.

Run as-is: python 00_discovery.py
"""

import numpy as np
import pandas as pd
import pyreadstat
import requests
import yaml

import common as c

# --------------------------------------------------------------------------- config
WINDOW_START = "2022Q4"        # evaluation quarters and their look-backs start here
LATEST = c.ASOF
ABS_TOL = 3.0                  # $000; rounding tolerance for identities
REL_TOL = 0.0005               # relative tolerance for identities
CLOSURE_TOL = 0.005            # 0.5% of the block total, as in the Stage 1 test
THRESHOLD_CUTS = [100_000, 300_000, 1_000_000, 5_000_000, 10_000_000, 100_000_000]  # $000
THRESHOLD_JUMP = 0.30          # jump in share non-zero across a cutoff that flags a threshold
THRESHOLD_BELOW = 0.10         # ... and almost nobody reports below the cutoff
SEASONAL_RATIO = 0.60          # a calendar quarter with < 60% of the best quarter's reporters
N_SPOTCHECK = 20
SYNCHRONY = 27314
SPECGRP_NAMES = {"1": "International", "2": "Agricultural", "3": "Credit card", "4": "Commercial lending",
                 "5": "Mortgage lending", "6": "Consumer lending", "7": "Other specialized <$1B",
                 "8": "All other <$1B", "9": "All other >$1B"}
TEXT_FIELDS = c.TEXT_FIELDS

OUT = c.out_dir("stage0")


# --------------------------------------------------------------------------- 1. data
def get_data():
    c.get_ris()
    c.fetch_zip_members(c.RIS_SAS_URL + c.RIS_SAS_LABEL_ZIP,
                        [f"RIS{c.quarter_to_tag(LATEST)}/{f.lower()}{c.quarter_to_tag(LATEST)}.sas7bdat"
                         for f in c.RIS_FILES], c.DATA_LABELS)
    c.download(c.API_DICT_URL, c.DATA_LABELS / "risview_properties.yaml")


def load_labels() -> pd.DataFrame:
    """Labels for every RIS column: SAS variable labels (complete) plus the API dictionary."""
    rows = []
    for f in c.RIS_FILES:
        _, meta = pyreadstat.read_sas7bdat(
            str(c.DATA_LABELS / f"{f.lower()}{c.quarter_to_tag(LATEST)}.sas7bdat"), metadataonly=True)
        rows += [(f, k.upper(), l or "") for k, l in zip(meta.column_names, meta.column_labels)]
    lab = pd.DataFrame(rows, columns=["file", "field", "label"])

    def find(o):
        if isinstance(o, dict):
            if isinstance(o.get("ASSET"), dict):
                return o
            for v in o.values():
                r = find(v)
                if r:
                    return r
    props = find(yaml.safe_load((c.DATA_LABELS / "risview_properties.yaml").read_text()))
    lab["api_title"] = lab["field"].map(lambda k: str(props.get(k, {}).get("title", "")))
    lab["in_api_dict"] = lab["field"].isin(props)
    return lab


def build_catalog(members: pd.DataFrame, labels: pd.DataFrame, cand: pd.DataFrame) -> pd.DataFrame:
    """Every column of every file and quarter, with label and the quarters it exists in."""
    rows = [(r.file, col, r.quarter) for r in members.itertuples() for col in c.read_header(r.zip, r.member)]
    h = pd.DataFrame(rows, columns=["file", "field", "quarter"])
    cat = h.groupby(["file", "field"])["quarter"].agg(first_quarter="min", last_quarter="max",
                                                     n_quarters="count").reset_index()
    cat = cat.merge(labels, on=["file", "field"], how="left")
    cat["is_candidate"] = cat["field"].isin(cand["field"])
    cat["n_quarters_available"] = members["quarter"].nunique()
    c.log(f"catalog: {len(cat)} file-field rows; {cat['field'].nunique()} distinct fields; "
          f"{(cat['n_quarters'] < cat['n_quarters_available']).sum()} not present in every quarter; "
          f"{(cat['label'].fillna('') == '').sum()} without a label")
    return cat.sort_values(["file", "field"])


# --------------------------------------------------------------------------- 2. field checks
def check_fill(p, cand):
    """Check 3: share non-blank and share non-zero by field, form and year."""
    num = [f for f in cand["field"] if f in p.columns and f not in TEXT_FIELDS]
    rows = []
    for (form, year), g in p.groupby(["form", "year"]):
        nn, nz = g[num].notna().mean(), (g[num].fillna(0) != 0).mean()
        rows.append(pd.DataFrame({"field": num, "form": form, "year": year, "n": len(g),
                                  "share_nonblank": nn.values, "share_nonzero": nz.values}))
    return pd.concat(rows, ignore_index=True)


def threshold_scan(x_nonzero: pd.Series, assets: pd.Series):
    """Largest jump in share non-zero across a known Call Report asset cutoff.

    Returns (cutoff, jump, share non-zero just below the cutoff).
    """
    best = (np.nan, 0.0, np.nan)
    for cut in THRESHOLD_CUTS:
        below = x_nonzero[(assets >= cut / 1.5) & (assets < cut)]
        above = x_nonzero[(assets >= cut) & (assets < cut * 1.5)]
        if len(below) >= 30 and len(above) >= 30:
            jump = above.mean() - below.mean()
            if jump > best[1]:
                best = (cut, jump, below.mean())
    return best


def check_semantics(p, cand):
    """Check 4: what blank and zero mean for each field on each form, in the evaluation window."""
    w = p[p["quarter"] >= WINDOW_START]
    num = [f for f in cand["field"] if f in p.columns and f not in TEXT_FIELDS]
    rows = []
    for form, g in w.groupby("form"):
        for f in num:
            x = g[f]
            nn = x.notna().mean()
            nzs = (x.fillna(0) != 0)
            nz = nzs.mean()
            by_q = nzs.groupby(g["cal_q"]).mean()
            cut, jump, below = threshold_scan(nzs.astype(float), g["ASSET"])
            seasonal = by_q.max() > 0.02 and by_q.min() < SEASONAL_RATIO * by_q.max()
            if nn < 0.01:
                cls = "blank"
            elif nn < 0.99:
                cls = "partial"
            elif nz == 0:
                cls = "all_zero"
            elif seasonal:
                cls = "seasonal"
            elif jump >= THRESHOLD_JUMP and below <= THRESHOLD_BELOW:
                cls = "threshold"
            else:
                cls = "reported"
            rows.append({"field": f, "form": form, "n": len(g), "share_nonblank": nn, "share_nonzero": nz,
                         **{f"nonzero_{q}": by_q.get(q, np.nan) for q in ["Q1", "Q2", "Q3", "Q4"]},
                         "threshold_cut_000": cut, "threshold_jump": jump,
                         "nonzero_below_cut": below, "class": cls})
    return pd.DataFrame(rows)


def check_identities(p, ident):
    """Check 5: accounting identities, pass rate by form."""
    rows = []
    for r in ident.itertuples():
        lhs, rhs = c.eval_formula(p, r.lhs, allow_nz=True), c.eval_formula(p, r.rhs, allow_nz=True)
        ok = lhs.notna() & rhs.notna()
        gap = lhs - rhs
        passed = gap.abs() <= np.maximum(ABS_TOL, REL_TOL * lhs.abs())
        rel = gap / p["ASSET"]
        for form, idx in p.groupby("form").groups.items():
            m = ok.loc[idx]
            e = m[m].index
            rows.append({"id": r.id, "lhs": r.lhs, "rhs": r.rhs, "expect": r.expect, "shows": r.shows,
                         "form": form, "n": len(idx), "share_evaluable": m.mean(),
                         "pass_rate": passed.loc[e].mean() if len(e) else np.nan,
                         "gap_to_assets_p01": rel.loc[e].quantile(0.01) if len(e) else np.nan,
                         "gap_to_assets_p99": rel.loc[e].quantile(0.99) if len(e) else np.nan})
    out = pd.DataFrame(rows)
    out["as_expected"] = np.where(out["expect"] == "hold", (out["pass_rate"] >= 0.995) | out["pass_rate"].isna(),
                                  out.groupby("id")["pass_rate"].transform("min") < 0.995)
    return out


def check_flows(p, flows):
    """Check 7: year-to-date income de-cumulated to quarters equals the CDI quarterly item."""
    d = p.sort_values(["cert", "quarter"]).copy()
    d["qi"] = d["quarter"].map(c.quarter_index)
    prev_ok = (d.groupby("cert")["qi"].diff() == 1)
    rows = []
    for r in flows.itertuples():
        prev = d.groupby("cert")[r.ytd].shift(1)
        own = np.where(d["cal_q"] == "Q1", d[r.ytd], np.where(prev_ok, d[r.ytd] - prev, np.nan))
        own = pd.Series(own, index=d.index)
        ok = own.notna() & d[r.qtr].notna()
        match = (own - d[r.qtr]).abs() <= np.maximum(ABS_TOL, REL_TOL * d[r.qtr].abs())
        for form, idx in d.groupby("form").groups.items():
            e = ok.loc[idx]
            rows.append({"ytd": r.ytd, "qtr": r.qtr, "line_id": r.line_id, "form": form,
                         "n_comparable": int(e.sum()),
                         "match_rate": match.loc[e[e].index].mean() if e.any() else np.nan})
    return pd.DataFrame(rows)


def residual_composition(p, cand):
    """Check 6b: what the asset residual is made of, as a share of gross assets."""
    plus = [f for f in cand.loc[(cand["line_id"] == "a_other") & (cand["role"] == "component"), "field"]]
    gross = p["ASSET"] + p["LNATRES"] + p["UNINC"]
    parts = p[plus + ["LNREFOR"]].fillna(0.0).div(gross, axis=0)
    parts["allowance_and_unearned_removed"] = (p["LNATRES"] + p["UNINC"]) / gross
    resid = parts[plus + ["LNREFOR"]].sum(axis=1)
    rows = []
    for label, mask in [("all rows", resid > -np.inf), ("residual > 25% of gross assets", resid > 0.25)]:
        for form, g in parts[mask].groupby(p.loc[mask, "form"]):
            rows.append({"rows": label, "form": form, "n": len(g), **g.mean().to_dict()})
    latest = p["quarter"] == LATEST
    allow = (p.loc[latest, ["cert", "NAMEFULL", "form", "ASSET"]]
             .assign(allowance_to_gross_assets=parts.loc[latest, "allowance_and_unearned_removed"],
                     card_to_total_assets=p.loc[latest, "LNCRCD"] / p.loc[latest, "ASSET"],
                     card_to_gross_assets=p.loc[latest, "LNCRCD"] / gross[latest])
             .nlargest(10, "allowance_to_gross_assets"))
    return pd.DataFrame(rows), allow


# --------------------------------------------------------------------------- 3. mapping checks
def check_mapping(m, cat):
    """Static checks on the mapping file itself."""
    known = set(cat["field"])
    problems = []
    for r in m.itertuples():
        for f in c.formula_fields(r.formula):
            if f not in known:
                problems.append(f"{r.line_id}/{r.form}: unknown field {f}")
        if "nz(" in r.formula:
            problems.append(f"{r.line_id}/{r.form}: nz() is not allowed in the mapping file")
        if r.confidence not in {"high", "medium", "low"}:
            problems.append(f"{r.line_id}/{r.form}: confidence {r.confidence!r}")
        if r.confidence != "high" and not r.note:
            problems.append(f"{r.line_id}/{r.form}: medium/low confidence without a note")
        if r.block not in c.COMPOSITION_BLOCKS + c.VALUE_BLOCKS:
            problems.append(f"{r.line_id}/{r.form}: block {r.block!r}")
    if problems:
        raise ValueError("mapping file problems:\n" + "\n".join(problems))
    rank = {"high": 0, "medium": 1, "low": 2}
    worst = m[~m["line_id"].isin(c.BLOCK_TOTAL_ID.values())].groupby("line_id")["confidence"].agg(
        lambda s: max(s, key=rank.get))
    c.log(f"mapping: {len(m)} rows, {len(worst)} lines plus {len(c.BLOCK_TOTAL_ID)} totals; "
          f"lowest confidence per line {worst.value_counts().to_dict()}")


def check_lines(lines):
    """Checks 3 and 6 at line level: coverage by line, form and year; closure by block."""
    lines = lines.assign(year=lines["quarter"].str[:4], share=lines["amount"] / lines["total"])
    cov = (lines.groupby(["line_id", "block", "form", "year"])["status"]
           .value_counts(normalize=True).unstack(fill_value=0.0).reset_index())
    statuses = ["reported", "zero", "rolled_up", "missing", "residual"]
    for s in statuses:
        if s not in cov:
            cov[s] = 0.0
    cov = cov.rename(columns={s: f"share_{s}" for s in statuses})
    n = lines.groupby(["line_id", "block", "form", "year"]).size().rename("n").reset_index()
    cov = cov.merge(n, on=["line_id", "block", "form", "year"])

    comp = lines[lines["block"].isin(c.COMPOSITION_BLOCKS)]
    resid = comp[comp["status"] == "residual"]
    neg = comp[comp["status"] != "residual"].assign(neg=lambda d: d["share"] < -1e-9)
    closure = resid.groupby(["block", "form"]).agg(
        n=("share", "size"),
        resid_p01=("share", lambda s: s.quantile(0.01)), resid_p50=("share", "median"),
        resid_p90=("share", lambda s: s.quantile(0.90)), resid_p99=("share", lambda s: s.quantile(0.99)),
        share_resid_below_minus_tol=("share", lambda s: (s < -CLOSURE_TOL).mean()),
        share_resid_above_25pct=("share", lambda s: (s > 0.25).mean())).reset_index()
    negl = neg.groupby(["line_id", "form"])["neg"].mean().rename("share_negative").reset_index()
    return cov, closure, negl[negl["share_negative"] > 0]


def check_power(lines, quarter):
    """Check 10: does each line separate banks? Cross-bank distribution in one quarter."""
    d = lines[(lines["quarter"] == quarter)].copy()
    d["value"] = np.where(d["block"].isin(c.VALUE_BLOCKS), d["amount"], d["amount"] / d["total"])
    q = lambda x: (lambda s: s.quantile(x))
    dist = d.groupby(["block", "line_id"])["value"].agg(
        n="count", share_positive=lambda s: (s > 0).mean(), mean="mean", p50="median", p90=q(0.90),
        p99=q(0.99), max="max", n_above_10pct=lambda s: (s >= 0.10).sum(),
        n_above_50pct=lambda s: (s >= 0.50).sum()).reset_index()

    a = d[d["block"] == "asset"]
    fam = a.groupby(["cert", "family"])["value"].sum().unstack(fill_value=0.0).drop(columns="Other", errors="ignore")
    top = pd.DataFrame({"top_family": fam.idxmax(axis=1), "top_share": fam.max(axis=1)})
    famsum = top.groupby("top_family").agg(n_banks_top_family=("top_share", "size"),
                                           median_top_share=("top_share", "median"),
                                           n_top_share_50pct=("top_share", lambda s: (s >= 0.5).sum())).reset_index()

    wide = d[d["block"].isin(c.COMPOSITION_BLOCKS)].pivot_table(index="cert", columns="line_id", values="value")
    corr = wide.corr(method="spearman")
    corr.index.name, corr.columns.name = "line_a", "line_b"
    pairs = corr.where(np.triu(np.ones(corr.shape, bool), 1)).stack().rename("spearman").reset_index()
    pairs = pairs[pairs["spearman"].abs() >= 0.6].sort_values("spearman", key=abs, ascending=False)
    return dist, famsum, pairs


def check_known(p, lines, quarter):
    """Check 9: answers known in advance."""
    rows = []
    s = p[p["cert"] == SYNCHRONY].sort_values("quarter").tail(4)
    for r in s.itertuples():
        rows.append({"check": "Synchrony LNCRCD / ASSET", "key": r.quarter, "value": r.LNCRCD / r.ASSET})
    rows.append({"check": "Synchrony LNCRCD / ASSET", "key": "mean of last 4 quarters",
                 "value": (s["LNCRCD"] / s["ASSET"]).mean()})
    gross = s["ASSET"] + s["LNATRES"] + s["UNINC"]
    for q, v in zip(s["quarter"], s["LNCRCD"] / gross):
        rows.append({"check": "Synchrony LNCRCD / gross assets", "key": q, "value": v})
    rows.append({"check": "Synchrony LNCRCD / gross assets", "key": "mean of last 4 quarters",
                 "value": (s["LNCRCD"] / gross).mean()})
    d = lines[(lines["quarter"] == quarter) & (lines["block"] == "asset")].assign(share=lambda x: x["amount"] / x["total"])
    fam = d.groupby(["cert", "family"])["share"].sum().unstack(fill_value=0.0)
    card = d[d["line_id"] == "a_con_card"].set_index("cert")["share"].rename("credit_card_line")
    g = p[p["quarter"] == quarter].set_index("cert")[["SPECGRP"]].join(fam).join(card)
    g["SPECGRP"] = g["SPECGRP"].str.lstrip("0")
    med = g.groupby("SPECGRP").median(numeric_only=True)
    med.insert(0, "n_banks", g.groupby("SPECGRP").size())
    med.insert(0, "specgrp_name", med.index.map(SPECGRP_NAMES))
    return pd.DataFrame(rows), med.reset_index()


def check_api(p, labels):
    """Check 9b: bulk file values equal the FDIC API for a random sample of bank-quarters."""
    fields = [f for f in ["ASSET", "LNLSGR", "LNRERES", "LNCI", "LNCRCD", "LNAG", "SC", "DEP", "EQTOT",
                          "BRO", "NIM", "NONII", "IFIDUC"] if labels.loc[labels["field"] == f, "in_api_dict"].any()]
    sample = p.sample(N_SPOTCHECK, random_state=c.SEED)
    rows = []
    for r in sample.itertuples():
        try:
            resp = requests.get(c.API_FIN_URL, timeout=60, params={
                "filters": f"CERT:{r.cert} AND REPDTE:{pd.to_datetime(r.REPDTE).strftime('%Y%m%d')}",
                "fields": ",".join(fields), "limit": 1})
            resp.raise_for_status()
            data = resp.json()["data"]
            api = data[0]["data"] if data else None
        except (requests.RequestException, ValueError, KeyError) as e:
            rows.append({"cert": r.cert, "quarter": r.quarter, "field": "", "status": f"api_error: {e}"})
            continue
        if api is None:
            rows.append({"cert": r.cert, "quarter": r.quarter, "field": "", "status": "not_in_api"})
            continue
        for f in fields:
            bulk, av = getattr(r, f), api.get(f)
            same = (pd.isna(bulk) and av is None) or (av is not None and not pd.isna(bulk) and abs(bulk - av) <= 1)
            rows.append({"cert": r.cert, "quarter": r.quarter, "field": f, "bulk": bulk, "api": av,
                         "status": "match" if same else "DIFF"})
    out = pd.DataFrame(rows)
    c.log(f"api spot-check: {out['status'].value_counts().to_dict()}")
    return out


# --------------------------------------------------------------------------- 4. report
def write_evidence(parts: dict):
    out = [f"# Stage 0 evidence: {c.ASOF}, variable set {c.VARSET_ID}\n",
           "Generated by `00_discovery.py`. Do not edit by hand; the reviewed summary is "
           "`docs/stage0_inventory.md`.\n"]
    for title, body in parts.items():
        out.append(f"\n## {title}\n\n{body}")
    (OUT / "evidence.md").write_text("\n".join(out))


def main():
    get_data()
    cand = pd.read_csv(c.CONFIG / "stage0_candidates.csv", dtype=str, keep_default_na=False)
    ident = pd.read_csv(c.CONFIG / "stage0_identities.csv", dtype=str, keep_default_na=False)
    flows = pd.read_csv(c.CONFIG / "stage0_flows.csv", dtype=str, keep_default_na=False)
    m = c.load_map()

    members = c.ris_members()
    labels = load_labels()
    cat = build_catalog(members, labels, cand)
    cat.to_csv(OUT / "field_catalog.csv", index=False)

    fields = c.needed_fields()
    missing = fields - set(cat["field"])
    if missing:
        raise ValueError(f"fields not in RIS: {sorted(missing)}")
    check_mapping(m, cat)
    p = c.universe(c.build_panel(members, fields))

    # field-level checks
    fill = check_fill(p, cand)
    sem = check_semantics(p, cand)
    idc = check_identities(p, ident)
    flw = check_flows(p, flows)
    fill.to_csv(OUT / "field_validity.csv", index=False)
    sem.to_csv(OUT / "field_semantics.csv", index=False)
    idc.to_csv(OUT / "identity_checks.csv", index=False)
    flw.to_csv(OUT / "flow_checks.csv", index=False)
    c.log(f"identities: {idc.groupby('id')['as_expected'].all().value_counts().to_dict()} (True = as expected)")

    # mapping-level checks
    lines = c.build_lines(p, m)
    c.log(f"lines: {len(lines)} rows; status {lines['status'].value_counts().to_dict()}")
    cov, closure, neg = check_lines(lines)
    rcomp, rallow = residual_composition(p, cand)
    rcomp.to_csv(OUT / "asset_residual_composition.csv", index=False)
    dist, famsum, pairs = check_power(lines, LATEST)
    known, spec = check_known(p, lines, LATEST)
    api = check_api(p, labels)
    cov.to_csv(OUT / "line_coverage.csv", index=False)
    closure.to_csv(OUT / "closure.csv", index=False)
    neg.to_csv(OUT / "negative_lines.csv", index=False)
    dist.to_csv(OUT / "line_distribution.csv", index=False)
    famsum.to_csv(OUT / "top_family_preview.csv", index=False)
    pairs.to_csv(OUT / "line_correlation.csv", index=False)
    known.to_csv(OUT / "known_answers.csv", index=False)
    spec.to_csv(OUT / "specgrp_check.csv", index=False)
    api.to_csv(OUT / "api_spotcheck.csv", index=False)

    # breaks: candidate fields and mapped lines
    num = [f for f in cand.loc[cand["role"].isin(["primary", "parent", "total"]), "field"]
           if f in p.columns and f not in TEXT_FIELDS]
    tot = p.groupby("quarter")["ASSET"].sum()
    field_amounts = p.melt(id_vars="quarter", value_vars=num, var_name="name", value_name="amount")
    line_amounts = lines.loc[lines["block"].isin(c.COMPOSITION_BLOCKS), ["line_id", "quarter", "amount"]].rename(columns={"line_id": "name"})
    ytd_names = set(flows["ytd"]) | set(lines.loc[lines["block"] == "revenue", "line_id"])
    series = c.industry_series(pd.concat([field_amounts, line_amounts], ignore_index=True), tot, ytd_names)
    series.to_csv(OUT / "industry_series.csv", index=False)
    cls = sem.groupby("field")["class"].agg(lambda s: "/".join(sorted(set(s)))).to_dict()
    brk = c.check_breaks(series, cls)
    brk.to_csv(OUT / "breaks.csv", index=False)

    # evidence file
    w = sem.pivot(index="field", columns="form", values="class").reset_index()
    w = cand[["field", "line_id", "role", "concept"]].merge(w, on="field", how="inner")
    lab1 = cat.drop_duplicates("field").set_index("field")["label"]
    w.insert(1, "ris_label", w["field"].map(lab1))
    latest_cov = cov[cov["year"] == LATEST[:4]].pivot_table(
        index=["block", "line_id"], columns="form",
        values=["share_reported", "share_zero", "share_rolled_up", "share_missing"])
    latest_cov.columns = [f"{a.replace('share_', '')}_{b}" for a, b in latest_cov.columns]
    idw = idc.pivot_table(index=["id", "expect", "lhs", "rhs", "shows"], columns="form", values="pass_rate").reset_index()
    ev = idc.pivot_table(index="id", columns="form", values="share_evaluable")
    idw["evaluable_min"] = idw["id"].map(ev.min(axis=1))
    idw["as_expected"] = idw["id"].map(idc.groupby("id")["as_expected"].all())
    api_sum = api["status"].value_counts().rename_axis("status").reset_index(name="n")
    write_evidence({
        "Universe": c.md_table(p.groupby(["year", "form"]).size().unstack(fill_value=0).reset_index()),
        "Field semantics by form (window from " + WINDOW_START + ")":
            "Class: reported; blank (never filled on this form); partial; all_zero; seasonal "
            "(not filled every calendar quarter); threshold (jump in reporting at an asset cutoff).\n\n" + c.md_table(w),
        "Seasonal and threshold detail": c.md_table(
            sem[sem["class"].isin(["seasonal", "threshold", "partial"])].drop(columns=["n"])),
        "Accounting identities (pass rate by form)": c.md_table(idw),
        "Year-to-date to quarterly flows": c.md_table(
            flw.pivot_table(index=["ytd", "qtr"], columns="form", values="match_rate").reset_index()),
        "Line coverage, " + LATEST[:4]: c.md_table(latest_cov.reset_index()),
        "Closure: residual line as share of block total": c.md_table(closure, "{:.4f}"),
        "What the asset residual is made of (mean share of gross assets)": c.md_table(rcomp, "{:.4f}"),
        "Largest allowance plus unearned income, " + LATEST: c.md_table(rallow),
        "Lines that go negative": c.md_table(neg, "{:.4f}"),
        "Line distribution across banks, " + LATEST: c.md_table(dist),
        "Top asset family preview, " + LATEST: c.md_table(famsum),
        "Correlated lines (|Spearman| >= 0.6)": c.md_table(pairs),
        "Known answers": c.md_table(known),
        "FDIC specialty group vs asset families (median share of assets), " + LATEST: c.md_table(spec),
        "FDIC API spot-check": c.md_table(api_sum) + "\n" + c.md_table(api[api["status"] != "match"]),
        "Breaks": c.md_table(brk),
    })
    c.log(f"stage 0 outputs written to {OUT}")


if __name__ == "__main__":
    main()
