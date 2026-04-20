#!/usr/bin/env bash
set -euo pipefail

# Navigate to project root (script located in scripts/)
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
cd "$PROJECT_ROOT"

VENV_DIR="${VENV_DIR:-.venv}"

if [ ! -d "$VENV_DIR" ]; then
  echo "Creating virtual environment at $VENV_DIR"
  python3 -m venv "$VENV_DIR"
fi

# shellcheck source=/dev/null
source "$VENV_DIR/bin/activate"

echo "Upgrading pip..."
pip install --upgrade pip

if [ -f requirements.txt ]; then
  echo "Installing dependencies from requirements.txt..."
  pip install -r requirements.txt
else
  echo "requirements.txt not found, skipping dependency installation."
fi

CMD="${1:-run}"

case "$CMD" in
  run)
    if [ -f main.py ]; then
      echo "Starting application: main.py"
      python main.py
    else
      echo "main.py not found. Exiting."
      exit 1
    fi
    ;;
  shell)
    echo "Dropping into shell with virtualenv activated."
    exec "${SHELL:-/bin/bash}"
    ;;
  *)
    echo "Usage: $0 [run|shell]"
    exit 2
    ;;
esac
