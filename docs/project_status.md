# Project status and plan

Updated 17 December 2026 · as-of quarter 2026Q3 · variable set v2

This page records where the build stands: what is done, what JP has decided, what is still open,
and the plan from here. The matching gates have their own page, `docs/gate_catalog.md`.

## 1. Where we are

**Stages 0 to 3 are built on variable set v2. Stage 3 is stopped at its gate.** JP closed the
Stage 2 gate on 17 December with the recommendations, and Stage 3 was built around the gate
catalog. The gate report is `docs/stage3_matching.md`; its seven decisions are in section 4.

| Stage | What it produces | State | Gate |
|---|---|---|---|
| 0. Discovery and mapping | RIS inventory, mapping file, evidence for each mapping | Built | Approved 15 Dec, with amendments |
| 1. Profile build | Asset, funding and revenue mix and indicators per bank and quarter; coverage report | Built | Approved 15 Dec, with four decisions |
| 2. Main lines and gates | Rules 1 to 3: main families, specialist, dominant line and fee-based flags, gate requirements | Built | Approved 17 Dec, with the recommendations |
| 3. Matching arms | Overlap score, size ladder, selection; gate catalog; arms M0 to M5 and M2w, plus five variants; score distributions | Built | **Open**: seven decisions, section 4 |
| 4. Evaluation | Eleven measures by arm and segment; sensitivity runs | Not started | Evaluation report |
| 5. Review pack and findings | Charts and peer lists for about 45 banks, blind version, findings memo, Power BI note | Not started | JP and the team review the pack |

93 tests pass. The work is on branch `claude/great-goldberg-jondpr`; no pull request has been opened.

## 2. What has been built

- **Mapping file** (`config/business_model_map.csv`, v2): 23 asset lines in ten families, 9 funding
  lines, 7 revenue lines, 9 indicators and one basis flag, for forms 031, 041 and 051. Each line has
  a formula per form, an averaging rule, a confidence, a note, a report label and a comparison
  scale. Behind it: 37 accounting identities and 11 flow checks in `config/stage0_*.csv`.
- **Profiles** for seven quarters (2023Q3, 2024Q3, 2025Q3 to 2026Q3): four-quarter averages of
  shares for assets and funding, trailing-four-quarter shares for revenue, each line floored at
  zero. Every share lies between 0 and 1. A line that cannot be built is rolled up, never zeroed.
- **Rules 1 to 3** (`common.main_lines`, `gate_requirements`, `gate_matrix`): 2026Q3 has 3,573
  diversified banks, 575 asset specialists and 119 fee-based banks.
- **Specialty classes** as labels: FDIC's concentration groups, the trust class and the bankers'
  bank class (from FFIEC Schedule RC-O item 10).
- **Three reviews**, which are not stages (`analysis/`, reports in `docs/`):

| Review | Main finding | What it changed |
|---|---|---|
| `variable_review.md` | Coverage is complete; the problem is that composition depends on size. Several lines are sparse or are size measures. | Variable set v2 |
| `business_model_validity.md` | Lending specialists are valid categories. Securities and Liquidity specialists are mixed groups. Business models form a continuum, so categories should gate and the score should rank. Off-balance-sheet businesses are invisible to the asset mix. | The indicator-gate proposal; two bug fixes |
| `call_form_review.md` | The 041 or 051 choice reflects size, not business model. A hard split by form would raise the banks short of peers from 289 to 477. | Recommendation: one pool (open) |

## 3. Decisions JP has made

