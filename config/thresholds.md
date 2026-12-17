# Thresholds

Fixed before the first run they apply to, as the build instructions require, so that no value is
chosen after seeing the result it decides. A change here is recorded below with its date and reason.

## 1. Indicator gates (arm M5): set 17 December 2026, before any arm was scored

The rule is set from each indicator's own distribution, by quarter. It is never set from matching
results.

| Item | Value | Parameter in `common.PARAMS` |
|---|---|---|
| Indicators gated | `i_serviced`, `i_fid_assets`, `i_card_lines` | gate rows in `config/gate_catalog.csv` |
| Trigger | The target's value is at least 2 robust standard deviations (1.4826 × median absolute deviation) above the median of the banks with the activity (value above zero), on a log10 scale | `INDICATOR_TRIGGER_Z` = 2.0 |
| Pass | The candidate holds at least half the target's value | `INDICATOR_PASS_RATIO` = 0.50 |
| Missing value | A target with a missing value is left out of that gate and flagged. A candidate with a missing value does not pass. | — |
| Direction | One-sided: only a target at or above the trigger imposes the gate | — |

The levels this gives in 2026Q3 are servicing 1.76 times assets (21 banks), fiduciary and custody
assets 10.75 times assets (94 banks) and unused card lines 6.6% of assets (46 banks). For every
quarter, see `outputs/<as-of>_<varset>/stage3/indicator_triggers.csv`.

Two variants are run for the Stage 3 gate report. They are not the M5 rule:
`INDICATOR_PASS_AT_TRIGGER` (a candidate at or above the trigger also passes) and
`INDICATOR_LADDER` (a target that triggers a gate climbs the size ladder).

## 2. Evaluation measures (Stage 4): starting thresholds from the build instructions

Set here before the first Stage 4 run. M0 is the baseline arm.

| Measure | Starting threshold |
|---|---|
| Main-line match | Reported. M4 is 100% by construction. |
| Padding | M4 at zero; the other arms reported |
| Peer quality | Higher than M0 |
| Held-out balance | Lower than M0. For M5, the gated indicators are reported apart, since they are no longer held out. |
| Specialty recovery | Higher than M0 |
| Size cost | Reported |
| Coverage | Reported by segment |
| Outcome spread | At least 80% of the spread in groups built on the asset band alone |
| Outcome correlation | Reported, not a pass test |
| Stability | At least 0.7 quarter over quarter |
| Arm agreement | Reported |

## 3. Changes

| Date | Change | Reason |
|---|---|---|
| 17 Dec 2026 | File created | Stage 3 |
