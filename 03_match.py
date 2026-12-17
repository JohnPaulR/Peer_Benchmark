"""Stage 3. Matching arms.

Implements Rules 4 to 6 of the build instructions (overlap, combined score, size ladder,
selection) and runs every arm for every bank and every profile quarter. The gates come from
config/gate_catalog.csv; each arm is a set of gate states, and arm M4 is the catalog defaults.
Reports the score distribution for random and matched pairs, so SIM_FLOOR can be set from data.
Writes to outputs/<asof>_<varset>/stage3/. Stops there: the eleven measures are Stage 4.

Run as-is: python 03_match.py   (after 02_main_lines.py)
"""

import zipfile

import numpy as np
import pandas as pd

import common as c

# --------------------------------------------------------------------------- config
PARAMS = c.PARAMS                        # starting values; not tuned
CHUNK = 400                              # targets scored at a time (memory, not results)
SYNCHRONY = 27314
REVIEW_QUARTER = c.ASOF
INDICATOR_GATES = {"ind_serviced": "require", "ind_fid_assets": "require", "ind_card_lines": "require"}

# The arms. M0 to M4 and M2w are the build instructions' arms; M5 adds the indicator gates (JP,
# 16 Dec 2026). The variants are for Stage 4 and the gate report, not arms to choose from:
# M4n1 lets a candidate miss one main family, M4xm excludes recent acquirers, M4nf drops the floor
# to show which matched pairs the floor removes, M5L lets a bank an indicator gate applies to climb
# the size ladder, and M5Lt also passes a candidate at or above the trigger.
ARMS = {
    "M0": dict(method="m0", band="fixed", gates=None, floor=False),
    "M1": dict(method="m1", band="fixed", gates=None, floor=False),
    "M2": dict(method="m2", band="fixed", gates=None, floor=False),
    "M2w": dict(method="m2w", band="fixed", gates=None, floor=False),
    "M3": dict(method="combined", band="fixed", gates=None, floor=False),
    "M4": dict(method="combined", band="ladder", gates={}, floor=True),
    "M5": dict(method="combined", band="ladder", gates=INDICATOR_GATES, floor=True),
    "M4n1": dict(method="combined", band="ladder", gates={}, floor=True, params={"MATCH_MISS_ALLOWED": 1}),
    "M4xm": dict(method="combined", band="ladder", gates={"recent_merger": "exclude"}, floor=True),
    "M4nf": dict(method="combined", band="ladder", gates={}, floor=False),
    "M5L": dict(method="combined", band="ladder", gates=INDICATOR_GATES, floor=True,
                params={"INDICATOR_LADDER": True}),
    "M5Lt": dict(method="combined", band="ladder", gates=INDICATOR_GATES, floor=True,
                 params={"INDICATOR_LADDER": True, "INDICATOR_PASS_AT_TRIGGER": True}),
}
MAIN_ARMS = ["M0", "M1", "M2", "M2w", "M3", "M4", "M5"]
FIXED_ARMS = [a for a, d in ARMS.items() if d["band"] == "fixed"]
FLOOR_SCAN = [0.50, 0.55, 0.60, 0.65, 0.70, 0.72, 0.75, 0.80]   # M4 at other floors, review quarter only: context for the
                                              # SIM_FLOOR decision, not a tuning step

# Recent merger (gate recent_merger). FDIC change codes (RIS dictionary, CODE2XX): 223 merger, 221
# absorption, 222 consolidation, 225 partial purchase and assumption, all without assistance;
# 224 merger of affiliated institutions; 211, 213 and 215 the acquisition of a failed bank, and 216
# the purchase of a failed bank's bridge bank. An absorption is left out as a group combining its
# own charters only when both banks were under one holding company (RIS structure file RSSDHCR)
# both in the quarter before the deal and AFFILIATE_HELD quarters before that. Code 224 and pooling
# accounting (MERGMETH 1) are recorded but do not decide: when a holding company buys another and
# merges the banks later, the bank merger is coded as an affiliate one (Flagstar and NYCB, Busey and
# CrossFirst), yet the surviving bank's profile blends two balance sheets all the same.
ABSORB_CODES = {"223", "221", "222", "224", "225", "211", "213", "215", "216"}
FAILED_CODES = {"211", "213", "215", "216"}
AFFILIATE_CODES = {"224"}
POOLING = "1"
AFFILIATE_HELD = 4                       # quarters both banks must have been under one holding company
CHAIN_DEPTH = 3                          # links followed back to find a bridge bank's last reported assets
CHAIN_CODES = FAILED_CODES | {"221"}     # a link is a failed bank going into a bridge or DINB, or one into the next
CHAIN_DAYS = 30                          # and only within this many days of the record it sizes

