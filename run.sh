#!/usr/bin/env bash
# Run command for MAAP registration from the repository (e.g. aq_ogc/run.sh).
# Passes the named OGC inputs (--start_date, --end_date, --kind) through to run.py,
# which fetches the submitter's MAAP AWS credentials, writes the GeoPackages
# to S3, and writes the run report to ./output.
set -euo pipefail

basedir=$(dirname "$(readlink -f "$0")")

export HMS_SCRIPTS_DIR="${basedir}/noaa_hms_smoke_fire/scripts"
python "${basedir}/noaa_hms_smoke_fire/run.py" "$@"
