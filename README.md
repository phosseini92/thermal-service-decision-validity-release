# Thermal-service specification and PV–battery investment decision validity

**Parisa Hosseini** (first and corresponding author; [ORCID](https://orcid.org/0009-0009-0168-8912)) and **Reza Hosseini** — Independent researchers, Iran.

**Version:** `0.4.2-rc.2` — private public-release candidate; manuscript not published; DOI not assigned. Do not change visibility until the release gate is met.

## Research question
When does an electrically adequate PV–battery investment decision become inadmissible under a more explicit thermal-service specification, and what does a correction cost? The comparison holds physical trajectories, electrical feasible set and cost function fixed while changing spatial and temporal acceptance criteria. A common Small Office archetype is evaluated under Phoenix and Houston conditions.

| Selected finding | Archived evidence |
|---|---|
| 54 of 120 nominal mean/event selections fail the full thermal-service criterion | `evidence/criterion_counts.csv` |
| 51 positive-cost corrections, one equal-cost alternative and two without a feasible solution | `evidence/invalid_choice_corrections.csv` |
| 52 available corrections change HVAC policy; three reduce battery energy capacity | `analysis/check_core_claims.py` |
| 15/15 Phoenix nominal failures persist at 35 °C under hypothetical ±0.5 °C perturbation; 8/8 Houston nominal failures are indeterminate | `A63/results/margin_sensitivity_summary.csv` |

## Install and run (release dependency candidate)
The proposed security-updated environment is **not yet qualified**. It must pass the release workflow before this repository is public. The exact historical environment remains in `qualification/reference_requirements.txt` for provenance; do not use it for new routine installations because some pinned packages have known vulnerabilities.

```sh
python3 -m venv .venv-release
source .venv-release/bin/activate
python -m pip install -r requirements.release.txt
python -m pip check
python tests/reproduce.py --report build/report.json --figures-dir build/figures
```

The public-only scope expects **9 PASS / 3 NOT_RUN_EXTERNAL_INPUTS** across the original 12 gates. It regenerates the main analysis, uncertainty outputs, nine figures, and A41 reoptimization. It does not execute EnergyPlus and does not claim H2 reoptimization or the original SR2 suite without the original inputs. See [REPRODUCIBILITY.md](REPRODUCIBILITY.md) for scope and the full-input option.

## Repository map
- `analysis/`, `optimization/`, `reproducibility/`, `A63/`: analysis and finite-grid reoptimization.
- `simulation/`: preserved simulation and controller source code, original manifests, selected reference outputs. Restricted model and raw weather files are not included.
- `evidence/`, `figures/`: selected archived evidence and reference images.
- `tests/`: verification harness and privacy audit.
- `provenance/`: original hashes, excluded-original manifest and per-file license scope.
- `qualification/`: earlier private test evidence (not qualification of this candidate).

## Limits, citation and rights
The results are conditional on one building archetype and two climates. Hypothetical temperature margins are not calibrated prediction errors or health-safety thresholds. Bounded native reruns on six cases were completed separately in the private research archive. There is no direct field validation. Cite both authors with [CITATION.cff](CITATION.cff); no DOI is claimed. See [LICENSE.md](LICENSE.md), [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md), and [SECURITY.md](SECURITY.md).
