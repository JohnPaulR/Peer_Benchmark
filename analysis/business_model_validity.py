"""Business-model categories: how valid are they?

Not a stage of the build. Reads the Stage 1 profiles and the Stage 2 main-line table and tests
the rule-based categories four ways. Writes tables to outputs/<asof>_<varset>/review/.
Changes nothing upstream; no parameter is tuned here.

1. Convergent validity: agreement with the FDIC concentration groups (SPECGRP), both directions,
   as Cohen's kappa and adjusted Rand index.
2. Structural validity: do the categories sit where the data cluster? Asset mixes are compared in
   Hellinger space (square-root shares, where Euclidean distance is the Hellinger distance).
   Silhouette of the rule-based labels against k-means and Gaussian-mixture clusters with the same
   number of groups, and the adjusted Rand index between them.
3. Criterion validity: how much variance in pre-tax ROA and the efficiency ratio the categories
   explain, beyond size, under 5-fold cross-validation, against FDIC's groups, against the
   unsupervised clusters, and against the full profile (gradient boosting) as an upper bound.
4. Reliability: share of banks whose category changes when a threshold moves by a small step
   (sensitivity, not tuning), and the same-quarter-last-year agreement.

Run as-is: python analysis/business_model_validity.py   (after 02_main_lines.py)
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats
from sklearn.cluster import KMeans
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import LinearRegression
from sklearn.metrics import adjusted_rand_score, cohen_kappa_score, normalized_mutual_info_score, silhouette_score
from sklearn.mixture import GaussianMixture
from sklearn.model_selection import KFold, cross_val_predict

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import common as c  # noqa: E402

# --------------------------------------------------------------------------- config
QUARTER = c.ASOF
YEAR_AGO = c.quarter_shift(c.ASOF, -4)
SEED = c.SEED
FOLDS = 5
WINSOR = (0.01, 0.99)          # outcomes are clipped at these quantiles before modelling
SILHOUETTE_SAMPLE = 4000       # all banks fit in one sample; kept explicit
SPECGRP_NAMES = {1: "International", 2: "Agricultural", 3: "Credit card", 4: "Commercial", 5: "Mortgage",
                 6: "Consumer", 7: "Other specialized <$1B", 8: "All other <$1B", 9: "All other >$1B"}
# Each FDIC group, and the rule-based label it corresponds to (for kappa)
SPECGRP_TO_RULE = {2: "Agriculture", 3: "Consumer", 5: "Residential", 6: "Consumer", 4: "Business/CRE"}
SENSITIVITY = {"SPECIALIST_SHARE": [0.45, 0.55], "LINE_DOMINANCE": [0.50, 0.70], "FEE_SHARE": [0.35, 0.45],
               "MAIN_COVERAGE": [0.50, 0.70], "MAIN_MIN": [0.05, 0.15]}

STAGE1, STAGE2 = c.out_dir("stage1"), c.out_dir("stage2")
OUT = c.out_dir("review")
KEY = ["cert", "quarter"]


# --------------------------------------------------------------------------- labels
def category(main: pd.DataFrame) -> pd.Series:
    """The rule-based category: fee-based on a line, specialist in a family, or diversified."""
    return pd.Series(np.where(main["group"] == "fee_based", "Fee: " + main["fee_line"],
                              np.where(main["group"] == "specialist", "Spec: " + main["top_family"], "Diversified")),
                     index=main.index)


def fine_category(main: pd.DataFrame) -> pd.Series:
    """Category with the diversified banks split by top family (every bank has a business-model label)."""
    base = category(main)
    return base.where(base != "Diversified", "Div: " + main["top_family"].replace("", "none"))


# --------------------------------------------------------------------------- data
def load():
    prof = pd.read_parquet(STAGE1 / "profiles.parquet")
    bq = pd.read_parquet(STAGE1 / "bank_quarter.parquet")
    main = pd.read_parquet(STAGE2 / "main_lines.parquet")
    fam = pd.read_parquet(STAGE2 / "family_shares.parquet")
    return prof, bq, main, fam


def matrices(prof: pd.DataFrame, fam: pd.DataFrame, quarter: str):
    """Asset families (incl. Other), asset lines, funding lines and revenue lines, as share matrices."""
    p = prof[prof["quarter"] == quarter]
    wide = lambda block: p[p["block"] == block].pivot(index="cert", columns="line_id", values="value")
    fams = (p[p["block"] == "asset"].groupby(["cert", "family"])["value"].sum(min_count=1).unstack())
    ind = wide("indicator")
    return {"families": fams, "asset": wide("asset"), "funding": wide("funding"), "revenue": wide("revenue"),
            "indicator": ind}


# --------------------------------------------------------------------------- 1. convergent
def convergent(now: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for g, rule in SPECGRP_TO_RULE.items():
        fdic = now["specgrp"] == g
        if rule == "Business/CRE":
            ours = now["specialist"] & now["top_family"].isin(["Business", "Commercial real estate"])
        else:
            ours = now["specialist"] & (now["top_family"] == rule)
        if g == 3:
            ours = ours & (now["dominant_line"] == "a_con_card")
        if g == 6:
            ours = now["specialist"] & (now["top_family"] == "Consumer") & (now["dominant_line"] != "a_con_card")
        rows.append({"fdic_group": SPECGRP_NAMES[g], "rule_label": rule + (" (cards)" if g == 3 else
                                                                         " (not cards)" if g == 6 else ""),
                     "fdic_banks": int(fdic.sum()), "rule_banks": int(ours.sum()), "both": int((fdic & ours).sum()),
                     "share_of_fdic_flagged": (fdic & ours).sum() / max(fdic.sum(), 1),
                     "share_of_rule_in_fdic": (fdic & ours).sum() / max(ours.sum(), 1),
                     "kappa": cohen_kappa_score(fdic, ours)})
    t = pd.DataFrame(rows)
    t.loc[len(t)] = {"fdic_group": "Trust class (trust powers, fiduciary income >= 40%)",
                     "rule_label": "Fee: r_fid", "fdic_banks": int(now["class_trust"].fillna(False).sum()),
                     "rule_banks": int((now["fee_line"] == "r_fid").sum()),
                     "both": int((now["class_trust"].fillna(False) & (now["fee_line"] == "r_fid")).sum()),
                     "share_of_fdic_flagged": np.nan, "share_of_rule_in_fdic": np.nan,
                     "kappa": cohen_kappa_score(now["class_trust"].fillna(False), now["fee_line"] == "r_fid")}
    t.loc[t.index[-1], "share_of_fdic_flagged"] = t["both"].iat[-1] / t["fdic_banks"].iat[-1]
    t.loc[t.index[-1], "share_of_rule_in_fdic"] = t["both"].iat[-1] / t["rule_banks"].iat[-1]
    return t


# --------------------------------------------------------------------------- 2. structural
def structural(X: pd.DataFrame, labels: dict[str, pd.Series]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Silhouette of each labelling in Hellinger space, and agreement with unsupervised clusters."""
    H = np.sqrt(X.fillna(0).clip(lower=0).to_numpy()) / np.sqrt(2)          # rows: Hellinger embedding
    rows, agree = [], []
    clusters = {}
    for name, lab in labels.items():
        y = lab.reindex(X.index).fillna("none").to_numpy()
        k = len(np.unique(y))
        km = KMeans(n_clusters=k, n_init=20, random_state=SEED).fit_predict(H)
        gm = GaussianMixture(n_components=k, covariance_type="diag", random_state=SEED, n_init=3).fit(H).predict(H)
        clusters[name] = km
        rows.append({"labelling": name, "groups": k,
                     "silhouette_rule": silhouette_score(H, y, random_state=SEED, sample_size=min(SILHOUETTE_SAMPLE, len(y))),
                     "silhouette_kmeans": silhouette_score(H, km, random_state=SEED, sample_size=min(SILHOUETTE_SAMPLE, len(y))),
                     "ari_rule_vs_kmeans": adjusted_rand_score(y, km), "nmi_rule_vs_kmeans": normalized_mutual_info_score(y, km),
                     "ari_rule_vs_gmm": adjusted_rand_score(y, gm), "nmi_rule_vs_gmm": normalized_mutual_info_score(y, gm)})
        if name == "category":
            ct = pd.crosstab(pd.Series(y, name="rule"), pd.Series(km, name="kmeans_cluster"))
            agree.append(ct)
    return pd.DataFrame(rows), (agree[0] if agree else pd.DataFrame()), clusters


