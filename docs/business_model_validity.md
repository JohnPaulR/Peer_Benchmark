# Business-model categories and specialists: what they are and how valid they look

As of 2026Q3 · variable set v1 · review requested by JP, 16 December 2026

This report describes the categories the Stage 2 rules produce and tests whether they are valid:
whether they agree with existing classifications, whether they match the structure of the data,
whether they explain differences in performance, and whether they hold when a threshold or a quarter
changes. The parameters are at their starting values and none was tuned. The analysis is in
`analysis/business_model_validity.py`; its tables are in `outputs/2026Q3_v1/review/validity_*.csv`.

## 1. Summary

- **The lending specialists are valid.** Residential, Agriculture, Consumer (cards), Commercial real
  estate and Business specialists sit in tight, separate regions of the data, agree with FDIC's
  groups wherever the definitions are comparable, and keep their label year to year.
- **Fiduciary fee-based banks are valid as a class but not as a peer group.** They agree almost
  exactly with the trust class (κ = 0.98), but they range from custody utilities to wealth managers;
  their ROA spread is 22 times that of all banks.
- **Securities and Liquidity specialists are labels, not business models.** Each mixes several
  different kinds of bank: brokerage sweep banks and rural banks with surplus deposits; new banks,
  trust companies, card-programme banks and digital-asset banks. Liquidity specialists have the
  widest spread of results of any category, and 14 of the 45 are under three years old.
- **"Diversified" is a residual**, 84% of banks, and as varied as the industry. That is acceptable,
  because their peers are found by the main-family gate and the overlap score, not by the label.
- **Business models form a continuum, not clusters.** No number of clusters fits the asset mix
  clearly. A hard threshold therefore splits near-identical banks, and `SPECIALIST_SHARE` is the
  parameter that matters most: 0.45 or 0.55 in place of 0.50 changes the number of specialists by
  +46% or −30%.
- **The asset mix cannot see off-balance-sheet businesses:** loan servicing, custody, card
  programmes, banking-as-a-service. The indicators can; they should act as gates at Stage 3, as the
  build instructions allow.
- **As predictors of performance** (a held-out test, since earnings are deliberately left out of
  matching), the categories add little beyond size: size plus category explains 8–9% of the
  variance in pre-tax ROA and 10–12% in the efficiency ratio, 4–6 points more than size alone. That
  is about what FDIC's groups achieve, somewhat less than data-driven clusters of the same number,
  and far less than the full profile (34% and 40%). The categories
  should gate; the continuous score should rank.

## 2. The categories

Every bank gets one category in 2026Q3:

| Group | Category | Banks | Median assets | What the median bank looks like |
|---|---|---|---|---|
| Diversified | Diversified | 3,573 | $418M | Loans 68% of assets, securities 18%; net interest income 89% of revenue |
| Specialist | Residential | 206 | $212M | Loans 78%; few non-interest-bearing deposits (8% of funding) |
| Specialist | Securities | 156 | $191M | Securities 57%, loans 29% |
| Specialist | Commercial real estate | 62 | $700M | Loans 80% |
| Specialist | Agriculture | 55 | $155M | Loans 77% |
| Specialist | Liquidity | 45 | $72M | Cash 73%, loans 16%, equity 25% |
| Specialist | Business | 32 | $669M | Loans 80% |
| Specialist | Consumer | 17 | $9.3B | Loans 78%; other income 11% of revenue |
| Specialist | Financial and other lending | 2 | $16.2B | TriState Capital, Northpointe |
| Fee-based | Fiduciary (`r_fid`) | 85 | $66M | No loans; equity 80% of assets; fiduciary income 94% of revenue |
| Fee-based | Loan sales and servicing (`r_mtg`) | 32 | $587M | Loans 77%; this line 58% of revenue, net interest 34% |
| Fee-based | Deposit service charges (`r_svc`) | 2 | $346M | Two banks: Surety Bank and FSNB |

The 70 banks that are both asset specialists and fee-based are counted as fee-based. Source:
`validity_taxonomy.csv`, `validity_category_profiles.csv`.

## 3. Convergent validity: do the categories agree with existing classifications?

