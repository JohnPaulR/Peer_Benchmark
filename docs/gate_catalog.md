# Matching gates: purpose, state and research needed

Updated 17 December 2026 · as-of quarter 2026Q3 · variable set v2

A matching gate is a test a candidate bank must pass before it can be a peer of a target bank. The
score ranks the banks that pass; a gate decides who is allowed to be ranked at all. This page lists
every gate that is built, specified, proposed or ruled out, and what still has to be found out about
each. (A *stage* gate, the approval stop at the end of a build stage, is a different thing; those
are in `docs/project_status.md`.)

## 1. Summary

**Every gate in the catalog is now built** (Stage 3, 17 December), in `config/gate_catalog.csv` and
`common.gate_pass`, each with three states: **Require**, **Allow** or **Exclude**. The default
states reproduce Rule 3 exactly, so M4 is still the arm the build instructions specify. The other
gates sit at Allow by default and are switched on by named arms: M5 (indicator gates) and the
variants M4n1, M4xm, M5L and M5Lt. The size ladder and the similarity floor are built as Rules 5
and 6. Results are in `docs/stage3_matching.md`.

| State | Meaning | Gates |
|---|---|---|
| **Built, on by default** | Require in M4 | Main family, dominant line, fee line; size ladder; similarity floor |
| **Built, off by default** | Allow in M4; Require or Exclude in a named arm | Indicator gates (servicing, custody, card lines), recent merger, new bank, same call form |
| **Idea** | Named, not yet examined | Other indicators, charter, ownership, geography |
| **Not recommended** | Examined and advised against as a default | Call form as a hard split |
| **Never** | Ruled out by the build instructions | Any outcome; specialty class as an input |

`config/gate_catalog.csv`:

| gate_id | Kind | Default | Arms that change it |
|---|---|---|---|
| `main_family` | business line | Require | M4n1 lets one family miss |
| `dominant_line` | business line | Require | — |
| `fee_line` | business line | Require | — |
| `ind_serviced` | indicator | Allow | Require in M5, M5L, M5Lt |
| `ind_fid_assets` | indicator | Allow | Require in M5, M5L, M5Lt |
| `ind_card_lines` | indicator | Allow | Require in M5, M5L, M5Lt |
| `recent_merger` | trait | Allow | Exclude in M4xm |
| `new_bank` | trait | Allow | — |
| `same_form` | same as target | Allow | — |

## 2. Built: the business-mix gates (Rule 3)

**Purpose.** A peer must be in the same business as the target. A candidate has to hold at least
half (`GATE_RATIO` 0.50) of the target's share in each thing the target is defined by. The test is
relative to the target, so a bank with 40% in commercial real estate asks for 20%, and a bank with
70% asks for 35%.

| Gate | Applies to | Test on the candidate | Requirements in 2026Q3 |
|---|---|---|---|
| **Main family** | Every bank that is not fee-based | Share of gross assets in each of the target's main families (one to three, Rule 1) ≥ 0.5 × the target's share. All must pass. | 10,407 across 4,148 banks |
| **Dominant line** | An asset specialist with one line holding 60% or more of its top family | Share of gross assets in that line ≥ 0.5 × the target's share | 453 |
| **Fee line** | A fee-based bank (one fee line ≥ 40% of revenue) | Share of revenue in that line ≥ 0.5 × the target's share. This **replaces** the family and line gates (JP, 15 Dec). | 119 |

Rules that go with them, all built and tested:

- A candidate whose line is rolled up or missing does not pass a requirement on that line. Missing
  is never treated as zero.
- A bank whose revenue mix is not usable (no income history, or net revenue of zero or less) has an
  unknown fee flag and blank revenue lines; it cannot pass a fee-line gate. 17 banks in 2026Q3.
- A target with no requirement at all is passed by no other bank. No bank is in that position today.
- Net interest income and other income are never fee lines.

