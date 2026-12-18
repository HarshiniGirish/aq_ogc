#!/usr/bin/env python3
"""OGC entrypoint for the daily HMS job: fetch NOAA shapefiles to S3, then build
daily GeoPackages in S3. Mirrors script/run_hms_daily.py in aq-data (dps-hms-daily).

With no inputs, processes yesterday (UTC) only. The current day is never
processed because NOAA's file for it is still incomplete.

MAAP passes each CWL input as a named argument (``--<name> value``) and stages
out everything written to ./output (here, the run report) when the job finishes.
"""

import argparse
from datetime import date, datetime, timedelta, timezone
import json
import os
from pathlib import Path
import subprocess
import sys

import boto3
from botocore.exceptions import ClientError

SCRIPTS_DIR = Path(os.environ.get("HMS_SCRIPTS_DIR", Path(__file__).resolve().parent / "scripts"))
BUCKET = "airquality-data-store-develop"
KINDS = {
    # kind: (shapefile prefix, gpkg output prefix)
    "fire": ("hms_fire/hms_fire", "hms_fire/hms_fire_point_featuresdb"),
    "smoke": ("hms_smoke/hms/hms_smoke", "hms_smoke/hms_smoke_featuresdb"),
}


def yesterday_utc():
    return datetime.now(timezone.utc).date() - timedelta(days=1)


def optional_date(value):
    """Blank strings from optional OGC inputs mean unset."""
    text = (value or "").strip()
    if not text:
        return None
    for fmt in ("%Y-%m-%d", "%Y%m%d"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    raise argparse.ArgumentTypeError(f"Invalid date {value!r}; use YYYY-MM-DD")


def parse_args():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--start_date", type=optional_date, help="YYYY-MM-DD (default: the end date)")
    p.add_argument("--end_date", type=optional_date, help="YYYY-MM-DD, inclusive (default: yesterday UTC)")
    p.add_argument("--kind", default="all", help="all, fire or smoke (default: all)")
    p.add_argument("--output_dir", default="output", help="Where the run report is written (DPS keeps ./output)")
    args = p.parse_args()
    args.kind = (args.kind or "").strip().lower() or "all"
    if args.kind not in ("all", "fire", "smoke"):
        p.error("--kind must be one of: all, fire, smoke")
    latest = yesterday_utc()
    args.end_date = args.end_date or latest
    args.start_date = args.start_date or args.end_date
    if args.end_date > latest:
        p.error(f"--end_date {args.end_date} is after yesterday ({latest}); today is never processed")
    if args.start_date > args.end_date:
        p.error("--start_date cannot be after --end_date")
    return args


def shapefile_exists(s3, kind, day):
    key = f"{KINDS[kind][0]}{day:%Y%m%d}.shp"
    try:
        s3.head_object(Bucket=BUCKET, Key=key)
        return True
    except ClientError as exc:
        if exc.response["Error"]["Code"] in ("404", "NoSuchKey", "NotFound"):
            return False
        raise


def run(cmd):
    print("+", " ".join(cmd), flush=True)
    return subprocess.run(cmd).returncode


def _credential_fields(resp):
    """Accept both maap-py response shapes and return (key, secret, token)."""
    creds = resp.get("credentials", resp) if isinstance(resp, dict) else {}
    key = creds.get("aws_access_key_id") or creds.get("accessKeyId")
    secret = creds.get("aws_secret_access_key") or creds.get("secretAccessKey")
    token = creds.get("aws_session_token") or creds.get("sessionToken")
    if not (key and secret and token):
        raise RuntimeError("MAAP did not return temporary AWS credentials")
    return key, secret, token


def configure_aws_credentials():
    """On MAAP, use the job submitter's temporary AWS credentials from maap-py.

    DPS sets MAAP_PGT for the user who submitted the job. Those credentials
    include any S3 bucket that user's MAAP team has been granted. Outside
    MAAP (no MAAP_PGT), the existing AWS credential chain is left alone so a
    local run can use the caller's own credentials.
    """
    if not os.environ.get("MAAP_PGT"):
        print("MAAP_PGT is not set; using the existing AWS credential chain", flush=True)
        return

    from maap.maap import MAAP

    resp = MAAP().aws.workspace_bucket_credentials()
    paths = resp.get("authorized_s3_paths") or []
    if paths:
        matches = [p for p in paths if p.get("bucket") == BUCKET]
        if not matches:
            listed = ", ".join(p.get("uri", p.get("bucket", "?")) for p in paths)
            raise SystemExit(
                f"{BUCKET} is not available to the user who submitted this job. "
                f"That user must be on the MAAP team the bucket was added to. "
                f"Authorized paths: {listed}"
            )
        if all(p.get("access") == "read_only" for p in matches):
            raise SystemExit(f"{BUCKET} is read-only for the user who submitted this job")
        for path in matches:
            print(f"S3 access: {path.get('uri')} ({path.get('access')})", flush=True)

    key, secret, token = _credential_fields(resp)
    os.environ["AWS_ACCESS_KEY_ID"] = key
    os.environ["AWS_SECRET_ACCESS_KEY"] = secret
    os.environ["AWS_SESSION_TOKEN"] = token
    os.environ.pop("AWS_PROFILE", None)
    print("Using temporary AWS credentials for the job submitter", flush=True)


def main():
    args = parse_args()
    configure_aws_credentials()
    kinds = list(KINDS) if args.kind == "all" else [args.kind]
    days = [args.start_date + timedelta(days=i) for i in range((args.end_date - args.start_date).days + 1)]
    print(f"Processing {args.start_date} .. {args.end_date} kinds={kinds}", flush=True)

    report = {"start_date": args.start_date.isoformat(), "end_date": args.end_date.isoformat(), "results": []}
    failed = False

    # 1. NOAA zip -> shapefile components in S3 (404s are reported, not fatal).
    rc = run([
        sys.executable, str(SCRIPTS_DIR / "fetch_hms_to_s3.py"),
        "--start-date", args.start_date.isoformat(),
        "--end-date", args.end_date.isoformat(),
        "--kind", args.kind,
    ])
    report["fetch_exit_code"] = rc
    failed |= rc != 0

    # 2. Shapefiles -> daily GPKG, only for days that actually landed in S3.
    s3 = boto3.client("s3")
    for day in days:
        for kind in kinds:
            entry = {"date": day.isoformat(), "kind": kind}
            if not shapefile_exists(s3, kind, day):
                entry["status"] = "skipped_no_shapefile"
            else:
                src = f"s3://{BUCKET}/{KINDS[kind][0]}{day:%Y%m%d}"
                dst = f"s3://{BUCKET}/{KINDS[kind][1]}"
                rc = run([sys.executable, str(SCRIPTS_DIR / "hms-gpkg.py"), src, dst, "--kind", kind, "--daily"])
                entry["status"] = "ok" if rc == 0 else "error"
                failed |= rc != 0
            report["results"].append(entry)

    out = Path(args.output_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / f"hms_daily_{args.end_date:%Y%m%d}.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
