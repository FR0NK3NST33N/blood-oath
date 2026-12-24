#!/usr/bin/env bash
# Package the already-tested executable from the current build directory.
set -euo pipefail
exec python3 scripts/release.py --package-server "${1:?Pass the Blood license directory}"
