#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
export PYTHONPATH="$ROOT/src${PYTHONPATH:+:$PYTHONPATH}"
PYTHON_BIN="${PYTHON_BIN:-}"
if [[ -z "$PYTHON_BIN" ]]; then
  if command -v python3 >/dev/null 2>&1; then
    PYTHON_BIN=python3
  elif command -v python >/dev/null 2>&1; then
    PYTHON_BIN=python
  else
    echo "Neither python3 nor python is available on PATH." >&2
    exit 127
  fi
fi
"$PYTHON_BIN" -m unittest discover -s tests -v
"$PYTHON_BIN" -m living_atlas.cli --minutes "${1:-180}" --seed "${2:-17}" --interaction "${3:-greeting}"
