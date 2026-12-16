# Variable review: coverage, distribution by size, and fitness for purpose

As of 2026Q3 · variable set v1 · review requested by JP, 16 December 2026

This review covers every variable the prototype uses: the 51 profile variables in
`config/business_model_map.csv` and the 69 RIS source fields they are built from. For each it shows
how many banks have a value, how the values spread across bank sizes, and whether the variable does
the job the build instructions give it. Nothing upstream was changed. The figures and tables are
produced by `analysis/variable_review.py` into `outputs/2026Q3_v1/review/`.

## 1. Summary

- **Coverage is not the problem.** All 23 asset and 10 funding variables have a value for every bank.
  The revenue mix is missing only for the 16 banks with under a year of income history. The two
  revenue lines not collected on the 051 (`r_trade`, `r_secz`) are blank there, not zero.
- **Size is the problem.** Most variables are non-zero for almost every bank above $1 billion and for
  far fewer below $100 million. Thirteen variables (not counting the two roll-up lines and the basis
  flag) are non-zero for under a third of banks, and most are large-bank activities: cards, loans
  to financial institutions, leases, trading, repo, subordinated debt, foreign deposits,
  securitization, fiduciary assets, loans held for sale. Composition itself changes with size (figures 1–4). A
  similarity score on these shares therefore partly measures size, even before the size band.
- **Five variables need a change before Stage 3** (section 4): `r_mtg` is not mortgage banking;
  `r_other` hides card interchange and fintech programme fees; `i_offices` and
  `i_uninsured_reported` are size measures; and the three ratio indicators with extreme tails need
  a log scale before any comparison.
- **Four variables carry almost no information** and could be merged: `f_subdebt` (1.3% of banks),
  `f_foreign` (0.7%), `r_secz` (2.3% where collected) and `i_securitized` (2.9%).
- **Three pairs rank banks alike** (Spearman ρ ≥ 0.70): `a_con_card` with `i_card_lines` (0.90),
  `a_ag_land` with `a_ag_prod` (0.87), `i_fid_assets` with `r_fid` (0.74). None is a problem for
  the overlap score, since indicators are not part of it, but `i_card_lines` adds little except for
  card banks that hold few of their own receivables.

## 2. How to read the tables

- Values are 2026Q3 four-quarter profiles, as matching will use them. Asset lines are shares of
  gross assets; funding lines are shares of total assets; revenue lines are shares of trailing
  four-quarter revenue, floored at zero; indicators are as defined in the mapping file.
- Size classes are total assets: under $100 million (568 banks), $100 million–$1 billion (2,646),
  $1–10 billion (896), $10–100 billion (124), $100 billion and over (33).
- "With a value" counts a reported zero as a value; rolled-up and missing lines are not values.
- Spearman ρ is the rank correlation of the variable with log total assets across all banks. Above
  about 0.3 in absolute value, size explains a noticeable part of the ranking.
- Full tables, including every quarter, are in `outputs/2026Q3_v1/review/variables.csv`,
  `variables_by_size.csv`, `variable_coverage_by_quarter.csv` and `source_fields.csv`.

## 3. Coverage and size dependence of every variable

Share of banks with a value; of those, share with a non-zero value, overall and by size class;
and the rank correlation with size.

