cwlVersion: v1.2
$graph:
- class: Workflow
  label: noaa_hms_smoke_fire
  doc: Downloads NOAA Hazard Mapping System (HMS) daily fire points and smoke polygons
    and converts them to daily GeoPackages for VEDA ingestion.
  id: noaa_hms_smoke_fire
  inputs:
    day:
      doc: Observation day in YYYYMMDD (or YYYY-MM-DD)
      label: Day
      type: string
    end_day:
      doc: Optional last day of an inclusive range, YYYYMMDD (or YYYY-MM-DD); defaults
        to day
      label: End day
      type: string?
    kind:
      doc: Which HMS product to process - all, fire, or smoke
      label: Kind
      type: string?
      default: all
    s3_output_prefix:
      doc: Optional s3://bucket/prefix to also upload the GeoPackages to (requires
        write access from the job)
      label: S3 output prefix
      type: string?
  outputs:
    out:
      type: Directory
      outputSource: process/outputs_result
  steps:
    process:
      run: '#main'
      in:
        day: day
        end_day: end_day
        kind: kind
        s3_output_prefix: s3_output_prefix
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
      ramMin: 4096
      coresMin: 2
      outdirMax: 2048
    ToolTimeLimit:
      timelimit: 3600
  baseCommand: run.py
  inputs:
    day:
      type: string
      inputBinding:
        position: 1
        prefix: --day
    end_day:
      type: string?
      inputBinding:
        position: 2
        prefix: --end_day
    kind:
      type: string?
      inputBinding:
        position: 3
        prefix: --kind
      default: all
    s3_output_prefix:
      type: string?
      inputBinding:
        position: 4
        prefix: --s3_output_prefix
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
s:commitHash: 63758b01abc41ea9c4f5d2a4682790a5e2e81d97
s:dateCreated: 2026-12-17
s:license: TBD
s:softwareVersion: 1.0.0
s:version: main
s:releaseNotes: Initial OGC application package of the aq-data HMS smoke/fire DPS
  algorithm.
s:keywords: ogc, air quality, hms, fire, smoke, geopackage
$namespaces:
  s: https://schema.org/
$schemas:
- https://raw.githubusercontent.com/schemaorg/schemaorg/refs/heads/main/data/releases/9.0/schemaorg-current-http.rdf
