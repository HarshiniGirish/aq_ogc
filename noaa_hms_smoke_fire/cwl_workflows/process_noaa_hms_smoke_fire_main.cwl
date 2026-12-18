cwlVersion: v1.2
$graph:
- class: Workflow
  label: noaa_hms_smoke_fire
  doc: Daily NOAA Hazard Mapping System (HMS) fire-point and smoke-polygon ingest.
    Downloads the shapefile ZIPs from NOAA for the requested date range, uploads the
    shapefile components to s3://airquality-data-store-develop, then builds one GeoPackage
    per day and kind there. With no inputs it processes yesterday (UTC) only; the
    current day is never processed.
  id: noaa_hms_smoke_fire
  inputs:
    start_date:
      doc: YYYY-MM-DD. Leave blank to default to the end date (yesterday UTC if that
        is blank too).
      label: Start date
      type: string?
    end_date:
      doc: YYYY-MM-DD, inclusive. Leave blank for yesterday (UTC). Must not be later
        than yesterday.
      label: End date
      type: string?
    kind:
      doc: Which HMS product to process - all, fire, or smoke
      label: Product kind
      type: string?
      default: all
  outputs:
    out:
      type: Directory
      outputSource: process/outputs_result
  steps:
    process:
      run: '#main'
      in:
        start_date: start_date
        end_date: end_date
        kind: kind
      out:
      - outputs_result
- class: CommandLineTool
  id: main
  requirements:
    DockerRequirement:
      dockerPull: ghcr.io/harshinigirish/noaa_hms_smoke_fire:main
    NetworkAccess:
      networkAccess: true
    ResourceRequirement:
      ramMin: 8192
      coresMin: 2
      outdirMax: 10240
    ToolTimeLimit:
      timelimit: 3600
  baseCommand: run.py
  inputs:
    start_date:
      type: string?
      inputBinding:
        position: 1
        prefix: --start_date
    end_date:
      type: string?
      inputBinding:
        position: 2
        prefix: --end_date
    kind:
      type: string?
      inputBinding:
        position: 3
        prefix: --kind
      default: all
  outputs:
    outputs_result:
      outputBinding:
        glob: ./output*
      type: Directory
s:author:
- class: s:Person
  s:name: VEDA
s:contributor:
- class: s:Person
  s:name: HarshiniGirish
s:citation: https://github.com/Air-Quality-Portal/aq-data.git
s:codeRepository: https://github.com/HarshiniGirish/aq_ogc.git
s:commitHash: d6599509fdd604983a0ccfe9092df5473b907578
s:dateCreated: 2026-12-18
s:license: TBD
s:softwareVersion: 1.0.0
s:version: main
s:releaseNotes: Match the aq-data dps-hms-daily job - start_date/end_date/kind inputs,
  yesterday (UTC) by default, fetch to S3 then build daily GeoPackages in S3.
s:keywords: ogc, air quality, hms, noaa, fire, smoke, geopackage
$namespaces:
  s: https://schema.org/
$schemas:
- https://raw.githubusercontent.com/schemaorg/schemaorg/refs/heads/main/data/releases/9.0/schemaorg-current-http.rdf