| Variable | With a value | Non-zero (of banks with a value) | Non-zero <100M | Non-zero 100M-1B | Non-zero 1B-10B | Non-zero 10B-100B | Non-zero >=100B | Spearman ρ with log assets |
|---|---|---|---|---|---|---|---|---|
| `a_res_closed` | 100.0% | 96.1% | 86% | 98% | 97% | 94% | 91% | -0.05 |
| `a_res_heloc` | 100.0% | 76.8% | 37% | 80% | 91% | 86% | 82% | +0.32 |
| `a_res_unsplit` | 100.0% | 0.0% | 0% | 0% | 0% | 0% | 0% | n/a |
| `a_cre_multi` | 100.0% | 82.2% | 38% | 87% | 96% | 92% | 88% | +0.51 |
| `a_cre_constr` | 100.0% | 91.2% | 65% | 95% | 96% | 89% | 85% | +0.34 |
| `a_cre_nonown` | 100.0% | 92.7% | 72% | 96% | 97% | 91% | 88% | +0.48 |
| `a_bus_ci` | 100.0% | 95.0% | 82% | 97% | 97% | 94% | 91% | +0.21 |
| `a_bus_ownocc` | 100.0% | 91.7% | 70% | 95% | 96% | 88% | 82% | +0.30 |
| `a_ag_land` | 100.0% | 80.4% | 75% | 84% | 76% | 70% | 64% | -0.25 |
| `a_ag_prod` | 100.0% | 70.1% | 69% | 73% | 63% | 66% | 61% | -0.24 |
| `a_con_card` | 100.0% | 16.3% | 5% | 13% | 28% | 41% | 79% | +0.24 |
| `a_con_auto` | 100.0% | 85.7% | 79% | 90% | 80% | 71% | 70% | -0.30 |
| `a_con_other` | 100.0% | 94.4% | 86% | 96% | 95% | 92% | 88% | -0.15 |
| `a_con_unsplit` | 100.0% | 0.0% | 0% | 0% | 0% | 0% | 0% | n/a |
| `a_fin_inst` | 100.0% | 18.2% | 2% | 12% | 34% | 87% | 97% | +0.38 |
| `a_fin_lease` | 100.0% | 16.3% | 8% | 14% | 23% | 54% | 67% | +0.19 |
| `a_fin_other` | 100.0% | 82.1% | 62% | 84% | 88% | 92% | 100% | +0.26 |
| `a_sec_mbs` | 100.0% | 85.9% | 62% | 87% | 95% | 98% | 100% | +0.21 |
| `a_sec_muni` | 100.0% | 81.8% | 65% | 84% | 85% | 78% | 82% | -0.11 |
| `a_sec_other` | 100.0% | 92.2% | 82% | 93% | 96% | 98% | 100% | -0.12 |
| `a_liq` | 100.0% | 99.9% | 99% | 100% | 100% | 100% | 100% | -0.33 |
| `a_trade` | 100.0% | 4.7% | 0% | 1% | 11% | 42% | 79% | +0.29 |
| `a_other` | 100.0% | 100.0% | 100% | 100% | 100% | 100% | 100% | +0.21 |
| `f_nib` | 100.0% | 97.6% | 89% | 99% | 99% | 98% | 100% | -0.05 |
| `f_ib_nonmat` | 100.0% | 98.0% | 90% | 99% | 99% | 100% | 100% | +0.32 |
| `f_time_small` | 100.0% | 97.3% | 89% | 99% | 98% | 97% | 97% | -0.22 |
| `f_time_large` | 100.0% | 96.7% | 87% | 98% | 98% | 94% | 94% | -0.07 |
| `f_foreign` | 100.0% | 0.7% | 0% | 0% | 1% | 6% | 52% | +0.13 |
| `f_repo` | 100.0% | 26.1% | 14% | 24% | 33% | 60% | 82% | +0.19 |
| `f_borrow` | 100.0% | 62.7% | 31% | 62% | 78% | 89% | 100% | +0.27 |
| `f_subdebt` | 100.0% | 1.3% | 0% | 0% | 1% | 15% | 70% | +0.18 |
| `f_equity` | 100.0% | 100.0% | 100% | 100% | 100% | 100% | 100% | -0.14 |
| `f_other` | 100.0% | 100.0% | 100% | 100% | 100% | 100% | 100% | +0.33 |
| `r_nii` | 99.6% | 99.9% | 100% | 100% | 100% | 100% | 100% | -0.32 |
| `r_svc` | 99.6% | 96.4% | 86% | 98% | 97% | 94% | 88% | +0.06 |
| `r_fid` | 99.6% | 35.8% | 15% | 30% | 58% | 72% | 79% | +0.35 |
| `r_mtg` | 99.6% | 52.5% | 18% | 49% | 79% | 81% | 73% | +0.39 |
| `r_trade` | 23.5% | 10.5% | 0% | 1% | 9% | 35% | 70% | +0.41 |
| `r_ins` | 99.6% | 33.7% | 18% | 32% | 45% | 63% | 45% | +0.19 |
| `r_secz` | 23.5% | 2.3% | 0% | 2% | 1% | 5% | 15% | +0.10 |
| `r_other` | 99.6% | 97.6% | 92% | 99% | 98% | 98% | 97% | +0.29 |
| `i_fid_assets` | 99.7% | 23.3% | 14% | 18% | 36% | 60% | 73% | +0.24 |
| `i_card_lines` | 100.0% | 18.2% | 5% | 14% | 32% | 50% | 79% | +0.28 |
| `i_securitized` | 100.0% | 2.9% | 1% | 2% | 3% | 26% | 61% | +0.16 |
| `i_hfs` | 100.0% | 32.8% | 4% | 25% | 65% | 85% | 88% | +0.48 |
| `i_serviced` | 100.0% | 35.2% | 8% | 29% | 61% | 84% | 82% | +0.39 |
| `i_brokered` | 98.6% | 50.4% | 21% | 47% | 70% | 85% | 100% | +0.32 |
| `i_uninsured` | 98.6% | 99.8% | 99% | 100% | 100% | 100% | 100% | +0.40 |
| `i_dep_per_office` | 99.9% | 98.6% | 93% | 99% | 99% | 100% | 100% | +0.61 |
| `i_offices` | 100.0% | 99.9% | 100% | 100% | 100% | 100% | 100% | +0.74 |
| `i_uninsured_reported` | 100.0% | 23.0% | 0% | 0% | 91% | 100% | 100% | +0.73 |

