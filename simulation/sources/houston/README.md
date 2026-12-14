# SR.2 — Final targeted H2 evidence package
This package contains the eight missing five-minute simulation models, archived/re-audited references and the verified finite-grid decision analysis. No native engine runs occurred during package creation. See SR2_Scientific_Decision.md and Manuscript_Revision_Guide.md.

Extract into Downloads and execute:
```
cd ~/Downloads/Paper6_v0.4.2A58SR2_minimum_evidence
bash run_sr2.sh --energyplus-home /Applications/EnergyPlus-26-1-0
```
The launcher first tries the SR1 virtual environment already installed on your Mac. If it is unavailable:
```
python3 -m venv .venv
source .venv/bin/activate
python -m pip install numpy
python run_sr2.py --energyplus-home /Applications/EnergyPlus-26-1-0
```
No changes to previous folders, no reinstall of EnergyPlus. Do not modify IDs or tolerance values. Both success and failure generate a Results.zip in Downloads once the Python runner starts. Send that file. Success message `COMPLETED_H2_FULL_POLICY_DIAGNOSTICS` denotes a complete H2 sensitivity experiment, not publication readiness or numerical convergence. Failure preserves native SQL and logs. 
`python -m unittest -v test_sr2` runs offline tests only. `python decision.py` regenerates historical and subset tables; `python fixed_replay.py` rechecks SR1 fixed designs. `reaudit.py` can rebuild prior arrays directly from original archived SQL (see CLI). Original sources and SQL hashes are listed in source_registry.json and prior audit CSVs.
