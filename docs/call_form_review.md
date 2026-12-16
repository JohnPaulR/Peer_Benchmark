# Should peers be segmented by Call Report form?

As of 2026Q3 · variable set v1 · question from JP, 16 December 2026

JP asked whether peers should be hard-segmented by Call Report form (only 031 banks compared with
031 banks, and so on), and whether the 041 and 051 should be split or combined. This note tests
that on the 2026Q3 data. The analysis is in `analysis/call_form_review.py`; its tables are
`outputs/2026Q3_v1/review/form_*.csv`. Nothing upstream was changed.

## 1. Answer

**Recommended: no hard split by form. Combine 041 and 051. Do not split off the 031 either.
Handle the form where it matters, which is data comparability for a few lines, not business
model.**

- **Between 041 and 051, the form reflects size and a filing choice, not a business model.** At
  the same size, a bank's asset, funding and revenue mix barely tells the two forms apart. Its
  nearest banks by business mix are no more likely to share its form than chance, and the form
  explains nothing about ROA or efficiency once size and category are known.
- **A hard split by form is costly.** Banks with fewer than ten gate-passing candidates in the
  first size band rise from 289 to 477. Small 041 filers are hit hardest: 55 of the 63 under
  $100 million would fall below ten.
- **The 031 is not a business model either.** The banks above $100 billion all file it, so the size
  band already keeps them together. Below that it is a mixed group: foreign-owned banks, banks in
  the territories, and trust and limited-purpose subsidiaries of large groups. Only 31 of the 81
  031 filers report any foreign deposits. A split would leave 79 of the 81 with fewer than ten
  peers.
- **The form does matter for comparing some lines** (section 5): two revenue lines are not collected
  on the 051, and one indicator is built from different fields on each form. That needs a rule at
  Stage 3, not a segment.

A hard split by form would be a new matching rule, so it is your decision. This note is evidence
for it.

## 2. Who files which form

| Size | 031 | 041 | 051 | Banks |
|---|---|---|---|---|
| Under $100M | 4 | 63 | 501 | 568 |
| $100M–300M | 4 | 144 | 1,072 | 1,220 |
| $300M–1B | 1 | 220 | 1,205 | 1,426 |
| $1B–3B | 9 | 188 | 419 | 616 |
| $3B–5B | 5 | 93 | 50 | 148 |
| $5B–10B | 6 | 116 | 10 | 132 |
| $10B–100B | 19 | 105 | 0 | 124 |
| $100B and over | 33 | 0 | 0 | 33 |
| **All** | **81** | **929** | **3,257** | **4,267** |

