# Stage 1 coverage: bank profiles

As of 2026Q3 · variable set v1 · gate report for JP

**Status: approved by JP on 15 December 2026, with the four decisions below.** Stage 2 follows in
`docs/stage2_specialists.md`.

**Variable set v2 (16 December 2026).** This report was written on v1 and is kept as the record of
the gate. v2 merges `f_subdebt` into `f_borrow`, folds `r_secz` into `r_other`, drops `i_offices` and
adds `i_unused_commit`; see `config/varset_changelog.md`. The current tables are regenerated in
`outputs/2026Q3_v2/stage1/`; the v1 tables this page cites stay in `outputs/2026Q3_v1/stage1/`.

## Decisions, 15 December 2026

| # | Question | Decision | Change made |
|---|---|---|---|
| 1 | Negative shares | Floor asset and funding lines at zero and rescale, as for revenue | `build_profiles` floors each line at each quarter-end. No share is negative any more. 166 asset and funding rows across the seven quarters (18 banks in 2026Q3) carry the `floored` flag. |
| 2 | Banks without a revenue mix | Keep in M0, M1 and M2; leave out of M3 and M4 | New flag `no_revenue_mix` in `bank_quarter.parquet` (16 banks in 2026Q3). Applies at Stage 3. |
| 3 | The 2024Q4 definition change | Leave the mapping as it is | None. The evaluation report will name it beside the year-over-year stability figures. |
| 4 | Variable set | Unchanged | None. `VARSET_ID` stays `v1`. |

Sections 1 to 7 are the report as it stood at the gate. The negative shares in sections 1, 3 and 4
describe the profiles before decision 1; the "every share lies between 0 and 1" test now passes
with no exceptions.

The full tables are in `outputs/2026Q3_v1/stage1/coverage_report.md`, which is regenerated on every
run. This page is the reviewed summary.

## 1. Summary

- Every bank has an asset mix and a funding mix. No asset or funding line had to be rolled up for
  any bank in any quarter.
- All but 16 of the 4,267 banks in 2026Q3 have a revenue mix. The 16 have fewer than four quarters
  of income history.
- Two revenue lines (`r_trade`, `r_secz`) are rolled into `r_other` for the 3,257 banks on the 051
  form, as decided at Stage 0. They are blank for those banks, not zero.
- The gross-assets denominator works: `a_other` is never negative. Synchrony's card share is 73.2%.
- A few shares are still negative: 9 in 2026Q3, of which 8 are rounding and 1 is a bank with
  negative equity (decision 1).
- The December rule for trust assets matters: 991 banks show fiduciary assets in the 2026Q3
  profile, against 394 if only the as-of quarter were read.