HIST_BINS = np.linspace(0.0, 1.0, 1001)      # score histograms, 0.001 wide
SCORES = ["s", "o_asset", "o_fund", "o_rev"]    # the combined score and its three parts

STAGE1 = c.out_dir("stage1")
OUT = c.out_dir("stage3")
KEY = ["cert", "quarter"]


# --------------------------------------------------------------------------- inputs
def m0_profiles(quarters: list[str]) -> pd.DataFrame:
    """The 13 loan lines of today's method, averaged like every other line (mean of four
    quarter-ends), from the cached panel and config/m0_loan_lines.csv."""
    m0 = c.load_map(c.M0_FILE)
    panel = pd.read_parquet(c.PANEL_FILE)
    first = c.quarter_shift(min(quarters), -3)
    panel = panel[panel["form"].isin(c.FORMS) & (panel["quarter"].map(c.quarter_index) >= c.quarter_index(first))]
    lines = c.build_lines(panel, m0)
    prof = c.build_profiles(lines, quarters)
    c.log(f"M0 loan lines: {len(prof)} profile rows, {prof['line_id'].nunique()} lines, "
          f"{prof['value'].isna().sum()} blank")
    return prof[["cert", "quarter", "line_id", "value", "status"]]


def stru(quarter: str) -> pd.DataFrame:
    mem = c.ris_members()
    r = mem[(mem["quarter"] == quarter) & (mem["file"] == "STRU")]
    if r.empty:
        raise FileNotFoundError(f"no RIS structure file for {quarter}")
    r = r.iloc[0]
    d = c.read_member(r.zip, r.member, usecols=["CERT", "ESTYMD", "RSSDHCR"])
    return pd.DataFrame({"cert": pd.to_numeric(d["CERT"], errors="coerce"),
                         "established": pd.to_datetime(d["ESTYMD"], format="%Y%m%d", errors="coerce"),
                         "hc": pd.to_numeric(d["RSSDHCR"].str.replace(",", "", regex=False), errors="coerce")})


def merger_file() -> pd.DataFrame:
    """The latest RIS merger file: the whole merger history as of the as-of quarter."""
    tag = c.quarter_to_tag(c.ASOF)
    member = f"ris{tag}/MERG{tag}.CSV"
    for z in c.RIS_ZIPS:
        with zipfile.ZipFile(c.DATA_RAW / z) as zf:
            if member in zf.namelist():
                d = c.read_member(z, member, usecols=["CODE2XX", "MERGMETH", "C_CERT", "NEWCERT", "L_ASSET", "EFFDATE"])
                break
    else:
        raise FileNotFoundError(member)
    d = pd.DataFrame({"code": d["CODE2XX"].fillna("").str.strip(), "method": d["MERGMETH"].fillna("").str.lstrip("0"),
                      "closed": pd.to_numeric(d["C_CERT"], errors="coerce"),
                      "acquirer": pd.to_numeric(d["NEWCERT"], errors="coerce"),
                      "last_assets": c.to_num(d["L_ASSET"]),
                      "effective": pd.to_datetime(d["EFFDATE"], format="%Y%m%d", errors="coerce")})
    c.log(f"merger file {member}: {len(d)} rows")
    return d


def hc_at(ev: pd.DataFrame, col: str, stru_q: dict) -> pd.DataFrame:
    """Holding company (RSSDHCR) of each event's closed and acquiring bank in the quarter named in `col`."""
    out = []
    for q, g in ev.groupby(col):
        if q not in stru_q:
            stru_q[q] = stru(q)
        h = stru_q[q].drop_duplicates("cert").set_index("cert")["hc"]
        out.append(pd.DataFrame({"closed": h.reindex(g["closed"]).to_numpy(),
                                 "acquirer": h.reindex(g["acquirer"]).to_numpy()}, index=g.index))
    return pd.concat(out) if out else pd.DataFrame(index=ev.index, columns=["closed", "acquirer"], dtype=float)


def resolve_assets(ev: pd.DataFrame, merg: pd.DataFrame, filers: set) -> pd.Series:
    """The absorbed bank's last reported assets. A record without them is sized through the chain
    only when its closed bank never filed a Call Report (a bridge bank or a deposit insurance national
    bank): its size is the sum of every failed-bank resolution (CHAIN_CODES) into it in the
    CHAIN_DAYS before, each sized the same way. A blank for a bank that files, or a chain with any
    unknown link, stays blank: never zero, and never the size of another bank."""
    prior = merg[(merg["acquirer"] > 0) & merg["code"].isin(CHAIN_CODES)]

    def size(closed, when, depth):
        if closed in filers or depth == 0:
            return np.nan
        links = prior[(prior["acquirer"] == closed) & (prior["effective"] <= when)
                      & (prior["effective"] >= when - pd.Timedelta(days=CHAIN_DAYS))]
        if links.empty:
            return np.nan
        parts = [r.last_assets if pd.notna(r.last_assets) else size(r.closed, r.effective, depth - 1)
                 for r in links.itertuples()]
        return float(np.sum(parts)) if not np.isnan(parts).any() else np.nan

    out = ev["last_assets"].copy()
    for i in out.index[out.isna()]:
        out.at[i] = size(ev.at[i, "closed"], ev.at[i, "effective"], CHAIN_DEPTH)
    return out


