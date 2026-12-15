"""Stage 1 tests. Fixture tests always run; data tests skip until 01_profile.py has been run."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import common as c  # noqa: E402
from test_stage0 import tiny_map  # noqa: E402

OUT = c.ROOT / "outputs" / f"{c.ASOF}_{c.VARSET_ID}" / "stage1"
needs_outputs = pytest.mark.skipif(not (OUT / "profiles.parquet").exists() or not c.PANEL_FILE.exists(),
                                   reason="run 01_profile.py first")
SYNCHRONY = 27314
BANKERS_BANKS = {22180, 23210, 23537, 23647, 24829, 25247, 25849, 26677, 26871, 27219, 27351}   # 2026Q3
YES_WITHOUT_DEDUCTION = {999, 8865, 9812, 30152}


# ----------------------------------------------------------------- averaging, on a hand-built fixture
def fixture_panel():
    q = ["2025Q3", "2025Q4", "2026Q1", "2026Q2", "2026Q3"]
    one = pd.DataFrame({
        "cert": 1, "quarter": q, "form": "041", "ASSET": 100.0, "ALLOW": 0.0,
        "CARD": [10.0, 20.0, 30.0, 40.0, 50.0], "AUTO": 0.0, "CASH": 10.0,
        "FID": [0.0, 500.0, 0.0, 0.0, 0.0],                       # reported in December only
        "NIM": [30.0, 40.0, 10.0, 20.0, 30.0],                    # year to date: 10 a quarter
        "NONII": [3.0, 0.0, -2.0, -4.0, -6.0]})                   # flows -3, -2, -2, -2
    one["CON"] = one["CARD"]
    two = pd.DataFrame({                                          # a new bank: two quarters only
        "cert": 2, "quarter": ["2026Q2", "2026Q3"], "form": "041", "ASSET": 100.0, "ALLOW": 0.0,
        "CARD": [10.0, 30.0], "AUTO": [5.0, np.nan], "CON": [15.0, 40.0], "CASH": [0.0, 0.0],
        "FID": [7.0, 7.0], "NIM": [5.0, 9.0], "NONII": [1.0, 2.0]})
    return pd.concat([one, two], ignore_index=True)


def fixture_profile():
    lines = c.build_lines(fixture_panel(), tiny_map())
    return c.build_profiles(lines, ["2026Q3"]).set_index(["cert", "line_id"])


def test_one_row_per_bank_quarter_and_line():
    p = fixture_profile().reset_index()
    assert not p.duplicated(["cert", "quarter", "line_id"]).any()
    assert set(p["quarter"]) == {"2026Q3"}
    assert p.groupby("cert")["line_id"].nunique().tolist() == [11, 11]     # every line of the map, no total rows


def test_mean4_is_the_mean_of_four_quarter_end_shares():
    p = fixture_profile()
    assert p.loc[(1, "a_con_card"), "value"] == pytest.approx((0.2 + 0.3 + 0.4 + 0.5) / 4)
    assert p.loc[(1, "a_con_card"), "n_quarters"] == 4
    assert p.loc[(1, "a_liq"), "value"] == pytest.approx(0.10)
    assert p.loc[(1, "a_other"), "value"] == pytest.approx(1 - 0.35 - 0.10)
    assert p.loc[(1, "i_x"), "value"] == pytest.approx(0.10)
    assert p[p["block"] == "asset"].groupby("cert")["value"].sum().tolist() == pytest.approx([1.0, 1.0])
    assert p[p["block"] == "asset"]["value"].dropna().between(0, 1).all()


def test_bank_with_short_history_is_kept_and_flagged():
    p = fixture_profile()
    assert p.loc[(2, "a_con_card"), "value"] == pytest.approx((0.1 + 0.3) / 2)
    assert p.loc[(2, "a_con_card"), "n_quarters"] == 2
    rev = p.loc[2][p.loc[2]["block"] == "revenue"]
    assert (rev["status"] == "short_history").all() and rev["value"].isna().all()   # no annualized guess


def test_december_rule_uses_the_december_value_not_the_mean():
    p = fixture_profile()
    assert p.loc[(1, "i_dec"), "value"] == pytest.approx(5.0)          # the mean would be 1.25
    assert p.loc[(2, "i_dec"), "status"] == "missing"                  # not filing in December
    assert np.isnan(p.loc[(2, "i_dec"), "value"])


def test_ttm_revenue_is_floored_and_shares_sum_to_one():
    p = fixture_profile()
    assert p.loc[(1, "r_nii"), "amount"] == 40 and p.loc[(1, "r_nii"), "total"] == 31
    assert p.loc[(1, "r_other"), "amount"] == -9 and bool(p.loc[(1, "r_other"), "floored"])
    assert p.loc[(1, "r_other"), "value"] == 0 and p.loc[(1, "r_nii"), "value"] == 1
    assert p.loc[(1, "r_trade"), "status"] == "rolled_up" and np.isnan(p.loc[(1, "r_trade"), "value"])


def test_negative_balance_line_is_floored_at_each_quarter_end():
    q = ["2025Q4", "2026Q1", "2026Q2", "2026Q3"]
    panel = pd.DataFrame({"cert": 3, "quarter": q, "form": "041", "ASSET": 100.0, "ALLOW": 0.0, "CARD": 60.0,
                          "AUTO": 0.0, "CON": 60.0, "CASH": [10.0, 10.0, 10.0, -10.0], "FID": 0.0,
                          "NIM": [4.0, 1.0, 2.0, 3.0], "NONII": 0.0})
    p = c.build_profiles(c.build_lines(panel, tiny_map()), ["2026Q3"]).set_index("line_id")
    # the last quarter: cash -10 is floored to 0, so the lines sum to 110 and card is 60 / 110
    assert p.loc["a_liq", "value"] == pytest.approx((0.1 * 3 + 0.0) / 4) and bool(p.loc["a_liq", "floored"])
    assert p.loc["a_con_card", "value"] == pytest.approx((0.6 * 3 + 60 / 110) / 4)
    assert not p.loc["a_con_card", "floored"]
    asset = p[p["block"] == "asset"]["value"]
    assert asset.sum() == pytest.approx(1.0) and asset.between(0, 1).all()
    assert p.loc["a_liq", "amount"] == -10                     # the reported amount is kept as it is


def test_a_line_that_cannot_be_built_now_stays_blank():
    p = fixture_profile()
    # bank 2 reported auto loans last quarter (5) but not this one: rolled up for the whole window,
    # not averaged and not zero. Last quarter's 5 and this quarter's unsplit 10 sit in the unsplit line.
    assert p.loc[(2, "a_con_auto"), "status"] == "rolled_up" and np.isnan(p.loc[(2, "a_con_auto"), "value"])
    assert p.loc[(2, "a_con_unsplit"), "value"] == pytest.approx((0.05 + 0.10) / 2)
    assert p.loc[(2, "i_flag"), "value"] == 0 and p.loc[(1, "i_flag"), "value"] == 1


def test_quarterly_flows_sum_to_year_to_date():
    d = fixture_panel()[["cert", "quarter", "NIM", "NONII"]]
    f = c.quarterly_flows(d, ["NIM", "NONII"])
    y26 = f[(f["cert"] == 1) & f["quarter"].str.startswith("2026")]
    assert y26["NIM"].sum() == 30 and y26["NONII"].sum() == -6
    assert np.isnan(f.loc[(f["cert"] == 1) & (f["quarter"] == "2025Q3"), "NIM"].iloc[0])   # no prior quarter
    assert np.isnan(f.loc[(f["cert"] == 2) & (f["quarter"] == "2026Q2"), "NIM"].iloc[0])


# ----------------------------------------------------------------- data
@pytest.fixture(scope="module")
def prof():
    return pd.read_parquet(OUT / "profiles.parquet")


@pytest.fixture(scope="module")
def bq():
    return pd.read_parquet(OUT / "bank_quarter.parquet")


@pytest.fixture(scope="module")
def panel():
    p = pd.read_parquet(c.PANEL_FILE)
    return p[p["form"].isin(c.FORMS) & (p["ASSET"] > 0)]


@needs_outputs
def test_profiles_one_row_per_bank_quarter_line(prof, bq, panel):
    assert not prof.duplicated(["cert", "quarter", "line_id"]).any()
    assert not bq.duplicated(["cert", "quarter"]).any()
    n_lines = prof.groupby(["cert", "quarter"])["line_id"].nunique()
    assert n_lines.nunique() == 1 and len(n_lines) == len(bq)
    # every in-scope bank that filed in a profile quarter has a profile
    for q in bq["quarter"].unique():
        assert set(bq.loc[bq["quarter"] == q, "cert"]) == set(panel.loc[panel["quarter"] == q, "cert"])
    assert not set(panel.loc[panel["quarter"] == c.ASOF, "form"]) - set(c.FORMS)     # no form 002


@needs_outputs
def test_blocks_reconcile(prof, panel):
    comp = prof[prof["block"].isin(c.COMPOSITION_BLOCKS) & (prof["status"] != "short_history")]
    s = comp.groupby(["block", "cert", "quarter"])["value"].sum(min_count=1).dropna()
    ok = (s - 1).abs() <= 0.005
    assert ok.groupby("block").mean().min() >= 0.99
    # asset mix is on gross assets, funding mix on total assets
    a = prof[(prof["line_id"] == "a_con_card") & (prof["quarter"] == c.ASOF)].merge(
        panel[panel["quarter"] == c.ASOF], on="cert")
    assert np.allclose(a["total"], a["ASSET"] + a["LNATRES"] + a["UNINC"])
    f = prof[(prof["line_id"] == "f_nib") & (prof["quarter"] == c.ASOF)].merge(
        panel[panel["quarter"] == c.ASOF], on="cert")
    assert np.allclose(f["total"], f["ASSET"])
    rec = pd.read_csv(OUT / "reconciliation.csv")
    assert (rec["share_within_tol"] >= 0.99).all()


@needs_outputs
def test_shares_lie_between_zero_and_one(prof):
    comp = prof[prof["block"].isin(c.COMPOSITION_BLOCKS) & prof["value"].notna()]
    # every line is floored at zero before shares are taken, so there are no exceptions
    assert comp["value"].between(0, 1 + 1e-9).all()
    floored = comp[comp["floored"]]
    assert len(floored) and (floored["block"] != "revenue").any()
    # a line that is negative in every quarter of the window has a share of exactly zero
    assert (comp.loc[(comp["block"] == "revenue") & comp["floored"], "value"] == 0).all()


@needs_outputs
def test_quarterly_flows_match_fdic_quarterly_fields(panel):
    w = panel.loc[panel["quarter"] >= "2022Q3", ["cert", "quarter", "NIM", "NONII", "NIMQ", "NONIIQ"]]
    f = c.quarterly_flows(w, ["NIM", "NONII"])
    for ytd, qtr in [("NIM", "NIMQ"), ("NONII", "NONIIQ")]:
        ok = f[ytd].notna() & f[qtr].notna()
        match = (f.loc[ok, ytd] - f.loc[ok, qtr]).abs() <= np.maximum(3, 0.0005 * f.loc[ok, qtr].abs())
        assert match.mean() >= 0.99
    # flows of a full calendar year add back to the year-to-date figure
    y = f[f["quarter"].str.startswith("2025")]
    full = y.groupby("cert").filter(lambda g: len(g) == 4 and g["NIM"].notna().all())
    dec = w[w["quarter"] == "2025Q4"].set_index("cert")["NIM"]
    assert np.allclose(full.groupby("cert")["NIM"].sum(), dec.reindex(full["cert"].unique()).sort_index())


@needs_outputs
def test_synchrony_is_a_card_bank(prof, panel):
    s = panel[(panel["cert"] == SYNCHRONY) & (panel["quarter"] == "2025Q4")].iloc[0]
    assert 0.80 < s["LNCRCD"] / s["ASSET"] < 0.85              # the build instructions' "about 82%"
    v = prof[(prof["cert"] == SYNCHRONY) & (prof["line_id"] == "a_con_card")].set_index("quarter")["value"]
    assert ((v > 0.70) & (v < 0.78)).all()                     # on gross assets, four-quarter mean


@needs_outputs
def test_no_missing_value_became_a_zero(prof, panel):
    m = c.load_map()
    at = panel[panel["quarter"] == c.ASOF]
    pv = prof[prof["quarter"] == c.ASOF].set_index(["cert", "line_id"])["value"]
    checked = 0
    for form, g in at.groupby("form"):
        rows = c.map_rows_for(m, form, c.ASOF)
        rows = rows[~rows["line_id"].isin(set(c.BLOCK_TOTAL_ID.values()) | set(c.BLOCK_RESIDUAL.values()))
                    & ~rows["line_id"].str.endswith("_unsplit") & rows["agg"].isin(["mean4", "last"])]
        for r in rows.itertuples():
            # no value at the source: a blank input, or a ratio with a zero denominator
            src = c.eval_formula(g, r.formula) if r.formula else pd.Series(np.nan, index=g.index)
            blank = ~np.isfinite(src)
            assert blank[g[c.formula_fields(r.formula)].isna().any(axis=1)].all()
            certs = g.loc[blank, "cert"]
            checked += len(certs)
            assert pv.reindex([(x, r.line_id) for x in certs]).isna().all(), r.line_id
    assert checked > 0
    # lines not collected on the 051 are rolled up for every 051 filer, never zero
    p51 = prof[(prof["quarter"] == c.ASOF) & (prof["form"] == "051") & prof["line_id"].isin(["r_trade", "r_secz"])]
    assert (p51["status"].isin(["rolled_up", "short_history"])).all() and p51["value"].isna().all()


@needs_outputs
def test_trust_assets_use_december(prof, panel):
    dec = c.quarter_shift(c.ASOF, -3)
    assert dec.endswith("Q4")
    d = panel[panel["quarter"] == dec].set_index("cert")
    expect = (d["TTMA"] + d["TTNMA"] + d["TCSNMA"]) / d["ASSET"]
    v = prof[(prof["quarter"] == c.ASOF) & (prof["line_id"] == "i_fid_assets")].set_index("cert")["value"]
    both = v.dropna().index.intersection(expect.dropna().index)
    assert len(both) > 4000 and np.allclose(v[both], expect[both])


@needs_outputs
def test_specialty_classes(bq):
    b = bq[bq["quarter"] == c.ASOF].set_index("cert")
    bb = set(b.index[b["class_bankers_bank"].fillna(False)])
    assert bb == BANKERS_BANKS
    assert not bb & YES_WITHOUT_DEDUCTION
    assert bool(b.loc[SYNCHRONY, "class_credit_card"])
    trust = b[b["class_trust"].fillna(False)]
    assert 50 < len(trust) < 120
    labels = [x for x in bq.columns if x.startswith("class_")]
    assert {x.removeprefix("class_") for x in labels} == set(c.load_classes()["class_id"])


@needs_outputs
def test_uninsured_basis_is_recorded(bq):
    b = bq[bq["quarter"] == c.ASOF]
    assert b["uninsured_reported"].notna().all()
    big = b[b["assets"] >= 10_000_000]
    assert (big["uninsured_reported"] == 1).all()
