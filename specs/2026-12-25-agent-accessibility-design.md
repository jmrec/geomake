# Geomake Agent Accessibility Design

**Date:** 2026-12-25
**Status:** Approved
**Location note:** Stored under `specs/` rather than `docs/superpowers/specs/` because `docs/` is Zensical's published documentation root (and triggers GitHub Pages deploys).

---

## Intent and Why

`geomake` is a Python library and CLI for building geospatial datasets from a `manifest.yml` of cached, ordered CLI steps (using external tools such as `mapshaper`, `tippecanoe`, `tile-join`, `duckdb`, and `mlt`).

The goal is to make `geomake` easy for an outside developer and their AI agent with a matching geospatial pipeline job to:

1. **Discover** `geomake` when searching for a geospatial build/pipeline runner.
2. **Use** `geomake` accurately on the first try — authoring valid manifests, catching mistakes before invoking slow external geospatial tools, and integrating with editors and agent tooling.

Today, several concrete gaps block that:

- Discovery metadata in `zensical.toml`, generated `llms.txt`, `docs/index.md`, and `docs/diagrams.md` still describes `geomake` narrowly as a Philippine administrative boundary GeoJSON utility with a Martin tile server.
- No official Agent Skill ships with the package or repository.
- No published JSON Schema exists for `manifest.yml` even though `src/geomake/schema.py` already defines strict Pydantic models.
- `geomake` only exposes `geomake build`, leaving agents with no fast, non-executing way to validate a manifest, check local tools/sources, list declared datasets, or inspect the manifest schema.

---

## Goals, Non-Goals, and Anti-Goals

### Goals
- **Accurate discovery:** Update docs metadata, `llms.txt`, `README.md`, `pyproject.toml`, and add `context7.json` so search engines, `llms.txt` consumers, PyPI, Context7, and skill directories reflect `geomake`'s general geospatial pipeline capabilities.
- **Single-source JSON Schema:** Derive a well-documented JSON Schema (Draft 2020-12) directly from `src/geomake/schema.py`, expose it via `geomake schema`, and publish a static `docs/schema.json` (served at `https://docs.jmrecondo.com/geomake/schema.json`) guarded by a drift test.
- **Lightweight read/check CLI commands:** Add `geomake validate`, `geomake list`, and `geomake schema` with machine-readable JSON output and clear exit codes.
- **Dual-channel Agent Skill:** Author an official `geomake` skill (`SKILL.md`) bundled inside the PyPI wheel for `library-skills` (`src/geomake/.agents/skills/geomake/SKILL.md`) and exposed at the repo root for `skills.sh` / `npx skills add jmrec/geomake` (`skills/geomake/SKILL.md`), kept byte-identical via test.

