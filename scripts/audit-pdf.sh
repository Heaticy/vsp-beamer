#!/usr/bin/env bash
set -euo pipefail

if [[ $# -lt 1 ]]; then
  echo "Usage: $0 PDF [PDF ...]" >&2
  exit 2
fi

if ! command -v python3 >/dev/null 2>&1; then
  echo 'Missing PDF audit dependency: python3' >&2
  exit 2
fi

exec python3 "$(dirname "$0")/diagnostics.py" "$@"