| Existing class | Rule-based label | Class banks | Rule banks | Both | Share of class flagged | Share of rule banks in class | Cohen's κ |
|---|---|---|---|---|---|---|---|
| Trust (trust powers, fiduciary income ≥ 40%) | Fee-based, `r_fid` | 82 | 85 | 82 | 100% | 96% | 0.98 |
| FDIC credit card | Consumer specialist, cards dominant | 9 | 8 | 8 | 89% | 100% | 0.94 |
| FDIC mortgage | Residential specialist | 312 | 215 | 191 | 61% | 89% | 0.71 |
| FDIC consumer | Consumer specialist, not cards | 33 | 11 | 10 | 30% | 91% | 0.45 |
| FDIC agricultural | Agriculture specialist | 903 | 55 | 55 | 6% | 100% | 0.09 |
| FDIC commercial | Business or CRE specialist | 2,399 | 94 | 94 | 4% | 100% | 0.03 |

- **Where the definitions are comparable, agreement is high** (trust, cards, mortgage: κ 0.71–0.98).
- **Where FDIC's threshold is lower, the rules flag a subset, and the subset is clean.** As I
  understand FDIC's definitions (from the Quarterly Banking Profile notes; not re-checked), an
  agricultural bank has farm loans above 25% of loans and a commercial lender has commercial loans
  above 25% of assets, against 50% of assets here. Every Agriculture, CRE and Business specialist is
  in the corresponding FDIC group. A low κ here measures the difference in threshold, not
  disagreement.
- The one FDIC card bank the rules miss is TCM Bank (Consumer 47%, just under 50%).

## 4. Structural validity: do the categories match the shape of the data?

Asset mixes (ten families including Other) are compared in Hellinger space: the square root of each
share, where Euclidean distance is the Hellinger distance between two mixes. The rule-based labels
are compared with k-means and Gaussian-mixture clusters of the same number of groups.

| Labelling | Groups | Silhouette, rule labels | Silhouette, k-means | Adjusted Rand, rule vs k-means | NMI, rule vs k-means |
|---|---|---|---|---|---|
| Category (diversified as one group) | 12 | 0.00 | 0.15 | 0.05 | 0.25 |
| Fine category (diversified split by top family) | 19 | 0.07 | 0.14 | 0.21 | 0.47 |
| Top family only | 10 | 0.12 | 0.15 | 0.22 | 0.39 |

- **There are no natural clusters to find.** The k-means silhouette is highest at two clusters
  (0.24) and falls steadily to 0.14 at twenty; the mixture model's BIC keeps improving up to about
  nineteen components. Bank business models vary continuously. (`validity_k_scan.csv`)
- **The specialist categories do line up with the data where they are lending lines.** In the
  12-cluster solution, 54 of 55 Agriculture specialists fall in one cluster, all 17 Consumer
  specialists in another, and 200 of 206 Residential specialists in two. (`validity_kmeans_crosstab.csv`)
- **They do not where they are cash or securities.** Securities specialists are split across three
  clusters. Liquidity specialists share a cluster with trust companies, because both hold little but
  cash and other assets.
- **The diversified residual drags the overall silhouette to zero.** Diversified banks are spread
  over every cluster. This is expected: the label means "no family above 50%", not a business model.

## 5. Criterion validity: do the categories explain differences in performance?

Earnings and efficiency are deliberately left out of matching, so they are a fair held-out test.
Each model predicts 2026Q3 pre-tax ROA or the efficiency ratio from size class plus a labelling,
scored by 5-fold cross-validated R². Two scales are shown: outcomes winsorized at the 1st and 99th
percentiles, and outcomes turned into normal scores (rank-based, so a few extreme banks cannot
dominate).

Cross-validated R², normal scores, fee-based banks left out (the robust case):

| Model | Pre-tax ROA | Efficiency ratio |
|---|---|---|
| Size class only | 0.04 | 0.06 |
| Size + group (diversified, specialist, fee-based) | 0.04 | 0.06 |
| Size + category | 0.08 | 0.10 |
| Size + fine category | 0.09 | 0.12 |
| Size + FDIC group | 0.08 | 0.12 |
| Size + k-means clusters, 12 | 0.11 | 0.15 |
| Size + k-means clusters, 19 | 0.12 | 0.15 |
| Gradient boosting on log assets + asset mix | 0.21 | 0.29 |
| Gradient boosting on log assets + asset, funding and revenue mix | 0.34 | 0.40 |