- The 051 is open to banks under $5 billion with only domestic offices (eligibility is set on the
  prior year's assets, so a few 051 filers sit just above $5 billion). An eligible bank may file
  the 041 instead, and 708 banks under $5 billion do.
- **The form changes over time.** 82 banks moved between 041 and 051 from 2023Q3 to 2026Q3 (69 to
  the 051, 13 back), and 31 banks changed form in the last year alone. A peer group fixed by form
  would change when a bank changes its paperwork.

## 3. Does the form say anything about the business model?

**Telling 041 from 051 by business mix.** Among the 3,391 banks of $100 million to $5 billion
(645 on the 041), a gradient-boosted classifier tells the two forms apart with a cross-validated
AUC of 0.64 from size alone. Adding the full asset, funding and revenue mix raises it to 0.65.
Almost all of what separates the forms is size. (`form_auc.csv`)

**Nearest banks by mix.** For each bank, I took its ten nearest banks by business mix (Hellinger
distance on asset, funding and revenue shares) within its 0.5–1.5 size band. I then compared the
share of those ten on the bank's own form with the share on its own form among all banks in the
band. If the form marked a business model, the nearest banks would share it more often than the
band as a whole.

| Target's form | Banks | Same form, all banks in the band | Same form, ten nearest by mix | Ratio |
|---|---|---|---|---|
| 041 | 928 | 37.3% | 39.1% | 1.05 |
| 051 | 3,254 | 84.3% | 85.5% | 1.01 |
| 031 | 58 | 18.7% | 17.9% | 0.96 |

The ratio is close to 1 in every size class (0.97 to 1.17 for the 041, 0.84 to 1.08 for the 051).
The matching would mix forms as freely as the size band does. (`form_neighbours.csv`)

**Where the mixes differ, the gap is small.** Between 041 and 051 banks of $100 million to
$5 billion in the same size class, no line differs in mean share by more than 4.4 points. The clearest pattern is that small 041 filers lean
slightly toward trust business: 4.9% of revenue from fiduciary income against 1.1% for 051 banks of
$100–300 million, with correspondingly less net interest income. Among banks under $5 billion,
3.2% of 041 filers are fee-based trust banks against 1.5% of 051 filers; 85% and 84% are
diversified. The rules already pick these banks out by their revenue line.
(`form_mix_gap.csv`, `form_composition.csv`)

**Outcomes.** Adding the form to the models of the validity report changes nothing
(cross-validated R², normal scores, fee-based banks left out):

| Model | Pre-tax ROA | Efficiency ratio |
|---|---|---|
| Size + category | 0.079 | 0.098 |
| Size + category + form | 0.078 | 0.099 |
| Gradient boosting, log assets + mix | 0.342 | 0.399 |
| Gradient boosting, log assets + mix + form | 0.341 | 0.400 |

(`form_outcomes.csv`)

## 4. What a hard split would cost

Other banks that pass each bank's gate within the first size band (0.5–1.5), before any similarity
floor:

| Form | Size class | Banks | Fewer than 10, no split | Fewer than 10, split by form | Fewer than 10, 031 apart, 041 + 051 together |
|---|---|---|---|---|---|
| 031 | all sizes | 81 | 46 | 79 | 79 |
| 041 | Under $100M | 63 | 9 | 55 | 10 |
| 041 | $100M–1B | 364 | 14 | 55 | 14 |
| 041 | $1B–10B | 397 | 42 | 58 | 43 |
| 041 | $10B–100B | 105 | 35 | 37 | 37 |
| 051 | Under $100M | 501 | 56 | 72 | 56 |
| 051 | $100M–1B | 2,277 | 56 | 72 | 56 |
| 051 | $1B–10B | 479 | 31 | 49 | 32 |
| **All** | | **4,267** | **289** | **477** | **327** |

The median bank's pool falls from 166 to 104 under a split by form. The size ladder of Rule 5
widens the band only for specialists, so most of the 188 extra short pools would stay short.
Splitting off only the 031 costs less (38 more short pools), but all of the cost falls on the 031
banks, and the 48 below $100 billion lose almost every candidate. (`form_pool_cost.csv`;
`form_pool_lost.csv` lists the 188 banks that have ten or more without a split and fewer than ten
with one.)

## 5. Where the form does matter: comparable lines

**Status, 16 December 2026:** variable set v2 folds `r_secz` into `r_other` on every form, so
`r_trade` is the only revenue line left that differs. The table below describes v1.

The form changes what is reported, so a few lines do not mean the same thing on every form:

| Line | Difference by form | Effect today | Suggested handling at Stage 3 |
|---|---|---|---|
| `r_trade`, `r_secz` | Not collected on the 051; folded into `r_other` | A 051 bank shows these lines blank, so it fails any gate on them. That is correct: it cannot show the activity. | In the revenue overlap, compare a 041 or 031 bank with a 051 bank on the 051 line set: merge these two lines into `r_other` for that pair, as this note does. |
| `i_securitized` | Built from different fields: seven loan types on the 031, two on the 041, one total on the 051 | Not used in matching yet | If it becomes a gate, build one definition every form supports, or compare it only within a form. |
| `a_fin_inst`, `a_fin_other` | The 031 uses the consolidated field for loans to other depository institutions | Small, and the 031 banks are compared mostly with each other through size | None needed. |
| `f_foreign` | Structurally zero on the 041 and 051 | It is the one real business difference the 031 carries; it is already in the funding mix | Consider a gate for a target with material foreign deposits (for example over 10% of funding), as with the indicators in the validity report. |

## 6. Options

1. **Recommended: no split.** 041 and 051 together, 031 included. Add the cross-form comparison
   rule for `r_trade` and `r_secz` at Stage 3, and show each peer's form in the review pack so a
   reader who wants like-for-like Call Report schedules can see it.
2. **Form as a tie-breaker only.** When two candidates are equally close, prefer the one on the
   target's form. This costs no peers. It may help users who compare schedule by schedule, but
   section 3 shows it would add no business-model information.
3. **Split off the 031 only.** Not recommended: the 031 below $100 billion is not a peer group.
4. **Split by all three forms.** Not recommended, for the reasons in sections 3 and 4.

## 7. Method notes

- Business mix: the asset, funding and revenue shares of the 2026Q3 profile, with `r_trade` and
  `r_secz` merged into `r_other` for every bank so the mix means the same on every form; square
  roots of the shares, so Euclidean distance within a block is the Hellinger distance. A bank
  without a revenue mix gets zeros in that block. Indicators are not used.
- Classifier: scikit-learn's HistGradientBoostingClassifier (200 iterations, learning rate 0.05),
  5-fold stratified cross-validation, fixed seed (`common.SEED`).
- Nearest banks: only banks whose size band holds at least ten banks and banks on more than one
  form are counted.
- Gate pools use the Stage 2 gate requirements after the code-review fixes, and the first size
  band of Rule 5 (0.5–1.5). No similarity floor is applied.
