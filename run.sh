#!/usr/bin/env bash
# Run command for MAAP registration from the repository (e.g. aq_ogc/run.sh).
# Passes the named OGC inputs (--day, --end_day, --kind, --s3_output_prefix)
# through to run.py, which writes results to ./output in the job's working directory.
set -euo pipefail

basedir=$(dirname "$(readlink -f "$0")")

export HMS_SCRIPTS_DIR="${basedir}/noaa_hms_smoke_fire/scripts"
python "${basedir}/noaa_hms_smoke_fire/run.py" "$@"