**What the data show** (2026Q3, fixed size band of 0.5 to 1.5 times the target's assets, before any
similarity floor; `outputs/2026Q3_v2/stage2/gate_pool_by_group.csv`):

| Group | Banks | Median banks passing | Banks with fewer than ten passing |
|---|---|---|---|
| Diversified | 3,573 | 190 | 146 |
| Asset specialist | 575 | 58 | 105 |
| Fee-based | 119 | 13 | 38 |

**Open points and research**

- *"All must pass" is strict for a bank with three main families.* A test on 2026Q3 found that 289
  banks have fewer than ten gate-passing banks under "match all", 100 under "all but one" and 81
  under "any one". For diversified banks, 146 fall to 19. This is the case for the "at least N"
  control in section 6. It changes Rule 3, so it is JP's decision, and Stage 4 should measure what
  it costs in main-line match.
- *The largest diversified banks run short and have no ladder:* 23 of the 26 above $100 billion have
  fewer than ten passing banks in the fixed band. The rules widen the band only for specialists.
  Stage 3 builds this as written and reports it.
- *The fee-line gate ignores the balance sheet.* 70 banks are both asset specialists and fee-based.
  Credit One Bank holds 74% of its assets in card loans and is gated on loan-sale income instead.
  Open as Stage 2 decision 2; the option is to apply both gates when both flags hold.
- *Securities and Liquidity specialists are mixed groups* (they include new banks and trust banks
  holding cash and securities). Their family gate is a weak statement about business model. Open as
  Stage 2 decision 1.
- *`GATE_RATIO`, `SPECIALIST_SHARE` and `MAIN_COVERAGE` are starting values.* Stage 4 runs the
  sensitivity. 542 banks sit within five points of the specialist threshold, and moving
  `MAIN_COVERAGE` by ten points changes the main families of 24% to 43% of banks.
- *Other income is not a fee line,* so card-programme and fintech-partner banks (46 banks earn 40%
  or more from it) have no revenue gate. Research: whether Schedule RI-E in the FFIEC bulk data
  gives interchange and programme fees for enough of these banks to build a line. RIS does not
  carry those items.

## 3. Built at Stage 3: size and similarity (Rules 5 and 6)

| Gate | Purpose | Test | State |
|---|---|---|---|
| **Size band and ladder** | Peers of similar size; a specialist may trade size for business match | Candidate's assets within 0.5–1.5× the target's. A specialist or fee-based bank with fewer than ten qualifying banks widens to 0.33–3×, then 0.2–5×, then no limit. The step used is recorded. | Built |
| **Similarity floor** | No peer below a minimum likeness | Combined overlap score ≥ `SIM_FLOOR` (0.60 to start). At most 20 peers, never padded; a group under ten is flagged. | Built; 0.72 proposed |

**Research**

- `SIM_FLOOR`: at 0.60 the floor hardly acts (98% of gate-passing similar-size pairs clear it, and
  it removes 2.2% of the peers M4 would pick without it). Proposed 0.72, the equal-error point between similar-size pairs
  and gate-passing pairs. Stage 3 decision 1.
- Fee-based banks climb the ladder (JP, 17 Dec). Their median in M4 is 13 peers.
- Diversified banks with too few peers: 37 get none in M4 (JPMorgan Chase, Morgan Stanley, Ally,
  USAA and others). A ladder for them would be a rule change; Stage 3 decision 4.
- Composition depends on size, so each arm's peers should be reported by size as well as by match.
- In the user pane, size is better shown as its own control (a band) than as a three-state gate.

## 4. Built, off by default: indicator gates (arm M5)

**Purpose.** Some businesses do not sit on the balance sheet, so the asset mix cannot see them: loan
servicing, custody and trust, card programmes, securitization. The indicators can. The build
instructions hold the indicators out of the score so they can test the match; they may be used as
gates. JP agreed on 16 December to add them as a separate arm, M5 = M4 plus these gates, so that
the report shows what they add.

**Evidence** (`docs/business_model_validity.md` §7): of the banks with a strong signal, few have a
category that reflects it.

