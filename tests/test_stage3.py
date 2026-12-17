"""Stage 3 tests. Fixture tests always run; data tests skip until 03_match.py has been run."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import common as c  # noqa: E402
import importlib.util  # noqa: E402

_spec = importlib.util.spec_from_file_location("match_stage", c.ROOT / "03_match.py")
match_stage = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(match_stage)

OUT = c.ROOT / "outputs" / f"{c.ASOF}_{c.VARSET_ID}" / "stage3"
STAGE1 = c.ROOT / "outputs" / f"{c.ASOF}_{c.VARSET_ID}" / "stage1"
needs_outputs = pytest.mark.skipif(not (OUT / "peers.parquet").exists(), reason="run 03_match.py first")
Q = "2026Q3"
SYNCHRONY = 27314
CATALOG = c.load_gate_catalog()
MAPPING = c.load_map()
M0_LINES = list(dict.fromkeys(c.load_map(c.M0_FILE)["line_id"]))
ASSET = {"a_res_closed": "Residential", "a_res_heloc": "Residential", "a_res_unsplit": "Residential",
         "a_con_card": "Consumer", "a_con_auto": "Consumer", "a_con_unsplit": "Consumer",
         "a_cre_nonown": "Commercial real estate", "a_cre_multi": "Commercial real estate", "a_bus_ci": "Business", "a_sec_other": "Securities",
         "a_liq": "Liquidity", "a_other": "Other"}
FUNDING = ["f_nib", "f_ib_nonmat", "f_equity", "f_other"]
REVENUE = ["r_nii", "r_svc", "r_fid", "r_mtg", "r_trade", "r_other"]
INDICATORS = ["i_serviced", "i_fid_assets", "i_card_lines"]
ARMS = {
    "M0": dict(method="m0", band="fixed", gates=None, floor=False),
    "M1": dict(method="m1", band="fixed", gates=None, floor=False),
    "M2": dict(method="m2", band="fixed", gates=None, floor=False),
    "M2w": dict(method="m2w", band="fixed", gates=None, floor=False),
    "M3": dict(method="combined", band="fixed", gates=None, floor=False),
    "M4": dict(method="combined", band="ladder", gates={}, floor=True),
}
FUND0 = {"f_nib": 0.25, "f_ib_nonmat": 0.50, "f_equity": 0.10, "f_other": 0.15}
REV0 = {"r_nii": 0.80, "r_svc": 0.10, "r_other": 0.10}


def bank(a, assets=1000.0, f=None, r=REV0, m0=None, ind=None, form="041", merger=0.0, new=0.0):
    return dict(a=a, assets=assets, f=f or FUND0, r=r, m0=m0 or {}, ind=ind or {}, form=form, merger=merger, new=new)


def make_quarter(banks: dict, params=c.PARAMS) -> c.MatchQuarter:
    """Hand-built banks -> the matcher's inputs. Shares not given are reported zeros; None is a
    line that cannot be built (blank). r=None is a bank without a revenue mix."""
    rows = []
    for cert, b in banks.items():
        for ln, fam in ASSET.items():
            v = b["a"].get(ln, 0.0)
            rows.append((cert, ln, "asset", fam, np.nan if v is None else v, "rolled_up" if v is None else "reported"))
        for ln in FUNDING:
            rows.append((cert, ln, "funding", "", b["f"].get(ln, 0.0), "reported"))
        for ln in REVENUE:
            v = np.nan if b["r"] is None else b["r"].get(ln, 0.0)
            st = "short_history" if b["r"] is None else ("rolled_up" if v is None else "reported")
            rows.append((cert, ln, "revenue", "", np.nan if v is None else v, st))
        for ln in INDICATORS:
            rows.append((cert, ln, "indicator", "", b["ind"].get(ln, 0.0), "reported"))
    p = pd.DataFrame(rows, columns=["cert", "line_id", "block", "family", "value", "status"]).assign(quarter=Q)
    p["value"] = p["value"].astype(float)
    p["amount"] = p["value"] * 1000
    main, fam = c.main_lines(p, params)
    bq = pd.DataFrame([{"cert": k, "assets": b["assets"], "form": b["form"]} for k, b in banks.items()])
    m0 = pd.DataFrame([{"cert": k, "line_id": ln, "value": b["m0"].get(ln, 0.0)} for k, b in banks.items() for ln in M0_LINES])
    tr = pd.DataFrame([{"cert": k, "recent_merger": b["merger"], "new_bank": b["new"]} for k, b in banks.items()])
    return c.match_inputs(p, main, fam, bq, m0, tr, Q, CATALOG, params, MAPPING)


def run(Qd, arms=ARMS, params=c.PARAMS):
    peers, targets, P, rule3 = c.match_chunk(Qd, np.arange(len(Qd.certs)), arms, CATALOG, params)
    return peers, targets, P, rule3


def pos(Qd, cert):
    return int(np.flatnonzero(Qd.certs == cert)[0])


# ----------------------------------------------------------------- five banks, computed by hand
FIVE = {
    1: bank({"a_res_closed": 0.5, "a_con_card": 0.2, "a_sec_other": 0.2, "a_other": 0.1},
            m0={"m0_res": 0.5, "m0_card": 0.2}),
    2: bank({"a_res_closed": 0.3, "a_con_card": 0.4, "a_sec_other": 0.2, "a_other": 0.1},
            f={"f_nib": 0.15, "f_ib_nonmat": 0.60, "f_equity": 0.10, "f_other": 0.15},
            r={"r_nii": 0.70, "r_svc": 0.05, "r_fid": 0.15, "r_other": 0.10}, m0={"m0_res": 0.3, "m0_card": 0.4}),
    3: bank({"a_con_card": 0.8, "a_sec_other": 0.1, "a_other": 0.1}, m0={"m0_card": 0.8}),
    4: bank({"a_res_closed": 0.6, "a_sec_other": 0.3, "a_other": 0.1}, m0={"m0_res": 0.6}),
    5: bank({"a_res_closed": 0.25, "a_con_card": 0.25, "a_sec_other": 0.25, "a_other": 0.25},
            m0={"m0_res": 0.25, "m0_card": 0.25, "m0_ci": 0.10}),
}


def test_five_bank_fixture_matches_hand_computed_overlaps_and_distances():
    Qd = make_quarter(FIVE)
    P = c.pair_scores(Qd, np.arange(5))
    i, j, k, l, m = (pos(Qd, x) for x in [1, 2, 3, 4, 5])
    # asset overlap: sum of the smaller share, line by line
    assert P["o_asset"][i, j] == pytest.approx(0.3 + 0.2 + 0.2 + 0.1)
    assert P["o_asset"][i, k] == pytest.approx(0.0 + 0.2 + 0.1 + 0.1)
    assert P["o_asset"][i, l] == pytest.approx(0.5 + 0.0 + 0.2 + 0.1)
    assert P["o_asset"][i, m] == pytest.approx(0.25 + 0.2 + 0.2 + 0.1)
    # squared distance (M1) and squared distance weighted by the average share (M2w)
    assert P["d_m1"][i, j] == pytest.approx(0.2 ** 2 + 0.2 ** 2)
    assert P["d_m1"][i, k] == pytest.approx(0.5 ** 2 + 0.6 ** 2 + 0.1 ** 2)
    assert P["d_m2w"][i, j] == pytest.approx(0.4 * 0.2 ** 2 + 0.3 * 0.2 ** 2)
    assert P["d_m2w"][i, k] == pytest.approx(0.25 * 0.5 ** 2 + 0.5 * 0.6 ** 2 + 0.15 * 0.1 ** 2)
    # funding and revenue overlap, and the combined score 0.5 / 0.3 / 0.2
    assert P["o_fund"][i, j] == pytest.approx(0.15 + 0.50 + 0.10 + 0.15)
    assert P["o_rev"][i, j] == pytest.approx(0.70 + 0.05 + 0.0 + 0.10)
    assert P["s"][i, j] == pytest.approx(0.5 * 0.8 + 0.3 * 0.9 + 0.2 * 0.85)
    assert P["s"][i, l] == pytest.approx(0.5 * 0.8 + 0.3 * 1.0 + 0.2 * 1.0)
    # M0: unscaled squared distance on the 13 loan lines
    assert P["d_m0"][i, j] == pytest.approx(0.2 ** 2 + 0.2 ** 2)
    assert P["d_m0"][i, m] == pytest.approx(0.25 ** 2 + 0.05 ** 2 + 0.10 ** 2)
    assert P["ratio"][i, j] == pytest.approx(1.0)


def test_overlap_is_symmetric_between_zero_and_one_and_one_with_itself():
    rng = np.random.default_rng(c.SEED)
    lines = ["a_res_closed", "a_res_heloc", "a_con_card", "a_con_auto", "a_cre_nonown", "a_bus_ci", "a_sec_other",
             "a_liq", "a_other"]
    banks = {}
    for k in range(1, 31):
        a = dict(zip(lines, rng.dirichlet(np.ones(len(lines)))))
        if k % 7 == 0:                                   # some banks without line detail in Consumer
            a = {**a, "a_con_unsplit": a["a_con_card"] + a["a_con_auto"], "a_con_card": None, "a_con_auto": None}
        r = dict(zip(REVENUE, rng.dirichlet(np.ones(len(REVENUE)))))
        if k % 5 == 0:                                   # some banks without trading detail (051)
            r = {**r, "r_other": r["r_other"] + r["r_trade"], "r_trade": None}
        banks[k] = bank(a, assets=float(rng.uniform(500, 1500)), r=r)
    Qd = make_quarter(banks)
    P = c.pair_scores(Qd, np.arange(len(Qd.certs)))
    for k in ["o_asset", "o_fund", "o_rev", "s"]:
        M = P[k]
        assert np.allclose(M, M.T), k
        assert (M >= -1e-12).all() and (M <= 1 + 1e-12).all(), k
        assert np.allclose(np.diag(M), 1.0), k
    for k in ["d_m1", "d_m2w", "d_m0"]:
        assert np.allclose(P[k], P[k].T) and np.allclose(np.diag(P[k]), 0.0)


# ----------------------------------------------------------------- the granularity rule
def test_family_without_line_detail_is_compared_at_family_level():
    banks = {1: bank({"a_con_card": 0.6, "a_con_auto": 0.1, "a_liq": 0.3}),
             2: bank({"a_con_card": None, "a_con_auto": None, "a_con_unsplit": 0.5, "a_liq": 0.5}),
             3: bank({"a_con_card": 0.1, "a_con_auto": 0.6, "a_liq": 0.3})}
    Qd = make_quarter(banks)
    P = c.pair_scores(Qd, np.arange(3))
    a, b, d = pos(Qd, 1), pos(Qd, 2), pos(Qd, 3)
    assert P["o_asset"][a, b] == pytest.approx(0.5 + 0.3)            # Consumer as one: min(0.7, 0.5)
    assert P["o_asset"][a, d] == pytest.approx(0.1 + 0.1 + 0.3)      # both split: line by line
    assert P["d_m1"][a, b] == pytest.approx(0.2 ** 2 + 0.2 ** 2)
    lvl, lab = P["lvl"]["asset"]
    assert lab[lvl[a, b]] == "Consumer: family level" and lab[lvl[a, d]] == ""


def test_family_whose_line_rolls_up_outside_it_is_compared_at_family_level_with_that_line():
    # a_cre_nonown rolls up to a_other: the whole CRE family and a_other become one cell for the pair
    banks = {1: bank({"a_cre_nonown": 0.30, "a_cre_multi": 0.10, "a_res_closed": 0.40, "a_other": 0.20}),
             2: bank({"a_cre_nonown": None, "a_cre_multi": 0.30, "a_res_closed": 0.40, "a_other": 0.30}),
             3: bank({"a_cre_nonown": 0.10, "a_cre_multi": 0.30, "a_res_closed": 0.40, "a_other": 0.20})}
    Qd = make_quarter(banks)
    P = c.pair_scores(Qd, np.arange(3))
    a, b, d = pos(Qd, 1), pos(Qd, 2), pos(Qd, 3)
    assert P["o_asset"][a, b] == pytest.approx(0.60 + 0.40)          # CRE + Other as one: min(0.6, 0.6)
    assert P["o_asset"][a, d] == pytest.approx(0.10 + 0.10 + 0.40 + 0.20)
    lvl, lab = P["lvl"]["asset"]
    assert lab[lvl[a, b]] == "Commercial real estate: family level, with a_other" and lab[lvl[a, d]] == ""
    peers, *_ = run(Qd, {"M2": ARMS["M2"]})
    w = peers[(peers["cert"] == 1) & (peers["peer"] == 2)]["why"].iloc[0]
    assert w.startswith("Commercial real estate + Other 60%")         # not credited to CRE alone


def test_a_block_that_was_not_compared_is_not_reported_as_line_by_line():
    banks = {1: bank({"a_liq": 1.0}), 2: bank({"a_liq": 1.0}, r=None)}
    peers, *_ = run(make_quarter(banks), {"M0": ARMS["M0"]})
    lv = peers.set_index(["cert", "peer"])["compare_level"]
    assert lv[(1, 2)] == "revenue not compared" and lv[(2, 1)] == "revenue not compared"


def test_an_arm_cannot_override_a_parameter_that_would_be_ignored():
    Qd = make_quarter(FIVE)
    for key in ["GATE_RATIO", "W_ASSET", "INDICATOR_TRIGGER_Z", "MAIN_COVERAGE"]:
        with pytest.raises(ValueError, match=key):
            run(Qd, {"X": dict(ARMS["M4"], params={key: 0.33})})
    run(Qd, {"X": dict(ARMS["M4"], params={"SIM_FLOOR": 0.5, "MATCH_MISS_ALLOWED": 1})})


def test_trading_revenue_is_merged_with_other_income_when_one_bank_lacks_it():
    banks = {1: bank({"a_liq": 1.0}, r={"r_nii": 0.6, "r_trade": 0.3, "r_other": 0.1}, form="041"),
             2: bank({"a_liq": 1.0}, r={"r_nii": 0.6, "r_trade": None, "r_other": 0.4}, form="051"),
             3: bank({"a_liq": 1.0}, r={"r_nii": 0.6, "r_trade": 0.0, "r_other": 0.4}, form="041")}
    Qd = make_quarter(banks)
    P = c.pair_scores(Qd, np.arange(3))
    a, b, d = pos(Qd, 1), pos(Qd, 2), pos(Qd, 3)
    assert P["o_rev"][a, b] == pytest.approx(0.6 + 0.4)              # trading and other income compared as one
    assert P["o_rev"][a, d] == pytest.approx(0.6 + 0.0 + 0.1)        # both report trading: line by line
    lvl, lab = P["lvl"]["revenue"]
    assert lab[lvl[a, b]] == "r_trade with r_other"


# ----------------------------------------------------------------- selection (Rules 5 and 6)
def crowd(n=25, assets=1000.0, spread=0.02, seed=0, **kw):
    """n diversified banks of about the same size and mix."""
    rng = np.random.default_rng(c.SEED + seed)
    out = {}
    for k in range(1, n + 1):
        x = np.array([0.30, 0.25, 0.20, 0.15, 0.10]) + rng.uniform(-spread, spread, 5)
        x = x / x.sum()
        out[k] = bank(dict(zip(["a_res_closed", "a_cre_nonown", "a_bus_ci", "a_sec_other", "a_other"], x)),
                      assets=assets * float(rng.uniform(0.8, 1.2)), **kw)
    return out


def test_m0_to_m3_return_20_peers_when_the_band_holds_20_banks():
    banks = crowd(25)
    banks[99] = bank({"a_res_closed": 1.0}, assets=1e6)                 # far outside every band
    peers, targets, *_ = run(make_quarter(banks))
    t = targets[targets["arm"].isin(["M0", "M1", "M2", "M2w", "M3"]) & (targets["cert"] != 99)]
    assert (t["n_peers"] == 20).all() and (t["n_in_band"] == 24).all()
    assert (targets.loc[targets["cert"] == 99, "n_peers"] == 0).all()   # band holds nobody: none returned
    assert not (peers["peer"] == 99).any()


def test_m4_never_returns_a_peer_that_fails_the_gate_or_the_floor_and_never_pads():
    banks = crowd(15)
    banks.update({100 + k: bank({"a_con_card": 0.9, "a_other": 0.1}) for k in range(8)})   # pass nobody's gate
    banks.update({200 + k: bank({"a_res_closed": 0.15, "a_cre_nonown": 0.15, "a_bus_ci": 0.12, "a_liq": 0.58},
                                f={"f_nib": 1.0}, r={"r_nii": 0.1, "r_other": 0.9})
                  for k in range(5)})                                    # pass the gate, fail the floor
    Qd = make_quarter(banks)
    peers, targets, P, rule3 = run(Qd)
    m4 = peers[peers["arm"] == "M4"]
    assert m4["passes_rule3"].all()
    assert (m4["s_combined"] >= c.PARAMS["SIM_FLOOR"]).all()
    t = targets[(targets["arm"] == "M4") & targets["cert"].between(1, 15)]
    assert (t["n_peers"] == t["n_qualify"]).all() and (t["n_peers"] == 14).all()
    crowd_rows = peers["cert"].between(1, 15)
    assert not m4.loc[crowd_rows, "peer"].ge(100).any()
    # the fillers do get into the arms without a gate
    assert peers.loc[(peers["arm"] == "M3") & crowd_rows, "peer"].ge(100).any()


def test_specialist_climbs_the_ladder_and_diversified_bank_does_not():
    banks = {1: bank({"a_con_card": 0.8, "a_other": 0.2}, assets=1000.0)}
    banks.update({10 + k: bank({"a_con_card": 0.8, "a_other": 0.2}, assets=2500.0) for k in range(6)})   # step 2
    banks.update({20 + k: bank({"a_con_card": 0.8, "a_other": 0.2}, assets=4500.0) for k in range(6)})   # step 3
    banks[30] = bank({"a_res_closed": 0.4, "a_sec_other": 0.3, "a_other": 0.3}, assets=1000.0)
    banks.update({40 + k: bank({"a_res_closed": 0.4, "a_sec_other": 0.3, "a_other": 0.3}, assets=2500.0)
                  for k in range(12)})
    Qd = make_quarter(banks)
    peers, targets, *_ = run(Qd)
    t = targets[targets["arm"] == "M4"].set_index("cert")
    assert Qd.group[pos(Qd, 1)] == "specialist" and Qd.group[pos(Qd, 30)] == "diversified"
    assert t.loc[1, "band_step"] == 3 and t.loc[1, "n_peers"] == 12 and not t.loc[1, "low_similarity"]
    assert t.loc[30, "band_step"] == 1 and t.loc[30, "n_peers"] == 0 and t.loc[30, "low_similarity"]
    assert targets["band_step"].notna().all() and (targets.loc[targets["status"] == "matched", "band_step"] >= 1).all()
    assert (targets.loc[targets["arm"] != "M4", "band_step"] == 1).all()


def test_fee_based_bank_climbs_the_ladder():
    trust = {"r_nii": 0.2, "r_fid": 0.7, "r_other": 0.1}
    banks = {1: bank({"a_liq": 0.5, "a_sec_other": 0.5}, r=trust, assets=1000.0)}
    banks.update({10 + k: bank({"a_liq": 0.5, "a_sec_other": 0.5}, r=trust, assets=4000.0) for k in range(10)})
    Qd = make_quarter(banks)
    _, targets, *_ = run(Qd)
    t = targets[targets["arm"] == "M4"].set_index("cert")
    assert Qd.group[pos(Qd, 1)] == "fee_based" and t.loc[1, "band_step"] == 3 and t.loc[1, "n_peers"] == 10


def test_low_similarity_flag_when_fewer_than_min_peers_qualify_at_the_widest_band():
    banks = {1: bank({"a_con_card": 0.8, "a_other": 0.2})}
    banks.update({10 + k: bank({"a_con_card": 0.8, "a_other": 0.2}, assets=9e5) for k in range(3)})
    _, targets, *_ = run(make_quarter(banks))
    t = targets[(targets["arm"] == "M4") & (targets["cert"] == 1)].iloc[0]
    assert t["band_step"] == len(c.PARAMS["BAND_STEPS"]) and t["n_peers"] == 3 and t["low_similarity"]


def test_ties_are_broken_by_size_closeness_then_certificate():
    mix = {"a_res_closed": 0.4, "a_cre_nonown": 0.3, "a_other": 0.3}
    banks = {1: bank(mix, assets=1000.0), 7: bank(mix, assets=1200.0), 5: bank(mix, assets=1200.0),
             3: bank(mix, assets=1050.0), 9: bank(mix, assets=1000.0 / 1.2)}
    peers, *_ = run(make_quarter(banks))
    order = peers[(peers["arm"] == "M4") & (peers["cert"] == 1)].sort_values("rank")["peer"].tolist()
    assert order == [3, 5, 7, 9]           # 1.05x first; 1.2x and 1/1.2x are equally close, so by certificate


def test_same_inputs_give_the_same_peers_in_the_same_order():
    banks = crowd(30, spread=0.08, seed=3)
    a, ta, *_ = run(make_quarter(banks))
    b, tb, *_ = run(make_quarter(dict(reversed(list(banks.items())))))
    cols = ["arm", "cert", "rank", "peer"]
    assert a[cols].sort_values(cols).reset_index(drop=True).equals(b[cols].sort_values(cols).reset_index(drop=True))
    pd.testing.assert_frame_equal(a.reset_index(drop=True), run(make_quarter(banks))[0].reset_index(drop=True))


def test_bank_without_a_revenue_mix_is_left_out_of_m3_and_m4_only():
    banks = crowd(12)
    banks[50] = bank({"a_res_closed": 0.30, "a_cre_nonown": 0.25, "a_bus_ci": 0.20, "a_sec_other": 0.15,
                      "a_other": 0.10}, r=None)
    peers, targets, *_ = run(make_quarter(banks))
    t = targets[targets["cert"] == 50].set_index("arm")
    assert (t.loc[["M3", "M4"], "status"] == "no_revenue_mix").all()
    assert (t.loc[["M0", "M1", "M2", "M2w"], "status"] == "matched").all()
    assert not peers.loc[peers["arm"].isin(["M3", "M4"]), "peer"].eq(50).any()
    assert peers.loc[peers["arm"] == "M2", "peer"].eq(50).any()


# ----------------------------------------------------------------- gate states (gate catalog)
def test_default_states_reproduce_the_rule_3_gate_matrix():
    rng = np.random.default_rng(c.SEED)
    lines = ["a_res_closed", "a_con_card", "a_cre_nonown", "a_bus_ci", "a_sec_other", "a_liq", "a_other"]
    banks = {k: bank(dict(zip(lines, rng.dirichlet(np.full(len(lines), 0.5)))),
                     r=dict(zip(["r_nii", "r_fid", "r_mtg", "r_other"], rng.dirichlet(np.full(4, 0.7)))))
             for k in range(1, 41)}
    Qd = make_quarter(banks)
    ok, _ = c.gate_pass(Qd, np.arange(len(Qd.certs)), c.gate_states(CATALOG), CATALOG)
    p = pd.concat([pd.DataFrame({"cert": k, "quarter": Q, "line_id": ln, "block": "asset", "family": f,
                                 "value": b["a"].get(ln, 0.0), "status": "reported"}, index=[0])
                   for k, b in banks.items() for ln, f in ASSET.items()]
                  + [pd.DataFrame({"cert": k, "quarter": Q, "line_id": ln, "block": "revenue", "family": "",
                                   "value": b["r"].get(ln, 0.0), "status": "reported"}, index=[0])
                     for k, b in banks.items() for ln in REVENUE], ignore_index=True)
    p["amount"] = p["value"] * 1000
    main, fam = c.main_lines(p)
    gm = c.gate_matrix(c.gate_requirements(main, fam), c.gate_features(p, fam, Q), Q).reindex(
        index=Qd.certs, columns=Qd.certs).to_numpy()
    off = ~np.eye(len(Qd.certs), dtype=bool)
    assert (ok[off] == gm[off]).all()
    assert (Qd.group != "diversified").any() and (Qd.group == "fee_based").any()


def gated(Qd, states=None, params=c.PARAMS, line_states=None):
    ok, notes = c.gate_pass(Qd, np.arange(len(Qd.certs)), c.gate_states(CATALOG, states), CATALOG, params, line_states)
    return pd.DataFrame(ok, index=Qd.certs, columns=Qd.certs), notes


THREE_FAMILY = {
    1: bank({"a_res_closed": 0.30, "a_cre_nonown": 0.25, "a_bus_ci": 0.20, "a_other": 0.25}),
    2: bank({"a_res_closed": 0.30, "a_cre_nonown": 0.25, "a_bus_ci": 0.02, "a_other": 0.43}),   # misses Business
    3: bank({"a_res_closed": 0.30, "a_cre_nonown": 0.02, "a_bus_ci": 0.02, "a_other": 0.66}),   # misses two
    4: bank({"a_con_card": 0.70, "a_res_closed": 0.15, "a_other": 0.15}),                       # card specialist
    5: bank({"a_con_card": 0.30, "a_con_auto": 0.45, "a_cre_nonown": 0.12, "a_other": 0.13}),   # Consumer, auto dominant
}


def test_allow_drops_a_business_gate_and_exclude_rejects_banks_with_that_main_line():
    Qd = make_quarter(THREE_FAMILY)
    ok, _ = gated(Qd)
    assert ok.loc[1, 2] == False and ok.loc[1, 3] == False                     # noqa: E712
    ok, _ = gated(Qd, {"main_family": "allow"})
    assert ok.loc[1].all()
    ok, _ = gated(Qd, {"main_family": "allow"}, line_states={"Commercial real estate": "exclude"})
    assert ok.loc[1, 3] and ok.loc[1, 4] and not ok.loc[1, 2]                   # 2 holds CRE as a main family
    ok, _ = gated(Qd, {"dominant_line": "exclude", "main_family": "allow"})
    assert not ok.loc[4, 4] and ok.loc[4, 5]                                    # 5 is Consumer but card is not dominant


def test_at_least_n_lets_a_candidate_miss_one_main_family_but_not_the_dominant_line():
    Qd = make_quarter(THREE_FAMILY)
    ok, _ = gated(Qd, params={**c.PARAMS, "MATCH_MISS_ALLOWED": 1})
    assert ok.loc[1, 2] and not ok.loc[1, 3]
    assert not ok.loc[4, 5]                                    # card specialist: dominant line still required
    assert ok.loc[4].sum() == 0 or not ok.loc[4, 5]
    ok, _ = gated(Qd, params={**c.PARAMS, "MATCH_MISS_ALLOWED": 5})
    assert ok.loc[1, 3] and not ok.loc[1, 5]                  # at least one main family is always required


def test_indicator_gate_applies_above_the_trigger_and_leaves_out_a_missing_target():
    banks = {1: bank({"a_liq": 1.0}, ind={"i_serviced": 3.0}),
             2: bank({"a_liq": 1.0}, ind={"i_serviced": 1.5}),     # exactly half: passes
             3: bank({"a_liq": 1.0}, ind={"i_serviced": 1.4}),
             4: bank({"a_liq": 1.0}, ind={"i_serviced": 0.0}),
             5: bank({"a_liq": 1.0}, ind={"i_serviced": np.nan})}
    Qd = make_quarter(banks)
    Qd.trig["i_serviced"] = 1.0
    ok, notes = gated(Qd, {"ind_serviced": "require", "main_family": "allow"})
    assert ok.loc[1, 2] and not ok.loc[1, 3] and not ok.loc[1, 5]
    assert ok.loc[2, 3] and not ok.loc[2, 4] and ok.loc[4].all() and ok.loc[5].all()
    i5 = pos(Qd, 5)
    assert notes["missing"][i5] == ["ind_serviced"] and notes["applied"][pos(Qd, 1)] == ["ind_serviced"]
    ok, _ = gated(Qd, {"ind_serviced": "exclude", "main_family": "allow"})
    assert list(ok.columns[ok.loc[4]]) == [4]                                  # at or above trigger, or blank, fail


def test_indicator_variants_pass_at_the_trigger_and_climb_the_ladder():
    mix = {"a_res_closed": 0.4, "a_cre_nonown": 0.3, "a_other": 0.3}             # diversified: no ladder of its own
    banks = {1: bank(mix, ind={"i_card_lines": 4.0}, assets=1000.0),
             2: bank(mix, ind={"i_card_lines": 1.2}, assets=1000.0),     # above trigger, under half
             3: bank(mix, ind={"i_card_lines": 0.5}, assets=1000.0)}
    banks.update({10 + k: bank(mix, ind={"i_card_lines": 3.0}, assets=4000.0) for k in range(10)})
    Qd = make_quarter(banks)
    Qd.trig["i_card_lines"] = 1.0
    ok, _ = gated(Qd, {"ind_card_lines": "require"})
    assert not ok.loc[1, 2]
    ok, _ = gated(Qd, {"ind_card_lines": "require"}, params={**c.PARAMS, "INDICATOR_PASS_AT_TRIGGER": True})
    assert ok.loc[1, 2] and not ok.loc[1, 3]
    arms = {"M5": dict(method="combined", band="ladder", gates={"ind_card_lines": "require"}, floor=True),
            "M5L": dict(method="combined", band="ladder", gates={"ind_card_lines": "require"}, floor=True,
                        params={"INDICATOR_LADDER": True})}
    _, t, *_ = run(Qd, arms)
    t = t.set_index(["arm", "cert"])
    assert Qd.group[pos(Qd, 1)] == "diversified"
    assert t.loc[("M5", 1), "band_step"] == 1 and t.loc[("M5", 1), "n_peers"] == 0
    assert t.loc[("M5L", 1), "band_step"] == 3 and t.loc[("M5L", 1), "n_peers"] == 10
    assert t.loc[("M5L", 3), "band_step"] == 1                     # the gate does not apply to bank 3


def test_indicator_trigger_follows_the_distribution():
    v = np.r_[np.zeros(50), 10 ** np.linspace(-2, 0, 41)]
    lv = np.log10(v[v > 0])
    mad = 1.4826 * np.median(np.abs(lv - np.median(lv)))
    assert c.indicator_trigger(v, 2.0) == pytest.approx(10 ** (np.median(lv) + 2 * mad))
    assert np.isnan(c.indicator_trigger(np.r_[np.zeros(50), [1.0] * 5], 2.0))


def test_trait_and_same_form_gates():
    banks = {1: bank({"a_liq": 1.0}, merger=1.0, form="041"), 2: bank({"a_liq": 1.0}, merger=0.0, form="051"),
             3: bank({"a_liq": 1.0}, merger=np.nan, new=1.0, form="041")}
    Qd = make_quarter(banks)
    ok, _ = gated(Qd, {"recent_merger": "exclude", "main_family": "allow"})
    assert list(ok.columns[ok.loc[1]]) == [2]                                  # blank never passes
    ok, _ = gated(Qd, {"recent_merger": "require", "main_family": "allow"})
    assert list(ok.columns[ok.loc[2]]) == [1]
    ok, _ = gated(Qd, {"same_form": "require", "main_family": "allow"})
    assert list(ok.columns[ok.loc[1]]) == [1, 3]
    ok, _ = gated(Qd, {"same_form": "exclude", "main_family": "allow"})
    assert list(ok.columns[ok.loc[1]]) == [2]


def test_gate_catalog_defaults_are_m4_and_bad_states_are_refused():
    s = c.gate_states(CATALOG)
    assert {k: s[k] for k in ["main_family", "dominant_line", "fee_line"]} == dict.fromkeys(
        ["main_family", "dominant_line", "fee_line"], "require")
    assert all(v == "allow" for k, v in s.items() if k not in ["main_family", "dominant_line", "fee_line"])
    with pytest.raises(ValueError):
        c.gate_states(CATALOG, {"main_family": "exclusive"})
    with pytest.raises(KeyError):
        c.gate_states(CATALOG, {"no_such_gate": "require"})


def test_why_this_peer_names_the_lines_that_contribute_most():
    peers, *_ = run(make_quarter(FIVE))
    w = peers[(peers["arm"] == "M2") & (peers["cert"] == 1) & (peers["peer"] == 4)]["why"].iloc[0]
    L = c.line_labels(MAPPING)
    assert w == f"{L['a_res_closed']} 50%; {L['a_sec_other']} 20%; {L['a_other']} 10%"


# ----------------------------------------------------------------- recent-merger trait
def test_bridge_bank_size_is_traced_back_and_unknown_stays_blank():
    t = pd.Timestamp
    merg = pd.DataFrame([  # failed banks 1 and 11 -> DINB 2 -> bridge 3 -> buyer 4
        dict(code="211", closed=1, acquirer=2, last_assets=500.0, effective=t("2023-03-10")),
        dict(code="211", closed=11, acquirer=2, last_assets=100.0, effective=t("2023-03-11")),
        dict(code="221", closed=2, acquirer=3, last_assets=np.nan, effective=t("2023-03-13")),
        dict(code="216", closed=3, acquirer=4, last_assets=np.nan, effective=t("2023-03-27")),
        dict(code="223", closed=5, acquirer=6, last_assets=np.nan, effective=t("2025-06-01")),   # no chain
        dict(code="221", closed=7, acquirer=8, last_assets=50.0, effective=t("2024-01-01")),     # 8 files
        dict(code="223", closed=8, acquirer=9, last_assets=np.nan, effective=t("2024-01-15")),
        dict(code="223", closed=12, acquirer=13, last_assets=900.0, effective=t("2019-01-01")),  # long ago
        dict(code="223", closed=13, acquirer=14, last_assets=np.nan, effective=t("2024-01-01"))])
    out = match_stage.resolve_assets(merg, merg, filers={4, 6, 8, 9, 14})
    assert out.tolist()[:4] == [500.0, 100.0, 600.0, 600.0]   # every bank into the bridge is counted
    assert np.isnan(out.iloc[4])           # a blank with nothing behind it stays blank
    assert np.isnan(out.iloc[6])           # a bank that files is never sized from a bank it absorbed
    assert np.isnan(out.iloc[8])           # nor from one absorbed years before
    assert "216" in match_stage.ABSORB_CODES and "216" in match_stage.FAILED_CODES


def test_merger_flag_is_blank_when_the_size_or_the_denominator_is_unknown():
    nan = np.nan
    # columns: absorbed, size unknown, known absorbed assets, assets a year ago, assets now
    cases = [(0, 0, nan, 100.0, 100.0, 0.0),        # no absorption
             (1, 0, 20.0, 100.0, 120.0, 1.0),       # 20% of the year-ago assets: material
             (1, 0, 5.0, 100.0, 105.0, 0.0),        # 5%: not material
             (1, 0, 200.0, nan, nan, nan),          # denominator missing: unknown, not material
             (1, 0, 200.0, nan, 150.0, 1.0),        # fallback denominator <= 0: absorbed >= today's assets
             (2, 1, 30.0, 100.0, 130.0, 1.0),       # known part already material
             (2, 1, 5.0, 100.0, 105.0, nan)]        # known part not material, one size unknown
    a = np.array(cases, dtype=float)
    _, share, flag = match_stage.merger_flag(a[:, 0], a[:, 1], a[:, 2], a[:, 3], a[:, 4])
    np.testing.assert_array_equal(flag, a[:, 5])
    assert np.isnan(share[3]) and np.isnan(share[6]) and share[0] == 0.0


def test_sister_charters_count_as_held_together_from_when_the_newer_one_first_appears():
    def st(rows):
        return pd.DataFrame(rows, columns=["cert", "hc"]).assign(established=pd.NaT)
    stru_q = {"2025Q1": st([(1, 100), (3, 200), (4, 300), (5, 100)]),       # 2 not chartered yet
              "2025Q2": st([(1, 100), (3, 200), (4, 300), (5, 100)]),
              "2025Q3": st([(1, 100), (2, 100), (3, 200), (4, 300), (5, 100)]),
              "2025Q4": st([(1, 100), (2, 100), (3, 200), (4, 300), (5, 100)]),
              "2026Q1": st([(1, 100), (2, 100), (3, 100), (4, np.nan), (5, 100)])}
    ev = pd.DataFrame([dict(closed=2, acquirer=1),     # de novo sister bank: held since it appeared
                       dict(closed=3, acquirer=1),     # bought by the group within the year
                       dict(closed=4, acquirer=1),     # no holding company
                       dict(closed=5, acquirer=1)]     # held together all along
                      ).assign(q_before="2026Q1", q_held="2025Q1")
    assert match_stage.held_together(ev, stru_q).tolist() == [True, False, False, True]


# ----------------------------------------------------------------- on the data
@pytest.fixture(scope="module")
def peers():
    return pd.read_parquet(OUT / "peers.parquet")


@pytest.fixture(scope="module")
def targets():
    return pd.read_parquet(OUT / "targets.parquet")


@needs_outputs
def test_every_bank_has_a_row_in_every_arm_and_quarter(targets):
    bq = pd.read_parquet(STAGE1 / "bank_quarter.parquet")
    n = targets.groupby(["arm", "quarter"]).size()
    per_q = bq.groupby("quarter").size()
    for (arm, q), k in n.items():
        assert k == per_q[q], (arm, q)
    assert not targets.duplicated(["arm", "quarter", "cert"]).any()


@needs_outputs
def test_gated_arms_hold_the_gate_and_the_floor_and_never_pad(peers, targets):
    g = peers[peers["arm"].isin(["M4", "M5", "M4xm"])]
    assert g["passes_rule3"].all() and (g["s_combined"] >= c.PARAMS["SIM_FLOOR"] - 1e-12).all()
    t = targets[targets["status"] == "matched"]
    assert (t["n_peers"] == np.minimum(t["n_qualify"], c.PARAMS["MAX_PEERS"])).all()
    assert (peers.groupby(["arm", "quarter", "cert"]).size() <= c.PARAMS["MAX_PEERS"]).all()


@needs_outputs
def test_fixed_band_arms_always_fill_from_the_band(targets):
    t = targets[targets["arm"].isin(["M0", "M1", "M2", "M2w"]) & (targets["status"] == "matched")]
    assert (t["n_qualify"] == t["n_in_band"]).all()
    assert (t["n_peers"] == np.minimum(t["n_in_band"], 20)).all()
    assert (targets.loc[targets["arm"].isin(["M0", "M1", "M2", "M2w", "M3"]), "band_step"] <= 1).all()


@needs_outputs
def test_band_step_is_recorded_and_diversified_banks_stay_in_the_first_band(targets):
    t = targets[targets["status"] == "matched"]
    assert t["band_step"].between(1, len(c.PARAMS["BAND_STEPS"])).all()
    climbed = t[(t["group"] == "diversified") & (t["band_step"] > 1)]
    # Only the indicator-ladder variants let a diversified bank climb, and only when an indicator gate applied.
    assert climbed["arm"].isin(["M5L", "M5Lt"]).all()
    assert climbed["gates_applied"].str.contains("ind_").all()


@needs_outputs
def test_banks_without_a_revenue_mix_are_only_in_the_asset_arms(targets):
    s2 = pd.read_parquet(c.out_dir("stage2") / "main_lines.parquet")
    none = set(s2.loc[(s2["quarter"] == Q) & ~s2["has_revenue_mix"].astype(bool), "cert"])
    t = targets[(targets["quarter"] == Q) & targets["cert"].isin(none)]
    assert len(none) > 0
    assert (t.loc[t["arm"].isin(["M3", "M4", "M5"]), "status"] == "no_revenue_mix").all()
    assert (t.loc[t["arm"].isin(["M0", "M1", "M2", "M2w"]), "status"] == "matched").all()


@needs_outputs
def test_synchrony_m4_peers_hold_far_more_cards_than_m0_peers(peers):
    prof = pd.read_parquet(STAGE1 / "profiles.parquet", filters=[("quarter", "==", Q), ("line_id", "==", "a_con_card")])
    card = prof.set_index("cert")["value"]
    s = peers[(peers["cert"] == SYNCHRONY) & (peers["quarter"] == Q)]
    m0 = card.reindex(s.loc[s["arm"] == "M0", "peer"]).median()
    m4 = card.reindex(s.loc[s["arm"] == "M4", "peer"]).median()
    assert m4 > m0 and m4 > 0.4


@needs_outputs
def test_m5_peers_hold_the_indicator_gates(peers, targets):
    trig = pd.read_csv(OUT / "indicator_triggers.csv")
    t = targets[(targets["arm"] == "M5") & (targets["gates_applied"] != "")]
    assert len(t) > 0
    prof = pd.read_parquet(STAGE1 / "profiles.parquet", filters=[("block", "==", "indicator")])
    iv = prof.pivot_table(index=["quarter", "cert"], columns="line_id", values="value")
    p = peers[peers["arm"] == "M5"].merge(t[["quarter", "cert", "gates_applied"]], on=["quarter", "cert"])
    for gate, line in [("ind_serviced", "i_serviced"), ("ind_fid_assets", "i_fid_assets"), ("ind_card_lines", "i_card_lines")]:
        x = p[p["gates_applied"].str.contains(gate)]
        tv = iv[line].reindex(pd.MultiIndex.from_frame(x[["quarter", "cert"]])).to_numpy()
        cv = iv[line].reindex(pd.MultiIndex.from_frame(x[["quarter", "peer"]])).to_numpy()
        assert (cv >= c.PARAMS["INDICATOR_PASS_RATIO"] * tv - 1e-12).all(), gate
        lvl = trig[trig["indicator"] == line].set_index("quarter")["trigger"].reindex(x["quarter"]).to_numpy()
        assert (tv >= lvl).all(), gate


@needs_outputs
def test_rerun_of_one_quarter_reproduces_the_stored_peers(peers):
    import runpy
    mod = runpy.run_path(str(c.ROOT / "03_match.py"), run_name="not_main")
    prof = pd.read_parquet(STAGE1 / "profiles.parquet", filters=[("quarter", "==", Q)])
    bq = pd.read_parquet(STAGE1 / "bank_quarter.parquet")
    main, fam = c.main_lines(prof)
    tr = pd.read_parquet(OUT / "traits.parquet")
    m0 = mod["m0_profiles"]([Q])
    Qd = c.match_inputs(prof, main, fam, bq[bq["quarter"] == Q], m0, tr[tr["quarter"] == Q], Q, CATALOG)
    rows = np.arange(0, 200)
    got, *_ = c.match_chunk(Qd, rows, {"M4": mod["ARMS"]["M4"], "M0": mod["ARMS"]["M0"]}, CATALOG)
    want = peers[(peers["quarter"] == Q) & peers["arm"].isin(["M4", "M0"]) & peers["cert"].isin(Qd.certs[rows])]
    cols = ["arm", "cert", "rank", "peer"]
    key = lambda d: d[cols].sort_values(cols).reset_index(drop=True)
    pd.testing.assert_frame_equal(key(got).astype({"cert": "int64", "peer": "int64"}),
                                  key(want).astype({"cert": "int64", "peer": "int64"}))


@needs_outputs
def test_recent_merger_catches_acquisitions_closed_through_the_holding_company_and_bridge_banks():
    tr = pd.read_parquet(OUT / "traits.parquet").set_index(["cert", "quarter"])
    assert tr.loc[(11063, "2023Q3"), "recent_merger"] == 1 and tr.loc[(11063, "2023Q3"), "failed_bank"]  # SVB bridge
    assert tr.loc[(16450, "2025Q3"), "recent_merger"] == 1      # Busey: CrossFirst, holding company first
    assert tr.loc[(32541, "2023Q3"), "recent_merger"] == 1      # Flagstar: NYCB (coded 224)
    unknown = (tr["n_size_unknown"] > 0) & tr["absorbed_share"].isna()
    assert unknown.any() and tr.loc[unknown, "recent_merger"].isna().all()   # never read as immaterial
