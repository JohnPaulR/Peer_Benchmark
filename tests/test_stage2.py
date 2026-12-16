"""Stage 2 tests. Fixture tests always run; data tests skip until 02_main_lines.py has been run."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import common as c  # noqa: E402

OUT = c.ROOT / "outputs" / f"{c.ASOF}_{c.VARSET_ID}" / "stage2"
STAGE1 = c.ROOT / "outputs" / f"{c.ASOF}_{c.VARSET_ID}" / "stage1"
needs_outputs = pytest.mark.skipif(not (OUT / "main_lines.parquet").exists(), reason="run 02_main_lines.py first")
SYNCHRONY = 27314
Q = "2026Q3"
FAMILY = {"a_con_card": "Consumer", "a_con_auto": "Consumer", "a_con_unsplit": "Consumer",
          "a_res_closed": "Residential", "a_cre_nonown": "Commercial real estate", "a_bus_ci": "Business",
          "a_ag_prod": "Agriculture", "a_sec_other": "Securities", "a_liq": "Liquidity", "a_other": "Other"}
REVENUE = ["r_nii", "r_svc", "r_fid", "r_other"]

# ----------------------------------------------------------------- hand-built banks
# asset lines as shares of assets, revenue lines as shares of revenue; None = rolled up (blank)
BANKS = {
    1: ({"a_con_card": 0.70, "a_con_auto": 0.05, "a_liq": 0.15, "a_other": 0.10},      # card specialist
        {"r_nii": 0.90, "r_svc": 0.05, "r_other": 0.05}),
    2: ({"a_res_closed": 0.30, "a_cre_nonown": 0.25, "a_bus_ci": 0.20, "a_sec_other": 0.15, "a_other": 0.10},
        {"r_nii": 0.80, "r_svc": 0.15, "r_other": 0.05}),                              # diversified, three families
    3: ({"a_liq": 0.30, "a_sec_other": 0.30, "a_other": 0.40},                         # trust bank, no loans
        {"r_nii": 0.08, "r_fid": 0.90, "r_other": 0.02}),
    4: ({"a_con_card": None, "a_con_auto": None, "a_con_unsplit": 0.70, "a_liq": 0.20, "a_other": 0.10},
        {"r_nii": 1.00}),                                                              # no line detail
    5: ({"a_res_closed": 0.35, "a_cre_nonown": 0.30, "a_liq": 0.05, "a_other": 0.30},  # diversified, two families
        {"r_nii": 0.95, "r_other": 0.05}),
    6: ({"a_res_closed": 0.20, "a_cre_nonown": 0.15, "a_bus_ci": 0.15, "a_ag_prod": 0.14, "a_other": 0.36},
        {"r_nii": 0.10, "r_other": 0.90}),                                             # four families; other income
    7: ({"a_res_closed": 0.45, "a_cre_nonown": 0.09, "a_bus_ci": 0.08, "a_other": 0.38},
        None),                                                                         # no revenue mix
    8: ({"a_liq": 0.20, "a_other": 0.80},                                              # mostly Other
        {"r_nii": 0.55, "r_fid": 0.45}),
    9: ({"a_con_card": 0.35, "a_con_auto": 0.025, "a_liq": 0.60, "a_other": 0.025},    # exactly half of bank 1
        {"r_nii": 1.00}),
}


def profile(banks=BANKS):
    rows = []
    for cert, (assets, revenue) in banks.items():
        for line, fam in FAMILY.items():
            v = assets.get(line, 0.0)
            rows.append((cert, Q, line, "asset", fam, np.nan if v is None else v,
                         "rolled_up" if v is None else "zero" if v == 0 else "reported"))
        for line in REVENUE:
            v = np.nan if revenue is None else revenue.get(line, 0.0)
            rows.append((cert, Q, line, "revenue", "", v, "short_history" if revenue is None else "reported"))
    p = pd.DataFrame(rows, columns=["cert", "quarter", "line_id", "block", "family", "value", "status"])
    return p.assign(amount=p["value"] * 1000)                        # every bank: 1,000 of assets and of revenue


def rules(banks=BANKS, params=c.PARAMS):
    p = profile(banks)
    main, fam = c.main_lines(p, params)
    req = c.gate_requirements(main, fam, params)
    gate = c.gate_matrix(req, c.gate_features(p, fam, Q), Q)
    return main.set_index("cert"), fam, req, gate


# ----------------------------------------------------------------- the four cases of the build instructions
def test_card_specialist_gets_one_main_family_and_a_dominant_line():
    main, fam, req, _ = rules()
    b = main.loc[1]
    assert b["main_families"] == "Consumer" and b["n_main"] == 1
    assert b["main_coverage"] == pytest.approx(0.75)
    assert b["specialist"] and b["dominant_line"] == "a_con_card" and b["group"] == "specialist"
    r = req[req["cert"] == 1].set_index("key")
    assert r["required_share"].to_dict() == pytest.approx({"Consumer": 0.375, "a_con_card": 0.35})


def test_diversified_bank_gets_two_or_three_main_families_and_no_specialist_flag():
    main, *_ = rules()
    assert main.loc[2, "main_families"] == "Residential|Commercial real estate|Business"     # 0.55 is short of 0.60
    assert main.loc[5, "main_families"] == "Residential|Commercial real estate"             # 0.65 reaches it
    for cert in (2, 5):
        assert not main.loc[cert, "specialist"] and main.loc[cert, "dominant_line"] == ""
        assert main.loc[cert, "group"] == "diversified"


def test_trust_bank_with_almost_no_loans_is_fee_based():
    main, _, req, _ = rules()
    b = main.loc[3]
    assert b["fee_based"] and b["fee_line"] == "r_fid" and b["fee_share"] == pytest.approx(0.90)
    assert b["group"] == "fee_based" and not b["specialist"]
    r = req[req["cert"] == 3]
    assert r[["level", "key"]].values.tolist() == [["revenue", "r_fid"]]          # the fee gate replaces the family gate
    assert r["required_share"].iat[0] == pytest.approx(0.45)


def test_bank_without_line_detail_is_handled_at_family_level():
    main, fam, req, _ = rules()
    b = main.loc[4]
    assert b["specialist"] and b["top_family"] == "Consumer" and b["top_share"] == pytest.approx(0.70)
    assert b["dominant_line"] == ""                                   # an unsplit line is never a dominant line
    assert not fam[(fam["cert"] == 4) & (fam["family"] == "Consumer")]["line_detail"].iat[0]
    assert req[req["cert"] == 4][["level", "key"]].values.tolist() == [["family", "Consumer"]]


# ----------------------------------------------------------------- rule edges
def test_main_families_stop_at_main_max():
    main, *_ = rules()
    b = main.loc[6]
    assert b["n_main"] == 3 and b["main_families"] == "Residential|Business|Commercial real estate"
    assert b["main_coverage"] == pytest.approx(0.50)                  # below MAIN_COVERAGE, and it stays there


def test_second_family_below_main_min_is_not_added():
    main, *_ = rules()
    assert main.loc[7, "main_families"] == "Residential" and main.loc[7, "main_coverage"] == pytest.approx(0.45)


def test_other_is_never_a_main_family():
    main, fam, *_ = rules()
    assert "Other" not in set(fam["family"])
    assert main.loc[8, "main_families"] == "Liquidity" and main.loc[8, "top_share"] == pytest.approx(0.20)
    only_other = {1: ({"a_other": 1.0}, {"r_nii": 1.0})}
    m, _, req, gate = rules(only_other)
    assert m.loc[1, "n_main"] == 0 and m.loc[1, "main_families"] == "" and not m.loc[1, "specialist"]
    assert not len(req) and gate.loc[1, 1]


def test_net_interest_income_and_the_residual_are_never_a_fee_line():
    main, *_ = rules()
    assert not main.loc[1, "fee_based"]                               # 90% net interest income
    assert not main.loc[6, "fee_based"] and main.loc[6, "fee_line"] == ""      # 90% other income
    assert main.loc[8, "fee_based"] and main.loc[8, "fee_line"] == "r_fid"     # 45% fiduciary


def test_fee_based_flag_is_unknown_without_a_revenue_mix():
    main, *_ = rules()
    assert pd.isna(main.loc[7, "fee_based"]) and not main.loc[7, "has_revenue_mix"]
    assert main.loc[7, "group"] == "diversified" and main.loc[7, "fee_line"] == ""


def test_candidate_exactly_at_the_gate_ratio_passes():
    *_, gate = rules()
    assert gate.loc[1, 9]                                             # half the family share and half the line share
    short = {k: v for k, v in BANKS.items() if k in (1, 9)}
    short[9] = ({"a_con_card": 0.349, "a_con_auto": 0.05, "a_liq": 0.60}, {"r_nii": 1.0})
    assert not rules(short)[3].loc[1, 9]                              # family passes, line just short


def test_candidate_with_a_rolled_up_line_fails_the_line_requirement():
    *_, gate = rules()
    assert not gate.loc[1, 4]             # holds 70% Consumer, but its card line is blank, not zero and not 70%
    assert gate.loc[4, 1]                 # the other way round the gate is at family level, and bank 1 passes


def test_fee_gate_replaces_the_family_gate():
    *_, gate = rules()
    assert gate.loc[3, 8]                 # 45% fiduciary income, a different asset mix: passes the trust bank's gate
    assert not gate.loc[3, 2] and not gate.loc[3, 7]      # no fiduciary income; no revenue mix at all
    both = {1: ({"a_con_card": 0.80, "a_other": 0.20}, {"r_nii": 0.50, "r_svc": 0.50}),
            2: ({"a_res_closed": 0.90, "a_other": 0.10}, {"r_nii": 0.70, "r_svc": 0.30})}
    main, _, req, gate = rules(both)
    assert main.loc[1, "specialist"] and main.loc[1, "group"] == "fee_based"   # both: the revenue line decides
    assert req[req["cert"] == 1]["level"].tolist() == ["revenue"] and gate.loc[1, 2]


def test_every_bank_passes_its_own_gate():
    *_, gate = rules()
    assert np.diag(gate.to_numpy()).all()


def negative_net_revenue(banks=BANKS, cert=8):
    """Bank `cert` with net interest income of -5,000 over the year and 300 of fee income: the
    floored shares say 45% fiduciary income, the bank has no revenue to speak of."""
    p = profile(banks)
    nii = (p["cert"] == cert) & (p["line_id"] == "r_nii")
    p.loc[nii, ["amount", "value"]] = [-5000.0, 0.0]
    fid = (p["cert"] == cert) & (p["line_id"] == "r_fid")
    p.loc[fid, ["amount", "value"]] = [300.0, 1.0]
    return p


def test_fee_flag_is_unknown_when_net_revenue_is_not_positive():
    p = negative_net_revenue()
    main, fam = c.main_lines(p)
    m = main.set_index("cert")
    assert pd.isna(m.loc[8, "fee_based"]) and not m.loc[8, "has_revenue_mix"] and m.loc[8, "fee_line"] == ""
    assert m.loc[3, "fee_based"] and m.loc[3, "has_revenue_mix"]                  # the others are untouched
    # as a candidate, its floored fiduciary share does not pass the trust bank's revenue gate
    gate = c.gate_matrix(c.gate_requirements(main, fam), c.gate_features(p, fam, Q), Q)
    assert not gate.loc[3, 8] and gate.loc[3, 3]


def test_small_negative_net_interest_income_keeps_the_fee_flag():
    p = profile()
    nii = (p["cert"] == 3) & (p["line_id"] == "r_nii")
    p.loc[nii, ["amount", "value"]] = [-15.0, 0.0]                 # a trust company a few thousand below zero
    m = c.main_lines(p)[0].set_index("cert")
    assert m.loc[3, "fee_based"] and m.loc[3, "fee_line"] == "r_fid"


def test_bank_with_nothing_to_match_on_is_passed_by_no_other_bank():
    banks = dict(BANKS)
    banks[10] = ({"a_other": 1.0}, {"r_nii": 0.95, "r_other": 0.05})   # all assets Other, no fee line
    main, fam, req, gate = rules(banks)
    assert main.loc[10, "n_main"] == 0 and not main.loc[10, "fee_based"]
    assert not (req["cert"] == 10).any()
    assert gate.loc[10].sum() == 1 and gate.loc[10, 10]            # only itself


def test_changed_parameters_change_the_flags():
    p = dict(c.PARAMS, SPECIALIST_SHARE=0.80, FEE_SHARE=0.95, MAIN_MAX=2)
    main, _, req, _ = rules(params=p)
    assert not main.loc[1, "specialist"] and main.loc[1, "dominant_line"] == ""
    assert not main.loc[3, "fee_based"] and main.loc[2, "n_main"] == 2
    assert c.PARAMS["SPECIALIST_SHARE"] == 0.50                       # the shared starting values are untouched


# ----------------------------------------------------------------- data
@pytest.fixture(scope="module")
def main_t():
    return pd.read_parquet(OUT / "main_lines.parquet")


@pytest.fixture(scope="module")
def fam_t():
    return pd.read_parquet(OUT / "family_shares.parquet")


@pytest.fixture(scope="module")
def bq():
    return pd.read_parquet(STAGE1 / "bank_quarter.parquet")


@needs_outputs
def test_one_row_per_bank_and_quarter(main_t, bq):
    assert not main_t.duplicated(["cert", "quarter"]).any()
    assert set(map(tuple, main_t[["cert", "quarter"]].values)) == set(map(tuple, bq[["cert", "quarter"]].values))
    assert set(main_t["group"]) == {"diversified", "specialist", "fee_based"}


@needs_outputs
def test_main_families_obey_rule_1(main_t, fam_t):
    m = fam_t[fam_t["is_main"]]
    assert m.groupby(["cert", "quarter"]).size().max() <= c.PARAMS["MAIN_MAX"]
    assert (m.loc[m["rank"] > 1, "share"] >= c.PARAMS["MAIN_MIN"]).all()
    assert (fam_t["family"] != c.OTHER_FAMILY).all()
    # main families are the top ones, with no gap
    assert (m.groupby(["cert", "quarter"])["rank"].max() == m.groupby(["cert", "quarter"]).size()).all()
    # a bank that stops short of the coverage target does so for one of the two allowed reasons
    short = main_t[(main_t["main_coverage"] < c.PARAMS["MAIN_COVERAGE"]) & (main_t["n_main"] > 0)]
    nxt = fam_t.merge(short[["cert", "quarter", "n_main"]], on=["cert", "quarter"])
    nxt = nxt[nxt["rank"] == nxt["n_main"] + 1]
    assert ((nxt["n_main"] == c.PARAMS["MAIN_MAX"]) | (nxt["share"] < c.PARAMS["MAIN_MIN"])).all()
    assert len(nxt) == len(short)


@needs_outputs
def test_flags_follow_the_thresholds(main_t):
    assert (main_t["specialist"] == (main_t["top_share"] >= c.PARAMS["SPECIALIST_SHARE"])).all()
    dom = main_t[main_t["dominant_line"] != ""]
    assert dom["specialist"].all() and not dom["dominant_line"].str.endswith("_unsplit").any()
    assert (dom["dominant_share"] >= c.PARAMS["LINE_DOMINANCE"] * dom["top_share"] - 1e-12).all()
    fee = main_t[main_t["fee_based"].fillna(False)]
    assert (fee["fee_share"] >= c.PARAMS["FEE_SHARE"]).all()
    assert not fee["fee_line"].isin([c.NET_INTEREST_LINE, c.BLOCK_RESIDUAL["revenue"]]).any()
    assert (main_t["fee_based"].isna() == ~main_t["has_revenue_mix"]).all()


@needs_outputs
def test_synchrony_is_a_consumer_specialist_with_cards_dominant(main_t):
    s = main_t[main_t["cert"] == SYNCHRONY]
    assert len(s) == main_t["quarter"].nunique()
    assert (s["main_families"] == "Consumer").all() and s["specialist"].all()
    assert (s["dominant_line"] == "a_con_card").all() and (s["group"] == "specialist").all()


@needs_outputs
def test_trust_class_banks_are_fee_based_on_fiduciary_income(main_t, bq):
    d = main_t.merge(bq[["cert", "quarter", "class_trust", "class_credit_card"]], on=["cert", "quarter"])
    trust = d[d["class_trust"].fillna(False)]
    assert len(trust) > 500 and (trust["fee_line"] == "r_fid").all()
    cards = d[d["class_credit_card"].fillna(False) & (d["quarter"] == c.ASOF)]
    assert (cards["top_family"] == "Consumer").all()


@needs_outputs
def test_gate_requirements_follow_rule_3(main_t, fam_t):
    req = pd.read_parquet(OUT / "gate_requirements.parquet")
    assert np.allclose(req["required_share"], c.PARAMS["GATE_RATIO"] * req["target_share"])
    r = req.merge(main_t[["cert", "quarter", "group", "n_main", "dominant_line"]], on=["cert", "quarter"])
    n = r.groupby(["cert", "quarter"]).agg(n=("key", "size"), group=("group", "first"), n_main=("n_main", "first"),
                                           dom=("dominant_line", "first"), levels=("level", set))
    fee = n[n["group"] == "fee_based"]
    assert (fee["n"] == 1).all() and (fee["levels"] == {"revenue"}).all()
    rest = n[n["group"] != "fee_based"]
    assert (rest["n"] == rest["n_main"] + (rest["dom"] != "")).all()
    # every bank passes its own gate, in the latest quarter
    prof = pd.read_parquet(STAGE1 / "profiles.parquet")
    gate = c.gate_matrix(req, c.gate_features(prof[prof["quarter"] == c.ASOF], fam_t, c.ASOF), c.ASOF)
    assert np.diag(gate.to_numpy()).all()
    pool = pd.read_csv(OUT / "gate_pool.csv").set_index("cert")
    assert (gate.sum(axis=1) - 1 == pool["pass_gate_any_size"].reindex(gate.index)).all()


@needs_outputs
def test_summary_reproduces_from_the_table(main_t, bq):
    now = main_t[main_t["quarter"] == c.ASOF]
    spec = pd.read_csv(OUT / f"specialists_{c.ASOF}.csv")
    assert set(spec["cert"]) == set(now.loc[now["group"] != "diversified", "cert"])
    by_q = pd.read_csv(OUT / "main_families_by_quarter.csv").set_index("quarter")
    assert by_q.loc[c.ASOF, "specialist"] == now["specialist"].sum()
    assert by_q.loc[c.ASOF, "fee_based"] == now["fee_based"].fillna(False).sum()
    assert by_q.loc[c.ASOF, "banks"] == len(now) == (bq["quarter"] == c.ASOF).sum()
    fam = pd.read_csv(OUT / "specialists_by_family.csv")
    assert fam["specialists"].sum() == now["specialist"].sum()
    # the stage reruns to the same table
    prof = pd.read_parquet(STAGE1 / "profiles.parquet")
    again, _ = c.main_lines(prof[prof["quarter"] == c.ASOF], c.PARAMS)
    cols = ["cert", "main_families", "specialist", "dominant_line", "fee_line", "group"]
    pd.testing.assert_frame_equal(again[cols].reset_index(drop=True), now[cols].reset_index(drop=True))