**Distribution by size class.** Median / 75th percentile in each size class, and the 99th
percentile and maximum across all banks.

| Variable | <100M | 100M-1B | 1B-10B | 10B-100B | >=100B | 99th pct, all | Max, all |
|---|---|---|---|---|---|---|---|
| `a_res_closed` | 11.4% / 27.0% | 16.4% / 25.9% | 12.9% / 21.5% | 12.1% / 16.7% | 8.6% / 11.9% | 66.2% | 85.0% |
| `a_res_heloc` | 0.0% / 0.5% | 1.0% / 2.6% | 1.6% / 3.1% | 1.3% / 2.8% | 0.5% / 1.8% | 10.1% | 33.6% |
| `a_res_unsplit` | 0.0% / 0.0% | 0.0% / 0.0% | 0.0% / 0.0% | 0.0% / 0.0% | 0.0% / 0.0% | 0.0% | 0.0% |
| `a_cre_multi` | 0.0% / 0.6% | 1.4% / 3.4% | 3.8% / 6.9% | 4.2% / 7.2% | 1.1% / 2.2% | 24.4% | 79.0% |
| `a_cre_constr` | 0.6% / 2.4% | 3.5% / 6.7% | 4.9% / 7.9% | 3.8% / 5.7% | 0.6% / 1.7% | 18.2% | 66.4% |
| `a_cre_nonown` | 1.5% / 4.4% | 6.7% / 12.5% | 13.3% / 18.8% | 11.3% / 15.7% | 2.2% / 3.4% | 34.1% | 71.9% |
| `a_bus_ci` | 4.3% / 8.2% | 5.8% / 9.2% | 7.2% / 12.2% | 9.7% / 14.2% | 11.0% / 16.6% | 33.2% | 68.1% |
| `a_bus_ownocc` | 1.7% / 4.9% | 6.8% / 11.0% | 8.3% / 11.3% | 6.3% / 9.6% | 0.9% / 3.2% | 26.9% | 45.7% |
| `a_ag_land` | 3.2% / 10.1% | 2.6% / 9.2% | 0.3% / 2.7% | 0.0% / 0.6% | 0.0% / 0.1% | 29.5% | 49.1% |
| `a_ag_prod` | 1.8% / 10.7% | 0.6% / 4.9% | 0.0% / 1.0% | 0.0% / 0.3% | 0.0% / 0.1% | 31.4% | 81.9% |
| `a_con_card` | 0.0% / 0.0% | 0.0% / 0.0% | 0.0% / 0.0% | 0.0% / 0.1% | 0.5% / 3.1% | 1.8% | 76.9% |
| `a_con_auto` | 0.8% / 2.0% | 0.4% / 1.1% | 0.1% / 0.4% | 0.0% / 0.4% | 0.4% / 2.9% | 11.7% | 74.3% |
| `a_con_other` | 1.0% / 1.9% | 0.6% / 1.4% | 0.4% / 1.1% | 0.5% / 1.6% | 0.5% / 3.5% | 14.2% | 90.7% |
| `a_con_unsplit` | 0.0% / 0.0% | 0.0% / 0.0% | 0.0% / 0.0% | 0.0% / 0.0% | 0.0% / 0.0% | 0.0% | 0.0% |
| `a_fin_inst` | 0.0% / 0.0% | 0.0% / 0.0% | 0.0% / 0.2% | 1.0% / 3.7% | 6.5% / 8.4% | 9.5% | 52.0% |
| `a_fin_lease` | 0.0% / 0.0% | 0.0% / 0.0% | 0.0% / 0.0% | 0.0% / 0.6% | 0.2% / 1.1% | 3.9% | 24.1% |
| `a_fin_other` | 0.0% / 0.2% | 0.1% / 0.5% | 0.2% / 1.0% | 1.0% / 2.5% | 3.2% / 5.5% | 6.4% | 51.9% |
| `a_sec_mbs` | 1.1% / 8.5% | 5.2% / 11.1% | 7.1% / 11.4% | 10.7% / 14.6% | 12.8% / 16.1% | 39.3% | 73.4% |
| `a_sec_muni` | 1.8% / 9.3% | 3.7% / 9.4% | 1.5% / 4.8% | 0.4% / 2.1% | 0.0% / 0.5% | 32.4% | 63.6% |
| `a_sec_other` | 6.6% / 17.3% | 3.8% / 8.5% | 2.8% / 5.8% | 2.8% / 5.1% | 6.1% / 14.0% | 49.7% | 94.3% |
| `a_liq` | 14.2% / 23.3% | 7.5% / 12.0% | 5.8% / 9.5% | 4.5% / 7.1% | 9.3% / 16.0% | 73.7% | 100.0% |
| `a_trade` | 0.0% / 0.0% | 0.0% / 0.0% | 0.0% / 0.0% | 0.0% / 0.1% | 0.3% / 1.9% | 0.5% | 54.8% |
| `a_other` | 3.7% / 5.8% | 4.4% / 5.8% | 5.1% / 6.3% | 7.1% / 8.5% | 8.6% / 10.1% | 20.4% | 100.0% |
| `f_nib` | 18.9% / 25.8% | 18.0% / 23.9% | 16.6% / 22.2% | 18.7% / 23.4% | 15.3% / 19.0% | 45.6% | 88.2% |
| `f_ib_nonmat` | 33.1% / 40.3% | 38.3% / 45.8% | 44.2% / 50.8% | 48.2% / 53.0% | 50.7% / 58.1% | 70.8% | 94.0% |
| `f_time_small` | 18.5% / 26.1% | 18.2% / 24.4% | 13.7% / 20.1% | 8.6% / 12.5% | 5.0% / 6.9% | 49.9% | 84.3% |
| `f_time_large` | 6.0% / 9.5% | 7.6% / 11.2% | 6.0% / 9.2% | 3.7% / 5.0% | 2.4% / 3.0% | 25.5% | 62.5% |
| `f_foreign` | 0.0% / 0.0% | 0.0% / 0.0% | 0.0% / 0.0% | 0.0% / 0.0% | 0.0% / 3.3% | 0.0% | 51.3% |
| `f_repo` | 0.0% / 0.0% | 0.0% / 0.0% | 0.0% / 0.2% | 0.1% / 0.7% | 0.2% / 1.6% | 8.2% | 43.9% |
| `f_borrow` | 0.0% / 0.7% | 0.8% / 4.0% | 1.9% / 5.2% | 2.1% / 5.0% | 4.8% / 6.6% | 19.0% | 53.6% |
| `f_subdebt` | 0.0% / 0.0% | 0.0% / 0.0% | 0.0% / 0.0% | 0.0% / 0.0% | 0.3% / 0.5% | 0.2% | 9.2% |
| `f_equity` | 12.6% / 17.7% | 10.2% / 12.4% | 10.3% / 11.9% | 11.3% / 12.9% | 9.9% / 11.6% | 85.7% | 100.0% |
| `f_other` | 0.5% / 1.0% | 0.6% / 1.0% | 0.9% / 1.3% | 1.4% / 1.7% | 2.7% / 4.0% | 14.7% | 98.6% |
| `r_nii` | 92.4% / 95.7% | 89.9% / 93.4% | 85.7% / 90.1% | 83.9% / 88.2% | 69.7% / 77.7% | 99.2% | 100.0% |
| `r_svc` | 1.7% / 3.0% | 2.1% / 3.5% | 2.1% / 3.4% | 2.8% / 4.2% | 3.2% / 4.7% | 12.5% | 71.1% |
| `r_fid` | 0.0% / 0.0% | 0.0% / 0.1% | 0.3% / 3.1% | 1.6% / 5.0% | 4.2% / 7.3% | 92.9% | 100.0% |
| `r_mtg` | 0.0% / 0.0% | 0.0% / 1.2% | 0.8% / 2.4% | 0.8% / 2.1% | 0.5% / 2.0% | 29.1% | 94.8% |
| `r_trade` | 0.0% / 0.0% | 0.0% / 0.0% | 0.0% / 0.0% | 0.0% / 0.1% | 1.4% / 5.2% | 5.4% | 30.2% |
| `r_ins` | 0.0% / 0.0% | 0.0% / 0.0% | 0.0% / 0.1% | 0.0% / 0.4% | 0.0% / 0.2% | 9.6% | 39.1% |
| `r_secz` | 0.0% / 0.0% | 0.0% / 0.0% | 0.0% / 0.0% | 0.0% / 0.0% | 0.0% / 0.0% | 0.1% | 10.7% |
| `r_other` | 3.1% / 5.7% | 5.1% / 7.5% | 6.4% / 9.0% | 6.9% / 9.4% | 12.9% / 18.2% | 42.4% | 98.5% |
| `i_fid_assets` | 0.0% / 0.0% | 0.0% / 0.0% | 0.0% / 13.7% | 6.7% / 32.2% | 38.2% / 1.05× | 156.22× | 34424.32× |
| `i_card_lines` | 0.0% / 0.0% | 0.0% / 0.0% | 0.0% / 0.2% | 0.0% / 1.2% | 3.1% / 11.0% | 7.6% | 285.42× |
| `i_securitized` | 0.0% / 0.0% | 0.0% / 0.0% | 0.0% / 0.0% | 0.0% / 0.0% | 0.0% / 1.4% | 5.3% | 2.01× |
| `i_hfs` | 0.0% / 0.0% | 0.0% / 0.0% | 0.0% / 0.2% | 0.1% / 0.4% | 0.3% / 0.5% | 8.5% | 51.4% |
| `i_serviced` | 0.0% / 0.0% | 0.0% / 2.8% | 2.0% / 11.5% | 4.9% / 15.0% | 4.8% / 32.2% | 98.5% | 29.77× |
| `i_brokered` | 0.0% / 0.0% | 0.0% / 3.5% | 1.9% / 8.1% | 3.5% / 8.3% | 4.4% / 9.1% | 38.1% | 99.8% |
| `i_uninsured` | 16.0% / 23.2% | 23.9% / 31.2% | 30.6% / 40.5% | 39.2% / 46.8% | 42.3% / 49.1% | 68.5% | 100.4% |
| `i_dep_per_office` | $34M / $52M | $65M / $97M | $112M / $190M | $202M / $1,758M | $549M / $42,487M | $4,968M | $245,177M |
| `i_offices` | 1 / 2 | 4 / 6 | 14 / 24 | 80 / 165 | 418 / 1,256 | 209 | 5,161 |
| `i_uninsured_reported` | 0.0% / 0.0% | 0.0% / 0.0% | 100.0% / 100.0% | 100.0% / 100.0% | 100.0% / 100.0% | 100.0% | 100.0% |