| Indicator | Strong signal | Banks | Category reflects it | State |
|---|---|---|---|---|
| `i_serviced` loans serviced for others ÷ assets | above 1× | 41 | 10 | Built (M5) |
| `i_fid_assets` fiduciary and custody assets ÷ assets | above 10× | 95 | 81 | Built (M5) |
| `i_card_lines` unused card lines ÷ assets | above 1× | 17 | 6 | Built (M5) |
| `i_securitized` securitized loans ÷ assets | above 25% | 14 | 4 | Proposed; needs a definition first |
| `i_unused_commit` unused commitments excluding cards ÷ assets | above 50% | 14 | not measured | Idea; new in v2 |
| `i_hfs` loans held for sale ÷ assets | — | — | — | Idea |
| `i_brokered`, `i_uninsured` | — | — | — | Idea; closer to funding choices than business lines |
| `i_dep_per_office` deposits per office | — | — | — | Idea; mostly a size measure (rank correlation 0.61 with assets) |
| Foreign deposits (`f_foreign`) | any | 31 of the 81 form 031 filers | — | Idea; a better "international bank" test than the form |

**Suggested form of the test.** Two-sided: when the target is above a trigger level, the candidate
must hold at least a set fraction of the target's ratio, compared on the log scale (the `scale`
column of the mapping file). Optionally the reverse too: a target without the activity excludes
candidates far above the trigger.

**As built** (`config/thresholds.md`, fixed before any arm was scored): a bank triggers a gate when
its ratio is above the median plus two robust standard deviations of the log ratio, among banks with
the activity, by quarter. A candidate passes at half the target's ratio. One-sided. 2026Q3 triggers:
loans serviced 1.76× assets (21 banks), fiduciary assets 10.75× (94), unused card lines 6.6% (46).

**Finding (Stage 3).** Pass at half the target's ratio leaves the card-line and servicing banks with
a median of 0 peers, because a triggered bank is an outlier and a diversified bank cannot climb the
ladder. Variant M5L adds the ladder; M5Lt also passes any candidate at or above the trigger (card
lines median 2 peers, servicing 3, custody 13). Stage 3 decision 2.

**Research, now partly answered**

1. *Trigger and pass levels.* Set as above; the levels have not been reviewed by anyone who knows
   these businesses. Originally: none was set. The "strong signal" levels above were chosen to describe
   the problem, not to gate on. They should be set from each indicator's distribution (for example a
   break in the upper tail) and fixed in `config/thresholds.md` before any arm is scored, so that
   they are not tuned to results.
2. *One-sided or two-sided.* A one-sided gate protects the servicer from being matched with
   non-servicers; a two-sided gate also protects the non-servicer. Two-sided shrinks more pools.
3. *The held-out test.* Held-out balance (Stage 4) uses the indicators because no arm sees them.
   Once an indicator is a gate it is no longer held out for M5. The report must show the gated and
   ungated indicators separately.
4. *`i_securitized`* is built from different fields on each form (seven loan types on the 031, two
   on the 041, one total on the 051). It needs one definition every form supports before it gates
   anything.
5. *`i_fid_assets` and `r_fid` overlap* (rank correlation 0.74), and the fee-line gate already
   catches 81 of the 95 custody banks. The gate may add little beyond the 14 it misses.
6. *Missing values.* An indicator missing for a bank is left out of that bank's gates and flagged
   (build instructions). Before an indicator gates anything, check by form that a blank cannot be
   read as "does not have the activity".
7. *Reporting basis.* Fiduciary assets use the December value; the others are four-quarter
   averages.

## 5. Built, off by default: trait gates

A trait gate is a yes/no fact about a bank, not a share of its business. The default for every
trait gate is **Allow** (no effect), so that the default match is the one the build instructions
specify.

### Recent merger (M&A)

**Purpose.** A bank that has just absorbed another has a profile that blends two balance sheets over
its four-quarter window, and its recent results carry deal accounting. A user may not want it as a
peer; a user at a bank that has just merged may want peers that have.