| Date | Decision |
|---|---|
| 15 Dec | FDIC RIS is the data source. Proceed without the RC-C framework and the propensity file, which are not in the repository. |
| 15 Dec | Asset shares are divided by gross assets (total assets plus allowance and unearned income). |
| 15 Dec | Fiduciary assets use the December value in the window. |
| 15 Dec | Loans serviced uses `ASTSERV` on every form. Uninsured deposits uses `DEPUNINS`, with the basis recorded in a flag. |
| 15 Dec | `r_fid`, `r_mtg` and `r_ins` definitions confirmed. Form 002 excluded. |
| 15 Dec | Bankers' bank = RC-O item 10 yes and a non-zero deduction. Trust bank = trust powers and fiduciary income at least 40% of revenue. |
| 15 Dec | Asset and funding lines are floored at zero and rescaled, as revenue is. |
| 15 Dec | Banks without a revenue mix stay in M0 to M2 and are left out of M3 and M4. |
| 15 Dec | The 2024Q4 definition change (loans to nondepository institutions on the 031) stays in the mapping and is named in the evaluation report. |
| 15 Dec | A fee-based bank is gated on its revenue line only; that gate replaces the asset-family gate. |
| 15 Dec | Other income (`r_other`) is not a fee line. Banks it would have caught are listed for review. |
| 16 Dec | Fix the two code-review bugs (fee flag with negative net revenue; empty gate). Done. |
| 16 Dec | Variable set v2. Done; see `config/varset_changelog.md`. |
| 16 Dec | Add indicator gates as a separate arm, and consider an M&A gate. Built at Stage 3. |
| 17 Dec | Stage 2 gate closed with the recommendations: keep Securities and Liquidity specialists; leave the fee-line gate as decided. The specialist list itself (694 banks) has not been reviewed line by line. |
| 17 Dec | Build Stage 3 with the recommendations: one pool across call forms; a gate catalog with three states (Require / Allow / Exclude); "at least N" as a variant; indicator gates on servicing, custody and card lines as arm M5; M&A gate at Allow with a four-quarter lookback and 10% materiality, Exclude tested as a variant; fee-based banks climb the ladder; `SPECIALIST_SHARE` sensitivity at Stage 4; new-bank flag and gate. Done. |

## 4. Decisions open

Stage 3 gate (`docs/stage3_matching.md` §9):

| # | Question | Recommendation | Alternative |
|---|---|---|---|
| 1 | `SIM_FLOOR` for Stage 4 | 0.72 (equal-error rule); sensitivity at 0.60 and 0.80 | Keep 0.60; sensitivity at 0.50 and 0.70 as specified |
| 2 | M5 design: M5 as agreed leaves most card-line and servicing banks without peers | Carry M5 and M5Lt (ladder, pass at trigger) into Stage 4 | M5 only |
| 3 | "At least N" (M4n1) | Carry into Stage 4 as a variant | Drop it |
| 4 | Large diversified banks without peers | No rule change now; report at Stage 4 | A ladder for diversified banks above a size |
| 5 | Recent-merger gate default | Allow; compare with Exclude (M4xm) at Stage 4 | Exclude |
| 6 | Revenue overlap barely separates banks | Note it; weights unchanged | Stage 4 sensitivity with weights 0.6 / 0.4 / 0 |
| 7 | Which mergers are a group combining its own charters (left out of the merger trait) | Both banks under one holding company for a year before | The quarter before only, or code 224 and pooling |

Not needed until later: who reviews the blind pack (Stage 5).

## 5. The plan from here

**Stage 3. Matching arms: built** (`03_match.py`, `docs/stage3_matching.md`)

- Overlap with the granularity rule pair by pair, combined score 0.5 / 0.3 / 0.2, size ladder,
  selection with floor, cap and no padding, low-similarity flag, band step recorded.
- Gates read from `config/gate_catalog.csv`, three states each; M4 = the default states = Rule 3.
- Arms M0 to M5 and M2w for every bank and all seven quarters, plus variants M4n1 (one miss), M4xm
  (recent acquirers excluded), M4nf (no floor), M5L and M5Lt (indicator-gate ladder and pass at
  trigger).
- Recent-merger and new-bank traits from the RIS merger and structure files; indicator triggers
  fixed in `config/thresholds.md` before scoring.
- Score distributions and floor proposals; chart from `analysis/stage3_score_chart.py`.

**Stage 4. Evaluation**

- The eleven measures for every arm, by specialist against diversified and by size class: main-line
  match, padding, peer quality, held-out balance, specialty recovery, size cost, coverage, outcome
  spread, outcome correlation, stability, arm agreement. Thresholds go in `config/thresholds.md`
  before the first run.
