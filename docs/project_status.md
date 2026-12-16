# Project status and plan

Updated 16 December 2026 · as-of quarter 2026Q3 · variable set v2

This page records where the build stands: what is done, what JP has decided, what is still open,
and the plan from here. The matching gates have their own page, `docs/gate_catalog.md`.

## 1. Where we are

**Stages 0 to 2 are built on variable set v2. Stage 3 (matching) has not started.** It waits on
two things: the Stage 2 gate decisions (section 4) and the design of the gate catalog (section 5 and
`docs/gate_catalog.md`), because that design decides how the matcher is built.

| Stage | What it produces | State | Gate |
|---|---|---|---|
| 0. Discovery and mapping | RIS inventory, mapping file, evidence for each mapping | Built | Approved 15 Dec, with amendments |
| 1. Profile build | Asset, funding and revenue mix and indicators per bank and quarter; coverage report | Built | Approved 15 Dec, with four decisions |
| 2. Main lines and gates | Rules 1 to 3: main families, specialist, dominant line and fee-based flags, gate requirements | Built | **Open**: three decisions, section 4 |
| 3. Matching arms | Overlap score, size ladder, selection; arms M0 to M4 and M2w; score distributions | Not started | Score report and a proposed `SIM_FLOOR` |
| 4. Evaluation | Eleven measures by arm and segment; sensitivity runs | Not started | Evaluation report |
| 5. Review pack and findings | Charts and peer lists for about 45 banks, blind version, findings memo, Power BI note | Not started | JP and the team review the pack |

59 tests pass. The work is on branch `claude/great-goldberg-jondpr`; no pull request has been opened.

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
| 16 Dec | Add indicator gates as a separate arm, and consider an M&A gate. Design in `docs/gate_catalog.md`; not built. |

## 4. Decisions open

| # | Question | Recommendation | Where the evidence is |
|---|---|---|---|
| 1 | Stage 2 gate: keep Securities and Liquidity specialists as specialists? | Keep, and report them as a separate group in the evaluation | `stage2_specialists.md` §6; `business_model_validity.md` §7–8 |
| 2 | Stage 2 gate: banks that are both asset specialists and fee-based (70) | Leave the revenue gate as decided; watch Credit One | `stage2_specialists.md` §6 |
| 3 | Stage 2 gate: review of the specialist list (694 banks) | JP to review | `outputs/2026Q3_v2/stage2/specialists_2026Q3.csv` |
| 4 | Call form: split peers by 031, 041, 051? | No split; one pool. Form as a tie-breaker is the softer option. | `call_form_review.md` |
| 5 | Build Stage 3 around a gate catalog with three states per gate and an "at least N" match? | Yes | `gate_catalog.md` §5–6 |
| 6 | Names of the three states | Require / Allow / Exclude | `gate_catalog.md` §5 |
| 7 | Which indicator gates, and at what thresholds | Servicing, custody and card lines first; thresholds need research | `gate_catalog.md` §3 |
| 8 | M&A gate: default state, lookback and materiality | Default Allow; four quarters; 10% of pre-deal assets; test Exclude at Stage 4 | `gate_catalog.md` §4 |
| 9 | Does a fee-based bank climb the size ladder? | Yes; it is a specialist under Rule 2 | `stage2_specialists.md` §7 |
| 10 | Add `SPECIALIST_SHARE` (0.45, 0.55) to the Stage 4 sensitivity runs | Yes | `business_model_validity.md` §6 |
| 11 | Flag banks under three years old | Yes, as a flag in the bank table and a gate in the catalog | `business_model_validity.md` §7 |
| 12 | Who reviews the blind pack | Not needed until Stage 5 | |

## 5. The plan from here

**Before Stage 3**

1. JP closes the Stage 2 gate (decisions 1 to 3) and decides 4 to 6.
2. Research items that Stage 3 depends on (section 6, marked "before Stage 3").

**Stage 3. Matching arms** (build instructions, plus what has been agreed or proposed since)