def held_together(ev: pd.DataFrame, stru_q: dict) -> pd.Series:
    """Both banks of each event under one holding company in the quarter before the deal and
    AFFILIATE_HELD quarters earlier. A bank not yet in the structure file that far back (chartered
    within the year) is taken as held since it first appears: the test then uses the first quarter
    in which both banks are in the file."""
    def hc_in(q):
        if q not in stru_q:
            stru_q[q] = stru(q)
        return stru_q[q].drop_duplicates("cert").set_index("cert")["hc"]

    out = pd.Series(False, index=ev.index)
    for i, r in ev.iterrows():
        h = hc_in(r["q_before"])
        if not (r["closed"] in h.index and r["acquirer"] in h.index and h[r["closed"]] > 0
                and h[r["closed"]] == h[r["acquirer"]]):
            continue
        q = r["q_held"]
        while q != r["q_before"]:
            h = hc_in(q)
            if r["closed"] in h.index and r["acquirer"] in h.index:
                break
            q = c.quarter_shift(q, 1)
        h = hc_in(q)
        out[i] = bool(h[r["closed"]] > 0 and h[r["closed"]] == h[r["acquirer"]])
    return out


def merger_flag(n_absorbed, n_size_unknown, absorbed_assets, assets_year_ago, assets_now):
    """Materiality of each bank's absorptions. The denominator is the bank's assets a year earlier,
    or, when that is missing, today's assets less the known absorbed assets (zero or less means the
    absorbed assets are at least today's, so material). Returns the denominator, the share and the
    flag: 1 when the known absorptions reach MERGER_MATERIALITY; blank when they do not and a size or
    the denominator is unknown; 0 otherwise (including no absorption)."""
    known = np.nan_to_num(np.asarray(absorbed_assets, dtype=float), nan=0.0)
    before = np.asarray(assets_year_ago, dtype=float)
    before = np.where(np.isnan(before), np.asarray(assets_now, dtype=float) - known, before)
    with np.errstate(divide="ignore", invalid="ignore"):
        share = np.where(np.isnan(before), np.nan,
                         np.where(before > 0, known / np.where(before > 0, before, 1.0),
                                  np.where(known > 0, np.inf, np.nan)))
    share = np.where(n_absorbed > 0, share, 0.0)
    material = share >= PARAMS["MERGER_MATERIALITY"]
    unknown = ~material & ((n_size_unknown > 0) | ((n_absorbed > 0) & np.isnan(share)))
    flag = np.where(material, 1.0, np.where(unknown, np.nan, 0.0))
    return before, np.where(unknown, np.nan, share), flag