def k_scan(X: pd.DataFrame, ks=range(2, 21)) -> pd.DataFrame:
    """How many natural groups do the asset mixes hold? Silhouette of k-means, BIC of a diagonal GMM."""
    H = np.sqrt(X.fillna(0).clip(lower=0).to_numpy()) / np.sqrt(2)
    rows = []
    for k in ks:
        km = KMeans(n_clusters=k, n_init=10, random_state=SEED).fit(H)
        gm = GaussianMixture(n_components=k, covariance_type="diag", random_state=SEED).fit(H)
        rows.append({"k": k, "silhouette": silhouette_score(H, km.labels_, random_state=SEED,
                                                            sample_size=min(SILHOUETTE_SAMPLE, len(H))),
                     "gmm_bic": gm.bic(H)})
    return pd.DataFrame(rows)


# --------------------------------------------------------------------------- 3. criterion
def cv_r2(X: np.ndarray, y: np.ndarray, model) -> float:
    pred = cross_val_predict(model, X, y, cv=KFold(FOLDS, shuffle=True, random_state=SEED))
    return 1 - ((y - pred) ** 2).sum() / ((y - y.mean()) ** 2).sum()


def criterion(now: pd.DataFrame, mats: dict, clusters: dict) -> pd.DataFrame:
    d = now.set_index("cert")
    size = pd.get_dummies(d["size_class"], prefix="size", dtype=float)
    logA = np.log(d[["assets"]].astype(float)).rename(columns={"assets": "log_assets"})
    dummies = lambda s, p: pd.get_dummies(s.astype(str), prefix=p, dtype=float, drop_first=True)
    designs = {
        "size class only": size,
        "size + group (3)": size.join(dummies(d["group"], "g")),
        "size + category (rule, specialists by family)": size.join(dummies(d["category"], "c")),
        "size + fine category (rule, every bank by top family)": size.join(dummies(d["fine_category"], "f")),
        "size + FDIC group (SPECGRP)": size.join(dummies(d["specgrp"], "s")),
        "size + k-means clusters, as many as the categories": size.join(
            dummies(pd.Series(clusters["category"], index=mats["families"].index).reindex(d.index), "k")),
        "size + k-means clusters, as many as the fine categories": size.join(
            dummies(pd.Series(clusters["fine_category"], index=mats["families"].index).reindex(d.index), "k")),
    }
    full = logA.join(mats["asset"]).join(mats["funding"]).join(mats["revenue"].fillna(-1), rsuffix="_r")
    gbm = lambda: HistGradientBoostingRegressor(random_state=SEED, max_iter=300, learning_rate=0.05)
    rows = []
    for outcome in ["roa_pretax", "efficiency_ratio"]:
        raw = d[outcome].astype(float)
        scales = {"winsorized": raw.clip(*raw.quantile(list(WINSOR))),
                  "normal scores": pd.Series(stats.norm.ppf((raw.rank() - 0.5) / raw.notna().sum()), index=raw.index)}
        for scale, y in scales.items():
            for subset, keep in [("all banks", pd.Series(True, index=d.index)),
                                 ("excluding fee-based banks", d["group"] != "fee_based")]:
                ok = y.notna() & keep
                for name, X in designs.items():
                    rows.append({"outcome": outcome, "scale": scale, "banks": subset, "model": name,
                                 "parameters": X.shape[1],
                                 "cv_r2": cv_r2(X[ok].to_numpy(), y[ok].to_numpy(), LinearRegression())})
                rows.append({"outcome": outcome, "scale": scale, "banks": subset,
                             "model": "gradient boosting on log assets + full asset, funding and revenue mix",
                             "parameters": full.shape[1], "cv_r2": cv_r2(full[ok].to_numpy(), y[ok].to_numpy(), gbm())})
                rows.append({"outcome": outcome, "scale": scale, "banks": subset,
                             "model": "gradient boosting on log assets + asset mix only",
                             "parameters": 1 + mats["asset"].shape[1],
                             "cv_r2": cv_r2(logA.join(mats["asset"])[ok].to_numpy(), y[ok].to_numpy(), gbm())})
    return pd.DataFrame(rows)