- Overlap (Rule 4), with the granularity rule family by family, and the combined score with weights
  0.50 assets, 0.30 funding, 0.20 revenue.
- Size ladder (Rule 5) and selection (Rule 6): similarity floor, at most 20 peers, never pad, a
  low-similarity flag under 10. The band step is recorded for every target.
- Arms M0 to M4 and M2w for every bank and all seven profile quarters. M0 uses loans ÷ total
  assets, as today's method does.
- The 17 banks without a usable revenue mix (16 without income history, plus Union County Savings
  Bank) stay in M0 to M2 and out of M3 and M4.
- *Proposed:* gates read from a catalog file, with a state per gate. M4 is the default states, so
  it stays exactly as the build instructions specify.
- *Agreed in principle:* arm M5 = M4 plus the indicator gates, so the report shows what they add.
- *Proposed:* when a 041 or 031 bank is compared with a 051 bank, `r_trade` is merged into
  `r_other` for that pair.
- Score distribution for random and matched pairs, and a proposed `SIM_FLOOR`.

**Stage 4. Evaluation**

- The eleven measures for every arm, by specialist against diversified and by size class: main-line
  match, padding, peer quality, held-out balance, specialty recovery, size cost, coverage, outcome
  spread, outcome correlation, stability, arm agreement. Thresholds go in `config/thresholds.md`
  before the first run.
- Sensitivity, as specified: `GATE_RATIO` 0.33 and 0.67, `SIM_FLOOR` 0.50 and 0.70,
  `MAIN_COVERAGE` 0.50 and 0.70.
- *Proposed additions:* `SPECIALIST_SHARE` 0.45 and 0.55; the M&A gate at Allow against Exclude;
  "match all" against "at least N" for the main-family gates.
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
| 1 | What do the merger file's type codes mean (`CODE2XX` 223 and 224, `MERGMETH` 1 to 3)? | Needed to separate an acquisition from a group merging its own charters | Before the M&A gate is built |
| 2 | Can the acquirer and the acquired bank be tied to one holding company from the structure file? | Second way to identify affiliate consolidations | Before the M&A gate is built |
| 3 | Trigger and pass thresholds for each indicator gate | None is set. They must come from the indicator's distribution, not from results | Before arm M5 |
| 4 | One definition of securitized loans that every form supports | `i_securitized` is built from different fields on each form | Before it is used as a gate |
| 5 | Does Schedule RI-E (FFIEC bulk data) give usable interchange and programme-fee items? | `r_other` hides card and fintech-partner models: 46 banks earn 40% or more from it. RI-E items are reported only above a threshold. | Can wait; affects about 50 banks |
| 6 | What to do for large diversified banks with too few peers | 146 diversified banks have fewer than ten gate-passing banks in the fixed band, including 23 of the 26 above $100 billion. "At least N" cuts 146 to 19; a ladder for them would be a rule change. | Stage 3 report, then JP |
| 7 | `SIM_FLOOR` | The least certain parameter; set from the score distributions | Stage 3 gate |
| 8 | What "Exclude" means for a business line | Proposed: the line is one of the candidate's main families. Not tested. | Before the catalog is built |
| 9 | Branch and portfolio purchases | 105 banks grew over 25% in a year with no merger on record. Growth itself is partly an outcome, so it should not be a gate. | Low priority |
| 10 | Target-side treatment of a bank that has just merged | Its four-quarter profile blends two balance sheets. Using the latest quarter is one option; it would be a profile rule change. | With the M&A gate |
| 11 | Charter, regulator and ownership fields in the structure file | Listed in the build instructions as filters and labels; not yet inventoried | When the pane's trait gates are chosen |
| 12 | Can the gates and the overlap score run at query time in Power BI? | Decides whether user-controlled gates are practical. Untested. | Stage 5 note |
| 13 | Stability of `MAIN_COVERAGE` | Moving it by ten points changes the main families of 24% to 43% of banks | Stage 4 sensitivity |
