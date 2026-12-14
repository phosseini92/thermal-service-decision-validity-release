#!/bin/bash
set -e
cd "$(dirname "$0")"
for PY in "$HOME/Downloads/Paper6_v0.4.2A58SR1_R2_numerical_verification/.venv/bin/python" python3 "$PWD/.venv/bin/python"; do
  if "$PY" -c 'import numpy' >/dev/null 2>&1; then exec "$PY" run_sr2.py "$@"; fi
done
echo "NumPy not found. Activate existing SR1 .venv, or follow README.md."
exit 1
