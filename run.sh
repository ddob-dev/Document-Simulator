#!/usr/bin/env bash
# run.sh – quick launcher for SmartDoc (Linux / macOS)
#
# Usage:
#   ./run.sh                       # activate venv, show help
#   ./run.sh doctor                # check environment
#   ./run.sh benchmark --count 5   # run benchmark
#
# Make executable:  chmod +x run.sh

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# 1. Activate venv if not already active
if [[ -z "${VIRTUAL_ENV:-}" ]]; then
    if [[ -f ".venv/bin/activate" ]]; then
        # shellcheck disable=SC1091
        source .venv/bin/activate
    else
        echo "✗ .venv not found. Create it with:" >&2
        echo "  python3 -m venv .venv" >&2
        echo "  source .venv/bin/activate" >&2
        echo "  pip install -e '.[dev]'" >&2
        exit 1
    fi
fi

# 2. Verify invoicebot is available
if ! command -v invoicebot >/dev/null 2>&1; then
    echo "✗ 'invoicebot' command not found in PATH." >&2
    echo "  Run: pip install -e '.[dev]'" >&2
    exit 1
fi

# 3. Run command (or show help if no arguments)
if [[ $# -eq 0 ]]; then
    invoicebot --help
else
    invoicebot "$@"
fi