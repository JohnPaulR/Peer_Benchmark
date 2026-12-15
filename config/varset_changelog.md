# Variable-set changelog

Every change to `business_model_map.csv` gets a new `VARSET_ID` (set in `common.py`) and an entry here.

## v1 — 2026-12-15 — approved at the Stage 0 gate, with amendments

Amendments decided by JP at the gate (the draft was never run downstream, so the ID stays v1):

- Asset mix is divided by gross assets. Denominators are now rows in the mapping file: `a_total` =
  `ASSET + LNATRES + UNINC`, `f_total` = `ASSET`, `r_total` = `NIM + NONII`.
- New column `agg`, the averaging rule per line: `mean4`, `ttm`, `december`, `last`. This column is
  not in the build instructions' list; it keeps the averaging rules out of code.
- `i_fid_assets` uses the December value in the window (`agg` = `december`).
- `i_serviced` is `ASTSERV / ASSET` on every form.
- New flag `i_uninsured_reported` records whether `i_uninsured` is reported or FDIC's estimate.
- Revenue definitions of `r_fid`, `r_mtg` and `r_ins` confirmed as drafted.
- Specialty classes (labels only) are defined in `config/specialty_classes.csv`.

Profile rule decided by JP at the Stage 1 gate (the mapping file is unchanged, so the ID stays v1):

- Asset and funding lines are floored at zero at each quarter-end and shares are taken of the floored
  block total, as revenue lines already were on the trailing-four-quarter amount. Every composition
  share is now between 0 and 1. The rule is in `common.build_profiles`.
- `config/specialty_classes.csv` gains the column `expected_main`: the asset families or revenue line a
  bank of the class should show as its main line. It is used only for the Stage 2 agreement table.

As drafted:

First mapping of the build-instructions variable set (three compositions, nine indicators) to FDIC RIS
fields. Source: RIS bulk CSV, 2016Q1–2026Q3, forms 031, 041 and 051.

Differences from the indicative sources in the build instructions, each backed by a check in
`outputs/2026Q3_v1/stage0/evidence.md`:

- `a_sec_other` is `SC - SCMTGBK - SCMUNI`. Equity securities (RC 2.c) are not added because RIS
  already counts them inside `SC`.
- `f_time_small` uses `NTRCDSMJ`, not `NTRTMMED`. `NTRTMMED` does not add up to total time deposits.
- `f_foreign` is a structural zero on the 041 and 051 (no foreign offices).
- `r_trade` and `r_secz` are not collected on the 051; they roll up into `r_other`.
- `r_fid` is fiduciary income plus the combined investment banking and brokerage line.
- `r_ins` includes annuity sales fees, which RIS folds into the insurance total.
- `i_uninsured` uses `DEPUNINS`, because the reported figure is zero below $1 billion in assets.
- `i_securitized` uses different fields by form. (`i_serviced` did too in the draft; see the
  amendments above.)
- `a_res_unsplit` and `a_con_unsplit` are added as roll-up targets. They are zero in every row of
  2016Q1–2026Q3 because both families always split fully.
- On the 031, `a_fin_inst` switches from `LNNDEPD` to `LNNDEPC` at 2024Q4, when the consolidated
  field starts.