**As built** (Stage 3): absorptions (codes 221, 222, 223, 225) and failed-bank acquisitions (211,
213, 215) in the last four quarters, with absorbed assets at least 10% of the acquirer's assets a
year earlier; bridge-bank purchases (216) count, with the size traced back to the failed bank. A
merger is left out only when both banks were under one holding company for a year before it; code
224 and pooling do not decide, because a holding-company acquisition followed by a bank merger is
coded that way (Flagstar and NYCB, Busey and CrossFirst). An absorption of unknown size leaves the
trait blank. 113 banks are recent acquirers in 2026Q3 (5 through failed banks); 8 sister-charter
mergers were left out. Excluding recent acquirers (M4xm) moves the banks without a peer from 48 to
49.

**Evidence before it was built** (RIS merger file `MERG`, 28,594 records; counts include affiliate
consolidations):

- In the year to 2026Q3, 147 banks in the universe (3.4%) absorbed another institution. For 119 of
  them the absorbed bank's last reported assets were at least 10% of the acquirer's pre-deal assets,
  and for 66 at least 25%. Over three years, 250 banks pass the 10% test.
- Median one-year asset growth is 31% for acquirers and 3% for other banks.
- 105 other banks grew more than 25% in a year with no merger on record.

**Definition proposed on 16 Dec (now built, above).** Absorbed institutions in the last four quarters with combined last-reported
assets of at least 10% of the acquirer's assets a year earlier. Default state Allow; Stage 4 tests
Exclude as a sensitivity (does removing recent acquirers improve peer quality or stability?).

**Research needed**

1. *Decode the merger type fields.* Done from FDIC's documentation: 223 merger, 221 absorption,
   222 consolidation, 225 partial purchase and assumption, 211/213/215 failed-bank acquisitions,
   224 affiliate merger, 216 bridge-bank purchase; `MERGMETH` 1 pooling, 2 purchase, 3 failed
   institution. Large cases checked by the Stage 3 review; the rest not checked bank by bank.
2. *Holding-company test.* Done, and it decides: both banks under one `RSSDHCR` the quarter before
   the deal and a year before that. 8 events in the year to 2026Q3. (The quarter before alone finds
   20, code 224 finds 25 and pooling 27, but these include third-party acquisitions closed at the
   holding company first.)
3. *Materiality and lookback.* 10% and four quarters are proposals. The lookback should match the
   profile window, since that is what the merger distorts.
4. *Branch and portfolio purchases* are not in the merger file. The 105 fast growers may include
   them. Growth is partly an outcome under the build instructions, so growth itself should not be
   the gate.
5. *The target side.* If the target has just merged, its own profile is blended. Options: flag only;
   or use the latest quarter instead of the average, which would be a profile rule change.
6. *Failed-bank acquisitions* may deserve their own value, since the acquirer did not choose the mix.

### New bank

**Built** (Stage 3): flag when the bank is under three years old at the quarter end, from `ESTYMD`.
27 banks in 2026Q3. Gate at Allow; no arm uses it yet.

**Purpose.** A bank under three years old holds cash and securities while it builds a loan book, and
the rules read that as a business model: 14 of the 45 Liquidity specialists are under three years
old. **Proposed:** a flag in the bank table from the establishment date (`ESTYMD`), and a trait gate
with default Allow. **Research:** whether three years is the right cut (how fast the asset mix
settles after opening); how to treat a charter that is new because of a conversion or reorganisation
and not a new business.

### Call form

**Not recommended** (`docs/call_form_review.md`). Among banks of $100 million to $5 billion, form 041
against 051 is predicted by size (AUC 0.64) and hardly better with the business mix added (0.65). A
hard split would raise the banks short of peers from 289 to 477, and 82 banks changed form between
2023Q3 and 2026Q3. Form 031 marks international activity poorly: only 31 of 81 filers report foreign
deposits. **JP chose one pool (17 Dec).** `same_form` is in the catalog at Allow for the pane. When
a bank that reports trading revenue is compared with a 051 bank, `r_trade` is merged into other
income for that pair (built).

