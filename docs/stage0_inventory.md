# Stage 0 inventory: RIS fields for the business-model profile

As of 2026Q3 · variable set v1 · gate report for JP

**Status: approved by JP on 15 December 2026, with the amendments below.** Sections 1 to 7 are the
report as written for the gate and describe the draft mapping. Stage 1 results are in
`docs/stage1_coverage.md`.

**Variable set v2 (16 December 2026).** This report was written on v1 and is kept as the record of
the gate. v2 merges `f_subdebt` into `f_borrow`, folds `r_secz` into `r_other`, drops `i_offices` and
adds `i_unused_commit`; see `config/varset_changelog.md`. The current tables are regenerated in
`outputs/2026Q3_v2/stage0/`; the v1 tables this page cites stay in `outputs/2026Q3_v1/stage0/`.

## Decisions, 15 December 2026

| # | Question | Decision | Change made |
|---|---|---|---|
| 1 | Loan-loss allowance in the asset mix | Divide by gross assets | New row `a_total` = `ASSET + LNATRES + UNINC`. `a_other` is now never negative. Synchrony's card share is 73.2% (79.5% on total assets). |
| 2 | Trust assets | Use the December value | `i_fid_assets` has averaging rule `december`. Banks with fiduciary assets in the 2026Q3 profile: 991, against 394 on the as-of quarter alone. |
| 3 | Loans serviced | `ASTSERV` on every form | `i_serviced` = `ASTSERV / ASSET`. No indicator is uncollected on the 051 any more. |
| 3 | Uninsured deposits | `DEPUNINS`, basis recorded | New flag `i_uninsured_reported` (1 = reported on RC-O, 0 = FDIC estimate). |
| 4 | Three revenue definitions | Confirmed as drafted | Notes updated; no formula change. |
| 5 | Insured branches of foreign banks (form 002) | Excluded | No change; they are dropped when the universe is built (17 filers in 2026Q3). |
| 5 | Bankers' banks | Schedule RC-O item 10 = yes, and a non-zero deduction in 10.a or 10.b | New file `config/specialty_classes.csv`. Source is the FFIEC bulk Call Report data, because RIS does not carry item 10. |
| 5 | Trust banks | Trust powers exercised and fiduciary income at least 40% of revenue | Same file. 82 banks in 2026Q3. |

Two structural changes to the mapping file follow from these:

- The three denominators are now rows in the file (`a_total`, `f_total`, `r_total`), not constants
  in code.
- A new column `agg` holds each line's averaging rule: `mean4`, `ttm`, `december` or `last`.

After the amendments the mapping has 51 lines (the 50 drafted plus the basis flag): 34 high
confidence, 17 medium, none low.

**Bankers' bank finding.** In 2026Q3, 15 banks answer yes to item 10. Eleven report a deduction and
are bankers' banks by name; they form the class. Four answer yes with a zero deduction and look
like ordinary community banks: Adams State Bank, G. W. Jones Exchange Bank, Heritage Bank Minnesota
and Milford Building and Loan Association. Pacific Coast Bankers' Bank answers no, so it is outside
the class. RIS fields `AVBBKDED` and `AVBBKDLM` equal items 10.a and 10.b for all 15.

`outputs/2026Q3_v1/stage0/evidence.md` has been regenerated on the amended mapping, so its closure
and line tables are on the gross-assets basis and differ from the draft figures quoted below.

## 1. Summary

- RIS can build every asset, funding and revenue line in the variable set, and eight of the nine
  indicators, for all three Call Report forms. The ninth, `i_serviced`, has no source on the 051.