def dispersion(now: pd.DataFrame) -> pd.DataFrame:
    """Within-category spread of the outcomes against the spread across all banks (robust: IQR)."""
    iqr = lambda s: s.quantile(0.75) - s.quantile(0.25)
    out = now.groupby("category").agg(banks=("cert", "size"),
                                      roa_median=("roa_pretax", "median"), roa_iqr=("roa_pretax", iqr),
                                      eff_median=("efficiency_ratio", "median"), eff_iqr=("efficiency_ratio", iqr),
                                      median_assets=("assets", "median"))
    out.loc["All banks"] = [len(now), now["roa_pretax"].median(), iqr(now["roa_pretax"]),
                            now["efficiency_ratio"].median(), iqr(now["efficiency_ratio"]), now["assets"].median()]
    out["roa_iqr_vs_all"] = out["roa_iqr"] / iqr(now["roa_pretax"])
    out["eff_iqr_vs_all"] = out["eff_iqr"] / iqr(now["efficiency_ratio"])
    return out.reset_index().sort_values("banks", ascending=False)


# --------------------------------------------------------------------------- 4. reliability
def sensitivity(prof: pd.DataFrame, base: pd.DataFrame) -> pd.DataFrame:
    p = prof[prof["quarter"] == QUARTER]
    b = base.set_index("cert")
    rows = []
    for name, values in SENSITIVITY.items():
        for v in values:
            m, _ = c.main_lines(p, dict(c.PARAMS, **{name: v}))
            m = m.set_index("cert").reindex(b.index)
            cat = category(m.reset_index()).set_axis(m.index)
            rows.append({"parameter": name, "starting_value": c.PARAMS[name], "value": v,
                         "specialist_or_fee_based": int((m["group"] != "diversified").sum()),
                         "category_changed": (cat != b["category"]).mean(),
                         "group_changed": (m["group"] != b["group"]).mean(),
                         "main_families_changed": (m["main_families"] != b["main_families"]).mean(),
                         "dominant_line_changed": (m["dominant_line"] != b["dominant_line"]).mean()})
    return pd.DataFrame(rows)


