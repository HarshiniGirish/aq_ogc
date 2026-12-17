#!/usr/bin/env bash
# Build command for MAAP registration from the repository (e.g. aq_ogc/build.sh).
# Installs the algorithm's Python dependencies on top of the base container.
set -euo pipefail

basedir=$(dirname "$(readlink -f "$0")")

python -m pip install --no-cache-dir -r "${basedir}/noaa_hms_smoke_fire/requirements.txt"
