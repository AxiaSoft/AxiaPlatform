#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"
if [[ ! -f .env ]]; then echo 'Run python3 tools/setup_host.py first.' >&2; exit 1; fi
# This file is local configuration created with mode 0600 by setup_host.py.
source .env
exec python3 -u server/app.py