**Figures.** Median, interquartile range and 90th percentile across half-decade size bins:

- [Figure 1, asset mix](../outputs/2026Q3_v1/review/distribution_asset.png)
- [Figure 2, funding mix](../outputs/2026Q3_v1/review/distribution_funding.png)
- [Figure 3, revenue mix](../outputs/2026Q3_v1/review/distribution_revenue.png)
- [Figure 4, activity indicators](../outputs/2026Q3_v1/review/distribution_indicator.png)

What the figures show:

- **Small banks hold cash, securities, farm loans and equity.** Under $100 million the median bank
  holds 14% cash, 6.6% other securities and 12.6% equity, and farm lending is concentrated there.
  This is why a third of banks under $100 million are specialists, against 12–14% in the middle
  classes.
- **Mid-size banks are commercial real estate lenders.** Non-owner-occupied CRE has a median of 13%
  of assets at $1–10 billion and 1.5% under $100 million (ρ = +0.48); multifamily follows the same
  hump (ρ = +0.51).
- **The largest banks are different on almost every line.** Above $100 billion, CRE and farm lines
  fall away; loans to financial institutions (6.5% median), trading, repo, card lines and other
  income (12.9% of revenue) appear; net interest income falls to 70% of revenue.
- **Funding shifts from time deposits to non-maturity deposits with size.** Small time deposits fall
  from 18.5% to 5.0% of assets; non-maturity interest-bearing deposits rise from 33% to 51%.

