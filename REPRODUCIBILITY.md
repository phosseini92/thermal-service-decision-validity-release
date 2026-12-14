# Reproducibility and scope

The private parent commit `cf6b4b7c6dd752c5a2bd6335c1f363b289dc1f71` passed 12/12 gates on GitHub (Ubuntu 24.04, Python 3.13.5), with 9/9 exact raster matches. Author macOS testing passed 12/12 gates (Python 3.13.17, 7/9 raster-exact; two figures visually and numerically reviewed). The six EnergyPlus native reruns and nine historical A40 table comparisons are separate prior results. Those records are distinct from the scoped release qualification described below.

## Public-only scope
392 of 473 original manifested files are distributed unchanged. 81 original manifested paths are withheld: restricted external inputs or private lineage/technical records. The harness verifies the retained hashes and absence of withheld files. Nine original gates run, three explicitly report NOT_RUN_EXTERNAL_INPUTS: native preflight, original SR2 unit suite, and H2 reoptimization. A PASS is never inferred for these three. This is a narrower release scope, not a substitute for the 12/12 private result.

## Qualified public candidate

The GitHub run for `f987af1883cc246c27b3a74b849d8ddf00f0a917` recorded nine PASS and three NOT_RUN_EXTERNAL_INPUTS, 392 retained hashes, 6,768 reoptimized design rows, 118 transfer rows, 298 margin rows, 828 scenario rows and nine raster-exact figures. Five main figure summary tables and six stress tables were checked. The exact reports are in `qualification/release_candidate_*`. Python 3.13.5, Pillow 13.0.0 and the release lock were used; prior macOS and full-input tests used the reference lock and are not tests of the new release lock. The report does not imply execution of EnergyPlus or full independent reconstruction of withheld inputs.

## Authorised full-input scope
If you already lawfully possess the exact original source tree, run:

```sh
python tests/reproduce.py --external-root /path/to/authorised-original-tree --report build/full-report.json
```

The harness requires every withheld original path in `provenance/external_originals.csv` with its exact SHA-256 and stages them in a disposable temporary directory only. No files are added to the Git working tree. It then runs the original 12 gates. The full-input option is not a public acquisition route; the exact modified IDFs, mixed weather inputs and ancillary private records are not currently downloadable from this repository. The DOE and weather source pages in THIRD_PARTY_NOTICES.md are starting points, not proof that a re-download or reconstruction matches archived hashes. Contact the authors for lawful access options; availability is conditional on rights. Do not commit restored inputs. The original native preflight is not execution of EnergyPlus.

## Numerical and raster criteria
Original numerical tolerances and scientific scripts retained; CSV comparisons rtol 1e-10 and atol 1e-7, categorical fields exact. Pixel equality is diagnostic. Report figure differences and inspect meaningful changes. A separate environment report records the commit where available. The release lock changes Pillow and fonttools only, which passed the scoped Linux CI regression and dependency audit on 14 December 2026.

Historical A40 integration requires five exact archives listed in `historical/A40/required_archives.csv`; these are not redistributed. The native execution workflow requires the original source trees and EnergyPlus build 26.1.0-6f2e40d102. Use the private archive when authorised. Neither full historical integration nor native engine runs are in the default public CI.

The private archive-verification utility `analysis/verify_external_archives.py` requires the separate original private archive registry; it is retained for provenance, not a public quick-start command. Historical subdirectory READMEs describe the original private experiments, not the distribution contents of this candidate.
