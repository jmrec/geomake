---
name: geomake
description: Build geospatial datasets — GeoJSON, Shapefiles, GeoParquet, PMTiles, or MLT — from a manifest.yml of cached, ordered CLI steps that shell out to tools such as mapshaper, tippecanoe, tile-join, duckdb, and mlt. Use when writing, validating, or inspecting a geomake manifest, or when a task needs to convert, reproject, simplify, tile, or otherwise process geospatial files into finished artifacts via the geomake CLI or Python API.
---

# Geomake

Build geospatial datasets from a manifest of cached, ordered CLI steps. Any
command-line tool that reads an input file and writes an output file works:
`mapshaper`, `tippecanoe`, `tile-join`, `duckdb`, `mlt`, and more.

## Install & prerequisites

```bash
pip install geomake        # or: uv add geomake
```

- Python >= 3.12.
- The tools your manifest calls must be on `PATH`; geomake never installs
  them. `geomake validate --check-tools` reports what's missing.
- Reads `manifest.yml` from the current folder unless `--manifest` (`-m`)
  names another `.yml`/`.yaml` file.

## Recommended agent workflow

```bash
geomake schema                              # 1. exact JSON Schema (draft 2020-12)
geomake list --json                         # 2. declared datasets, no building
geomake validate --check-sources --check-tools --json   # 3. verify before heavy builds
geomake build <dataset> --log-format json   # 4. build; stdout prints <path>  <sha256>
```

- `geomake list --json`: one `datasets[]` entry per dataset — `name`,
  `sources`, `steps` (count), `tools`, `out`, `output_path`, `attribution`.
- `geomake validate --json`: `ok: true` means safe to build; otherwise each
  `errors[]` item carries a `kind` (`manifest`, `unknown_dataset`,
  `missing_source`, `missing_tool`) and a `message`; exit code 1.
- `geomake build`: logs stream to stderr, one JSON object per line; stdout
  keeps one `<path>  <sha256>` line per built artifact. Exit code 1 on
  failure. Useful flags: `--output-dir` (`-o`), `--workspace` (`-w`),
  `--keep-intermediates`, `--quiet` (`-q`).

## Manifest rules & pitfalls

Put the schema header on line 1 so editors and agents share one contract:

```yaml
# yaml-language-server: $schema=https://docs.jmrecondo.com/geomake/schema.json
```

The schema is strict (`extra="forbid"`): unknown keys fail at load time. The
top level allows only `datasets`; a dataset allows `source`, `steps`, and
optional `attribution`; a step allows `run`, `out`, and `id`.

### Sources

`source` is one path/glob, or a mapping of identifier to path/glob:

```yaml
source:
  barangays: data/raw/barangays/*.json
  roads: data/raw/roads.json
```

- Relative paths resolve from the manifest's folder; absolute paths as given.
- A glob merges all matches, sorted, into one FeatureCollection at
  `.cache/build/raw/<dataset>/<name>.geojson`; each match must itself be a
  GeoJSON FeatureCollection. The merged copy is scratch — deleted after the
  build unless `--keep-intermediates` — and declared files are never touched.

### Steps

- `run` is the command as typed in a shell; quoting follows shell rules.
  Placeholders are substituted after splitting, so a path with spaces stays
  one argument.
- Every step must write `{out}` and read `{in}` (the previous step's output —
  the sole source on step 1), a source name (`{barangays}`), or an earlier
  step's `id` (`{brgy_tiles}`). A step reading several names merges branches.
- Step 1 may not use `{in}` when the dataset has several sources; name one of
  the sources instead.
- `id` names this step's output for later steps: a plain identifier (a letter
  or `_`, then letters, digits, `_`) that is not `in` or `out`, not a source
  name, and not reused. Steps may only read sources and earlier `id`s.
- `out` is a plain file name — no `/`. Required on the last step, and unique
  across datasets: the final artifact goes to `data/processed/` next to the
  manifest unless `--output-dir` overrides it. Intermediate steps may set
  `out` too; those files land in `.cache/build/steps/<dataset>/` (default
  `<id>.geojson` or `step<N>.geojson`) and must not collide within the
  dataset.

## Caching rules

A step reruns when an input's SHA-256 changes (a source or an upstream
output), when its command text or `out` name changes, or when its tool's
version changes — geomake records `<tool> --version` output in the cache key.

Reruns and downstream steps are decoupled: if a rerun produces identical
bytes, the steps after it stay cached. State lives in `<workspace>/cache.json`
(default `.cache/build/cache.json`); delete it to force a full rebuild. A
failed build keeps finished steps cached, so a rerun resumes where it stopped.

## Recipes

### Linear: Shapefile to GeoJSON to PMTiles

```yaml
# yaml-language-server: $schema=https://docs.jmrecondo.com/geomake/schema.json
datasets:
  country:
    source: data/raw/country.shp
    steps:
      - run: >
          mapshaper -i {in} -proj wgs84 -clean
          -simplify visvalingam 10% keep-shapes
          -o {out} precision=0.00001
      - run: >
          tippecanoe -o {out} -f -P --layer=country -Z4 -z14
          --drop-densest-as-needed {in}
        out: country.pmtiles
```

### Branched: named sources, two branches, merged by tile-join

```yaml
datasets:
  country:
    source:
      barangays: data/raw/barangays.json
      roads: data/raw/roads.json
    steps:
      - id: brgy
        run: mapshaper -i {barangays} -clean -o {out}
      - id: brgy_tiles
        run: tippecanoe -o {out} -f -P --layer=barangays -Z4 -z14 {brgy}
        out: barangays.pmtiles
      - id: road_tiles
        run: tippecanoe -o {out} -f -P --layer=roads -Z4 -z14 {roads}
        out: roads.pmtiles
      - run: tile-join -o {out} -f {brgy_tiles} {road_tiles}
        out: country.pmtiles
```

### DuckDB GeoParquet export

```yaml
datasets:
  barangays_parquet:
    source: data/raw/barangays.json
    steps:
      - id: geo
        run: mapshaper -i {in} -proj wgs84 -clean -o {out}
      - run: >
          duckdb -c "INSTALL spatial; LOAD spatial;
          COPY (SELECT name, ST_CollectionExtract(ST_MakeValid(geom), 3) AS geom
          FROM ST_Read('{geo}') ORDER BY name) TO '{out}'
          (FORMAT parquet, COMPRESSION zstd)"
        out: barangays.geoparquet
```

## Python API

```python
from geomake import build

artifacts = build("country", "regions", manifest="manifest.yml")
for artifact in artifacts:
    print(artifact.path, artifact.sha256)  # Artifact.path: Path, .sha256: str
```

Keyword arguments mirror the CLI: `manifest`, `output_dir`, `workspace`,
`keep_intermediates`, `stream`. Every dataset name is checked before anything
runs, and the first failure stops the build. Catch:

- `geomake.manifest.ManifestError` — invalid manifest or unknown name/reference
- `geomake.build.ToolError` — a tool is not on `PATH`, or exited nonzero
- `geomake.build.StepError` — a step wrote no file to `{out}`
- `FileNotFoundError` — a source is missing, or a glob matched nothing

## References

- `geomake schema` — the exact, always-current JSON Schema.
- <https://docs.jmrecondo.com/geomake/llms.txt> — full docs, formatted for LLMs.