def year_agreement(main: pd.DataFrame) -> pd.DataFrame:
    a = main[main["quarter"] == YEAR_AGO].set_index("cert")
    b = main[main["quarter"] == QUARTER].set_index("cert")
    both = a.index.intersection(b.index)
    ca, cb = category(a.loc[both].reset_index()).to_numpy(), category(b.loc[both].reset_index()).to_numpy()
    fa, fb = fine_category(a.loc[both].reset_index()).to_numpy(), fine_category(b.loc[both].reset_index()).to_numpy()
    return pd.DataFrame([{"from": YEAR_AGO, "to": QUARTER, "banks": len(both), "labelling": "category",
                          "same": (ca == cb).mean(), "kappa": cohen_kappa_score(ca, cb)},
                         {"from": YEAR_AGO, "to": QUARTER, "banks": len(both), "labelling": "fine category",
                          "same": (fa == fb).mean(), "kappa": cohen_kappa_score(fa, fb)}])


def transitions(main: pd.DataFrame) -> pd.DataFrame:
    a = main[main["quarter"] == YEAR_AGO].set_index("cert")
    b = main[main["quarter"] == QUARTER].set_index("cert")
    both = a.index.intersection(b.index)
    t = pd.crosstab(category(a.loc[both].reset_index()).rename(f"category {YEAR_AGO}"),
                    category(b.loc[both].reset_index()).rename(f"category {QUARTER}"))
    return t


# --------------------------------------------------------------------------- face validity
def profiles_by_category(now: pd.DataFrame, mats: dict) -> pd.DataFrame:
    """Median profile of each category: what the label means in balance-sheet terms."""
    f = mats["families"].copy()
    f["loans"] = f[["Residential", "Commercial real estate", "Business", "Agriculture", "Consumer",
                    "Financial and other lending"]].sum(axis=1)
    f = f.join(mats["funding"][["f_nib", "f_equity", "f_borrow"]]).join(
        mats["revenue"][["r_nii", "r_fid", "r_mtg", "r_other"]])
    d = now.set_index("cert")[["category", "assets"]].join(f)
    cols = ["assets", "loans", "Securities", "Liquidity", "Other", "f_nib", "f_equity", "f_borrow", "r_nii", "r_fid",
            "r_mtg", "r_other"]
    out = d.groupby("category")[cols].median()
    out.insert(0, "banks", d.groupby("category").size())
    return out.reset_index().sort_values("banks", ascending=False)


