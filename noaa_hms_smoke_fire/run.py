#!/usr/bin/env python3
"""OGC entrypoint: download NOAA HMS fire/smoke shapefiles for a day (or range)
and convert them to daily GeoPackages under ./output.

MAAP passes each CWL input as a named argument (``--<name> value``) and stages
out everything written to ./output when the job finishes.
"""

import argparse
from datetime import date, datetime, timedelta
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
from urllib.error import HTTPError

SCRIPTS_DIR = Path(os.environ.get("HMS_SCRIPTS_DIR", Path(__file__).resolve().parent / "scripts"))
OUTPUT_DIR = Path("output")

# Matches the S3 layout used by the aq-data ingestion configs.
OUTPUT_SUBDIRS = {
    "fire": Path("hms_fire") / "hms_fire_point_featuresdb",
    "smoke": Path("hms_smoke") / "hms_smoke_featuresdb",
}


def _load_module(name, filename):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS_DIR / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def parse_day(value):
    text = str(value).strip()
    for fmt in ("%Y%m%d", "%Y-%m-%d"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    raise argparse.ArgumentTypeError(f"Invalid date {value!r}; use YYYYMMDD or YYYY-MM-DD")


def optional(value):
    """Treat empty strings from optional OGC inputs as unset."""
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def download_day(fetch, kind, day, raw_dir):
    """Download one HMS ZIP and write its shapefile components to raw_dir/<kind>."""
    url = fetch.build_url(kind, day)
    payload = fetch.download_zip(url)
    files = fetch.extract_components(payload, kind, day)
    target = raw_dir / kind
    target.mkdir(parents=True, exist_ok=True)
    for filename, content in files.items():
        (target / filename).write_bytes(content)
    return url


def upload_outputs(prefix, files):
    import boto3

    bucket, _, key_prefix = prefix.removeprefix("s3://").partition("/")
    if not prefix.startswith("s3://") or not bucket:
        raise ValueError(f"s3_output_prefix must look like s3://bucket/prefix, got {prefix!r}")
    s3 = boto3.client("s3")
    uploaded = []
    for path in files:
        relative = path.relative_to(OUTPUT_DIR).as_posix()
        key = f"{key_prefix.rstrip('/')}/{relative}" if key_prefix else relative
        s3.upload_file(str(path), bucket, key)
        uploaded.append(f"s3://{bucket}/{key}")
    return uploaded


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--day", required=True, type=parse_day, help="Observation day: YYYYMMDD or YYYY-MM-DD")
    parser.add_argument("--end_day", help="Optional last day of an inclusive range: YYYYMMDD or YYYY-MM-DD")
    parser.add_argument("--kind", default="all", help="all, fire, or smoke (default: all)")
    parser.add_argument("--s3_output_prefix", help="Optional s3://bucket/prefix to also upload the GeoPackages to")
    args = parser.parse_args()

    end_day = parse_day(args.end_day) if optional(args.end_day) else args.day
    if end_day < args.day:
        parser.error("--end_day cannot be before --day")
    kind = (optional(args.kind) or "all").lower()
    if kind not in ("all", "fire", "smoke"):
        parser.error("--kind must be one of: all, fire, smoke")
    kinds = ("fire", "smoke") if kind == "all" else (kind,)
    s3_prefix = optional(args.s3_output_prefix)

    fetch = _load_module("fetch_hms_to_s3", "fetch_hms_to_s3.py")
    hms_gpkg = _load_module("hms_gpkg", "hms-gpkg.py")

    OUTPUT_DIR.mkdir(exist_ok=True)
    days = [args.day + timedelta(days=offset) for offset in range((end_day - args.day).days + 1)]
    report = {"day": args.day.isoformat(), "end_day": end_day.isoformat(), "kind": kind, "results": []}
    failures = 0

    with tempfile.TemporaryDirectory(prefix="hms_raw_") as tmp:
        raw_dir = Path(tmp)
        for day in days:
            for layer in kinds:
                entry = {"kind": layer, "date": day.isoformat(), "url": fetch.build_url(layer, day)}
                try:
                    download_day(fetch, layer, day, raw_dir)
                    entry["status"] = "downloaded"
                except HTTPError as exc:
                    entry["status"] = "not_available" if exc.code == 404 else "error"
                    entry["error"] = str(exc)
                    failures += exc.code != 404
                except Exception as exc:
                    entry["status"] = "error"
                    entry["error"] = str(exc)
                    failures += 1
                print(json.dumps(entry), flush=True)
                report["results"].append(entry)

        written = []
        for layer in kinds:
            source = raw_dir / layer
            if not source.is_dir():
                continue
            target = OUTPUT_DIR / OUTPUT_SUBDIRS[layer]
            try:
                hms_gpkg.build_gpkg(str(source), str(target), kind=layer, daily=True)
            except Exception as exc:
                failures += 1
                print(json.dumps({"kind": layer, "status": "conversion_error", "error": str(exc)}), flush=True)
                continue
            written.extend(sorted(target.glob("*.gpkg")))

    report["geopackages"] = [p.relative_to(OUTPUT_DIR).as_posix() for p in written]
    if s3_prefix and written:
        report["s3_uploads"] = upload_outputs(s3_prefix, written)

    report["failed"] = failures
    (OUTPUT_DIR / "manifest.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({"geopackages": len(written), "failed": failures}), flush=True)

    if failures:
        sys.exit(1)
    if not written:
        print("No HMS data was available for the requested dates.", file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
