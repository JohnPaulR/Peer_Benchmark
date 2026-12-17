# Stage 3: matching arms

As of 2026Q3 · variable set v2 · gate report for JP · 17 December 2026

**Status: stopped at the Stage 3 gate.** Every arm has been run for every bank in all seven profile
quarters (371,640 target rows, 7,162,076 peer rows). The build instructions ask this gate for a
score-distribution report and a proposed `SIM_FLOOR`; both are below. Seven decisions are in
[section 9](#9-decisions-needed).

Stage 3 was built around the gate catalog, with my recommendations on every open point, as you
asked on 17 December (section 2). All parameters are at their starting values; none was tuned. The
full tables are in `outputs/2026Q3_v2/stage3/summary.md`, regenerated on every run; this page is
the reviewed summary.

## 1. The answer

- **Proposed `SIM_FLOOR`: 0.72**, the point where the share of similar-size pairs that score above
  the floor equals the share of gate-passing pairs that score below it (30% each). At the starting
  value of 0.60 the floor hardly acts: 68% of all pairs of banks clear it, and so do 98% of the
  similar-size pairs that pass the gate. It removes 2.2% of the peers M4 would pick without it. At 0.72 the
  banks flagged low-similarity in M4 double, from 221 to 422 of 4,250 (section 3).
- **The gate does the work, not the floor.** Rule 3 removes 80% of similar-size pairs before any
  score is computed. Between 21% (M1) and 32% (M0) of the peers chosen by the ungated arms fail
  the target's gate.
- **M4 gives 20 peers to 88% of banks.** 48 banks get none. Most are large or unusual diversified
  banks (JPMorgan Chase, Morgan Stanley, Ally, USAA, fintech-partner banks), which have no size
  ladder under the rules and must match on every main family, two or three of them (section 4).
- **Letting a candidate miss one main family (variant M4n1)** cuts the diversified banks without a
  peer from 37 to 7 and the low-similarity flags from 167 to 42. The cost: 23% of its peers fail
  the full gate. This is a rule change and Stage 4 should price it.
- **The indicator gates (M5) leave most of the banks they apply to without peers.** For the 46
  banks with heavy unused card lines the median is 0 peers; for the 21 large loan servicers, also
  0. This is the rules working as written, not a bug: a diversified bank cannot climb the ladder,
  and few banks hold half of an outlier's ratio. Two variants that fix part of it are built for
  your decision (section 5).
- **Synchrony comes out as intended in M4:** 7 peers, all card banks (Comenity Capital, Comenity,
  Barclays Delaware, Merrick, Credit One, Capital One, American Express), with a median card share
  of 66%. M0 to M3 return the 20 banks in its size band, whose median card share is 0.1% (section 7).
- **Recent mergers and new banks are built as traits:** 113 banks absorbed a material bank in the
  year to 2026Q3 (long-standing sister charters left out); 27 banks are under three years old.
  Excluding recent acquirers (M4xm) costs almost no coverage (section 6).
- **An independent review recomputed every 2026Q3 peer list from the spec and matched all 249,411
  peer rows exactly.** It found five defects, all now fixed: two in the recent-merger trait that
  mattered (section 10), three latent.
- 95 tests pass, 36 of them for Stage 3.

## 2. What was built

**Arms**, in `03_match.py`. M0 to M4 and M2w are the build instructions' arms. M5 adds the indicator
gates (your decision of 16 December). The variants are evidence for decisions and for Stage 4, not
arms to choose from.

| Arm | Score | Size | Gates | Floor |
|---|---|---|---|---|
| M0 | 13 loan lines ÷ total assets, squared distance (today's method, without the propensity score) | Fixed band 0.5–1.5× | None | No |
| M1 | Full asset mix, squared distance | Fixed | None | No |
| M2 | Asset overlap | Fixed | None | No |
| M2w | Squared distance weighted by the average share | Fixed | None | No |
| M3 | Combined overlap S = 0.5 assets + 0.3 funding + 0.2 revenue | Fixed | None | No |
| **M4** | Combined | Ladder for specialists and fee-based banks | Catalog defaults (= Rule 3) | 0.60 |
| **M5** | Combined | Ladder | M4 + servicing, custody and card-line gates | 0.60 |
| M4n1 | Combined | Ladder | Rule 3 with one main family allowed to miss | 0.60 |
| M4xm | Combined | Ladder | M4 + recent acquirers excluded | 0.60 |
| M4nf | Combined | Ladder | M4 | None (shows what the floor removes) |
| M5L | Combined | Ladder, also for a bank an indicator gate applies to | M5 | 0.60 |
| M5Lt | Combined | As M5L | M5, and a candidate at or above the trigger passes | 0.60 |

**Your recommendations, as built:**

| Decision (project status §4) | Built as |
|---|---|
| 1. Keep Securities and Liquidity specialists | Kept; they climb the ladder like any specialist |
| 2. Fee-based banks keep the revenue gate only | Kept |
| 4. One pool across call forms | One pool; `same_form` is a gate in the catalog at Allow |
| 5–6. Gate catalog, three states | `config/gate_catalog.csv`: nine gates, each Require, Allow or Exclude. The defaults reproduce Rule 3 exactly (tested against Stage 2's gate matrix). |
| "At least N" | `MATCH_MISS_ALLOWED` (0 by default); variant M4n1 at 1 |
| 7. Indicator gates | Servicing, custody, card lines; levels fixed in `config/thresholds.md` before any arm was scored |
| 8. M&A gate | Default Allow; four-quarter lookback; 10% materiality; Exclude tested as M4xm |
| 9. Fee-based banks climb the ladder | Yes |
| 11. New-bank flag and gate | Flag from the establishment date; gate at Allow |

**The matching rules as implemented** (`common.py`, parameters in `common.PARAMS`):

- Overlap is Σ min(xᵢ, xⱼ) over the lines, with the granularity rule applied pair by pair: where one
  bank's line is rolled up, both banks are compared at the rolled-up level. For assets the whole
  family is compared at family level (together with `a_other` when the line's amount sits there);
  for revenue, `r_trade` is merged into `r_other` when a 051 bank is in the pair. A line missing for
  a bank is never read as zero. The level used is counted for every pair of banks
  (`comparison_levels_all_pairs.csv`) and named on every peer row. In the current data no asset or
  funding line is ever rolled up, so the only merge that runs is trading revenue for 94% of pairs.
- Ladder: 0.5–1.5×, 0.33–3×, 0.2–5×, then no size limit. A bank climbs only while fewer than ten
  candidates qualify. The step used is recorded for every target.
- Selection: in the band, passes the gates, score at or above the floor; ranked by score, then size
  closeness, then cert number; at most 20; never padded. A gated arm flags low similarity when
  fewer than ten qualify at the widest band it reached.
- The 17 banks without a usable revenue mix are matched in M0 to M2w and marked `no_revenue_mix` in
  M3 onwards.
- Every peer row carries the comparison level used and a "why this peer" line: the three asset
  lines the two banks share most.

**Indicator gate rule** (`config/thresholds.md`, fixed before scoring). In each quarter, a bank
triggers the gate when its ratio is above the median plus two robust standard deviations of the
log ratio among banks with the activity. A candidate then passes when it holds at least half the
target's ratio. The gate is one-sided: it protects the servicer, not the non-servicer. 2026Q3
triggers: loans serviced 1.76× assets (21 banks), fiduciary assets 10.75× (94 banks), unused card
lines 6.6% of assets (46 banks). An indicator missing for a bank is left out of that bank's gates
and recorded.

**Recent merger trait.** The RIS merger file was decoded (codes from the FDIC RIS documentation).
An absorption is a merger or absorption without assistance (codes 221 to 225, 224 being a merger of
affiliated banks) or the acquisition of a failed bank or its bridge bank (211, 213, 215, 216), with
the acquirer as the surviving bank. It counts when it falls in the last four quarters and the
absorbed banks' last reported assets come to at least 10% of the acquirer's assets a year earlier.
A bridge bank never files, so its size is traced back to the failed bank. A merger is left out as a
group combining its own charters only when both banks were under one holding company for at least
a year before it. An absorption whose size cannot be found leaves the trait blank, not "no".

## 3. Score distributions and the floor

![Similarity scores, 2026Q3](../outputs/2026Q3_v2/review/stage3_score_distribution.png)

Combined score S, evaluation quarters (2023Q3 to 2026Q3, Q3 only) pooled:

| Pairs | Pairs scored | p05 | p25 | p50 | p75 | p95 | Share ≥ 0.60 | Share ≥ 0.72 |
|---|---|---|---|---|---|---|---|---|
| All pairs | 80,114,692 | 0.365 | 0.576 | 0.653 | 0.716 | 0.788 | 68.3% | 23.3% |
| Similar size (first band) | 17,983,855 | 0.457 | 0.605 | 0.675 | 0.733 | 0.800 | 76.2% | 30.3% |
| Similar size, passing the gate | 3,510,783 | 0.633 | 0.709 | 0.752 | 0.789 | 0.835 | 97.7% | 69.4% |
| M4 peers | 336,499 | 0.710 | 0.791 | 0.823 | 0.845 | 0.872 | 100% | 93.9% |

The three parts behave differently (medians for all pairs, similar-size gate-passing pairs, M4
peers): asset overlap 0.50, 0.67, 0.76; funding 0.77, 0.80, 0.86; revenue 0.91, 0.92, 0.94.
**Revenue overlap barely separates banks.** 96% of banks earn at least half their revenue as net
interest income (the median bank, 89%), so most pairs share 90% of their revenue mix. Its 20% weight adds about 0.18 to
almost every pair, which is part of why 0.60 is so easy to clear.

**Candidate floors** (`floor_proposals.csv`):

| Rule | Value |
|---|---|
| More alike than 95% of all pairs | 0.788 |
| More alike than 95% of similar-size pairs | 0.800 |
| Equal error: similar-size pairs above = gate-passing pairs below | **0.720** |
| Median of gate-passing similar-size pairs | 0.752 |
| Starting value | 0.600 |

**What each floor costs in M4**, 2026Q3, 4,250 banks with a revenue mix (`floor_scan.csv`). This is
context for the decision, not a tuning run: no outcome or evaluation measure is looked at.

| Floor | 20 peers | 0 peers | Low-similarity flag | Fee-based median peers | Specialists with 0 peers |
|---|---|---|---|---|---|
| 0.50 | 3,800 | 28 | 183 | 15 | 2 |
| 0.60 | 3,761 | 48 | 221 | 13 | 8 |
| 0.70 | 3,580 | 100 | 356 | 10 | 20 |
| **0.72** | 3,498 | 120 | 422 | 9 | 24 |
| 0.80 | 2,158 | 411 | 1,355 | 2 | 72 |

My reading: the floor is meant to stop a bank that passes the gate but differs in everything else
from becoming a peer. At 0.60 it stops almost nothing, because the revenue part lifts every score
and the gate has already removed the clearly different banks. The equal-error point is a rule that
can be stated in advance and uses no outcome. At 0.72 one in ten banks is flagged low-similarity,
which is what the flag is for. 0.80 empties too many groups.

## 4. Coverage by arm, and the banks without peers

2026Q3 (`coverage_by_arm.csv`):

| Arm | Group | Banks | 20 peers | 10–19 | 1–9 | 0 | Low-similarity |
|---|---|---|---|---|---|---|---|
| M0 to M2w | all | 4,267 | 4,228 | 27 | 12 | 0 | — |
| M4 | diversified | 3,572 | 3,321 | 84 | 130 | 37 | 167 |
| M4 | specialist | 559 | 428 | 94 | 29 | 8 | 37 |
| M4 | fee-based | 119 | 12 | 90 | 14 | 3 | 17 |
| M4n1 | diversified | 3,572 | 3,504 | 26 | 35 | 7 | 42 |
| M4n1 | specialist | 559 | 454 | 79 | 24 | 2 | 26 |
| M5 | diversified | 3,572 | 3,302 | 81 | 127 | 62 | 189 |
| M5 | fee-based | 119 | 6 | 76 | 31 | 6 | 37 |

In the fixed-band arms a bank gets fewer than 20 only when its band holds fewer than 20 banks: 39
banks, 29 of the 30 largest and the 10 smallest.

**Who gets no peer in M4** (48 banks, `review_m4_no_peers.csv`):

- *37 diversified banks.* Among them JPMorgan Chase (one bank in its band), Morgan Stanley's two
  banks, Ally, HSBC USA, UBS, USAA, Axos, Toyota Financial, BancFirst, Bancorp Bank, Cross River,
  Stride, Nelnet and Chain Bridge. 21 of the 37 hold three main families, all of which must match;
  the other 16 hold two. Removing the floor (M4nf) rescues 16 of them; allowing one miss (M4n1)
  rescues 30.
- *8 specialists and 3 fee-based banks* reach the widest band and still find none: TriState
  Capital, Beal Bank USA, Northpointe, Green Dot, John Deere Financial, WebBank, Jonesboro State,
  Cenlar, Square Financial Services, Credit One and DSRM National Bank. These are genuinely
  unusual balance sheets.

**The ladder** (M4, 2026Q3): 446 of 559 specialists match in the first band, 62 need the widest. Of
the 119 fee-based banks, 36 match in the first band and 35 need the widest; their median is 13
peers.

**Rule 3 share of the ungated arms' peers** (2026Q3): M0 68.2%, M1 78.7%, M2 76.8%, M2w 74.5%,
M3 72.8%. M0's peers are the least alike by business line, as the build instructions expect.

## 5. Indicator gates (M5) and the two variants

| Gate | Banks it applies to | M4 median peers | M5 | M5L (ladder) | M5Lt (ladder, pass at trigger) |
|---|---|---|---|---|---|
| Unused card lines | 46 | 2 | 0 (28 with none) | 1 (14) | 2 (10) |
| Fiduciary assets | 93 | 13 | 11 (7) | 11 (4) | 13 (1) |
| Loans serviced | 21 | 15 | 0 (11) | 2 (8) | 3 (6) |

Median peers, with the number of banks left with none in brackets (`m5_indicator_gates.csv`).

- *Why M5 empties these groups.* A triggered bank is an outlier by construction, and half its ratio
  is still far out in the tail. First Bank & Trust (South Dakota) has unused card lines of 1.99× its
  assets and has 20 peers in M4 and none in M5; Bank of England services loans of 5.4× its assets
  and goes from 20 peers to none. Credit First's unused card lines are 285 times its assets; no bank
  anywhere holds half of that. A diversified bank cannot climb the ladder, so it cannot look further.
- *M5L* lets a bank an indicator gate applies to climb the ladder. *M5Lt* also passes any candidate
  at or above the trigger, so that "is a big servicer" is enough. Both change rules; neither is
  M5 as agreed.
- *Custody adds little,* as expected: the fee-line gate already catches most custody banks.
- The card-line gate applies mostly to banks that are already short of peers (M4 median 2). The
  gate is right that these banks are different; the problem is that there are few of them.

## 6. Recent merger and new bank

2026Q3 (`traits_summary.csv`, `merger_events.csv`, `affiliate_tests.csv`):

- **113 banks are recent acquirers**: five of them through failed-bank acquisitions. Another 28
  absorbed a bank below the 10% materiality level. None is unknown in 2026Q3; one bank is in each of
  four earlier quarters (an absorption with no reported size).
- Absorptions in the year to 2026Q3: 131 mergers (code 223), 25 mergers of affiliated banks (224),
  6 failed-bank acquisitions (211) and 1 absorption (221). Only 8 are left out as sister charters
  held together for a year or more.
- *Why code 224 and pooling do not decide.* When one holding company buys another and merges the
  banks later, FDIC codes the bank merger as an affiliate one, or records it under pooling. Flagstar
  absorbing New York Community Bank ($63 billion, code 224), Busey absorbing CrossFirst
  ($7.4 billion, pooling) and U.S. Bank absorbing MUFG Union ($100 billion, pooling) are all of this
  kind, and each surviving bank's profile blends two balance sheets.
- **27 banks are under three years old.**
- **Excluding recent acquirers (M4xm)** changes coverage very little: banks without a peer rise
  from 48 to 49, and the low-similarity flags from 221 to 229. Whether it improves peer quality or
  stability is a Stage 4 question.

## 7. Synchrony

| Arm | Band step | Peers | Median card share of peers | Peers under 10% cards | Median score |
|---|---|---|---|---|---|
| M0 to M3 | 1 | 20 | 0.1% | 19 | 0.427 |
| M4 | 4 (no size limit) | 7 | 66.4% | 0 | 0.736 |
| M5 | 4 | 4 | 73.9% | 0 | 0.838 |

Synchrony's size band holds exactly 20 banks, so every fixed-band arm returns the same 20, whatever
its score. The build instructions quote 27% as the median card share of Synchrony's production peers
under M0; this M0 gives 0.1%. Production adds a propensity score, which is not in the repository,
so the figure is not reproduced and should not be compared.

## 8. Checks, tests and what was not verified

**Checks in the script** (each stops the run if it fails): no gated arm with a floor returns a peer
below the floor; no gated arm without misses returns a peer that fails Rule 3; every target has a
band step; no bank is its own peer or appears twice. The Stage 2 main lines are recomputed and
compared before matching. One quarter is rerun by a test and must reproduce the stored peers.

**Tests** (`tests/test_stage3.py`, 36): the five-bank hand-computed fixture; overlap symmetric,
between 0 and 1 and 1 with itself; the granularity rule at family level and for trading revenue;
M0 to M3 return 20; M4 never returns a peer that fails the gate or floor and never pads; the ladder
for specialists and fee-based banks; the low-similarity flag; tie-breaks; determinism; the catalog
defaults equal Rule 3; Allow, Exclude, at-least-N, indicator and trait gates; the fixes from the
review; and data tests on the stored outputs. The full suite (95 tests) passes.

**Independent review.** A separate review of the matcher against the build instructions, with
adversarial verification of each finding. Results in section 10.

**Not verified, or a reading of the rules:**

- *Merger codes* are decoded from FDIC's documentation. The review checked the large cases by hand
  (SVB, Signature, First Republic, NYCB, CrossFirst, MUFG Union, Premier); the rest were not checked
  bank by bank. The "held together for a year" test is my reading of what a reorganisation is; a
  group that formed a new holding company shortly before combining its banks would count as a
  merger.
- *Partial purchases of a failed bank* count the failed bank's whole last reported assets (Flagstar
  bought part of Signature Bank). This can only overstate materiality.
- *Materiality* uses the absorbed bank's last reported assets against the acquirer's assets a year
  earlier. Where the earlier figure is missing it uses current assets less the absorbed assets.
- *The low-similarity flag* is read as "fewer than ten qualify at the widest band the bank reached".
  For a diversified bank that is the first band.
- *Indicator triggers* are set by a rule I chose (median plus two robust standard deviations of the
  log ratio). The rule was fixed before any arm was scored. The levels themselves were not
  reviewed by anyone who knows these businesses.
- *M0* cannot be checked against production (section 7).
- *Runtime:* the full run takes about four minutes.

## 9. Decisions needed

| # | Decision | Recommendation | Alternative |
|---|---|---|---|
| 1 | `SIM_FLOOR` for Stage 4 | **0.72** (equal-error rule). Sensitivity at 0.60 and 0.80 in place of 0.50 and 0.70. | Keep 0.60 and the specified sensitivity (0.50, 0.70); the floor then does almost nothing and M4 ≈ M4nf. |
| 2 | M5 design | Carry **M5 as agreed and M5Lt** into Stage 4, and decide on the evidence. | M5 only, reporting that it empties the card and servicing groups. |
| 3 | "At least N" (M4n1) | Carry it into Stage 4 as a variant and decide when main-line match is measured. | Drop it; keep "match all" as Rule 3 says. |
| 4 | Large diversified banks without peers (JPMorgan Chase, Morgan Stanley, Ally, USAA…) | No rule change now. Report them in Stage 4 and look again with M4n1's results. | Give diversified banks above a size (for example $100 billion) the ladder: a rule change. |
| 5 | Recent-merger gate | Keep the default at Allow; compare with M4xm on stability at Stage 4. | Default Exclude. |
| 6 | Revenue overlap barely separates banks | Note it; leave the weights at 0.5 / 0.3 / 0.2 (they are not tuned). | Ask for a Stage 4 sensitivity with weights 0.6 / 0.4 / 0. |
| 7 | What counts as a group combining its own charters (left out of the merger trait) | Both banks under one holding company for at least a year before the merger | The quarter before only, or FDIC's code 224 and pooling, which also catch holding-company acquisitions (Flagstar and NYCB) |

## 10. Independent review

Four reviewers worked independently of the code's author: spec compliance, core matching logic, the
Stage 3 script, and a recomputation from the build instructions without calling the matcher. A
verifier then tried to refute each finding.

**The matcher is right.** The recomputation rebuilt every 2026Q3 peer list for M2, M3 and M4 from
the spec text: all 249,411 peer rows and 12,801 target rows matched exactly (peers, ranks, scores,
band steps, peer counts). A second reference implementation of all twelve arms agreed on 237
targets chosen to exercise the gates and the ladder, and on 3,600 sampled pairs. The equal-error
floor recomputes to 0.72.

**Five defects confirmed, all fixed and tested:**

| Defect | Effect | Fix |
|---|---|---|
| The affiliate tests (code 224, pooling, same holding company the quarter before) dropped real acquisitions closed through the holding company first | Flagstar, Busey, WesBanco and U.S. Bank were not flagged after absorbing NYCB, CrossFirst, Premier and MUFG Union | Left out only when both banks were under one holding company for a year before the deal; 98 → 113 recent acquirers in 2026Q3 |
| Bridge-bank purchases (code 216) were not counted | First Citizens was not flagged after SVB | 216 added; the bridge bank's size traced back to the failed bank |
| An absorption with no reported size was summed as zero | Read as immaterial instead of unknown | Left blank and counted as unknown |
| An unbuilt asset line whose amount sits in `a_other` was merged with `a_other` only, not compared at family level; the "why" text then credited the residual to that family | Latent: no asset line is rolled up in the data | Whole family compared at family level with `a_other`; the cell is named "Commercial real estate + Other" |
| Pairs whose revenue could not be compared were labelled as compared line by line; arm overrides of `GATE_RATIO`, the score weights or the trigger were silently ignored | Mislabel in `comparison_levels.csv` (2,170 peer rows in M0 to M2w, 2026Q3); the override issue was latent | Labelled "revenue not compared"; such an override now raises an error |

Two findings were refuted: a test that had already been corrected, and a request for a
per-requirement gate breakdown on each peer row (every peer of a gated arm passes all of that arm's
gates, and which gates applied is recorded per target). The review also noted that the build
instructions ask for the comparison level of every pair, not only of the peers chosen; that table
has been added.

**Second check, after the fixes.** A further reviewer tried to break the five fixes and recomputed
the merger trait from the raw files for the four evaluation quarters: it matched exactly, unknowns
included. It found one more latent gap, now closed: the size lookup for a bridge bank could follow
any earlier merger, so a bank of unknown size could have taken the size of a bank it absorbed years
before. A second checker recomputed every figure in this report; nine wording or figure errors it
found are corrected here. It names one merger the "held for a year" rule gets wrong: Premier Bank
Rochester into Premier Bank Minnesota (2022), two charters that joined one new holding company nine
months earlier.

**Code review, after that.** Three more latent defects in the merger trait, fixed and tested; no
flag or share changed on rerun:

- The size of a merger record with no reported assets is now traced only through banks that never
  filed a Call Report (bridge banks and deposit insurance national banks), and every failed bank
  that went into them in the 30 days before is added up. A blank for a bank that files stays blank.
- A bank whose assets are missing both a year earlier and now is left blank, not counted as an
  acquirer.
- A sister bank chartered within the year counts as held by the group since it first appears in
  the structure file, so merging it into the main bank is not an acquisition. No such event occurs
  in the data since 2022.