## 4. Fitness for purpose, variable by variable

The test for each variable: does it measure the business it is meant to reveal, is it comparable
across forms and sizes, and does it add information? "Keep" means use as is. "Caveat" means use,
but know the limit. "Change" means a change is recommended before Stage 3. "Merge" means the
variable carries too little to stand alone.

**Asset mix** (share of gross assets)

| Variable | Verdict | Reason |
|---|---|---|
| `a_res_closed` | Keep | The core residential line: 96% of banks, almost no size gradient (ρ = −0.05). Defines 214 of the 215 Residential specialists. |
| `a_res_heloc` | Keep | Small (median 0.9%), rarely decisive, measured cleanly. |
| `a_res_unsplit`, `a_con_unsplit` | Keep | Zero for every bank in every quarter: both families always split fully. They exist only as roll-up targets, which the rules need. |
| `a_cre_multi`, `a_cre_constr`, `a_cre_nonown` | Keep | Clean, widely reported. Size-related (ρ 0.34–0.51) because CRE is a mid-size-bank business, which is a real business-model fact, not an artefact. |
| `a_bus_ci` | Keep | 95% of banks, mild size gradient. |
| `a_bus_ownocc` | Caveat | Owner-occupied CRE sits in Business, not CRE. Defensible (repayment comes from the business), but FDIC's commercial group counts it as real estate, so CRE specialist counts are lower than an FDIC reader expects. |
| `a_ag_land`, `a_ag_prod` | Keep | Clean. They rank banks alike (ρ = 0.87), which is fine within one family. |
| `a_con_card` | Keep | Non-zero for only 16% of banks and 4.5% of industry assets, but it is the line that identifies card banks: all 8 card specialists with a dominant line. |
| `a_con_auto` | Keep | Clean. |
| `a_con_other` | Caveat | Mixes student loans (Sallie Mae), personal loans, fintech-originated loans and loans under related plans. A Consumer specialist dominated by this line can be very different businesses. |
| `a_fin_inst` | Caveat | Medium confidence. Changes definition at 2024Q4 on the 031 (consolidated field starts), which moved about 40 banks by more than a point. Large-bank line: non-zero for 97% above $100 billion, 2% under $100 million. |
| `a_fin_lease` | Keep | Sparse (16%) but clean. |
| `a_fin_other` | Change (minor) | Medium confidence and a mixed bag: loans to municipalities, foreign governments and other loans, less loans to non-depository institutions. Municipal loans are a community-bank activity; the rest is large-bank. Consider moving municipal loans next to municipal securities, or to their own line. |
| `a_sec_mbs`, `a_sec_muni` | Keep | Clean. |
| `a_sec_other` | Caveat | Treasuries, agencies, asset-backed, corporate and equity securities together. For brokerage sweep banks (Schwab, Ameriprise) it is the business; for small rural banks it is surplus liquidity. One line cannot tell them apart, and 187 banks are Securities specialists. |
| `a_liq` | Caveat | Cash and fed funds sold. Above 50% of assets it marks four different situations: new banks not yet lent out, trust companies, card-programme banks whose receivables sit elsewhere, and payments or digital-asset banks. The variable is right; the label "Liquidity specialist" is not one business model (see the validity report). |
| `a_trade` | Keep | Clean; large-bank line. |
| `a_other` | Keep | Residual, reconciled to its named Call Report items. Its tail is trust companies whose assets are mostly "other". |

