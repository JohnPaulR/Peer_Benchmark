# Variable-set changelog

Every change to `business_model_map.csv` gets a new `VARSET_ID` (set in `common.py`) and an entry here.

## v1 — 2026-12-15 — draft, awaiting Stage 0 approval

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
- `i_securitized` and `i_serviced` use different fields by form; `i_serviced` has no 051 source yet.
- `a_res_unsplit` and `a_con_unsplit` are added as roll-up targets. They are zero in every row of
  2016Q1–2026Q3 because both families always split fully.
- On the 031, `a_fin_inst` switches from `LNNDEPD` to `LNNDEPC` at 2024Q4, when the consolidated
  field starts.