def odd_cases(now: pd.DataFrame, mats: dict) -> pd.DataFrame:
    """Banks whose label the indicators contradict: off-balance-sheet card, servicing or custody
    businesses that the asset mix cannot see."""
    ind = mats["indicator"]
    d = now.set_index("cert")[["name", "assets", "category"]].join(
        ind[["i_card_lines", "i_serviced", "i_fid_assets", "i_securitized"]])
    flags = []
    for col, thr, what in [("i_card_lines", 1.0, "unused card lines above total assets"),
                           ("i_serviced", 1.0, "loans serviced for others above total assets"),
                           ("i_fid_assets", 10.0, "fiduciary and custody assets above 10x total assets"),
                           ("i_securitized", 0.25, "securitized loans outstanding above 25% of assets")]:
        x = d[d[col] >= thr].assign(signal=what, value=lambda t: t[col])
        flags.append(x[["name", "assets", "category", "signal", "value"]])
    out = pd.concat(flags).reset_index()
    out["label_reflects_it"] = (
        ((out["signal"].str.startswith("unused card")) & out["category"].str.contains("Consumer"))
        | ((out["signal"].str.startswith("loans serviced")) & out["category"].str.contains("r_mtg"))
        | ((out["signal"].str.startswith("fiduciary")) & out["category"].str.contains("r_fid"))
        | ((out["signal"].str.startswith("securitized")) & out["category"].str.contains("r_mtg|r_secz")))
    return out.sort_values(["signal", "assets"], ascending=[True, False])


def bank_age(now: pd.DataFrame) -> pd.DataFrame:
    """Years since establishment (RIS structure file, ESTYMD), by category. New banks hold cash
    before they lend, so a cash-heavy label can reflect age rather than a business model."""
    mem = c.ris_members()
    r = mem[(mem["quarter"] == QUARTER) & (mem["file"] == "STRU")].iloc[0]
    e = c.read_member(r.zip, r.member, usecols=["CERT", "ESTYMD"])
    e = pd.DataFrame({"cert": pd.to_numeric(e["CERT"]), "established": pd.to_datetime(e["ESTYMD"], format="%Y%m%d",
                                                                                         errors="coerce")})
    d = now.merge(e, on="cert", how="left")
    d["age"] = (pd.Timestamp(c.quarter_end(QUARTER)) - d["established"]).dt.days / 365.25
    return d.groupby("category").agg(banks=("cert", "size"), median_age_years=("age", "median"),
                                     under_3_years=("age", lambda s: int((s < 3).sum())),
                                     share_under_3_years=("age", lambda s: (s < 3).mean())).reset_index()


# --------------------------------------------------------------------------- main
def main():
    prof, bq, main_t, fam = load()
    main_t = main_t.assign(category=category(main_t), fine_category=fine_category(main_t))
    now = main_t[main_t["quarter"] == QUARTER].merge(
        bq[bq["quarter"] == QUARTER][["cert", "name", "assets", "size_class", "specgrp", "roa_pretax",
                                      "efficiency_ratio", "class_trust"]], on="cert")
    mats = matrices(prof, fam, QUARTER)
    c.log(f"{len(now)} banks in {QUARTER}; {now['category'].nunique()} categories, "
          f"{now['fine_category'].nunique()} fine categories")

    conv = convergent(now)
    X = mats["families"]
    labels = {"category": now.set_index("cert")["category"], "fine_category": now.set_index("cert")["fine_category"],
              "top_family": now.set_index("cert")["top_family"].replace("", "none")}
    struct, ct, clusters = structural(X, labels)
    scan = k_scan(X)
    crit = criterion(now, mats, clusters)
    disp = dispersion(now)
    sens = sensitivity(prof, now)
    yr = year_agreement(main_t)
    trans = transitions(main_t)
    prof_cat = profiles_by_category(now, mats)
    odd = odd_cases(now, mats)
    age = bank_age(now)
    tax = (now.groupby(["group", "category"]).size().rename("banks").reset_index()
           .sort_values(["group", "banks"], ascending=[True, False]))

    for name, df in {"validity_taxonomy": tax, "validity_convergent": conv, "validity_structural": struct,
                     "validity_kmeans_crosstab": ct.reset_index(), "validity_k_scan": scan,
                     "validity_criterion": crit, "validity_dispersion": disp, "validity_sensitivity": sens,
                     "validity_year_agreement": yr, "validity_transitions": trans.reset_index(),
                     "validity_category_profiles": prof_cat, "validity_odd_cases": odd, "validity_age": age}.items():
        df.to_csv(OUT / f"{name}.csv", index=False)
    c.log(f"validity outputs written to {OUT}")


if __name__ == "__main__":
    main()
