# Stage 2: main lines and specialists

As of 2026Q3 · variable set v2 · gate report for JP

**Status: stopped at the Stage 2 gate.** Rules 1 to 3 are built and every bank has its main
families, specialist flag, dominant line and fee-based flag for all seven profile quarters. No
overlap scores and no matching have been built. The list to review is
`outputs/2026Q3_v2/stage2/specialists_2026Q3.csv` (694 banks). Three decisions are in
[section 6](#6-decisions-needed).

**Variable set v2 (16 December 2026).** Stages 0 to 2 were re-run on v2
(`config/varset_changelog.md`). Every main family, specialist flag, dominant line and fee-based
flag is the same as under v1. Two small differences: the fee share of three fee-based bank-quarters
moves by under 0.3 points, and one bank (Cedar Rapids Bank and Trust) leaves the other-income
review list, because its negative securitization income now nets against other income (40.1% to
39.7%).

The full tables are in `outputs/2026Q3_v2/stage2/summary.md`, which is regenerated on every run.
This page is the reviewed summary. All parameters are at their starting values; none was tuned.

## 1. Summary

- **694 of 4,267 banks are specialists in 2026Q3:** 575 asset specialists gated on their assets,
  and 119 fee-based banks gated on a revenue line. The other 3,573 are diversified.
- **Synchrony comes out as intended:** one main family (Consumer, 77.4% of gross assets), dominant
  line credit cards (73.2%). Nine banks pass its gate at any size, none inside the 0.5–1.5 size
  band.
- **The rules agree with the classes they should agree with.** All 9 credit card banks have Consumer
  as top family and 8 are specialists. All 82 trust-class banks are fee-based on fiduciary income.
  All 55 Agriculture specialists are in FDIC's agricultural group.
- **Four in ten asset specialists hold mainly securities or cash**, not loans: 187 Securities and
  71 Liquidity specialists of 645 (decision 1).
- **Card banks will run short of peers.** 12 of the 17 Consumer specialists have fewer than ten
  banks passing their gate at any size. This is the case the size ladder and the "never pad" rule
  were written for.
- **The largest diversified banks also run short**, and the rules give them no ladder: 23 of the 26
  diversified banks above $100 billion have fewer than ten gate-passing banks in the fixed size
  band (section 7).
- 54 tests pass: 32 from Stages 0 and 1, one new Stage 1 test for the flooring rule, 21 for Stage 2.

## 2. What was built

**Stage 1 decision applied first.** Asset and funding lines are floored at zero at each quarter-end,
as revenue already was. No composition share is negative now. The record is in
`docs/stage1_coverage.md`.

**The rules as implemented**, in `common.py`, parameters in `common.PARAMS`:

| Rule | Implementation |
|---|---|
| 1. Main families | Asset families sorted by share, Other left out. The top family always counts. The next is added while the main families cover less than 60%, fewer than three are held, and the next holds at least 10%. |
| 2. Specialist | Top family at least 50% of gross assets. |
| 2. Dominant line | One line at least 60% of the top family. Looked for only where the family has line detail; an unsplit line is never dominant. |
| 2. Fee-based | One revenue line at least 40% of revenue. Net interest income and other income (`r_other`) are not fee lines (your decision). Unknown, not "no", for a bank with no revenue mix. |
| 3. Gate, fee-based bank | The candidate holds at least half the target's share of the main revenue line. Nothing else is tested (your decision). |
| 3. Gate, any other bank | The candidate holds at least half the target's share in each main family, and in the dominant line if the target is a specialist with one. A candidate whose line is rolled up or missing fails that test. |

A bank that is both an asset specialist and fee-based is treated as fee-based (70 banks, decision 2).

**Files**, in `outputs/2026Q3_v2/stage2/`:

| File | Content |
|---|---|
| `main_lines.parquet` | The deliverable. One row per bank and quarter: main families and shares, coverage, top family, specialist flag, dominant line, fee-based flag and line, group. |
| `family_shares.parquet` | One row per bank, quarter and family: share, rank, main or not, line detail or not. |
| `gate_requirements.parquet` | Rule 3 as a table: what a candidate must hold for each target. |
| `specialists_2026Q3.csv` | **The list to review.** 694 banks with name, state, assets, flags, lines and classes. |
| `summary.md` and CSVs | Every table behind this page, and the review lists in section 5. |

The three parquet files (6 MB) are not committed; `python run_all.py` rebuilds them.

## 3. Results, 2026Q3

**Main families.** One bank has none (UMB Bank and Trust: all its assets are "other"; it is
fee-based).

| Main families | Banks |
|---|---|
| One | 315 |
| Two | 1,573 |
| Three | 2,378 |

For 235 banks the main families cover less than 60% of assets, because a fourth family is not
allowed or the next one is under 10%. They include most of the largest banks.

**Asset specialists by top family** (645, of which 70 are also fee-based):

| Top family | Banks with it as top family | Specialists | With a dominant line | Most common dominant line |
|---|---|---|---|---|
| Residential | 1,092 | 215 | 214 | Closed-end 1–4 family mortgages (214) |
| Securities | 1,123 | 187 | 123 | Other securities (59), mortgage-backed (45), municipal (19) |
| Liquidity | 194 | 71 | 71 | Cash and balances (one-line family) |
| Commercial real estate | 866 | 62 | 42 | Non-owner-occupied (27), multifamily (14) |
| Agriculture | 456 | 55 | 24 | Farm production loans (18) |
| Business | 468 | 32 | 22 | Commercial and industrial (19) |
| Consumer | 49 | 19 | 19 | Credit cards (8), other consumer (8), auto (3) |
| Financial and other lending | 16 | 2 | 2 | |
| Trading | 2 | 2 | 2 | Both are trust companies, fee-based |

519 specialists have a dominant line; 126 do not.

**Fee-based banks** (119):

| Revenue line | Banks | Also asset specialists | Median share of revenue |
|---|---|---|---|
| Fiduciary and brokerage (`r_fid`) | 85 | 58 | 94% |
| Loan sales and servicing (`r_mtg`) | 32 | 11 | 58% |
| Deposit service charges (`r_svc`) | 2 | 1 | 56% |

**By size class:**

| Size class | Banks | Specialist or fee-based | Share |
|---|---|---|---|
| Under $100 million | 568 | 196 | 35% |
| $100 million–$1 billion | 2,646 | 359 | 14% |
| $1–10 billion | 896 | 117 | 13% |
| $10–100 billion | 124 | 15 | 12% |
| $100 billion and over | 33 | 7 | 21% |

**Agreement with the existing classes.** Share of each class that shows the main line the class
implies (the expected line is in the new column `expected_main` of `config/specialty_classes.csv`):

| Class | Banks | Expected main line | Is top family | Is a main family | Specialist in it |
|---|---|---|---|---|---|
| Credit card | 9 | Consumer | 100% | 100% | 89% |
| Agricultural | 903 | Agriculture | 51% | 91% | 6% |
| Mortgage | 312 | Residential | 84% | 93% | 61% |
| Commercial | 2,399 | Business or Commercial real estate | 54% | 98% | 4% |
| Consumer | 33 | Consumer or Residential | 97% | 100% | 30% |
| Trust | 82 | `r_fid` | Fee-based on it: 100% | | |
| Bankers' bank | 11 | None | None is a specialist | | |

- The main families contain the class's line for 91% to 100% of banks. The figures are within three
  points of these in the other six quarters.
- The specialist flag is much narrower than FDIC's groups, as it should be. FDIC's agricultural
  group needs farm loans above 25% of loans, and its commercial group needs 25% of assets; the
  specialist flag needs 50% of assets. (FDIC's definitions quoted from memory of the Quarterly
  Banking Profile notes, not re-checked.)
- In the other direction the flags are clean. All 55 Agriculture specialists are in the
  agricultural group, all 62 Commercial real estate and 32 Business specialists are in the
  commercial group, and 184 of the 206 Residential specialists are in the mortgage group.
- The one credit card bank that is not a specialist is TCM Bank (Consumer 47%).
- 82 of the 85 banks fee-based on `r_fid` are in the trust class. The agreement is partly by
  construction, since the class uses nearly the same test.
- Bankers' banks hold commercial real estate, cash and loans to financial institutions, 20% to 44%
  in their top family. The main-line rules do not single them out. Whether matching recovers them
  is a Stage 4 measure.

**Gate pool preview.** Other banks that pass each bank's gate, before any similarity floor:

| Group | Banks | Median, size band 0.5–1.5 | Fewer than 10 in the band | Median, any size | Fewer than 10 at any size |
|---|---|---|---|---|---|
| Diversified | 3,573 | 190 | 146 | 819 | 24 |
| Asset specialist | 575 | 58 | 105 | 318 | 24 |
| Fee-based | 119 | 13 | 38 | 80 | 2 |

Where specialists run short even with no size limit:

| Flag | Banks | Median, any size | Fewer than 10 at any size |
|---|---|---|---|
| Consumer specialist | 17 | 8 | 12 |
| Financial and other lending specialist | 2 | 0 | 2 |
| Business specialist | 32 | 104 | 3 |
| Commercial real estate specialist | 62 | 284 | 3 |
| Liquidity specialist | 45 | 87 | 2 |
| Fee-based on `r_svc` | 2 | 7 | 2 |

- 326 of the 575 asset specialists are gated on more than one family, because their top family is
  under 60% and Rule 1 adds a second. This narrows the pool sharply for some: American Express
  National Bank must be matched on Consumer, Business and cards, and one bank passes. Capital One
  (Consumer, Securities, cards): three.
- Two specialists have no bank passing their gate at any size: TriState Capital Bank and
  Northpointe Bank, both in Financial and other lending.

**Synchrony Bank.** The same result in all seven quarters: Consumer is the only main family (77.3%
to 79.4%), cards are the dominant line, not fee-based. Its 2026Q3 gate asks for Consumer at 38.7% of
assets and cards at 36.6%. The banks that pass, with assets relative to Synchrony's:

| Bank | Assets vs Synchrony | Card share | Flag |
|---|---|---|---|
| Capital One | 5.7 | 37% | Consumer specialist |
| American Express National Bank | 1.8 | 51% | Consumer specialist |
| Barclays Bank Delaware | 0.37 | 66% | Consumer specialist |
| Comenity Capital Bank | 0.12 | 74% | Consumer specialist |
| Merrick Bank | 0.08 | 60% | Consumer specialist |
| Comenity Bank | 0.07 | 77% | Consumer specialist |
| Stride Bank | 0.03 | 43% | Diversified |
| Credit One Bank | 0.02 | 74% | Fee-based |
| TCM Bank | 0.003 | 47% | Diversified |

Twenty banks sit in Synchrony's 0.5–1.5 size band and none passes. The ladder therefore runs to
"no limit" and stops at nine peers, one short of `MIN_PEERS`.

**Stability of the flags:**

| Between | Specialist flag changes | Top family changes | Set of main families changes | Specialists that stay specialists |
|---|---|---|---|---|
| Adjacent quarters (four pairs) | 1.0–1.1% of banks | 2.7–3.2% | 7.0–7.8% | 96% |
| One year apart (three pairs) | 3.5–4.5% | 10–12% | 22–24% | 84–88% |

- 542 banks sit within five points of the 50% specialist threshold: 328 just below and 214 just
  above. These are the banks that flip.
- The fee-based flag is steadier: 0.1% to 0.3% of banks change per quarter.
- The set of main families decides the gate, so about 7% of banks face a different gate each
  quarter. Stage 4's stability measure will show what that does to peer groups.

## 4. Tests

The four tests in the build instructions, on hand-built banks:

| Test | Result |
|---|---|
| A card specialist gets one main family and a dominant line | Pass |
| A diversified bank gets two or three main families and no specialist flag | Pass, one bank of each kind |
| A trust bank with almost no loans is flagged fee-based | Pass; its gate is the revenue line only |
| A bank without line detail is handled at family level | Pass; specialist, no dominant line, gate at family level |

Further tests, on the same hand-built banks:

- Main families stop at three; a second family under 10% is not added; Other is never a main family.
- Net interest income and other income are never a fee line.
- The fee-based flag is unknown without a revenue mix.
- A candidate exactly at half the target's share passes; one just under fails.
- A candidate with a rolled-up line fails the line test.
- The fee gate replaces the family gate; every bank passes its own gate.
- Changed parameters change the flags, and leave the shared starting values untouched.

On the data: one row per bank and quarter; Rule 1 and the thresholds hold for every row; Synchrony is
a Consumer specialist with cards dominant in every quarter; every trust-class bank is fee-based on
`r_fid`; the summary tables reproduce from the parquet.

## 5. Cases for review

Each list is a CSV in `outputs/2026Q3_v2/stage2/`, shown in `summary.md`.

| List | Banks | What it shows |
|---|---|---|
| `review_other_income.csv` | 46 | Other income at least 40% of revenue, no fee line. Not flagged fee-based, as you decided. |
| `review_specialist_and_fee_based.csv` | 70 | Both flags; gated on the revenue line only. |
| `review_specialist_with_several_families.csv` | 326 | Specialists gated on two or three families. |
| `review_low_coverage.csv` | 235 | Main families cover less than 60%. |
| `review_no_strong_family.csv` | 401 | No family above 25% of assets, not fee-based. Their gate is weak. |
| `review_bankers_banks.csv` | 11 | Main families and gate pool of each bankers' bank. |
| `review_no_revenue_mix.csv` | 17 | Fee-based flag unknown: no revenue history, or net revenue of zero or less. |

Points worth a look:

- **Other income.** The 46 include American Express National Bank (64% other income; it is a
  Consumer specialist anyway), Toyota Financial Savings Bank (84%), Green Dot Bank (86%), Cenlar
  (95%, a mortgage servicer in the mortgage group) and a group of fintech-partner banks (Coastal
  Community, Lead, Sutton, Thread, FinWise, Hatch). Their business model is in a line the rules
  cannot read.
- **No revenue mix.** Of the 16 without income history, 15 are asset specialists, 12 of them in Liquidity. All have under
  a year of income history, so for most the flag reflects a new bank still holding cash, not a
  business model.
- **Union County Savings Bank** was fee-based on deposit service charges (71%) only because its net
  interest income (−$5.4 million over the year, against $0.2 million of fee income) was floored at
  zero, leaving fees as all of revenue. Fixed after the code review: when net revenue over the four
  quarters is zero or less, the revenue mix is treated as missing. The bank is now a Securities
  specialist (68% securities) with an unknown fee flag, and the 17th bank in this list. Trust
  companies whose net interest income is only slightly negative (Wellington, Nationwide) keep
  their flag.

## 6. Decisions needed

**1. Securities and Liquidity specialists.** 258 of the 645 asset specialists hold mainly securities
(187) or cash (71). Most are small banks with few loans, not banks with a specialty line. As
specialists they climb the size ladder in M4.

- **Recommended: keep them, as the rules are written.** The evaluation can report them as a separate
  group, so the specialty results for lenders are not diluted.
- Or limit the specialist flag to lending and trading families. This changes Rule 2, so it would be
  your change to the rules, not a tuning of a parameter.

**2. Banks that are both asset specialists and fee-based** (70).

- For the 58 on `r_fid` the revenue gate is right: they are trust banks that park assets in
  securities or cash.
- For the other 12 it is less clear. Ten are Residential or Securities specialists that sell
  loans. One is Credit One Bank, a card bank with 50% of revenue from servicing and loan sales
  (`r_mtg` is not limited to mortgages). Its gate is now that revenue line, and the 60 banks that
  pass it are banks with a large share of loan-sale and servicing income, not card banks. One,
  FSNB, is on deposit service charges.
- **Recommended: leave the rule as you decided it,** and watch Credit One in the credit card results.
  It still passes other card banks' gates as a candidate.
- Or apply both gates when a bank holds both flags and has a dominant asset line. That would keep
  Credit One among card banks, and would also narrow the pools of the 58 trust banks.

**3. The list of specialists.** `specialists_2026Q3.csv`, 694 banks, sorted by group, top family and
size. Please review it and say whether any bank is wrongly in or wrongly out. The Synchrony table in
section 3 is the first thing to check.

## 7. Carried forward

- **Large diversified banks.** In the fixed 0.5–1.5 band, 146 diversified banks have fewer than ten
  gate-passing banks, including 23 of the 26 above $100 billion (JPMorgan has one bank in its band,
  and it fails the gate). Rule 5 widens the band only for specialists and Rule 6 never pads, so M4
  will return short or empty peer groups for them. Stage 3 will build this as written and report it;
  Stage 4's coverage measure will count it.
- **Specialists gated on several families.** American Express and Capital One get one and three
  gate-passing banks. Stage 3 builds this as written.
- Stage 3: the 16 banks without a revenue mix stay in M0, M1 and M2 and out of M3 and M4. M0 uses
  loans ÷ total assets. Whether a fee-based bank climbs the size ladder is still open; my reading of
  Rule 5 is that it does, since it is a specialist.
- Stage 4: the 2024Q4 definition change is named beside the year-over-year stability figures.
- Stage 5: who reviews the blind pack.

## 8. Files and how to rerun

| File | Purpose |
|---|---|
| `02_main_lines.py` | Stage 2 script |
| `common.py` | Now also `PARAMS`, `family_shares`, `main_lines`, `gate_requirements`, `gate_features`, `gate_matrix` |
| `config/specialty_classes.csv` | New column `expected_main` |
| `outputs/2026Q3_v2/stage2/summary.md` | Full tables; CSVs beside it |
| `outputs/2026Q3_v2/stage2/specialists_2026Q3.csv` | The list to review |
| `tests/test_stage2.py` | 21 tests |

`python run_all.py` runs Stages 0 to 2 in about two minutes. `pytest` runs the 54 tests.
