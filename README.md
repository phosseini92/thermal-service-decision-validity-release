# Thermal-service specification and PV–battery investment decision validity

**Parisa Hosseini** (first and corresponding author; [ORCID](https://orcid.org/0009-0009-0168-8912)) and **Reza Hosseini** — Independent researchers, Iran.

**Version:** `0.4.3` — scoped computational research artifacts. The v0.4.2 baseline is preserved under its original tag and DOI (https://doi.org/10.5281/zenodo.25209434).

## v0.4.3 follow-up
The [follow-up analysis](followup_v043/README.md) adds exact decision-regime mapping, tie-invariant asset analysis, initial-SOC and duration-constrained economic sensitivity. Its public CI passed on the candidate commit `fe84c57` on 15 December 2026; final metadata-bound qualification is required before archival publication. Run the follow-up verifier in addition to the original workflow. The new version-specific archival DOI is https://doi.org/10.5281/zenodo.25230368 (reserved; registered upon archive publication).

The associated journal manuscript is not part of this release.

## Research question
When does an electrically adequate PV–battery investment decision become inadmissible under a more explicit thermal-service specification, and what does a correction cost? The comparison holds physical trajectories, electrical feasible set and cost function fixed while changing spatial and temporal acceptance criteria. A common Small Office archetype is evaluated under Phoenix and Houston conditions.

| Selected finding | Archived evidence |
|---|---|
| 54 of 120 nominal mean/event selections fail the full thermal-service criterion | `evidence/criterion_counts.csv` |
| 51 positive-cost corrections, one equal-cost alternative and two without a feasible solution | `evidence/invalid_choice_corrections.csv` |
| 52 available corrections change HVAC policy; three reduce battery energy capacity | `analysis/check_core_claims.py` |
| 15/15 Phoenix nominal failures persist at 35 °C under hypothetical ±0.5 °C perturbation; 8/8 Houston nominal failures are indeterminate | `A63/results/margin_sensitivity_summary.csv` |

## Install and run (qualified release environment)
The release dependency set passed the independent GitHub qualification on 14 December 2026 (Ubuntu 24.04, Python 3.13.5, x86_64). The exact historical environment remains in `qualification/reference_requirements.txt` for provenance; do not use it for new routine installations because some pinned packages have known vulnerabilities.

```sh
python3 -m venv .venv-release
source .venv-release/bin/activate
python -m pip install -r requirements.release.txt
python -m pip check
python tests/reproduce.py --report build/report.json --figures-dir build/figures
```

The public-only scope expects **9 PASS / 3 NOT_RUN_EXTERNAL_INPUTS** across the original 12 gates. It regenerates the main analysis, uncertainty outputs, nine figures, and A41 reoptimization. It does not execute EnergyPlus and does not claim H2 reoptimization or the original SR2 suite without the original inputs. See [REPRODUCIBILITY.md](REPRODUCIBILITY.md) for scope and the full-input option.

## Qualification evidence

| Scope | Recorded result |
|---|---|
| Scoped release candidate on GitHub | 9/9 applicable gates passed; 3 external-input gates not run |
| Retained scientific file integrity | 392/392 SHA-256 matches; 81 original paths withheld |
| A41 reoptimization | 6,768 design rows; 118 transfer rows |
| Figures and tables | 9/9 raster-exact figures; 5 main figure tables and 6 stress tables checked |
| Python dependency audit | 14 pinned packages checked; no known vulnerabilities reported at audit time |

Evidence is archived in [qualification/](qualification/) for candidate commit `f987af1883cc246c27b3a74b849d8ddf00f0a917`. It qualifies the scientific files and release lock tested at that commit, not an unexecuted later commit. The final documentation-only commit should also pass CI before public release. The security scan does not cover all native libraries or system components.

## Repository map
- `analysis/`, `optimization/`, `reproducibility/`, `A63/`: analysis and finite-grid reoptimization.
- `simulation/`: preserved simulation and controller source code, original manifests, selected reference outputs. Restricted model and raw weather files are not included.
- `evidence/`, `figures/`: selected archived evidence and reference images.
- `tests/`: verification harness and privacy audit.
- `provenance/`: original hashes, excluded-original manifest and per-file license scope.
- `qualification/`: prior private and scoped release-candidate test evidence, with commit identifiers.

## Limits, citation and rights
The results are conditional on one building archetype and two climates. Hypothetical temperature margins are not calibrated prediction errors or health-safety thresholds. Bounded native reruns on six cases were completed separately in the private research archive. There is no direct field validation. Cite both authors with [CITATION.cff](CITATION.cff) and the version-specific [Zenodo archive](https://doi.org/10.5281/zenodo.25230368). The new identifier is registered upon archive publication. For baseline-only evidence, cite v0.4.2 separately. See [LICENSE.md](LICENSE.md), [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md), and [SECURITY.md](SECURITY.md).