- Of the 50 lines, 33 are high confidence, 15 medium and 2 low. Every medium and low line is listed with its
  reason in [section 4](#4-medium-and-low-confidence-mappings).
- The checks changed the draft in six places. The three that would have produced wrong numbers:
  - Equity securities are already inside the RIS securities total, so adding them double counts.
  - The field labelled "time deposits of $250,000 or less" is not that. It falls short of the
    true figure in 97% of rows, by a median of 8.5% of assets.
  - Annuity sales fees sit in the insurance total, not in the investment banking line.
- The largest open issue: loan lines are gross of the loan-loss allowance, so "other assets" goes
  negative for banks with a large allowance. Those are the card banks. Synchrony's residual is −3.8%
  of assets.
- All 36 accounting identities behave as predicted, and 260 of 260 values spot-checked against the
  FDIC API match.

## 2. The data

| Item | Finding |
|---|---|
| Location | FDIC RIS bulk download, `https://www.fdic.gov/foia/ris-data-bulk-download`. Six CSV zips, 1984–2026. |
| Used here | The two newest zips, 2016Q1–2026Q3, 43 quarters, 0.9 GB. Stored in `data/raw/ris/`, not committed. |
| Format | One folder per quarter (`ris2609/`), five CSV files: `FTS` (3,375 columns: balance sheet, year-to-date income, off-balance sheet), `CDI` (1,097: derived items, quarterly income), `RAT` (253: ratios), `STRU` (123: charter, offices), `MERG` (mergers, not used). |
| Grain | One row per bank (`CERT`) per quarter. 219,094 bank-quarters; 218,363 after dropping form 002. |
| Forms | `CALLFORM`. 2026Q3: 3,257 on the 051, 929 on the 041, 81 on the 031, 17 on the 002. The 051 starts 2017Q1. |
| History | The column set is identical in all 43 quarters: 4,833 fields, none added or dropped. A field that stops being collected stays as a blank column, so "the column exists" proves nothing; fill has to be checked. |
| Field names | FDIC mnemonics (`LNCRCD`), not Call Report line codes. One name covers all three forms. |
| Labels | SAS-format RIS files carry a label for all 4,833 fields. The FDIC API dictionary covers only 1,525 of them and lists three fields that are not in the bulk files (`TFRA`, `LNSOTHER`, `SCEQNFT`). |
| Latest quarter | 2026Q3 (file dated 14 November 2026). 4,267 banks in scope. |

Evaluation quarters under the build instructions are 2026Q3, 2025Q3, 2024Q3 and 2023Q3. With their
look-backs, Stage 1 needs 2022Q4 onward. The older four zips are not needed.

**Not in the repository:** the RC-C standardization framework (`structure_patterns.py`) and any
propensity score file. Per your decision the loan mappings are built from RIS directly and there is
no M0p arm.

**Existing specialty classes:** RIS has FDIC's asset concentration group, `SPECGRP`. It is not used
as an input. As a check, the draft asset families already recover it (median share of assets, 2026Q3):

| FDIC group | Banks | Family it should show | Median share |
|---|---|---|---|
| Credit card | 9 | Consumer (credit card line) | 81% (72%) |
| Agricultural | 903 | Agriculture | 28% |
| Mortgage lending | 312 | Residential | 55% |
| Commercial lending | 2,399 | Commercial real estate + Business | 24% + 19% |
| Consumer lending | 33 | Consumer | 24% |

`SPECGRP` has no trust-bank or bankers'-bank class. See decision 5.

## 3. What the checks found

Each check ran on every candidate field, by form and year. Full tables are in
`outputs/2026Q3_v1/stage0/evidence.md`.

**1. Exists and stable.** All fields exist in all quarters. Not informative on its own (see History).

**2. Defined.** Every field has a label. Four labels mislead:

| Field | Label suggests | Actually |
|---|---|---|
| `NIM` | Net interest margin | Dollars of net interest income (= `INTINC − EINTEXP`, 100% of rows) |
| `ITRADE` | Trading revenue | Interest income on trading assets. Trading revenue is `IGLTRAD`. |
| `NTRTMMED` | Time deposits of $250,000 or less | Something narrower; fails the time-deposit identity in 97% of rows |
| `SCEQ` | Equity securities | Blank since 2018. The live field is `SCEQFV`. |

**3 and 4. Fill, and what blank and zero mean.** This is the main finding. A blank or a zero in RIS
has four different meanings, and only the first is safe:

| Meaning | Example | How found | Treatment |
|---|---|---|---|
| True zero | `LNCRCD` = 0 for 84% of banks | Filled on every form, identities hold | Use as is |
| Blank = true zero | `DEPFOR`, `LNFG` on the 041/051 | `DEP = DEPDOM` in 100% of rows | Formula `0` on those forms |
| Blank = not collected | `IGLTRAD`, `ISECZ`, `MSRNRECE`, `SZLNRES` on the 051 | Noninterest income still adds up without them, so the amount sits in "other" | Roll up; never zero |
| Zero = below a reporting threshold | `DEPUNA` (uninsured deposits) | 93% of banks at $1–10 billion report it; 0.4% under $1 billion | Do not use as zero |
| Zero = not this quarter | `TTMA`, `TTNMA`, `TCSNMA` (trust assets) | On the 051, 18% of banks report in Q4, 3% in Q1 and Q3 | Carry December forward |

Counts of candidate fields by class (2022Q4 onward): on the 051, 33 are blank, 6 seasonal, 1
threshold; on the 041, 19 blank; on the 031, 9 blank.

The trust-asset case is material. Of 991 banks reporting fiduciary assets in 2025Q4, 601 show zero in
2026Q3, and 479 of those still book fiduciary income that quarter. Averaging the last four
quarter-ends, as the build instructions say, would cut those banks' indicator by three quarters.

**5. Accounting identities.** 36 identities, 24 expected to hold and 12 expected to fail. All 36
behaved as expected. The ones that settle a mapping:

- `ASSET` = cash + securities + fed funds sold + net loans + trading + premises + OREO + two
  investment items + intangibles + other assets, exactly, in 100% of rows. So the content of `a_other`
  is known, not a guess.
- Gross loans = the nine loan categories, exactly. `LNMUNI` and `LNDEP` are outside `LNOTHER`; loans to
  nondepository institutions are inside it. This fixes `a_fin_inst` and `a_fin_other`.
- `SC` = held-to-maturity + available-for-sale + equity securities − allowance. Equity securities are
  already in `SC`.
- Residential, consumer, construction and nonfarm nonresidential each split exactly into their lines
  on every form. No bank lacks line detail in 2016–2026, so the roll-up lines are always zero.
- Liabilities = deposits + repos + trading liabilities + other borrowings + subordinated debt + other,
  exactly. So `f_other` is trading liabilities plus other liabilities.
- Noninterest income = its twelve parts, exactly, treating the 051's blanks as zero. That proves
  trading, venture capital and securitization income on the 051 are inside other noninterest income.
- On the 031, real estate detail covers domestic offices only. Foreign-office real estate (`LNREFOR`)
  has no line detail.

**6. Closure.** Asset and funding lines plus their residual equal total assets by construction.
The residuals, as a share of the block total, all quarters:

| Block | Form | Median | 99th percentile | Below −0.5% | Above 25% |
|---|---|---|---|---|---|
| Asset | 051 | 3.5% | 14% | 0.6% of rows | 0.5% |
| Asset | 041 | 4.0% | 18% | 0.6% | 0.6% |
| Asset | 031 | 6.3% | 85% | 1.7% | 4.4% |
| Funding | all | 0.5–1.9% | 7–23% | none | 0.2–0.7% |
| Revenue (year-to-date) | 051 | 5.3% | 36% | 1.1% | 2.0% |
| Revenue (year-to-date) | 031 | 10.7% | 94% | 1.3% | 13.9% |

Large asset residuals are real, not a missing line: they are intangibles and other assets (39% and 18%
of assets on average in the 031 cases). Negative asset residuals are the allowance problem in decision 1.
Revenue here is year-to-date, not the trailing four quarters Stage 1 will use, and is not yet floored.

**7. Year-to-date to quarterly.** Year-to-date income, differenced by quarter, equals the CDI
quarterly field in 99.5% to 99.99% of comparable rows for all eleven income items. Stage 1 can
de-cumulate with confidence; the remainder is mergers and restatements.

**8. Breaks.** One definition break affects mapped lines:

- **2024Q4:** `a_fin_inst` rises 28% and `a_con_other` falls 27% industry-wide in one quarter.
  This is consistent with the Call Report change that moved loans to nondepository financial
  institutions into their own item; I have not checked the instructions text. It sits between
  evaluation quarters 2024Q3 and 2025Q3, so year-over-year stability will show it.

Other flags are business events, not definitions: liquidity up in 2020Q1, borrowings and time deposits
up in 2023Q1, service charges down in 2020Q2. Trust-asset fields flag every Q4 and Q1 (seasonal
reporting, above).

**9. Known answers.**

- Synchrony (27314), credit cards to total assets: 82.6% (2025Q4), 77.7%, 78.8%, 79.5% (2026Q3). The
  four-quarter mean is 79.7%. The "about 82%" in the build instructions matches 2025Q4.
- FDIC API: 20 random bank-quarters, 13 fields each, 260 of 260 equal.

**10. Does each line separate banks?** 2026Q3, 4,267 banks:

- Lines with real spread: closed-end residential (184 banks above 50% of assets), non-owner CRE,
  C&I, owner-occupied, farmland, agricultural production, mortgage-backed securities, liquidity.
- Lines that are zero for most banks but decisive for a few, which is what a specialist line should
  look like: credit cards (non-zero for 16% of banks; 7 above 50%), trading assets (4%; 1 above 50%),
  leases, loans to financial institutions.
- Lines that will rarely matter: `f_subdebt` (1% of banks, never above 10% of assets), `f_foreign`
  (1% of banks), `r_secz` (positive at 20 banks; above 10% of revenue at 1), `r_trade` (positive at
  97 banks; above 10% of revenue at 7).
- Redundancy: only farmland and agricultural production move together (rank correlation 0.86). They
  are in the same family, so this is harmless.
- Preview of Rule 2 at the starting threshold: 686 banks have a top family at or above 50% of assets
  (226 residential, 191 securities, 78 CRE, 69 liquidity, 65 agriculture, 21 consumer). By revenue,
  86 banks have fiduciary and investment income at or above 40% and 34 have mortgage income at or
  above 40%.

## 4. Medium and low confidence mappings

The full mapping is `config/business_model_map.csv` (153 rows: one per line, form and date range).
High-confidence lines map one-to-one to a field that passed every check and are not listed here.

| Line | Formula | Confidence | Reason |
|---|---|---|---|
| `a_fin_inst` (031) | `LNDEP + LNNDEPD`, then `LNDEP + LNNDEPC` from 2024Q4 | medium | The consolidated field starts 2024Q4. Before that, foreign-office loans to nondepository institutions fall into `a_fin_other`. 18 of 81 banks affected, 10 by more than 0.1% of assets. |
| `a_fin_other` | `LNMUNI + LNOTHER − LNNDEPD` (+ `LNFG` on the 031) | medium | Derived by subtraction. Never negative in the data. |
| `a_sec_mbs` | `SCMTGBK` | medium | FDIC-derived total from the CDI file, mixing amortized cost and fair value. |
| `a_sec_other` | `SC − SCMTGBK − SCMUNI` | medium | Derived by subtraction. Negative in under 0.1% of rows. |
| `a_other` | residual | medium | Negative for high-allowance banks (decision 1). On the 031 it also holds foreign-office real estate: above 1% of assets at 7 of 81 banks, at most 10%. |
| `f_ib_nonmat` | `DEPIDOM − NTRTIME` | medium | Assumes time deposits are interest-bearing. Negative in under 0.2% of rows. |
| `r_fid` | `IFIDUC + IINVFEE` | medium | `IINVFEE` is investment banking plus securities brokerage; the 051 cannot split them (decision 4). |
| `r_mtg` | `ISERFEE + NETGNSLN` | medium | All servicing fees and all loan-sale gains, not only mortgage (decision 4). |
| `r_ins` | `IINSCOM` | medium | Includes annuity sales fees; the 051 cannot remove them. |
| `r_trade`, `r_secz` (051) | none; roll up to `r_other` | medium | Not collected on the 051. 76% of banks. |
| `i_securitized` | seven `SZLN*` columns (031); two (041); `SZLNTL` (051) | medium | Different detail by form. Non-zero for 3% of banks. |
| `i_serviced` (031, 041) | `MSRECE + MSRNRECE` | medium | 1–4 family serviced for others. |
| `i_serviced` (051) | none | **low** | Not collected (decision 3). |
| `i_uninsured` | `DEPUNINS / DEP` | medium | Reported figure at $1 billion and up, FDIC estimate below (decision 3). |
| `i_fid_assets` | `(TTMA + TTNMA + TCSNMA) / ASSET` | **low** | December-only reporting for small trust departments (decision 2). |
| `i_offices`, `i_dep_per_office` | `OFFDOM`; `DEPDOM / OFFDOM` | medium | From the RIS structure file, not Summary of Deposits. `OFFDOM` equals the Summary of Deposits count in 88% of rows. |

Indicators that divide by deposits (`i_brokered`, `i_uninsured`) are missing, not zero, for banks with
no deposits: 1% of 051 filers and 9% of 031 filers in 2026Q3.

## 5. Decisions needed

**1. How to handle the loan-loss allowance in the asset mix.** Loan lines are gross; total assets are
net of the allowance. So `a_other` is other assets minus the allowance, and it is negative for 40 banks
in 2026Q3 (19 below −0.5%). The worst are card banks: Merrick −5.2%, Synchrony −3.8%, Comenity Capital
−3.5%, Credit One −2.4%. Stage 1 requires every share between 0 and 1.

- **Recommended: divide by gross assets** (total assets + allowance + unearned income). Every share is
  then between 0 and 1 and the block sums to 100%. Synchrony's card share becomes about 73%.
- Keep total assets as the denominator and floor `a_other` at zero. Card shares stay as in the build
  instructions (Synchrony 79.5%), but the block sums to more than 100% for those banks.
- Net the allowance out of each loan line pro rata. This assumes equal loss rates across loan types,
  which is wrong for card banks.

**2. Trust assets.** Use the latest December value (or the latest non-zero value in the last four
quarters) instead of the four-quarter mean? Recommended: yes.

**3. Two indicators without a clean source.**

- `i_serviced` on the 051: use `ASTSERV` (all assets serviced for others) on every form, or leave the
  indicator missing for 76% of banks. `ASTSERV` is filled everywhere, is never below the 1–4 family
  figure, equals it in 72% of 031/041 rows, and correlates 0.85. Recommended: `ASTSERV` on all forms.
- `i_uninsured`: accept `DEPUNINS`, which mixes reported and estimated figures across the $1 billion
  line. Recommended: yes, with the basis recorded per bank.

**4. Three revenue definitions.** Confirm or change:

- Securities brokerage is grouped with fiduciary income in `r_fid`.
- `r_mtg` covers all servicing and all loan sales.
- Annuity sales fees stay in `r_ins`.

**5. Scope and checks.**

- Exclude the 17 form 002 filers (insured branches of foreign banks; most fields blank).
- Trust banks and bankers' banks have no FDIC class in RIS. Proposed trust check: trust powers
  exercised (`TREXER`, 1,058 banks) plus fiduciary revenue share. Bankers' banks need a list from you.
- Size classes for reporting, as a starting value: under $100 million (568 banks), $100 million–$1
  billion (2,646), $1–10 billion (896), $10–100 billion (124), $100 billion and up (33).

## 6. Open items from the build instructions

| Item | Status |
|---|---|
| Where the Call Report data lives, forms and years | Answered: section 2. |
| RC-C framework and specialty classes in the repository | Not in the repository. `SPECGRP` found in RIS. |
| Propensity score file | None. No M0p arm. |
| Which quarter is "latest" | 2026Q3. |
| Who reviews the blind pack | Open; not needed until Stage 5. |

## 7. Files and how to rerun

| File | Purpose |
|---|---|
| `config/business_model_map.csv` | The draft mapping. **This is what the gate approves.** |
| `config/varset_changelog.md` | What v1 is and how it differs from the indicative sources. |
| `config/stage0_candidates.csv` | Fields examined, with the line and role of each. |
| `config/stage0_identities.csv`, `stage0_flows.csv` | The identities and flow pairs tested. |
| `outputs/2026Q3_v1/stage0/evidence.md` | All result tables. CSVs beside it hold the detail. |
| `outputs/2026Q3_v1/stage0/field_catalog.csv` | All 4,833 RIS fields with labels, for searching. |
| `00_discovery.py`, `common.py`, `run_all.py` | Stage 0 script, shared helpers, runner. |
| `tests/test_stage0.py` | 13 tests, all passing. |

`python run_all.py` downloads the data if absent (0.9 GB) and regenerates every output in about two
minutes. `pytest` runs the tests. Changing the mapping file and rerunning is enough to test a
revision; give it a new `VARSET_ID` in `common.py` and a changelog entry.

One limit of the automatic classes: the threshold detector flags trading assets and trading revenue
on the 031 at $5 billion. That is most likely size, not a reporting rule, and they are treated as
reported.
