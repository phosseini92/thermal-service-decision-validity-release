#!/bin/bash
set -euo pipefail
BASE="$(cd "$(dirname "$0")" && pwd)"
PY=python3
if [ -x "$HOME/Downloads/Paper6_v0.4.2A04_protocol/.venv/bin/python" ]; then
 PY="$HOME/Downloads/Paper6_v0.4.2A04_protocol/.venv/bin/python"
fi
if ! "$PY" -c 'import numpy,pandas; assert hasattr(pandas.DatetimeIndex,"as_unit")' 2>/dev/null; then
 python3 -m venv "$BASE/.venv"
 PY="$BASE/.venv/bin/python"
 "$PY" -m pip install 'numpy>=1.24,<3' 'pandas>=2.1,<4'
fi
"$PY" "$BASE/run_holdout.py" "$@"