- With all banks and winsorized ROA, the category model reaches R² = 0.36. Almost all of that is
  the fiduciary fee-based banks, whose median ROA is 9.6% (on a balance sheet that is mostly
  equity). Left out, or on the rank scale, it falls to 0.05–0.13. The robust figures above are the
  ones to quote.
- **The categories carry real but limited information.** They do as well as FDIC's groups, slightly
  worse than clusters of the same size, and capture about a quarter of what the full profile can
  predict. Hard labels throw information away, which is the argument for using them only to gate,
  and for ranking peers by the continuous combined overlap, as the build instructions do.
- Funding and revenue mix add a great deal to the asset mix (0.21 → 0.34 for ROA), which supports
  arms M3 and M4 over M1 and M2.

**Spread of results within each category** (interquartile range relative to all banks; below 1
means more alike than banks in general):

| Category | Banks | ROA spread vs all banks | Efficiency spread vs all banks |
|---|---|---|---|
| Agriculture | 55 | 0.86 | 0.97 |
| Residential | 206 | 0.86 | 1.13 |
| Diversified | 3,573 | 0.90 | 0.90 |
| Securities | 156 | 1.13 | 1.27 |
| Fee-based, `r_mtg` | 32 | 1.48 | 0.70 |
| Consumer | 17 | 1.51 | 1.53 |
| Commercial real estate | 62 | 1.57 | 1.45 |
| Business | 32 | 2.19 | 1.86 |
| Liquidity | 45 | 5.25 | 8.96 |
| Fee-based, `r_fid` | 85 | 22.5 | 1.46 |

Agriculture and Residential specialists are more homogeneous than banks in general. Liquidity
specialists are the least homogeneous group in the industry.

## 6. Reliability: do the categories hold?

**Over time.** 96.3% of banks keep their category from 2025Q3 to 2026Q3 (κ = 0.87); 86.7% keep
their fine category (κ = 0.84). The largest flows are between Diversified and Securities (27 one way,
24 the other) and from Residential to Diversified (16). Residential (194 of 210) and CRE (57 of 65)
specialists keep their label most often; Liquidity specialists least (27 of 37). (`validity_transitions.csv`)

**Under small changes to a threshold** (a sensitivity check, not tuning; starting values unchanged):

| Parameter | Starting value | Tried | Specialist or fee-based banks (694 at start) | Banks whose category changes | Banks whose main families change |
|---|---|---|---|---|---|
| `SPECIALIST_SHARE` | 0.50 | 0.45 | 1,011 | 7.4% | 0% |
| | | 0.55 | 489 | 4.8% | 0% |
| `LINE_DOMINANCE` | 0.60 | 0.50 / 0.70 | 694 | 0% (dominant line changes for 2.2% / 1.6%) | 0% |
| `FEE_SHARE` | 0.40 | 0.35 / 0.45 | 708 / 687 | 0.4% / 0.2% | 0% |
| `MAIN_COVERAGE` | 0.60 | 0.50 / 0.70 | 694 | 0% | 43% / 24% |
| `MAIN_MIN` | 0.10 | 0.05 / 0.15 | 694 | 0% | 0.6% / 18% |

- `SPECIALIST_SHARE` decides who is a specialist, and 542 banks sit within five points of it. It is
  not in the sensitivity list of the build instructions (`GATE_RATIO`, `SIM_FLOOR`,
  `MAIN_COVERAGE`).
- `MAIN_COVERAGE` decides each bank's gate: moving it by ten points changes the main families of a
  quarter to two-fifths of all banks. It is already in the Stage 4 sensitivity list.
- `FEE_SHARE` and `LINE_DOMINANCE` barely matter.

## 7. Face validity: cases the rules get wrong

**Off-balance-sheet businesses.** The indicators reveal businesses the asset mix cannot see. Of the
banks with a strong indicator signal, the share whose category reflects it:

| Signal | Banks | Category reflects it | Examples it misses |
|---|---|---|---|
| Fiduciary and custody assets above 10× total assets | 95 | 81 | Charles Schwab Trust Bank and Principal Bank (labelled Securities); Stifel Bank (Diversified) |
| Loans serviced for others above total assets | 41 | 10 | KeyBank (3.2×), PNC, Arvest, Merchants Bank of Indiana, Union Savings Bank |
| Unused card lines above total assets | 17 | 6 | Credit First (285×, labelled Liquidity), First National Bank of Omaha, TD Bank USA (labelled Securities), John Deere Financial (Agriculture) |
| Securitized loans above 25% of assets | 14 | 4 | CFG Bank, Happen Bank, FirstBank |

