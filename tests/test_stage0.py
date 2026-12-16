"""Stage 0 tests. Unit tests always run; data tests skip when the panel has not been built."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import common as c  # noqa: E402

OUT = c.ROOT / "outputs" / f"{c.ASOF}_{c.VARSET_ID}" / "stage0"
PANEL = c.DATA_INTERIM / "ris_panel.parquet"
needs_outputs = pytest.mark.skipif(not (OUT / "field_catalog.csv").exists(), reason="run 00_discovery.py first")
needs_panel = pytest.mark.skipif(not PANEL.exists(), reason="run 00_discovery.py first")

# Lines of variable set v2: the build-instructions list, less the lines merged or dropped and plus
# the indicator added in config/varset_changelog.md.
SPEC_LINES = {
    "asset": ["a_res_closed", "a_res_heloc", "a_cre_multi", "a_cre_constr", "a_cre_nonown", "a_bus_ci",
              "a_bus_ownocc", "a_ag_land", "a_ag_prod", "a_con_card", "a_con_auto", "a_con_other",
              "a_fin_inst", "a_fin_lease", "a_fin_other", "a_sec_mbs", "a_sec_muni", "a_sec_other",
              "a_liq", "a_trade", "a_other"],
    "funding": ["f_nib", "f_ib_nonmat", "f_time_small", "f_time_large", "f_foreign", "f_repo", "f_borrow",
                "f_equity", "f_other"],
    "revenue": ["r_nii", "r_svc", "r_fid", "r_mtg", "r_trade", "r_ins", "r_other"],
    "indicator": ["i_fid_assets", "i_card_lines", "i_securitized", "i_hfs", "i_serviced", "i_brokered",
                  "i_uninsured", "i_dep_per_office", "i_unused_commit"],
}


# ----------------------------------------------------------------- formula evaluator
def frame():
    return pd.DataFrame({"A": [10.0, np.nan, 0.0], "B": [1.0, 2.0, 3.0], "ASSET": [100.0, 100.0, 100.0]})


def test_formula_blank_propagates_and_never_becomes_zero():
    out = c.eval_formula(frame(), "A + B")
    assert out.iloc[0] == 11 and np.isnan(out.iloc[1]) and out.iloc[2] == 3


def test_formula_nz_refused_unless_allowed():
    with pytest.raises(ValueError):
        c.eval_formula(frame(), "nz(A) + B")
    assert c.eval_formula(frame(), "nz(A) + B", allow_nz=True).tolist() == [11, 2, 3]


def test_formula_arithmetic_constants_and_unknown_field():
    assert c.eval_formula(frame(), "(A - B) / ASSET").iloc[0] == pytest.approx(0.09)
    assert c.eval_formula(frame(), "0").tolist() == [0, 0, 0]
    with pytest.raises(KeyError):
        c.eval_formula(frame(), "A + NOPE")
    with pytest.raises(ValueError):
        c.eval_formula(frame(), "__import__('os')")


def test_formula_comparisons_keep_blanks_blank():
    df = frame()
    assert c.eval_formula(df, "A > 5").tolist()[0] == 1 and np.isnan(c.eval_formula(df, "A > 5").iloc[1])
    # where() on a blank condition is blank, not the 'else' value
    out = c.eval_formula(df, "where(A > 5, 1, 0)")
    assert out.iloc[0] == 1 and np.isnan(out.iloc[1]) and out.iloc[2] == 0
    assert c.eval_formula(df, "B == 2").tolist() == [0, 1, 0]


def test_formula_and_or_follow_three_valued_logic():
    df = frame()
    # A > 5 is [true, blank, false]; B >= 2 is [false, true, true]
    assert c.eval_formula(df, "(A > 5) & (B >= 2)").iloc[0] == 0          # true & false
    assert np.isnan(c.eval_formula(df, "(A > 5) & (B >= 2)").iloc[1])      # blank & true
    assert c.eval_formula(df, "(A > 5) & (B >= 2)").iloc[2] == 0          # false & true
    assert c.eval_formula(df, "(A > 5) | (B >= 2)").tolist() == [1, 1, 1]  # blank | true is true
    assert c.eval_formula(df, "(A > 5) & (B > 5)").iloc[1] == 0           # blank & false is false


def test_formula_fields():
    assert c.formula_fields("(TTMA + TTNMA) / ASSET") == ["TTMA", "TTNMA", "ASSET"]
    assert c.formula_fields("") == []


def test_quarter_helpers():
    assert c.tag_to_quarter("2609") == "2026Q3" and c.quarter_to_tag("2026Q3") == "2609"
    assert c.quarter_index("2026Q3") - c.quarter_index("2025Q4") == 3


# ----------------------------------------------------------------- line builder
def tiny_map():
    rows = [
        ("a_total", "asset", "", "041", "2016Q1", "", "ASSET + ALLOW", "", "", "high", ""),
        ("a_con_card", "asset", "Consumer", "041", "2016Q1", "", "CARD", "a_con_unsplit", "mean4", "high", ""),
        ("a_con_auto", "asset", "Consumer", "041", "2016Q1", "", "AUTO", "a_con_unsplit", "mean4", "high", ""),
        ("a_con_unsplit", "asset", "Consumer", "041", "2016Q1", "", "CON", "a_other", "mean4", "high", ""),
        ("a_liq", "asset", "Liquidity", "041", "2016Q1", "", "CASH", "a_other", "mean4", "high", ""),
        ("a_other", "asset", "Other", "041", "2016Q1", "", "", "", "mean4", "high", ""),
        ("r_total", "revenue", "", "041", "2016Q1", "", "NIM + NONII", "", "", "high", ""),
        ("r_nii", "revenue", "", "041", "2016Q1", "", "NIM", "r_other", "ttm", "high", ""),
        ("r_trade", "revenue", "", "041", "2016Q1", "", "", "r_other", "ttm", "medium", "not collected"),
        ("r_other", "revenue", "", "041", "2016Q1", "", "", "", "ttm", "high", ""),
        ("i_x", "indicator", "", "041", "2016Q1", "", "CASH / ASSET", "", "mean4", "high", ""),
        ("i_dec", "indicator", "", "041", "2016Q1", "", "FID / ASSET", "", "december", "high", ""),
        ("i_flag", "flag", "", "041", "2016Q1", "", "where(CASH > 0, 1, 0)", "", "last", "high", ""),
    ]
    return pd.DataFrame(rows, columns=c.MAP_COLUMNS[:11]).assign(label="", scale="")


def tiny_panel():
    return pd.DataFrame({
        "cert": [1, 2], "quarter": ["2026Q3", "2026Q3"], "form": ["041", "041"], "ASSET": [95.0, 100.0],
        "ALLOW": [5.0, 0.0], "CARD": [30.0, 20.0], "AUTO": [10.0, np.nan], "CON": [40.0, 50.0],
        "CASH": [20.0, 0.0], "FID": [50.0, np.nan], "NIM": [8.0, 9.0], "NONII": [2.0, 1.0]})


def test_build_lines_rollup_unsplit_residual():
    lines = c.build_lines(tiny_panel(), tiny_map()).set_index(["cert", "line_id"])
    # bank 1 splits fully: unsplit is zero, residual is what is left
    assert lines.loc[(1, "a_con_unsplit"), "amount"] == 0
    assert lines.loc[(1, "a_other"), "amount"] == 40
    # bank 2 has no auto figure: it is rolled up, not zero, and lands in the unsplit line
    assert lines.loc[(2, "a_con_auto"), "status"] == "rolled_up" and np.isnan(lines.loc[(2, "a_con_auto"), "amount"])
    assert lines.loc[(2, "a_con_unsplit"), "amount"] == 30
    assert lines.loc[(2, "a_liq"), "status"] == "zero"
    # every block adds up to its total, and the total comes from the mapping file's total row
    asset = lines[lines["block"] == "asset"].groupby("cert")["amount"].sum()
    assert asset.tolist() == [100, 100]
    assert lines.loc[(1, "a_con_card"), "total"] == 100          # 95 of assets + 5 of allowance
    # a line with no formula on this form is rolled up into the residual
    assert lines.loc[(1, "r_trade"), "status"] == "rolled_up"
    assert lines.loc[(1, "r_other"), "amount"] == 2
    assert lines.loc[(1, "i_x"), "amount"] == pytest.approx(20 / 95)
    # an indicator without a value is missing, never zero
    assert lines.loc[(2, "i_dec"), "status"] == "missing" and np.isnan(lines.loc[(2, "i_dec"), "amount"])
    assert lines.loc[(2, "i_flag"), "amount"] == 0 and lines.loc[(2, "i_flag"), "status"] == "zero"


def test_build_lines_needs_a_total_row():
    m = tiny_map()
    with pytest.raises(ValueError):
        c.build_lines(tiny_panel(), m[m["line_id"] != "a_total"])


def test_overlapping_map_rows_rejected():
    m = pd.concat([tiny_map(), tiny_map().iloc[[0]]], ignore_index=True)
    with pytest.raises(ValueError):
        c.map_rows_for(m, "041", "2026Q3")


# ----------------------------------------------------------------- mapping file
def test_map_has_every_spec_line_for_every_form_and_evaluation_quarter():
    m = c.load_map()
    for q in ["2026Q3", "2025Q3", "2024Q3", "2023Q3", "2022Q4"]:
        for form in c.FORMS:
            rows = c.map_rows_for(m, form, q)
            for block, ids in SPEC_LINES.items():
                have = set(rows.loc[rows["block"] == block, "line_id"])
                assert set(ids) <= have, f"{form} {q} {block}: missing {set(ids) - have}"


def test_map_rows_are_well_formed():
    m = c.load_map()
    assert set(m["block"]) == {"asset", "funding", "revenue", "indicator", "flag"}
    totals = m["line_id"].isin(c.BLOCK_TOTAL_ID.values())
    assert (m.loc[totals, "formula"] != "").all() and (m.loc[totals, "agg"] == "").all()
    assert set(m.loc[~totals, "agg"]) <= c.AGG_RULES
    assert set(m.loc[m["block"] == "revenue", "agg"]) - {""} == {"ttm"}
    assert set(m["confidence"]) <= {"high", "medium", "low"}
    assert (m.loc[m["confidence"] != "high", "note"] != "").all(), "medium/low rows need a reason"
    assert not m["formula"].str.contains("nz(", regex=False).any(), "blank may not be coerced to zero"
    built = m[(m["formula"] == "") & ~m["line_id"].isin(c.BLOCK_RESIDUAL.values())]
    assert ((built["rollup_to"] != "") | built["block"].isin(c.VALUE_BLOCKS)).all(), "unbuilt lines need rollup_to"
    assert set(m.loc[m["rollup_to"] != "", "rollup_to"]) <= set(m["line_id"])


@needs_outputs
def test_map_formulas_use_only_real_ris_fields():
    known = set(pd.read_csv(OUT / "field_catalog.csv", usecols=["field"])["field"])
    m = c.load_map()
    used = {f for s in m["formula"] for f in c.formula_fields(s)}
    assert used <= known, used - known
    # class rules may also use FFIEC items and trailing-four-quarter sums of RIS fields
    ffiec = {i for items in c.FFIEC_ITEMS.values() for i in items}
    used = {f.removesuffix("_TTM") for s in c.load_classes()["rule"] for f in c.formula_fields(s)} - ffiec
    assert used <= known, used - known


# ----------------------------------------------------------------- data
@needs_panel
def test_panel_one_row_per_bank_and_quarter():
    p = pd.read_parquet(PANEL, columns=["cert", "quarter"])
    assert not p.duplicated().any()
    assert p["quarter"].min() == "2016Q1" and p["quarter"].max() == c.ASOF


@needs_panel
def test_blocks_add_up_and_synchrony_is_a_card_bank():
    p = pd.read_parquet(PANEL)
    p = p[p["form"].isin(c.FORMS) & (p["quarter"] == c.ASOF)]
    lines = c.build_lines(p, c.load_map())
    comp = lines[lines["block"].isin(c.COMPOSITION_BLOCKS)]
    tot = comp.groupby(["cert", "block"]).agg(s=("amount", "sum"), t=("total", "first"))
    assert ((tot["s"] - tot["t"]).abs() <= 1).all()
    # the asset mix is on gross assets, so no asset residual is negative
    assert (lines.loc[lines["line_id"] == "a_other", "amount"] >= -1).all()
    card = lines[(lines["cert"] == 27314) & (lines["line_id"] == "a_con_card")].iloc[0]
    assert 0.70 < card["amount"] / card["total"] < 0.78


@needs_outputs
def test_reported_evidence_is_consistent():
    idc = pd.read_csv(OUT / "identity_checks.csv")
    assert idc["as_expected"].all()
    api = pd.read_csv(OUT / "api_spotcheck.csv")
    assert (api["status"] == "match").all()
    cat = pd.read_csv(OUT / "field_catalog.csv")
    assert (cat["label"].fillna("") != "").all()


# ----------------------------------------------------------------- labels and scales (v2)
def test_log_scale_is_log1p_and_blank_stays_blank():
    s = pd.Series([0.0, 1.0, np.nan, 285.0])
    out = c.on_scale(s, "log")
    assert out.iloc[0] == 0 and np.isclose(out.iloc[1], np.log(2)) and np.isnan(out.iloc[2])
    assert np.isclose(out.iloc[3], np.log(286)) and c.on_scale(s, "").equals(s)
    with pytest.raises(ValueError):
        c.on_scale(s, "sqrt")


def test_every_line_has_one_label_and_the_wide_ratios_are_on_a_log_scale():
    m = c.load_map()
    labels, scales = c.line_labels(m), c.line_scales(m)
    assert (labels != "").all() and labels["r_mtg"] == "Loan sales and servicing"
    assert set(scales[scales == "log"].index) == {"i_fid_assets", "i_card_lines", "i_serviced",
                                                  "i_dep_per_office", "i_unused_commit"}
    assert (scales[~scales.index.str.startswith("i_")] == "").all()      # composition shares are never rescaled
