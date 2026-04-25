#!/usr/bin/env bash
# Run the ratchet test suite. Stdlib only — no pip deps.
set -euo pipefail
cd "$(dirname "$0")"
exec python3 -m unittest discover -s tests -t .