**Funding mix** (share of total assets)

| Variable | Verdict | Reason |
|---|---|---|
| `f_nib`, `f_time_small`, `f_time_large` | Keep | Clean, near-universal. |
| `f_ib_nonmat` | Keep | Medium confidence (interest-bearing less time deposits), but it closes. The largest funding line (45% of industry assets). |
| `f_foreign` | Merge | Non-zero for 31 banks, all on the 031; a structural zero elsewhere. Could fold into `f_ib_nonmat` or `f_other` without loss. |
| `f_repo`, `f_borrow` | Keep | Clean; size-related as expected. |
| `f_subdebt` | Merge | Non-zero for 1.3% of banks, never above 9.2% of assets, 99th percentile 0.2%. Fold into `f_borrow`. |
| `f_equity` | Caveat | Equity reflects capital policy as much as business model, and for trust companies (median 80% of assets) it only says the balance sheet is small. Floored at zero for the few banks with negative equity. |
| `f_other` | Keep | Residual, reconciled. |

**Revenue mix** (share of trailing-four-quarter revenue, floored at zero)

| Variable | Verdict | Reason |
|---|---|---|
| `r_nii` | Caveat | Universal. When it is negative it is floored at zero, which makes the remaining lines look larger than they are; Union County Savings Bank becomes "fee-based" this way (code review finding). |
| `r_svc` | Keep | Clean; no size gradient (ρ = +0.06). |
| `r_fid` | Caveat | Fiduciary income plus investment banking, advisory and brokerage fees (`IINVFEE`). The trust class agrees with it (82 of 85), but a broker-dealer-affiliated bank and a trust bank both score here. Consider splitting `IINVFEE` out. |
| `r_mtg` | Change | Servicing fees plus net gains on loan sales, for all loan types. It measures loan sales and servicing, not mortgage banking: Credit One (a card bank) is fee-based on it at 50%. Rename it "loan sales and servicing" in every report, and do not read a fee-based flag on it as "mortgage bank". |
| `r_trade` | Keep | Not collected on the 051 (blank there, correctly). Non-zero for 70% of the largest banks. |
| `r_ins` | Keep | Medium confidence; includes annuity sales fees. |
| `r_secz` | Merge | Positive for 2.3% of the banks that report it, never above 10.7%. Fold into `r_mtg` (it is income from selling and servicing loans) or into `r_other`. |
| `r_other` | Change | The residual: median 5.2%, rising to 12.9% above $100 billion, and 40% or more for 49 banks. It holds card interchange (American Express 64%), banking-as-a-service and programme fees (Green Dot 86%, Lead, Sutton, Thread) and servicer income (Cenlar 95%). These are business models the rules cannot see. Schedule RI-E itemizes the larger components of other noninterest income above a reporting threshold; whether RIS carries those items should be checked before Stage 3. |

