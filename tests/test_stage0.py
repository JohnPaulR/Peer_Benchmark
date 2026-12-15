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

# Lines required by the build instructions (variable set v1).
SPEC_LINES = {
    "asset": ["a_res_closed", "a_res_heloc", "a_cre_multi", "a_cre_constr", "a_cre_nonown", "a_bus_ci",
              "a_bus_ownocc", "a_ag_land", "a_ag_prod", "a_con_card", "a_con_auto", "a_con_other",
              "a_fin_inst", "a_fin_lease", "a_fin_other", "a_sec_mbs", "a_sec_muni", "a_sec_other",
              "a_liq", "a_trade", "a_other"],
    "funding": ["f_nib", "f_ib_nonmat", "f_time_small", "f_time_large", "f_foreign", "f_repo", "f_borrow",
                "f_subdebt", "f_equity", "f_other"],
    "revenue": ["r_nii", "r_svc", "r_fid", "r_mtg", "r_trade", "r_ins", "r_secz", "r_other"],
    "indicator": ["i_fid_assets", "i_card_lines", "i_securitized", "i_hfs", "i_serviced", "i_brokered",
                  "i_uninsured", "i_dep_per_office", "i_offices"],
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


def test_formula_fields():
    assert c.formula_fields("(TTMA + TTNMA) / ASSET") == ["TTMA", "TTNMA", "ASSET"]
    assert c.formula_fields("") == []


def test_quarter_helpers():
    assert c.tag_to_quarter("2609") == "2026Q3" and c.quarter_to_tag("2026Q3") == "2609"
    assert c.quarter_index("2026Q3") - c.quarter_index("2025Q4") == 3


# ----------------------------------------------------------------- line builder
def tiny_map():
    rows = [
        ("a_con_card", "asset", "Consumer", "041", "2016Q1", "", "CARD", "a_con_unsplit", "high", ""),
        ("a_con_auto", "asset", "Consumer", "041", "2016Q1", "", "AUTO", "a_con_unsplit", "high", ""),
        ("a_con_unsplit", "asset", "Consumer", "041", "2016Q1", "", "CON", "a_other", "high", ""),
        ("a_liq", "asset", "Liquidity", "041", "2016Q1", "", "CASH", "a_other", "high", ""),
        ("a_other", "asset", "Other", "041", "2016Q1", "", "", "", "high", ""),
        ("r_nii", "revenue", "", "041", "2016Q1", "", "NIM", "r_other", "high", ""),
        ("r_trade", "revenue", "", "041", "2016Q1", "", "", "r_other", "medium", "not collected"),
        ("r_other", "revenue", "", "041", "2016Q1", "", "", "", "high", ""),
        ("i_x", "indicator", "", "041", "2016Q1", "", "CASH / ASSET", "", "high", ""),
    ]
    return pd.DataFrame(rows, columns=c.MAP_COLUMNS)


def tiny_panel():
    return pd.DataFrame({
        "cert": [1, 2], "quarter": ["2026Q3", "2026Q3"], "form": ["041", "041"], "ASSET": [100.0, 100.0],
        "CARD": [30.0, 20.0], "AUTO": [10.0, np.nan], "CON": [40.0, 50.0], "CASH": [20.0, 0.0],
        "NIM": [8.0, 9.0], "NONII": [2.0, 1.0]})


def test_build_lines_rollup_unsplit_residual():
    lines = c.build_lines(tiny_panel(), tiny_map()).set_index(["cert", "line_id"])
    # bank 1 splits fully: unsplit is zero, residual is what is left
    assert lines.loc[(1, "a_con_unsplit"), "amount"] == 0
    assert lines.loc[(1, "a_other"), "amount"] == 40
    # bank 2 has no auto figure: it is rolled up, not zero, and lands in the unsplit line
    assert lines.loc[(2, "a_con_auto"), "status"] == "rolled_up" and np.isnan(lines.loc[(2, "a_con_auto"), "amount"])
    assert lines.loc[(2, "a_con_unsplit"), "amount"] == 30
    assert lines.loc[(2, "a_liq"), "status"] == "zero"
    # every block adds up to its total
    asset = lines[lines["block"] == "asset"].groupby("cert")["amount"].sum()
    assert asset.tolist() == [100, 100]
    # a line with no formula on this form is rolled up into the residual
    assert lines.loc[(1, "r_trade"), "status"] == "rolled_up"
    assert lines.loc[(1, "r_other"), "amount"] == 2
    assert lines.loc[(1, "i_x"), "amount"] == pytest.approx(0.2)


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
    assert set(m["block"]) == {"asset", "funding", "revenue", "indicator"}
    assert set(m["confidence"]) <= {"high", "medium", "low"}
    assert (m.loc[m["confidence"] != "high", "note"] != "").all(), "medium/low rows need a reason"
    assert not m["formula"].str.contains("nz(", regex=False).any(), "blank may not be coerced to zero"
    built = m[(m["formula"] == "") & ~m["line_id"].isin(c.BLOCK_RESIDUAL.values())]
    assert ((built["rollup_to"] != "") | (built["block"] == "indicator")).all(), "unbuilt lines need rollup_to"
    assert set(m.loc[m["rollup_to"] != "", "rollup_to"]) <= set(m["line_id"])


@needs_outputs
def test_map_formulas_use_only_real_ris_fields():
    known = set(pd.read_csv(OUT / "field_catalog.csv", usecols=["field"])["field"])
    m = c.load_map()
    used = {f for s in m["formula"] for f in c.formula_fields(s)}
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
    comp = lines[lines["block"] != "indicator"]
    tot = comp.groupby(["cert", "block"]).agg(s=("amount", "sum"), t=("total", "first"))
    assert ((tot["s"] - tot["t"]).abs() <= 1).all()
    card = lines[(lines["cert"] == 27314) & (lines["line_id"] == "a_con_card")].iloc[0]
    assert 0.75 < card["amount"] / card["total"] < 0.85


@needs_outputs
def test_reported_evidence_is_consistent():
    idc = pd.read_csv(OUT / "identity_checks.csv")
    assert idc["as_expected"].all()
    api = pd.read_csv(OUT / "api_spotcheck.csv")
    assert (api["status"] == "match").all()
    cat = pd.read_csv(OUT / "field_catalog.csv")
    assert (cat["label"].fillna("") != "").all()
