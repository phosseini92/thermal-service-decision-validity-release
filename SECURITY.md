# Security and privacy

On 14 December 2026 the scoped release candidate `f987af1883cc246c27b3a74b849d8ddf00f0a917` passed the independent GitHub Actions reproduction workflow. `pip-audit` reported no known vulnerabilities in the 14 packages pinned in `requirements.release.txt` (including Pillow 13.0.0 and FontTools 4.69.1). See [dependency audit](qualification/release_candidate_dependency_audit.json) and [environment](qualification/release_candidate_github_environment.json). This is a point-in-time audit of the pinned Python packages, not certification of native bundled libraries, EnergyPlus, the Python runtime or the operating system. Recheck advisories before reuse.

The historical lock `qualification/reference_requirements.txt` is retained solely for provenance; do not install it for routine use because some historical pins have reported vulnerabilities. Use the release lock and trusted, hash-verified research inputs.

The candidate privacy scan covered 329 reachable Git objects and 247 unique blobs, including 49 binary blobs. It reported no recognized secret patterns, no unknown binary paths and no scan errors. One apparent email pattern was previously reviewed as a matrix-multiplication expression. Commit author/committer emails were classified as placeholders. See [privacy report](qualification/release_candidate_privacy.json). Pattern scanning cannot establish absence of every secret, nor inspect remote caches or hidden objects. Do not expose the original private archive or restore withheld files into the public working tree.

Report a suspected issue privately via the repository owner's GitHub contact route; do not post secrets, private data or exploit details in public issues.