**Activity indicators** (gates, tie-breakers and held-out checks; not part of any overlap)

| Variable | Verdict | Reason |
|---|---|---|
| `i_fid_assets` | Change (scale) | Non-zero for 23% of banks; ranges up to 34,424 times assets (The Depository Trust Company) and 156 times at the 99th percentile. Any use other than a yes/no gate needs a log scale. The December rule is right. |
| `i_card_lines` | Change (scale) | Ranks banks almost exactly like `a_con_card` (ρ = 0.90), so it adds information only where cards are off the balance sheet: Credit First (285 times assets), DSRM, John Deere Financial, First National Bank of Omaha. Use on a log scale. |
| `i_securitized` | Merge or drop | Non-zero for 2.9% of banks, and built from different fields on the 051. Little to gate on. |
| `i_hfs` | Keep | Loans held for sale. Size-related (ρ = +0.48), as mortgage origination is. |
| `i_serviced` | Change (scale) | Up to 29.8 times assets. Use on a log scale. Non-mortgage servicing is reported only above $10 million, so small values are not comparable across banks. |
| `i_brokered` | Keep | Clean; blank for banks without deposits. |
| `i_uninsured` | Caveat | The bank's own figure only at or above $1 billion; FDIC's estimate below. Differences across the $1 billion line are partly method. One value above 100% (a data quirk). |
| `i_dep_per_office` | Change (scale) | Ranges from $34 million (median, under $100 million) to $245 billion per office (Morgan Stanley). Size explains much of it (ρ = +0.61), but the extreme values are a real model: branchless sweep and card banks. Use on a log scale, compared within size band. |
| `i_offices` | Change | A count of offices is a size measure (ρ = +0.74), not a business model. `i_dep_per_office` already carries the branch-intensity signal. Drop it, or replace it with offices per $1 billion of deposits. |
| `i_uninsured_reported` | Change | Records the basis of `i_uninsured`. It is 0 below $1 billion and 1 above, so it is a size flag. Keep as metadata; never use it as a feature. |