- Sensitivity, as specified: `GATE_RATIO` 0.33 and 0.67, `SIM_FLOOR` 0.50 and 0.70 (or 0.60 and
  0.80 if the floor moves to 0.72, Stage 3 decision 1), `MAIN_COVERAGE` 0.50 and 0.70.
- *Agreed additions:* `SPECIALIST_SHARE` 0.45 and 0.55; the M&A gate at Allow against Exclude
  (M4xm); "match all" against "at least N" (M4n1). *Proposed:* M5 against M5Lt.
- To report alongside: the size distribution of peers for each arm (composition depends on size);
  Securities and Liquidity specialists as a separate group; the 2024Q4 definition change beside the
  year-over-year stability figures.
- Held-out balance uses the indicators on their comparison scale (`scale` column). For M5 the gated
  indicators are no longer held out and are reported separately.

**Stage 5. Review pack and findings**

- Panel of about 45 banks chosen by rule; covariate charts, peer tables with "why this peer" lines,
  M0 against M4 side by side, and a blind version.
- One-page findings memo and a Power BI feasibility note: which rules can run at query time and
  which must be precalculated. The user-controlled gate pane is assessed there; Power BI work itself
  is out of scope for this build.
- The variable-set comparison script from the build instructions (how much each panel bank's peer
  group changes between two variable sets) is not built yet; it needs peer lists.

**Next round** (out of scope here): learned weights, the "who performs better" filter, the explain
step, and the opportunity tier.

## 6. Research backlog

| # | Question | Why it matters | When |
|---|---|---|---|
| 1 | What do the merger file's type codes mean (`CODE2XX` 223 and 224, `MERGMETH` 1 to 3)? | **Done at Stage 3.** Decoded from FDIC's documentation; not checked bank by bank | — |
| 2 | Can the acquirer and the acquired bank be tied to one holding company from the structure file? | **Done at Stage 3.** It decides: same holding company for a year before the deal (8 events in the year to 2026Q3). Code 224 and pooling also catch holding-company acquisitions, so they do not decide | — |
| 3 | Trigger and pass thresholds for each indicator gate | **Set at Stage 3** (`config/thresholds.md`). Pass at half the target's ratio empties the card and servicing groups; Stage 3 decision 2 | Stage 4 |
| 4 | One definition of securitized loans that every form supports | `i_securitized` is built from different fields on each form | Before it is used as a gate |
| 5 | Does Schedule RI-E (FFIEC bulk data) give usable interchange and programme-fee items? | `r_other` hides card and fintech-partner models: 46 banks earn 40% or more from it. RI-E items are reported only above a threshold. | Can wait; affects about 50 banks |
| 6 | What to do for large diversified banks with too few peers | In M4, 37 diversified banks get no peer and 167 are flagged low-similarity; M4n1 cuts these to 7 and 42. A ladder for them would be a rule change. | Stage 3 decision 4 |
| 7 | `SIM_FLOOR` | Proposed 0.72 from the score distributions | Stage 3 decision 1 |
| 8 | What "Exclude" means for a business line | Built as proposed (a main family, or the dominant or fee line). Fixture-tested; no arm uses it | When the pane is designed |
| 9 | Branch and portfolio purchases | 105 banks grew over 25% in a year with no merger on record. Growth itself is partly an outcome, so it should not be a gate. | Low priority |
| 10 | Target-side treatment of a bank that has just merged | Its four-quarter profile blends two balance sheets. Using the latest quarter is one option; it would be a profile rule change. | With the M&A gate |
| 11 | Charter, regulator and ownership fields in the structure file | Listed in the build instructions as filters and labels; not yet inventoried | When the pane's trait gates are chosen |
| 12 | Can the gates and the overlap score run at query time in Power BI? | Decides whether user-controlled gates are practical. Untested. | Stage 5 note |
| 13 | Stability of `MAIN_COVERAGE` | Moving it by ten points changes the main families of 24% to 43% of banks | Stage 4 sensitivity |