### Specialty class, charter, ownership, geography

- **Specialty class** (credit card, trust, bankers' bank, FDIC concentration groups): by the build
  instructions these are labels and checks, never inputs to an arm, because Stage 4 uses them to
  test whether the rules recover known groups. A user filter on them in the pane would be a product
  decision outside the prototype. Note that none of the 11 bankers' banks is flagged by any rule;
  their recovery is a Stage 4 measure.
- **Charter and ownership** (regulator, thrift or commercial, mutual or stock, Subchapter S, holding
  company): named in the build instructions as filters and labels. Idea only. **Research:** which
  structure-file fields are filled and reliable.
- **Geography** (state, region, metro or rural): Idea only. Common in today's peer tools; it cuts
  pools hard, so it should never be on by default.

## 6. User control of the gates (catalog built; pane not in scope)

JP's idea (16 December): show the user the default gates for their bank and let them set each one.

- **Three states per gate.** *Require* (JP's "exclusive"): the peer must pass. *Allow* ("include"):
  no effect; the peer may or may not have it. *Exclude*: the peer must not have it. The names are a
  suggestion; "include" can be read as either of the first two.
- **Defaults reproduce M4.** The bank's own main families, dominant line or fee line start at
  Require; every other gate starts at Allow. A reset returns to this.
- **And/or without writing logic.** One control over the required business-line gates: "match all"
  (default) or "at least N of them". Trait gates are always "and".
- **Guardrails.** Show the number of qualifying banks as the user changes a gate. Mark a peer group
  as custom when any gate differs from the default. Size is a separate control. Outcomes are never
  offered as gates.
- **How it would be built.** Gates become rows in a catalog file (gate ID, kind, test, parameter,
  default state), read by the matcher in the same way the variable set is read from the mapping
  file. Each arm is then a set of states: M4 is the defaults, M5 adds the indicator gates.

**Research and decisions needed**

1. *Approval of the design.* Approved 17 Dec and built.
2. *What Exclude means for a business line.* Built as proposed: the line is one of the candidate's
   main families (or its dominant or fee line). Fixture-tested; no arm uses it.
3. *"At least N"* is built as `MATCH_MISS_ALLOWED` and reported as variant M4n1: diversified banks
   without a peer fall from 37 to 7, and 23% of its peers fail the full gate.
4. *Evaluation.* Stage 4 measures the default states and named variants only. A user's custom
   selection is not evaluated, which is why the custom mark matters.
5. *Power BI.* Whether gates and scores can be recalculated at query time is untested. It is a
   question for the Stage 5 feasibility note; the pane itself is outside this build.

## 7. Never gates

From the build instructions, "Left out on purpose":

- **Outcomes:** yields, margin, efficiency, loss rates, earnings. They are what the peer group is
  used to judge, so they cannot choose the peers.
- **Partly outcomes:** capital ratios and growth rates. Treated the same way.
- **Specialty class as an input** to any arm (see section 5).

A gate proposal that amounts to "banks that perform like mine" belongs to the next round's "who
performs better" filter, not to the gate catalog.

## 8. Research by priority

| Priority | Item | Blocks |
|---|---|---|
| Stage 3 gate | `SIM_FLOOR`; M5 design (ladder, pass at trigger); "at least N"; large diversified banks without peers | Stage 4 |
| Stage 4 | Cost of "at least N"; `SPECIALIST_SHARE` and `MAIN_COVERAGE` sensitivity; M&A Allow against Exclude; M5 against M5Lt | Findings |
| Before `i_securitized` gates anything | One definition every form supports | — |
| Can wait | Schedule RI-E split of other income; new-bank age cut; charter and ownership fields; branch purchases; merger decoding checked bank by bank; Power BI query-time test | Later rounds |