- All 32 tests pass. Two tests from the build instructions were restated because of the
  gross-assets decision ([section 4](#4-tests)).

## 2. What was built

| Item | Detail |
|---|---|
| Profile quarters | 2026Q3, 2025Q3, 2024Q3, 2023Q3 (evaluation) and 2025Q4, 2026Q1, 2026Q2 (for stability) |
| Source quarters | 2022Q3 to 2026Q3 |
| Banks | 4,267 in 2026Q3 (3,257 on the 051, 929 on the 041, 81 on the 031); 4,669 in 2023Q3 |
| Rows | 30,970 bank-quarters, 51 lines each |
| Asset and funding lines | Mean of the last four quarter-end shares |
| Revenue lines | Year-to-date turned into quarterly flows, four quarters summed, each line floored at zero, then shares |
| Indicators | Mean of the last four quarter-end values; `i_fid_assets` takes the December value |
| Labels | Seven specialty classes, size class, form, pre-tax ROA and efficiency ratio. None is a matching input. |

Files, in `outputs/2026Q3_v1/stage1/`:

- `profiles.parquet`: one row per bank, quarter and line, with value, amount, total, status,
  quarters used and a floored flag.
- `bank_quarter.parquet`: one row per bank and quarter, with name, form, assets, gross assets, size
  class, class labels, outcomes and flags.

The two parquet files (17 MB) are not committed; `python run_all.py` rebuilds them.

## 3. Coverage

**Reconciliation.** Every check holds for 100% of rows, against a tolerance of 0.5%:

| Check | Rows | Largest gap |
|---|---|---|
| Asset lines sum to gross assets | 77,338 bank-quarters | 0 |
| Funding lines sum to total assets | 77,338 | 0 |
| Revenue lines sum to operating revenue | 77,338 | 0 |
| `a_other` equals premises + OREO + investments + intangibles + other assets | 77,338 | 0.012% of gross assets |
| `f_other` equals trading liabilities + other liabilities | 77,338 | 0.011% of assets |
| Gross loans less allowance and unearned income equal net loans | 218,363 | 0 |

The first three hold by construction. The next two do not: they compare each residual with the
Call Report items it should consist of, so they show no line is missing.

**Lines that cannot be built.** Only two, both on the 051 and both expected:

| Line | Form | Status |
|---|---|---|
| `r_trade` | 051 | Rolled up into `r_other` for every filer |
| `r_secz` | 051 | Rolled up into `r_other` for every filer |

**Residual lines** (profile share, all seven quarters):

| Line | Form | Median | 99th percentile | Above 25% |
|---|---|---|---|---|
| `a_other` | 051 | 4.4% | 16% | 0.6% of rows |
| `a_other` | 041 | 5.0% | 20% | 0.7% |
| `a_other` | 031 | 7.3% | 85% | 5.5% |
| `f_other` | all | 0.6–2.2% | 11–25% | 0.3–1.2% |
| `r_other` | 051 | 5.3% | 36% | 2.0% |
| `r_other` | 041 | 6.3% | 47% | 3.9% |
| `r_other` | 031 | 9.9% | 98% | 12.3% |

The largest asset residuals are trust companies whose assets are almost all "other assets"
(UMB Bank and Trust 100%, Wellington Trust 95%, BlackRock Institutional Trust 84%). These are the
banks the fee-based rule in Stage 2 is meant to catch.

**Negative shares.** 85 composition shares are negative across the seven quarters, in three lines:

| Line | Rows | Banks | Lowest | Cause |
|---|---|---|---|---|
| `f_equity` | 39 | 20 | −6.4% | Negative equity. Real. |
| `a_sec_other` | 38 | 11 | −0.03% | FDIC's mortgage-backed total slightly above total securities. Rounding. |
| `f_ib_nonmat` | 8 | 3 | −0.1% | Time deposits slightly above interest-bearing deposits. |

In 2026Q3 there are 9: eight `a_sec_other` values below 0.01%, and Union County Savings Bank with
equity at −2.0% of assets. No share is above 1.

**Revenue.** Share of bank-quarters where a line's trailing-four-quarter amount was negative and
floored at zero:

| Line | Floored |
|---|---|
| `r_mtg` | 1.9% |
| `r_trade` | 1.6% of 031/041 filers |
| `r_other` | 1.1% |
| `r_ins` | 0.8% |
| `r_secz` | 0.6% of 031/041 filers |
| `r_nii`, `r_fid`, `r_svc` | 0.1% each |

In 2026Q3, 195 banks have at least one floored line.

**Banks without a full history, 2026Q3:**

| Case | Banks | Treatment |
|---|---|---|
| Fewer than four quarter-ends | 15 | Kept; asset and funding mix averaged over the quarters available |
| Fewer than four quarterly income flows | 16 | No revenue mix; flagged `short_history` |
| Trailing revenue not positive | 1 | Flagged. Its mix is built from its positive lines only, so net interest income is 0% (Union County Savings Bank) |

**Indicators, 2026Q3.** Share of banks with a value, and the size pattern that matters:

| Indicator | With a value | Note |
|---|---|---|
| `i_card_lines`, `i_hfs`, `i_securitized`, `i_serviced`, `i_offices` | 100% | |
| `i_dep_per_office` | 99.9% | Missing where a bank has no domestic office |
| `i_fid_assets` | 99.7% | Missing for 14 banks that did not file in December 2025 |
| `i_brokered`, `i_uninsured` | 98.6% | Missing for banks with no deposits; 93% under $100 million |

- **Uninsured deposits.** The figure is the bank's own report for 0% of banks under $100 million,
  0.3% at $100 million–$1 billion, 91% at $1–10 billion and 100% above. Elsewhere it is FDIC's
  estimate. The basis is in `bank_quarter.parquet` as `uninsured_reported`.
- **Trust assets.** Of the 892 banks with fiduciary income in 2026Q3, 500 would show zero fiduciary
  assets on the as-of quarter. Under the December rule 24 do.
- **Loans serviced.** `i_serviced` is non-zero for 29% of 051 filers, 54% of 041 filers and 64% of
  031 filers. One caveat, from my reading of the form and not checked against the instructions:
  the part of `ASTSERV` other than 1–4 family mortgages is reported only above $10 million.

**Breaks.** One definition change falls inside the evaluation window:

- **2024Q4:** industry share of `a_con_other` falls 27.5% and `a_fin_inst` rises 28.5% in one quarter.
  About 40 banks moved by more than one point of assets, mostly large ones (KeyBank, City National,
  Citizens, State Street). This matches the Call Report change to loans to nondepository financial
  institutions; I have not checked the instructions text.

The other flags are business events: borrowings and time deposits up in 2023Q1, subordinated debt
down in 2026Q3, insurance income down in 2024Q1.

**Specialty classes** (labels for checking, never inputs):

| Class | 2026Q3 | 2025Q3 | 2024Q3 | 2023Q3 | Source |
|---|---|---|---|---|---|
| Credit card | 9 | 9 | 10 | 10 | FDIC group |
| Agricultural | 903 | 955 | 1,000 | 1,020 | FDIC group |
| Mortgage | 312 | 317 | 319 | 318 | FDIC group |
| Commercial | 2,399 | 2,433 | 2,491 | 2,524 | FDIC group |
| Consumer | 33 | 33 | 41 | 39 | FDIC group |
| Bankers' bank | 11 | 11 | 11 | 11 | Schedule RC-O item 10, FFIEC bulk data |
| Trust | 82 | 87 | 84 | 78 | Trust powers exercised, fiduciary income ≥ 40% of revenue |

- Every bank in RIS was found in the FFIEC file in all seven quarters.
- 56 banks left item 10 blank in 2026Q3. They are recorded as unknown, not as "no". None has a
  bankers' bank deduction in RIS.
- Of the 85 banks whose `r_fid` share is at least 40% in 2026Q3, 82 are in the trust class. The
  overlap is expected: the class and the fee-based rule use nearly the same test.

**Synchrony Bank, 2026Q3 profile:**

| Line | Value |
|---|---|
| Credit cards (`a_con_card`) | 73.2% of gross assets |
| Liquidity (`a_liq`) | 12.8% |
| Other assets (`a_other`) | 4.5% |
| Net interest income (`r_nii`) | 95.7% of revenue |
| Unused card lines (`i_card_lines`) | 3.9 times assets |

Its card share is between 72.7% and 76.3% in all seven quarters.

## 4. Tests

The six Stage 1 tests in the build instructions, and how each came out:

| Test | Result |
|---|---|
| One row per bank and quarter | Pass. Also one row per bank, quarter and line. |
| Asset and funding lines sum to total assets within 0.5% for 99% of rows; revenue sums to operating revenue | Pass for 100% of rows. **Restated:** asset lines sum to gross assets, which less allowance and unearned income equal total assets. |
| Every share lies between 0 and 1 | **Not met in full.** 85 negative shares of 1.2 million, confined to the three lines above. The test asserts that and nothing more (decision 1). |
| Quarterly revenue flows sum to the year-to-date figure | Pass. Flows also match FDIC's quarterly fields in over 99% of rows. |
| Synchrony's credit card share is about 82% of assets | **Restated.** 82.6% of total assets at 2025Q4, as in the build instructions; 73.2% of gross assets in the profile. Both are tested. |
| No missing value has been turned into a zero | Pass, on a hand-built fixture and by re-evaluating every source formula at 2026Q3. |

Further tests cover the averaging rules on a hand-built fixture, the December rule against the
panel, the bankers' bank class (exactly the 11 banks) and the uninsured-deposit basis.

## 5. Decisions needed

**1. Negative shares.** 85 rows, 9 in 2026Q3.

- **Recommended: floor asset and funding lines at zero and rescale,** as the build instructions
  already do for revenue. One rule for all three blocks, and every share is then between 0 and 1.
- Or leave them. A negative share lowers a bank's overlap with every peer by that amount, which for
  the rounding cases is invisible and for negative equity is arguably right.

**2. Banks without a revenue mix** (16 in 2026Q3).

- **Recommended: keep them in the arms that use only assets (M0, M1, M2), and leave them out of M3
  and M4 as both targets and candidates,** counted in the coverage measure.
- Or score them in M3 and M4 on asset and funding overlap alone, with the weights rescaled.

**3. The 2024Q4 definition change.**

- **Recommended: leave the mapping as it is.** The lines are right under each period's definition.
  Year-over-year stability between 2024Q3 and 2025Q3 will show it for about 40 banks, and the
  evaluation report should say so.
- Or merge `a_con_other` into `a_fin_other` before 2024Q4, which hides the break but blurs a real
  line.

**4. Variable set.** This gate is where you revise it. Nothing in the coverage argues for a change,
but three lines carry almost no information and could be dropped or merged:

- `f_subdebt`: non-zero for 1% of banks, never above 10% of assets.
- `f_foreign`: non-zero for 31 banks.
- `r_secz`: positive for 23 banks, and rolled up on the 051.

A revision gets a new `VARSET_ID` and a changelog entry; Stages 0 and 1 then rerun in about two
minutes.

## 6. Carried forward

- M0, the production baseline in Stage 3, keeps loans ÷ total assets, since it reproduces today's
  method.
- Size classes stay at the starting edges.
- Who reviews the blind pack is still open (Stage 5).

## 7. Files and how to rerun

| File | Purpose |
|---|---|
| `01_profile.py` | Stage 1 script |
| `common.py` | Shared helpers, now including the panel build, the FFIEC download and `build_profiles` |
| `config/business_model_map.csv` | Approved mapping, with denominators and averaging rules |
| `config/specialty_classes.csv` | Class rules |
| `outputs/2026Q3_v1/stage1/coverage_report.md` | Full coverage tables; CSVs beside it |
| `tests/test_stage1.py` | 16 tests |

`python run_all.py` runs Stages 0 and 1. The FFIEC files (about 6 MB a quarter) download on first
run into `data/raw/ffiec/`.