def traits(quarters: list[str], bq: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Per bank and quarter: recent_merger and new_bank (1.0 / 0.0, blank when unknown), with the
    absorption detail behind them. Also returns the absorption events used."""
    look = PARAMS["MERGER_LOOKBACK"]
    stru_q = {q: stru(q) for q in sorted({c.quarter_shift(q, -k) for q in quarters for k in range(look + 2)})}
    merg = merger_file()
    ev = merg[merg["code"].isin(ABSORB_CODES) & (merg["acquirer"] > 0)
              & (merg["acquirer"] != merg["closed"]) & merg["effective"].notna()].copy()
    first = pd.Timestamp(c.quarter_end(c.quarter_shift(min(quarters), -look))) + pd.Timedelta(days=1)
    ev = ev[ev["effective"] >= first].copy()
    filers = set(pd.read_parquet(c.PANEL_FILE, columns=["cert"])["cert"].unique())
    ev["last_assets"] = resolve_assets(ev, merg, filers)
    # holding company of both banks in the quarter before the deal, and AFFILIATE_HELD quarters earlier
    ev["q_before"] = ev["effective"].map(lambda d: c.quarter_shift(f"{d.year}Q{(d.month - 1) // 3 + 1}", -1))
    ev["q_held"] = ev["q_before"].map(lambda q: c.quarter_shift(q, -AFFILIATE_HELD))
    h1 = hc_at(ev, "q_before", stru_q)
    ev["hc_closed"], ev["hc_acquirer"] = h1["closed"], h1["acquirer"]
    ev["same_hc"] = (h1["closed"] > 0) & (h1["closed"] == h1["acquirer"])
    ev["same_hc_held"] = held_together(ev, stru_q)
    ev["code_224"] = ev["code"].isin(AFFILIATE_CODES)
    ev["pooling"] = ev["method"] == POOLING
    ev["affiliate"] = ev["same_hc_held"]
    ev["failed_bank"] = ev["code"].isin(FAILED_CODES)
    c.log(f"absorption events since {first.date()}: {len(ev)}; affiliate consolidations {int(ev['affiliate'].sum())}; "
          f"size unknown {int(ev['last_assets'].isna().sum())}")

    assets = pd.read_parquet(c.PANEL_FILE, columns=["cert", "quarter", "ASSET"]).drop_duplicates(KEY).set_index(KEY)["ASSET"]
    rows = []
    for q in quarters:
        end = pd.Timestamp(c.quarter_end(q))
        start = pd.Timestamp(c.quarter_end(c.quarter_shift(q, -look)))
        e = ev[(ev["effective"] > start) & (ev["effective"] <= end) & ~ev["affiliate"]]
        g = e.groupby("acquirer").agg(n_absorbed=("closed", "size"),
                                      absorbed_assets=("last_assets", lambda x: x.sum(min_count=1)),
                                      n_size_unknown=("last_assets", lambda x: int(x.isna().sum())),
                                      failed_bank=("failed_bank", "any"))
        b = bq.loc[bq["quarter"] == q, ["cert", "assets"]].set_index("cert")
        b = b.join(g, how="left")
        b["n_absorbed"] = b["n_absorbed"].fillna(0).astype(int)
        b["n_size_unknown"] = b["n_size_unknown"].fillna(0).astype(int)
        b["failed_bank"] = b["failed_bank"].fillna(False).astype(bool)
        before = assets.reindex(pd.MultiIndex.from_product([b.index, [c.quarter_shift(q, -look)]])).to_numpy()
        b["assets_before"], b["absorbed_share"], b["recent_merger"] = merger_flag(
            b["n_absorbed"].to_numpy(), b["n_size_unknown"].to_numpy(), b["absorbed_assets"].to_numpy(),
            before, b["assets"].to_numpy())
        s = stru_q[q].drop_duplicates("cert").set_index("cert")["established"].reindex(b.index)
        b["age_years"] = ((end - s).dt.days / 365.25).to_numpy()
        b["new_bank"] = np.where(b["age_years"].isna(), np.nan, (b["age_years"] < PARAMS["NEW_BANK_YEARS"]).astype(float))
        rows.append(b.reset_index().assign(quarter=q))
    t = pd.concat(rows, ignore_index=True)
    return t, ev


# --------------------------------------------------------------------------- reports
def hist_quantiles(h: np.ndarray, qs=(0.05, 0.10, 0.25, 0.50, 0.75, 0.90, 0.95)) -> dict:
    """Quantiles from a 0.001-wide histogram (upper bin edge, so accurate to 0.001)."""
    cum = np.cumsum(h) / h.sum()
    return {f"p{int(q * 100):02d}": float(HIST_BINS[1:][np.searchsorted(cum, q)]) for q in qs}


def share_above(h: np.ndarray, t: float) -> float:
    return float(h[HIST_BINS[:-1] >= t - 1e-9].sum() / h.sum())


def coverage(targets: pd.DataFrame) -> pd.DataFrame:
    m = targets[targets["status"] == "matched"]
    g = m.groupby(["arm", "quarter", "group"])
    out = g.agg(targets=("cert", "size"), peers_20=("n_peers", lambda s: int((s >= 20).sum())),
                peers_10_19=("n_peers", lambda s: int(s.between(10, 19).sum())),
                peers_1_9=("n_peers", lambda s: int(s.between(1, 9).sum())),
                peers_0=("n_peers", lambda s: int((s == 0).sum())),
                low_similarity=("low_similarity", "sum"), median_peers=("n_peers", "median")).reset_index()
    return out


def band_steps(targets: pd.DataFrame) -> pd.DataFrame:
    m = targets[(targets["status"] == "matched") & (targets["band_step"] > 0) & ~targets["arm"].isin(FIXED_ARMS)]
    t = m.groupby(["arm", "quarter", "group", "band_step"]).size().unstack(fill_value=0)
    t.columns = [f"step_{int(x)}" for x in t.columns]
    return t.reset_index()


def write_summary(parts: dict):
    out = [f"# Stage 3 summary: matching arms, {c.ASOF}, variable set {c.VARSET_ID}\n",
           "Generated by `03_match.py`. Regenerated on every run; do not edit by hand. The reviewed report "
           "is `docs/stage3_matching.md`.\n",
           "Parameters (starting values, not tuned): "
           + ", ".join(f"{k} {v}" for k, v in PARAMS.items() if not isinstance(v, list)) + ".\n"]
    for title, body in parts.items():
        out.append(f"\n## {title}\n\n{body}")
    (OUT / "summary.md").write_text("\n".join(out))


# --------------------------------------------------------------------------- main
def main():
    prof = pd.read_parquet(STAGE1 / "profiles.parquet")
    bq = pd.read_parquet(STAGE1 / "bank_quarter.parquet")
    quarters = sorted(prof["quarter"].unique())
    catalog = c.load_gate_catalog()
    mapping = c.load_map()
    c.log(f"profiles: {len(prof)} rows, quarters {quarters}; gate catalog: {len(catalog)} gates")

    main_t, fam = c.main_lines(prof, PARAMS)
    s2 = pd.read_parquet(c.out_dir("stage2") / "main_lines.parquet", columns=KEY + ["group"])
    chk = main_t[KEY + ["group"]].merge(s2, on=KEY, suffixes=("", "_s2"))
    if len(chk) != len(s2) or (chk["group"] != chk["group_s2"]).any():
        raise ValueError("main lines differ from the Stage 2 output: rerun 02_main_lines.py")
    m0 = m0_profiles(quarters)
    tr, events = traits(quarters, bq)
    c.log(f"traits: {len(tr)} rows; recent_merger {int(tr['recent_merger'].sum())}, "
          f"new_bank {int(tr['new_bank'].sum())}, unknown age {int(tr['new_bank'].isna().sum())}")

    peers_all, targets_all, hist_rows, trig_rows, scan_rows, level_rows = [], [], [], [], [], []
    for q in quarters:
        Q = c.match_inputs(prof[prof["quarter"] == q], main_t[main_t["quarter"] == q], fam[fam["quarter"] == q],
                           bq[bq["quarter"] == q], m0[m0["quarter"] == q], tr[tr["quarter"] == q], q, catalog,
                           PARAMS, mapping)
        n = len(Q.certs)
        trig_rows += [{"quarter": q, "indicator": k, "trigger": v, "banks_at_or_above": int((Q.ind[k] >= v).sum()),
                       "banks_missing": int(np.isnan(Q.ind[k]).sum())} for k, v in Q.trig.items()]
        hists = {(m, k): np.zeros(len(HIST_BINS) - 1) for m in SCORES for k in ["all_pairs", "same_band", "same_band_gate"]}
        scan = {f: [] for f in FLOOR_SCAN} if q == REVIEW_QUARTER else {}
        lv_count = {}                  # (block, level) -> ordered pairs compared at that level (every pair)
        for start in range(0, n, CHUNK):
            rows = np.arange(start, min(n, start + CHUNK))
            peers, targets, P, rule3 = c.match_chunk(Q, rows, ARMS, catalog, PARAMS)
            peers_all.append(peers)
            targets_all.append(targets)
            lo, hi = PARAMS["BAND_STEPS"][0]
            notself = Q.certs[None, :] != Q.certs[rows][:, None]
            valid = ~np.isnan(P["s"]) & notself
            band = (P["ratio"] >= lo - c.EPS) & (P["ratio"] <= hi + c.EPS)
            for block, (lvl, lab) in P["lvl"].items():
                lab = lab + [f"{block} not compared"]
                ids, cnt = np.unique(lvl[notself], return_counts=True)
                for i, k in zip(ids, cnt):
                    key = (block, lab[i] or "all lines")
                    lv_count[key] = lv_count.get(key, 0) + int(k)
            for k, msk in [("all_pairs", valid), ("same_band", valid & band), ("same_band_gate", valid & band & rule3)]:
                for m in SCORES:
                    hists[(m, k)] += np.histogram(np.clip(P[m][msk], 0, 1), HIST_BINS)[0]
            for f in scan:
                arm = {f"M4_floor_{f:.2f}": dict(ARMS["M4"], params={"SIM_FLOOR": f})}
                _, t, _, _ = c.match_chunk(Q, rows, arm, catalog, PARAMS)
                scan[f].append(t)
        level_rows += [{"quarter": q, "block": b, "level": l, "pairs": k} for (b, l), k in sorted(lv_count.items())]
        for (m, k), h in hists.items():
            hist_rows.append(pd.DataFrame({"quarter": q, "measure": m, "pairs": k, "bin_low": HIST_BINS[:-1], "count": h}))
        for f, parts in scan.items():
            t = pd.concat(parts, ignore_index=True)
            t = t[t["status"] == "matched"]
            for grp, g in [("all", t)] + list(t.groupby("group")):
                scan_rows.append({"floor": f, "group": grp, "targets": len(g),
                                  "peers_20": int((g["n_peers"] >= 20).sum()),
                                  "peers_10_19": int(g["n_peers"].between(10, 19).sum()),
                                  "peers_1_9": int(g["n_peers"].between(1, 9).sum()),
                                  "peers_0": int((g["n_peers"] == 0).sum()),
                                  "low_similarity": int(g["low_similarity"].sum()),
                                  "median_peers": float(g["n_peers"].median())})
        c.log(f"{q}: {n} banks matched in {len(ARMS)} arms")

    peers = pd.concat(peers_all, ignore_index=True)
    targets = pd.concat(targets_all, ignore_index=True)
    for col in ["gates_applied", "indicator_missing"]:
        targets[col] = targets[col].fillna("")
    c.log(f"peer rows: {len(peers)}; target rows: {len(targets)}")

    # ---- checks the build instructions name
    floored = peers["arm"].isin([a for a, d in ARMS.items() if d["floor"]])
    if (peers.loc[floored, "s_combined"] < PARAMS["SIM_FLOOR"] - c.EPS).any():
        raise ValueError("an arm with the floor returned a peer under SIM_FLOOR")
    rule3_arms = [a for a, d in ARMS.items() if d["gates"] is not None and not d.get("params", {}).get("MATCH_MISS_ALLOWED")]
    if not peers.loc[peers["arm"].isin(rule3_arms), "passes_rule3"].all():
        raise ValueError("an arm with the Rule 3 gate returned a peer that fails it")
    if (targets["band_step"].isna()).any() or (targets.loc[targets["status"] == "matched", "band_step"] < 1).any():
        raise ValueError("a matched target has no band step")
    if peers.duplicated(["arm", "quarter", "cert", "peer"]).any() or (peers["cert"] == peers["peer"]).any():
        raise ValueError("duplicate peer or a bank listed as its own peer")

    peers.to_parquet(OUT / "peers.parquet", index=False)
    targets.to_parquet(OUT / "targets.parquet", index=False)
    tr.to_parquet(OUT / "traits.parquet", index=False)

    # ---- score distributions and the SIM_FLOOR proposal
    hist = pd.concat(hist_rows, ignore_index=True)
    hist.to_parquet(OUT / "score_histograms.parquet", index=False)
    col = {"s": "s_combined", "o_asset": "o_asset", "o_fund": "o_fund", "o_rev": "o_rev"}
    dist = []
    for q in quarters + ["evaluation quarters"]:
        qq = [x for x in quarters if x.endswith("Q3")] if q == "evaluation quarters" else [q]
        for m in SCORES:
            for k in ["all_pairs", "same_band", "same_band_gate"]:
                h = hist[hist["quarter"].isin(qq) & (hist["measure"] == m) & (hist["pairs"] == k)].groupby(
                    "bin_low")["count"].sum().to_numpy()
                dist.append({"quarter": q, "measure": m, "pairs": k, "n": int(h.sum()), **hist_quantiles(h),
                             **{f"share_at_or_above_{f:.2f}": share_above(h, f) for f in FLOOR_SCAN}})
            for a in ["M3", "M4nf", "M4", "M5"]:
                v = peers.loc[(peers["arm"] == a) & peers["quarter"].isin(qq), col[m]].dropna()
                dist.append({"quarter": q, "measure": m, "pairs": f"{a}_peers", "n": len(v),
                             **{f"p{int(x * 100):02d}": float(v.quantile(x)) for x in (0.05, 0.10, 0.25, 0.50, 0.75, 0.90, 0.95)},
                             **{f"share_at_or_above_{f:.2f}": float((v >= f - c.EPS).mean()) for f in FLOOR_SCAN}})
    dist = pd.DataFrame(dist)
    dist.to_csv(OUT / "score_distribution.csv", index=False)

    ev_q = [x for x in quarters if x.endswith("Q3")]
    hs = hist[hist["quarter"].isin(ev_q) & (hist["measure"] == "s")]
    h_band, h_gate, h_all = (hs[hs["pairs"] == k].groupby("bin_low")["count"].sum().to_numpy()
                             for k in ["same_band", "same_band_gate", "all_pairs"])
    above_band = 1 - np.cumsum(h_band) / h_band.sum() + h_band / h_band.sum()     # share >= bin
    below_gate = np.cumsum(h_gate) / h_gate.sum() - h_gate / h_gate.sum()        # share < bin
    cross = HIST_BINS[:-1][np.argmax(above_band <= below_gate)]
    proposals = pd.DataFrame([
        {"rule": "More alike than 95% of all pairs", "value": hist_quantiles(h_all)["p95"]},
        {"rule": "More alike than 95% of pairs of similar size (first band)", "value": hist_quantiles(h_band)["p95"]},
        {"rule": "Equal error: share of similar-size pairs above = share of gate-passing similar-size pairs below",
         "value": float(cross)},
        {"rule": "Median of gate-passing pairs of similar size", "value": hist_quantiles(h_gate)["p50"]},
        {"rule": "Starting value in the build instructions", "value": PARAMS["SIM_FLOOR"]},
    ])
    proposals.to_csv(OUT / "floor_proposals.csv", index=False)
    floor_scan = pd.DataFrame(scan_rows)
    floor_scan.to_csv(OUT / "floor_scan.csv", index=False)

    # ---- descriptive tables (the measures themselves are Stage 4)
    cov = coverage(targets)
    cov.to_csv(OUT / "coverage_by_arm.csv", index=False)
    steps = band_steps(targets)
    steps.to_csv(OUT / "band_steps.csv", index=False)
    status = targets.groupby(["arm", "quarter", "status"]).size().unstack(fill_value=0).reset_index()
    status.to_csv(OUT / "target_status.csv", index=False)
    trig = pd.DataFrame(trig_rows)
    trig.to_csv(OUT / "indicator_triggers.csv", index=False)
    now_t = targets[(targets["quarter"] == REVIEW_QUARTER) & (targets["status"] == "matched")]
    m5 = now_t[now_t["arm"].isin(["M5", "M5L", "M5Lt"])]
    m5_applied = (m5.assign(gate=m5["gates_applied"].str.split("|")).explode("gate").query("gate != ''")
                  .groupby(["arm", "gate"]).agg(targets=("cert", "size"), median_peers=("n_peers", "median"),
                                                peers_0=("n_peers", lambda s: int((s == 0).sum())),
                                                low_similarity=("low_similarity", "sum")).reset_index())
    m4_same = now_t[now_t["arm"] == "M4"].set_index("cert")["n_peers"]
    m5_applied["median_peers_in_m4"] = [float(m4_same.reindex(m5.loc[(m5["arm"] == r.arm) & m5["gates_applied"].str.contains(r.gate), "cert"]).median())
                                        for r in m5_applied.itertuples()]
    zero = now_t[(now_t["arm"] == "M4") & (now_t["n_peers"] == 0)].merge(
        bq.loc[bq["quarter"] == REVIEW_QUARTER, ["cert", "name", "assets"]], on="cert").sort_values("assets", ascending=False)[
        ["cert", "name", "assets", "group", "band_step", "n_in_band", "n_qualify"]]
    zero.to_csv(OUT / "review_m4_no_peers.csv", index=False)
    m5_applied.to_csv(OUT / "m5_indicator_gates.csv", index=False)
    rule3_share = (peers[peers["quarter"] == REVIEW_QUARTER].groupby("arm")["passes_rule3"].mean()
                   .reindex(list(ARMS)).rename("share_of_peers_passing_rule3").reset_index())
    rule3_share.to_csv(OUT / "rule3_share_by_arm.csv", index=False)
    med = (peers[peers["quarter"] == REVIEW_QUARTER].groupby(["arm", "cert"])["s_combined"].median()
           .groupby("arm").median().reindex(list(ARMS)).rename("median_of_group_median_score").reset_index())
    med.to_csv(OUT / "median_score_by_arm.csv", index=False)
    levels = (peers[peers["quarter"] == REVIEW_QUARTER].assign(level=lambda d: d["compare_level"].replace("", "all lines"))
              .groupby(["arm", "level"]).size().rename("peer_rows").reset_index())
    levels.to_csv(OUT / "comparison_levels.csv", index=False)
    pd.DataFrame(level_rows).to_csv(OUT / "comparison_levels_all_pairs.csv", index=False)

    tr_now = tr[tr["quarter"] == REVIEW_QUARTER]
    trait_t = pd.DataFrame([
        {"trait": "recent_merger", "banks": int(tr_now["recent_merger"].sum()),
         "of_which_failed_bank_acquisition": int((tr_now["recent_merger"].eq(1) & tr_now["failed_bank"]).sum()),
         "absorbed_but_below_materiality": int(((tr_now["n_absorbed"] > 0) & tr_now["recent_merger"].eq(0)).sum()),
         "unknown": int(tr_now["recent_merger"].isna().sum())},
        {"trait": "new_bank", "banks": int(tr_now["new_bank"].sum()), "unknown": int(tr_now["new_bank"].isna().sum())}])
    trait_t.to_csv(OUT / "traits_summary.csv", index=False)
    ev_now = events[(events["effective"] > pd.Timestamp(c.quarter_end(c.quarter_shift(REVIEW_QUARTER, -PARAMS["MERGER_LOOKBACK"]))))
                    & (events["effective"] <= pd.Timestamp(c.quarter_end(REVIEW_QUARTER)))]
    ev_t = ev_now.groupby(["code", "affiliate"]).size().rename("events").reset_index()
    ev_t.to_csv(OUT / "merger_events.csv", index=False)
    aff_t = pd.DataFrame([{"test": k, "events": int(ev_now[k].sum()),
                           "decides": k == "same_hc_held"} for k in ["code_224", "pooling", "same_hc", "same_hc_held"]])
    aff_t.to_csv(OUT / "affiliate_tests.csv", index=False)

    names = bq[bq["quarter"] == REVIEW_QUARTER].set_index("cert")[["name", "assets"]]
    syn = peers[(peers["cert"] == SYNCHRONY) & (peers["quarter"] == REVIEW_QUARTER) & peers["arm"].isin(MAIN_ARMS)]
    syn = syn.merge(names, left_on="peer", right_index=True, how="left")
    card = prof[(prof["quarter"] == REVIEW_QUARTER) & (prof["line_id"] == "a_con_card")].set_index("cert")["value"]
    syn["peer_card_share"] = card.reindex(syn["peer"]).to_numpy()
    syn = syn[["arm", "rank", "peer", "name", "assets", "size_ratio", "band_step", "score", "s_combined", "o_asset",
               "o_fund", "o_rev", "passes_rule3", "peer_card_share", "why"]]
    syn.to_csv(OUT / "synchrony_peers.csv", index=False)
    syn_t = (targets[(targets["cert"] == SYNCHRONY) & (targets["quarter"] == REVIEW_QUARTER)]
             [["arm", "group", "status", "band_step", "n_in_band", "n_qualify", "n_peers", "low_similarity"]])
    syn_sum = syn.groupby("arm").agg(peers=("peer", "size"), median_card_share=("peer_card_share", "median"),
                                     peers_under_10pct_card=("peer_card_share", lambda s: int((s < 0.10).sum())),
                                     median_score=("s_combined", "median")).reindex(MAIN_ARMS).reset_index()

    # ---- summary
    cov_now = cov[cov["quarter"] == REVIEW_QUARTER].drop(columns="quarter")
    write_summary({
        f"Combined score distribution, {REVIEW_QUARTER} and the four evaluation quarters pooled": c.md_table(
            dist[dist["quarter"].isin([REVIEW_QUARTER, "evaluation quarters"]) & (dist["measure"] == "s")]),
        "The three overlaps, evaluation quarters pooled": c.md_table(
            dist[(dist["quarter"] == "evaluation quarters") & (dist["measure"] != "s")].iloc[:, :11]),
        "SIM_FLOOR: candidate values from the distributions (evaluation quarters pooled)": c.md_table(proposals),
        f"M4 coverage at other floors, {REVIEW_QUARTER} (context for the decision, not tuning)": c.md_table(floor_scan),
        f"Coverage by arm and group, {REVIEW_QUARTER}": c.md_table(cov_now),
        f"Band step used by the gated arms, {REVIEW_QUARTER}": c.md_table(
            steps[steps["quarter"] == REVIEW_QUARTER].drop(columns="quarter")),
        "Target status by arm and quarter": c.md_table(status),
        f"Share of peers passing the Rule 3 gate, {REVIEW_QUARTER}": c.md_table(rule3_share),
        f"Median of each group's median combined score, {REVIEW_QUARTER}": c.md_table(med),
        f"Comparison levels used (granularity rule), {REVIEW_QUARTER}, peers chosen": c.md_table(levels),
        f"Comparison levels for every pair of banks, {REVIEW_QUARTER}": c.md_table(
            pd.DataFrame(level_rows).query("quarter == @REVIEW_QUARTER")),
        "Indicator gate triggers by quarter": c.md_table(trig),
        f"M5 and its variants: targets each indicator gate applied to, {REVIEW_QUARTER}": c.md_table(m5_applied),
        f"Review: M4 targets with no peer, {REVIEW_QUARTER}": c.md_table(zero),
        f"Traits, {REVIEW_QUARTER}": c.md_table(trait_t),
        f"Absorption events in the {PARAMS['MERGER_LOOKBACK']} quarters to {REVIEW_QUARTER}": c.md_table(ev_t)
            + "\nAffiliate tests (an event can meet more than one):\n\n" + c.md_table(aff_t),
        f"Synchrony Bank, {REVIEW_QUARTER}": c.md_table(syn_t) + "\n" + c.md_table(syn_sum),
    })
    c.log(f"stage 3 outputs written to {OUT}")


if __name__ == "__main__":
    main()