## 5. Source fields

All 69 RIS fields used are present in 2026Q3. By form:

- **Blank by design** on some forms, and handled by the mapping: `DEPFOR` and `LNNDEPC` (031 only),
  `LNFG` (031 only), `IGLTRAD` and `ISECZ` (not on the 051), the securitization detail fields
  (`SZL*`, 031 or 031/041 only) and `SZLNTL` (051 only).
- **Fields reported only above a size threshold** show the same pattern as the lines: `DEPUNA`
  (0% non-zero below $1 billion, 91% at $1–10 billion), the fiduciary detail (`TTMA`, `TTNMA`,
  `TCSNMA`, non-zero for 3–4% of 051 filers), `SUBND` (0.1% of 051 filers).
- **No field is blank where it should be reported.** Every field used for a composition line is
  non-blank for 100% of banks on the forms that collect it.

Table: `outputs/2026Q3_v1/review/source_fields.csv` (label, lines using the field, non-blank and
non-zero share by form, non-zero share by size class).

## 6. What I recommend

**Status, 16 December 2026:** item 1 was approved and applied as variable set v2, with one change:
`r_secz` is folded into `r_other`, not `r_mtg`, because that is where the 051 already puts it. v2
also adds `i_unused_commit`. See `config/varset_changelog.md`. This report describes v1.

1. **Before Stage 3** (variable set v2, with a changelog entry):
   - rename `r_mtg` to "loan sales and servicing";
   - merge `f_subdebt` into `f_borrow`, and `r_secz` into `r_mtg`;
   - drop `i_offices` as a feature and keep `i_uninsured_reported` as metadata only;
   - state in the mapping file that `i_fid_assets`, `i_card_lines`, `i_serviced` and
     `i_dep_per_office` are compared on a log scale.
2. **Look into, then decide:** whether RIS carries the Schedule RI-E items of other noninterest
   income (interchange, programme fees). If it does, splitting `r_other` would give the rules a way to
   see card and fintech-partner models.
3. **Leave as is, but report it:** composition depends on size. Stage 4 should show the size
   distribution of peers for each arm, so that a gain in business-model similarity is not
   mistaken for a gain that comes only from matching size.

Items 1 and 2 change the variable set, which is your decision at a gate; nothing has been changed.