For the large diversified banks (JPMorgan and Citi hold custody assets above 10× their balance sheet)
the miss is harmless: they are universal banks. For the smaller ones it is not: a servicer or a
card-programme bank will be matched on its balance sheet alone. A related case: Credit One Bank
holds 74% of its assets in card loans but is labelled fee-based on loan sales (`r_mtg`, 50% of
revenue), because fee-based wins when a bank is both. (`validity_odd_cases.csv`)

**What sits inside the weak categories:**

- **Securities (156):** brokerage sweep banks (Charles Schwab Bank, Schwab Premier, Ameriprise,
  Schwab Trust), card or custody banks whose business is elsewhere (TD Bank USA, Principal), and
  small rural banks with more deposits than loan demand (30% are in FDIC's agricultural group).
- **Liquidity (45):** trust companies (Deutsche Bank Trust Company Americas, Wells Fargo Delaware
  Trust Company, U.S. Bank Trust National Association), digital-asset and payments banks (Erebor, Varo, Texas Exchange Bank), a card
  programme bank (Credit First), and new banks: 14 of the 45 are under three years old, against 8
  of 3,573 diversified banks. (`validity_age.csv`)
- **Fiduciary fee-based (85):** custody banks (State Street, BNY Mellon, Northern Trust), a
  market utility (The Depository Trust Company), brokerage and fund-family trust companies (Edward
  Jones Trust, Vanguard National Trust, Fidelity Personal Trust), payroll trust banks (ADP,
  Paycom, Dayforce) and community trust companies. Their
  ROA is measured on balance sheets that are mostly equity.

## 8. My assessment

1. **Keep the rules as the gate; do not use the categories as peer groups.** They are reliable and
   agree with what we know for the lending specialists, but they compress a continuous space and
   keep only part of its information. The build instructions already use them this way: they decide
   what a candidate must hold, and the combined overlap ranks.
2. **Treat Securities and Liquidity specialists as "no clear lending model", not as specialists.**
   Under Rule 5 they currently climb the size ladder like a card bank does. For most of them the
   ladder adds banks of very different size without making peers more alike. This is a rule change
   and your call; the alternative is to keep the rule and show them as a separate group in Stage 4,
   which I recommended at the Stage 2 gate.
3. **Use the indicators as gates at Stage 3**, as the build instructions allow: a target whose
   servicing, custody or card lines exceed its total assets should require candidates to show the
   same activity (for example at least half the target's ratio, on a log scale). That would catch
   the off-balance-sheet businesses in section 7.
4. **Add `SPECIALIST_SHARE` (0.45 and 0.55) to the Stage 4 sensitivity runs.** It is the threshold
   that moves the most banks.
5. **Flag new banks.** RIS carries the establishment date (`ESTYMD`). A bank under three years old
   should be flagged in the review pack, since its balance sheet reflects its age, not its model.
6. **Fix the two code-review findings first.** Done: a bank whose net revenue over the year is
   zero or less now has no revenue mix (Union County Savings Bank moved from fee-based to Securities
   specialist), and a bank with no main family and no fee line is passed by no other bank. The
   figures in this report are from the run after the fixes.

Points 1 to 5 change the rules or the evaluation plan, so they are your decision at a gate. None
has been changed.

## 9. Method notes

- Silhouette and clustering use all 4,267 banks, the ten asset families (Other included), and a
  fixed random seed (`common.SEED`). k-means uses 20 starts (10 in the scan over k); the Gaussian
  mixture is diagonal.
- Criterion models: ordinary least squares on dummy variables, and scikit-learn's
  HistGradientBoostingRegressor (300 iterations, learning rate 0.05) for the upper bound. The
  revenue mix of the 16 banks without income history is coded −1 in the boosting models only.
- Cross-validated R² moves by up to about 0.02 between runs when the sample changes slightly (moving
  one bank between categories reshuffles the folds), so differences smaller than that are noise.
- κ is Cohen's kappa on the yes/no flags; the adjusted Rand index and normalized mutual information
  compare whole partitions.
- Outcomes are FDIC's pre-tax ROA (`ROAPTX`) and efficiency ratio (`EEFFR`) for 2026Q3.