### Non-Goals
- No MCP server (`geomake mcp` or `geomake[mcp]` extra).
- No changes to `geomake build` execution semantics, cache key hashing, or `manifest.yml` syntax (100% backwards-compatible).
- No new runtime Python dependencies.
- No network requests inside CLI commands or tests.
- External registry submissions (submitting `jmrec/geomake` to Context7's web index, updating GitHub repository topics/description, verifying `skills.sh` listing after push) are manual maintainer follow-ups, documented but not automated.

### Anti-Goals
- Relaxing `extra="forbid"` in `ManifestModel` (manifests must stay strict; schema attachment uses `# yaml-language-server: $schema=...`).
- Allowing `docs/schema.json` to drift from `src/geomake/schema.py`, or allowing `skills/geomake/SKILL.md` to drift from `src/geomake/.agents/skills/geomake/SKILL.md`.
- Mixing human log lines into `--json` stdout output; when `--json` is passed, stdout must be a single valid JSON document.
- Writing a bloated skill that duplicates full documentation instead of concise procedural instructions and pitfalls.

---

## Constraints

- **Runtime & packaging:** Python `>=3.12`; `uv_build` backend (`pyproject.toml`). `uv_build` packages files inside `src/geomake/` into wheels and excludes arbitrary root-level directories from wheels.
- **Dependencies:** Runtime dependencies remain `pyyaml`, `typer`, `structlog`, and `pydantic`.
- **CI & docs:**
  - `.github/workflows/release.yml` runs `uv run ruff check`, `uv run pytest`, `uv run cz bump`, and `uv build`.
  - `.github/workflows/docs.yml` runs `zensical build --clean` from `docs/` to GitHub Pages (`https://docs.jmrecondo.com/geomake/`). Zensical's `meta-descriptions` plugin has `enable_checks = true`, so every Markdown page in `docs/` must define a frontmatter `description`.
- **Workspace hygiene:** Existing local uncommitted changes in `manifest.yml` must remain untouched.

---

## Approaches Considered

1. **Package-first: CLI inspection + single-source JSON Schema + dual-channel skill + discovery *(Selected)***
   Derives JSON Schema and inspection commands directly from existing Pydantic models and manifest loader, ships the skill inside the wheel and at repo root, and refreshes all discovery surfaces with zero new runtime dependencies.
   *Trade-off:* No live MCP server; agents interact via CLI + skill + docs/Context7.
2. **Minimal footprint: Static schema + `validate` only *(Rejected)***
   Smaller CLI surface (`build` + `validate`), but agents working offline or against a pinned version cannot query the installed CLI for its manifest schema or dataset list.
3. **Built-in MCP server (`geomake[mcp]`) *(Rejected)***
   Useful for MCP-only clients without shell access, but adds a new dependency and a third public interface to maintain alongside the CLI and Python API — overkill for a local CLI build tool.

---

## Detailed Design

### 1. Single-Source JSON Schema (`src/geomake/schema.py` + `docs/schema.json`)

- **Model annotations:** Add clear `Field(description=...)` metadata to `ManifestModel`, `DatasetModel`, and `StepModel` in `src/geomake/schema.py`.
- **Schema constraints without regressing validation messages:**
  - Existing unit tests assert specific error text (`"plain file name"`, `"plain identifier"`, `"at least 1 item"`, `"Extra inputs are not permitted"`). Keep existing Pydantic validators intact so runtime `ManifestError` messages do not regress.
  - Enrich the generated JSON Schema with accurate JSON Schema constraints (e.g., via `json_schema_extra` or schema post-processing in a dedicated helper) for:
    - `StepModel.out`: string without `/` (`pattern: "^[^/]+$"`), `minLength: 1` (or `null`).
    - `StepModel.id`: plain identifier not `in`/`out` (`pattern: "^(?!(?:in|out)$)[A-Za-z_]\\w*$"` or clear description + pattern `^[A-Za-z_]\w*$` with `not: {"enum": ["in", "out"]}` — note: `not` + `pattern` is standard JSON Schema 2020-12 and avoids lookahead portability issues across YAML validators!).
    - `DatasetModel.source` mapping keys (`propertyNames`: `pattern: "^[A-Za-z_]\\w*$"`, `not: {"enum": ["in", "out"]}`) and mapping values (`minLength: 1`).
    - `StepModel.run`: non-empty string (`minLength: 1`) containing `{out}` and at least one input placeholder (documented in description; cross-step placeholder reference checks remain enforced by `YamlManifest` / `geomake validate`).
- **Export function:** Add `manifest_json_schema() -> dict[str, Any]` in `src/geomake/schema.py`:
  - Builds from `ManifestModel.model_json_schema()`.
  - Sets top-level metadata:
    - `"$schema": "https://json-schema.org/draft/2020-12/schema"`
    - `"$id": "https://docs.jmrecondo.com/geomake/schema.json"`
    - `"title": "Geomake Manifest"`
    - `"description": "Manifest declaring geospatial datasets, their sources, and ordered cached CLI steps."`
- **Published artifact:** Commit `docs/schema.json` formatted with `json.dumps(manifest_json_schema(), indent=2, sort_keys=True) + "\n"`. Zensical publishes static files under `docs/` directly to `https://docs.jmrecondo.com/geomake/schema.json`.
- **Drift test:** A unit test verifies `docs/schema.json` matches `manifest_json_schema()` exactly.
- **YAML usage:** Document `# yaml-language-server: $schema=https://docs.jmrecondo.com/geomake/schema.json` in `docs/schema.md`, `manifest.example.yml`, and the skill.

---

### 2. Lightweight Agent-Friendly CLI Commands (`src/geomake/cli.py`)

Add three read-only subcommands alongside `geomake build`. All options use Typer's `Annotated[...]` style consistent with existing `cli.py` and the `typer` skill.

#### 2.1 `geomake schema`
Prints the formatted manifest JSON Schema (`manifest_json_schema()`) to stdout and exits `0`.

- Usage: `geomake schema`
- Output: Pretty-printed JSON (`indent=2, sort_keys=True`) on stdout.

#### 2.2 `geomake list`
Lists datasets declared in a manifest without executing any steps.

- Options:
  - `--manifest`, `-m`: `Path = Path("manifest.yml")`
  - `--output-dir`, `-o`: `Path | None = None` (default: `<manifest dir>/data/processed`, matching `build`)
  - `--json`: `bool = False` (emit machine-readable JSON on stdout)
- Dataset fields returned per dataset (in manifest declaration order):
  - `name`: `str`
  - `sources`: `dict[str, str]` (source key -> resolved path string; single-string sources appear under `"source"`, matching `DatasetSpec.sources`)
  - `steps`: `int` (number of steps)
  - `tools`: `list[str]` (unique executable names in order of first appearance, parsed via `shlex.split(step.run)[0]`)
  - `out`: `str` (final output filename)
  - `output_path`: `str` (resolved final artifact path under `output_dir`)
  - `attribution`: `str`
- Output formats:
  - Human (default): concise readable summary per dataset (name, final output path, step count, tools, sources).
  - `--json`:
    - Success (exit `0`):
      ```json
      {
        "ok": true,
        "manifest": "manifest.yml",
        "output_dir": "data/processed",
        "datasets": [ ... ]
      }
      ```
    - Error (`FileNotFoundError` or `ManifestError`, exit `1`):
      ```json
      {
        "ok": false,
        "manifest": "manifest.yml",
        "error": "<message>"
      }
      ```
  - Human error (exit `1`): clear error message to stderr (via `typer.echo(..., err=True)` or structlog error) and non-zero exit.

#### 2.3 `geomake validate`
Validates a manifest without running any steps, optionally checking local source files and required CLI tools.

- Arguments & options:
  - `names`: optional `list[str] | None = None` (`DATASET` metavar) — if given, validates only that those datasets exist (in addition to full manifest validation) and scopes source/tool checks to those datasets; if omitted, validates all datasets in the manifest.
  - `--manifest`, `-m`: `Path = Path("manifest.yml")`
  - `--check-sources`: `bool = False` — verify every declared source file exists (`path.is_file()`) or, for glob sources (`has_magic(str(path))`), matches at least one file (`glob(str(path))`).
  - `--check-tools`: `bool = False` — verify every step's executable (`shlex.split(step.run)[0]`) resolves via `shutil.which` (or exists as an executable file path if a path is given).
  - `--json`: `bool = False` — emit machine-readable JSON on stdout.
- Validation behavior:
  - Always loads and validates the manifest via `YamlManifest().load(manifest)` (checking YAML syntax, Pydantic schema, placeholders, step IDs, unique outputs). *Design call:* wrap `yaml.YAMLError` into `ManifestError` inside `YamlManifest.load()` so malformed YAML produces a clean structured error instead of an unhandled exception.
  - If `names` are provided, checks all provided dataset names and collects all unknown-name errors. When `names` mixes valid and unknown datasets with `--check-sources` and/or `--check-tools`, *design call:* continue running source/tool checks on the valid datasets in the same pass so every issue is reported together.
  - When `--check-sources` and/or `--check-tools` are enabled, collects **all** missing sources and missing tools across the target datasets (does not short-circuit on the first failure) so an agent can fix every issue in one pass.
- Output formats:
  - Human (default): concise pass line (e.g. `OK: manifest.yml (5 datasets)`) or bulleted list of errors to stderr, exit `0` or `1`.
  - `--json`:
    - *Design call:* `"datasets"` always contains the resolved valid target dataset names whenever the manifest loads successfully, and `[]` only when the manifest itself fails to load or no valid target datasets exist.
    - Success (exit `0`):
      ```json
      {
        "ok": true,
        "manifest": "manifest.yml",
        "datasets": ["demo", "boundaries"],
        "checks": {"sources": false, "tools": false},
        "errors": []
      }
      ```
    - Failure (exit `1`, e.g., valid manifest failing source/tool checks):
      ```json
      {
        "ok": false,
        "manifest": "manifest.yml",
        "datasets": ["demo"],
        "checks": {"sources": true, "tools": true},
        "errors": [
          {"kind": "missing_source", "dataset": "demo", "source": "source", "path": "...", "message": "..."},
          {"kind": "missing_tool", "dataset": "demo", "step": 1, "tool": "mapshaper-xl", "message": "..."}
        ]
      }
      ```
      Error `kind` values: `"manifest"` (file missing / YAML / schema / wiring error), `"unknown_dataset"`, `"missing_source"`, `"missing_tool"`.

#### 2.4 Python API boundary
Keep the inspection/validation logic in clean Python functions (e.g., in `src/geomake/api.py` or a small internal module) so both CLI commands and unit tests call them directly without duplicating logic. Keep `src/geomake/__init__.py` exporting `build` (and `manifest_json_schema` if helpful — left to the builder whether to expose `validate`/`list_datasets` in `__all__` or keep `__init__.py` focused on `build` + `manifest_json_schema`).

---

### 3. Official Agent Skill (Dual-Channel, Single Source of Truth)

- **Package location (wheel / `library-skills`):**
  `src/geomake/.agents/skills/geomake/SKILL.md`
  Because it resides inside `src/geomake/`, `uv_build` bundles it into the built `.whl` automatically, matching how `typer` ships its skill for `uvx library-skills`.
- **Repository location (`skills.sh` / `npx skills add jmrec/geomake`):**
  `skills/geomake/SKILL.md`
  Stored as a regular file (not a symlink, avoiding Windows git checkout issues) kept byte-identical to `src/geomake/.agents/skills/geomake/SKILL.md`.
- **Contributor skills hygiene (decided):**
  Untrack the existing repo-root `.agents/skills/` directory (`git rm -r --cached .agents/skills`, leaving local dev files intact on disk) and add `.agents/skills/` to `.gitignore`. Contributors can regenerate local dev skills (such as `typer`) via `uvx library-skills`, while `npx skills add jmrec/geomake` and `skills.sh` cleanly discover only `geomake`.
- **Verification tests:**
  1. Unit test asserting `src/geomake/.agents/skills/geomake/SKILL.md` and `skills/geomake/SKILL.md` exist, have valid frontmatter (`name: geomake`, non-empty `description`), and have identical contents.
  2. Packaging verification (test or build check) confirming `uv build` includes `geomake/.agents/skills/geomake/SKILL.md` in the wheel.
- **Skill content scope:**
  - Concise, actionable instructions following `agentskills.io` conventions (frontmatter `name` + trigger-rich `description` mentioning geospatial datasets, GeoJSON, Shapefiles, GeoParquet, PMTiles, MLT, `mapshaper`, `tippecanoe`, `tile-join`, `duckdb`, `manifest.yml`).
  - Covers:
    1. Prerequisites & install (`pip install geomake` / `uv add geomake`; external tools must be on `PATH`).
    2. Manifest structure & `# yaml-language-server: $schema=https://docs.jmrecondo.com/geomake/schema.json`.
    3. Exact rules and common pitfalls (`extra="forbid"`, `{out}` required on every step, `{in}` invalid on step 1 with multiple sources, `id` naming & reference ordering, `out` filename-only rule, unique final `out` per dataset, glob merging behavior & `--keep-intermediates`).
    4. Recommended agent workflow: inspect with `geomake schema` / `geomake list --json`, verify with `geomake validate --check-sources --check-tools --json`, execute with `geomake build <dataset> --log-format json`.
    5. Concise, copyable recipes: linear pipeline, branched `tile-join` pipeline, and DuckDB GeoParquet conversion.
    6. Python API (`from geomake import build`, `Artifact.path` / `.sha256`, exception types).
    7. Caching behavior (reruns on input hash, command text, or `<tool> --version` change; downstream steps skip if upstream bytes don't change).

---

### 4. Discovery & Documentation Refresh

- **`zensical.toml`:**
  - Update `site_description` to: `"Build geospatial datasets from a manifest of cached, ordered CLI steps."` (matching `pyproject.toml`).
  - Update `[project.plugins.llmstxt]` `markdown_description` to describe `geomake`'s general geospatial pipeline purpose (GeoJSON, Shapefiles, GeoParquet, PMTiles, MLT, any file-in/file-out CLI tool like `mapshaper`, `tippecanoe`, `tile-join`, `duckdb`, `mlt`), and list the new `agents.md` page in `[project.plugins.llmstxt.sections]` and `nav`.
- **`docs/` pages:**
  - `docs/index.md`: update frontmatter `description` to remove the narrow Philippine-boundary-only framing; add brief CLI commands overview (`build`, `validate`, `list`, `schema`) and a link to `agents.md`.
  - `docs/schema.md`: document the published JSON Schema (`https://docs.jmrecondo.com/geomake/schema.json`), the `# yaml-language-server: $schema=...` header for editors, and `geomake schema` / `geomake validate`.
  - `docs/diagrams.md`: generalize frontmatter `description`.
  - `docs/agents.md` (new): concise guide "Using with AI agents" covering:
    - Installing the skill (`uvx library-skills` after installing `geomake`, or `npx skills add jmrec/geomake`).
    - Reading docs via `https://docs.jmrecondo.com/geomake/llms.txt` and Context7.
    - Machine-readable workflow (`geomake schema`, `geomake list --json`, `geomake validate --check-sources --check-tools --json`, `geomake build --log-format json`).
- **`context7.json`** (repo root):
  - Configure `$schema` (`https://context7.com/schema/context7.json`), `projectTitle: "Geomake"`, general `description`, `folders: ["docs"]`, and concise `rules` encoding the strict manifest constraints and `geomake validate` workflow.
- **`README.md`:**
  - Keep concise; add short sections/mentions for `geomake validate` / `list` / `schema`, JSON Schema (`# yaml-language-server: $schema=...`), and AI agent usage (`uvx library-skills`, `npx skills add jmrec/geomake`, `llms.txt`).
- **`pyproject.toml`:**
  - Add relevant discovery keywords (e.g., `shapefile`, `geoparquet`, `duckdb`, `tile-join`, `caching`, `build-tool`, `cli`) while preserving existing metadata and classifiers.
- **`manifest.example.yml`:**
  - Add `# yaml-language-server: $schema=https://docs.jmrecondo.com/geomake/schema.json` on line 1.
- **Maintainer post-merge follow-ups (outside repo):**
  - Update GitHub repository description and topics to match the general positioning.
  - Submit `https://github.com/jmrec/geomake` (or docs URL) to Context7 so it indexes `context7.json` + `docs/`.
  - Verify `docs.jmrecondo.com/geomake/llms.txt` and `schema.json` after GitHub Pages deploys, and verify `npx skills add jmrec/geomake` + `uvx library-skills` after the next PyPI release.

---

## Decisions Left to the Builder

- Exact human-readable text formatting for `geomake list` and `geomake validate` (plain lines vs. columns), provided output stays clean and concise.
- Internal module organization for the validation/list helpers (inside `api.py` vs. a small helper module such as `inspect.py` or `validate.py`).
- Exact helper script or test mechanics for regenerating `docs/schema.json` (e.g. `geomake schema > docs/schema.json` documented in a test failure hint).
- Exact phrasing and examples inside `SKILL.md` and `docs/agents.md`, provided all rules, commands, and recipes above are accurately covered.
- Whether `manifest_json_schema`, `validate`, or `list_datasets` are re-exported from `geomake/__init__.py` beyond `build`.
