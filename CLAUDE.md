# Peer matching prototype

A Python prototype that tests whether business logic improves nearest-neighbour peer matching for
banks, especially specialty banks. It compares matching arms on the same data and reports which
finds the most relevant peers. The specification is
`docs/peer_matching_prototype_build_instructions.pdf` (JP, 15 Dec 2026). Read it before changing
any rule.

**Start here:** `docs/project_status.md` (where the build stands, decisions made, decisions open,
the plan) and `docs/gate_catalog.md` (every matching gate: purpose, state, research needed).
Keep both current: update them at every stage gate and whenever JP makes a decision.

## Two meanings of "gate"

- **Stage gate:** the stop at the end of each build stage. Write a short gate report and wait for
  JP's approval before starting the next stage.
- **Matching gate:** a test a candidate bank must pass to be a peer of a target bank (Rule 3 of the
  build instructions, and the gates proposed since). `docs/gate_catalog.md` lists them.

## Ground rules (from the build instructions)

- Scripts are plain Python and run as-is. Configuration is constants at the top of each file. No
  command-line arguments. One numbered script per stage, `run_all.py` to run them in order, shared
  helpers in `common.py`.
- The variable set lives in `config/business_model_map.csv`, never in code. A change to that file
  gets a new `VARSET_ID` in `common.py` and an entry in `config/varset_changelog.md`. Output folders
  are named `outputs/<as-of>_<varset>/`.
- Never guess a Call Report field mapping silently. Propose it in the mapping file with a
  confidence and a note, back it with a check, and raise it at a gate.
- A missing value is never zero. A line that cannot be built is rolled up, not zeroed. An indicator
  that is missing for a bank is left out of that bank's gates and flagged.
- Parameters marked "starting value" (`common.PARAMS`) are not tuned. Report results as they are.
  A sensitivity run is not tuning.
- Outcomes never define peers: yields, margin, efficiency, loss rates, earnings, capital ratios and
  growth rates stay out of every score and every gate.
- Tests use pytest. A stage is done when its tests pass and its gate report is written.
- Log row counts at each step. Use `common.SEED` for anything random.
- Do not touch the production report or its data.
- A rule change (as opposed to a parameter or a mapping) is JP's decision. Bring evidence and
  options; do not make the change first.

## Layout

| Path | What it is |
|---|---|
| `00_discovery.py` … `03_match.py` | Stages 0 to 3. Stage 4 (`04_…`, evaluation) is next. |
| `common.py` | Paths, `PARAMS`, the mapping loader and formula evaluator, profile builder, Rules 1 to 3, the matcher (overlap, gates, ladder, selection) |
| `run_all.py` | Runs the stages in order |
| `config/business_model_map.csv` | The variable set: one row per line, form and date range |
| `config/varset_changelog.md` | What changed in each variable set and why |
| `config/gate_catalog.csv` | The matching gates and their default states (Require / Allow / Exclude). Arms are sets of states. |
| `config/thresholds.md` | Indicator-gate levels and Stage 4 thresholds, fixed before results are seen |
| `config/m0_loan_lines.csv` | The 13 loan lines of arm M0 (today's method) |
| `config/specialty_classes.csv` | Existing classes (card, trust, bankers' bank…). Labels and checks only; never an input to matching |
| `config/stage0_*.csv` | Candidate fields, accounting identities and flow checks behind the mapping |
| `analysis/` | Reviews that are not stages: variable review, category validity, call-form review |
| `docs/` | The build instructions, one gate report per stage, the reviews, status and gate catalog |
| `outputs/<as-of>_<varset>/stageN/` | Generated tables and summaries. Parquet files are not committed. |
| `tests/` | `test_stageN.py`. Fixture tests always run; data tests skip until the stage has run. |
| `data/` | Downloaded source data. Never committed. |

## Running

- `python run_all.py` runs Stages 0 to 3 (about seven minutes with the panel cached; Stage 3 alone
  takes about four; the first run downloads about 1 GB from FDIC and FFIEC).
- `python -m pytest -q` runs every test.
- `python analysis/<script>.py` runs a review; these need scikit-learn, scipy and matplotlib.
- Downloaded data is untrusted. Run ad-hoc Python that reads it with `python -I`.

## Data

- **FDIC RIS bulk CSV**, 2016Q1 onward, forms 031, 041 and 051 (form 002 is excluded). Files `FTS`,
  `CDI`, `RAT`, `STRU`; `MERG` (mergers) is read by Stage 3 for the recent-merger trait. Field names are FDIC
  mnemonics, the same on every form. The column set never changes, so a column existing proves
  nothing: check that it is filled.
- **FFIEC bulk Call Report data**, used only for Schedule RC-O item 10 (bankers' bank class).
- As-of quarter 2026Q3: 4,267 banks. Profile quarters: 2023Q3, 2024Q3, 2025Q3 to 2026Q3.

## Writing reports for JP

- Lead with the answer, then the evidence. Plain words, full sentences, every figure checked against
  the output it came from before it is written down.
- Each gate report ends with the decisions needed, each with a recommendation and the alternative.
- Say what was not done or not verified. Say when a figure is an estimate or a reading of the rules.
- Do not open a pull request unless JP asks. Do not put a model name in commits, code or documents.
