# Geomake Agent Accessibility Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make `geomake` easy for outside developers and their AI agents to discover and use accurately via a single-source JSON Schema, lightweight CLI inspection commands (`schema`, `list`, `validate`), a dual-channel Agent Skill, and refreshed discovery metadata (`llms.txt`, `context7.json`, docs, PyPI).

**Architecture:** Enrich `src/geomake/schema.py` to emit a Draft 2020-12 JSON Schema (exported via CLI and committed to `docs/schema.json` with a drift test), build a focused `src/geomake/inspect.py` module for read-only manifest listing and multi-error validation consumed by new Typer commands in `src/geomake/cli.py`, ship a byte-identical `SKILL.md` in both `src/geomake/.agents/skills/geomake/` (wheel/`library-skills`) and `skills/geomake/` (repo/`skills.sh`), untrack `.agents/skills/` from git, and update all documentation and discovery metadata.

**Tech Stack:** Python `>=3.12`, Pydantic `>=2.14.4`, Typer `>=0.29.2`, PyYAML, `uv_build`, Pytest, Ruff, Zensical.

**Spec:** [specs/2026-12-25-agent-accessibility-design.md](../2026-12-25-agent-accessibility-design.md)
*(Plan saved under `specs/plans/` rather than `docs/superpowers/plans/` because `docs/` is Zensical's published documentation root and triggers GitHub Pages deploys.)*

## Global Constraints

- Python `>=3.12`; build backend remains `uv_build` (`pyproject.toml`).
- Zero new runtime dependencies (`pyyaml`, `typer`, `structlog`, `pydantic` only).
- `ManifestModel` keeps `extra="forbid"`; YAML manifests attach schema via `# yaml-language-server: $schema=https://docs.jmrecondo.com/geomake/schema.json`.
- `geomake build` execution semantics, cache key hashing, and existing `ManifestError` messages tested in `tests/unit/test_pipeline.py` must not regress.
- When `--json` is passed to CLI commands, stdout must contain only a single valid JSON document (no console log lines mixed in).
- Every Markdown page under `docs/` must define a frontmatter `description` (Zensical `meta-descriptions` plugin has `enable_checks = true`).
- Do not modify or stage the user's pre-existing uncommitted changes in `manifest.yml`.
- All checks (`uv run ruff check`, `uv run pytest`, `uv run zensical build --clean`) must pass with no network calls required.

## Review Focus

- **Malformed or non-mapping YAML root:** `YamlManifest.load()` must raise `ManifestError` (not `yaml.YAMLError` or `AttributeError`) for syntax errors or a top-level YAML list/scalar, while an empty/comments-only file loads cleanly with zero datasets (`Task 1`, `Task 3`).
- **Glob source matching only directories (no regular files):** `validate_manifest(..., check_sources=True)` must require at least one regular file (`Path(p).is_file()`) among glob matches so a directory matching `*` is reported as `missing_source` (`Task 2`).
- **Explicit executable path vs `PATH` lookup in `--check-tools`:** `validate_manifest(..., check_tools=True)` must accept an executable file path (e.g. `./bin/tool`) and reject a path pointing to a directory or non-executable file (`Task 2`).
- **Manifest in a nested folder with relative sources and default `output_dir`:** `list_datasets` and `validate_manifest` must resolve relative sources and default `output_dir` relative to `manifest_path.parent` (matching `geomake build`), never relative to CWD (`Task 2`, `Task 3`).
- **Repeated tools within a dataset and across multiple steps:** `list_datasets` must deduplicate `tools` preserving first-seen order, and `validate_manifest(..., check_tools=True)` must report every missing-tool step without short-circuiting (`Task 2`).

---

## File Map

| Action | Path | Responsibility |
|---|---|---|
| Modify | `src/geomake/schema.py` | Field descriptions + `manifest_json_schema()` Draft 2020-12 generator |
| Modify | `src/geomake/manifest.py` | Wrap `yaml.YAMLError` and non-mapping root YAML into `ManifestError` |
| Modify | `src/geomake/__init__.py` | Export `manifest_json_schema` alongside `build` |
| Create | `docs/schema.json` | Committed static JSON Schema published at `docs.jmrecondo.com/geomake/schema.json` |
| Create | `tests/unit/test_schema.py` | JSON Schema structure, drift check vs `docs/schema.json`, malformed YAML tests |
| Create | `src/geomake/inspect.py` | `DatasetSummary`, `ValidationIssue`, `ValidationReport`, `list_datasets()`, `validate_manifest()` |
| Create | `tests/unit/test_inspect.py` | Unit tests for `list_datasets()` and `validate_manifest()` including edge cases |
| Modify | `src/geomake/cli.py` | Add `schema`, `list`, and `validate` Typer commands with `--json` support |
| Create | `tests/unit/test_cli_inspect.py` | CLI tests for `geomake schema`, `geomake list`, and `geomake validate` |
| Modify | `.gitignore` | Add `.agents/skills/` (and untrack existing `.agents/skills` via `git rm -r --cached`) |
| Create | `src/geomake/.agents/skills/geomake/SKILL.md` | Canonical Agent Skill bundled inside PyPI wheel for `library-skills` |
| Create | `skills/geomake/SKILL.md` | Byte-identical repo-root Agent Skill for `npx skills add jmrec/geomake` / `skills.sh` |
| Create | `tests/unit/test_skill.py` | Skill frontmatter validation and wheel/root byte-identity check |
| Create | `context7.json` | Context7 indexing config (`projectTitle`, `description`, `folders`, `rules`) |
| Create | `docs/agents.md` | "Using with AI agents" documentation page |
| Modify | `zensical.toml` | Generalize `site_description` and `llmstxt` metadata; add `agents.md` to `nav` and `llmstxt` |
| Modify | `docs/index.md` | Generalize frontmatter description; document `list`/`validate`/`schema` and link `agents.md` |
| Modify | `docs/schema.md` | Document JSON Schema URL, `# yaml-language-server` header, `geomake schema`, `geomake validate` |
| Modify | `docs/diagrams.md` | Generalize frontmatter description |
| Modify | `README.md` | Add brief CLI inspection, JSON Schema, and AI agent setup sections |
| Modify | `pyproject.toml` | Expand discovery `keywords` |
| Modify | `manifest.example.yml` | Add `# yaml-language-server: $schema=...` header line |

---

### Task 1: Single-Source JSON Schema & YAML Error Wrapping

**Files:**
- Modify: `src/geomake/schema.py`
- Modify: `src/geomake/manifest.py:18-35`
- Modify: `src/geomake/__init__.py`
- Create: `docs/schema.json`
- Test: `tests/unit/test_schema.py`

**Interfaces:**
- Consumes: `ManifestModel`, `DatasetModel`, `StepModel`, `YamlManifest`, `ManifestError`
- Produces:
  - `geomake.schema.manifest_json_schema() -> dict[str, Any]` (also re-exported from `geomake.__init__`)
  - `docs/schema.json` matching `manifest_json_schema()`
  - `YamlManifest.load(path: Path) -> YamlManifest` raising `ManifestError` on `yaml.YAMLError` or non-mapping root YAML

- [ ] **Step 1: Write failing tests in `tests/unit/test_schema.py`**

```python
"""Tests for manifest JSON Schema generation, drift detection, and YAML errors."""

import json
from pathlib import Path

import pytest

from geomake import manifest_json_schema
from geomake.manifest import ManifestError, YamlManifest

SCHEMA_PATH = Path(__file__).resolve().parents[2] / "docs" / "schema.json"


def test_manifest_json_schema_has_standard_metadata_and_constraints() -> None:
    schema = manifest_json_schema()

    assert schema["$schema"] == "https://json-schema.org/draft/2020-12/schema"
    assert schema["$id"] == "https://docs.jmrecondo.com/geomake/schema.json"
    assert schema["title"] == "Geomake Manifest"
    assert schema["description"]
    assert schema["additionalProperties"] is False

    step_props = schema["$defs"]["StepModel"]["properties"]
    assert step_props["run"]["description"]
    assert step_props["run"]["minLength"] == 1

    out_variants = step_props["out"]["anyOf"]
    out_str = next(v for v in out_variants if v.get("type") == "string")
    assert out_str["pattern"] == "^[^/]+$"
    assert out_str["minLength"] == 1

    id_variants = step_props["id"]["anyOf"]
    id_str = next(v for v in id_variants if v.get("type") == "string")
    assert id_str["pattern"] == r"^[A-Za-z_]\w*$"
    assert id_str["not"] == {"enum": ["in", "out"]}

    dataset_props = schema["$defs"]["DatasetModel"]["properties"]
    source_variants = dataset_props["source"]["anyOf"]
    source_str = next(v for v in source_variants if v.get("type") == "string")
    assert source_str["minLength"] == 1
    source_obj = next(v for v in source_variants if v.get("type") == "object")
    assert source_obj["minProperties"] == 1
    assert source_obj["propertyNames"] == {
        "pattern": r"^[A-Za-z_]\w*$",
        "not": {"enum": ["in", "out"]},
    }
    assert source_obj["additionalProperties"] == {"type": "string", "minLength": 1}


def test_docs_schema_json_is_in_sync() -> None:
    assert SCHEMA_PATH.is_file(), (
        "docs/schema.json is missing; generate it with `geomake schema > docs/schema.json`"
    )
    assert json.loads(SCHEMA_PATH.read_text()) == manifest_json_schema()


def test_malformed_yaml_raises_manifest_error(tmp_path: Path) -> None:
    bad = tmp_path / "manifest.yml"
    bad.write_text("datasets:\n  broken: [\n")

    with pytest.raises(ManifestError, match="invalid YAML"):
        YamlManifest().load(bad)


def test_non_mapping_yaml_root_raises_manifest_error(tmp_path: Path) -> None:
    bad = tmp_path / "manifest.yml"
    bad.write_text("- not-a-mapping\n")

    with pytest.raises(ManifestError, match="invalid manifest"):
        YamlManifest().load(bad)


def test_empty_yaml_loads_with_no_datasets(tmp_path: Path) -> None:
    empty = tmp_path / "manifest.yml"
    empty.write_text("# comment only\n")

    loaded = YamlManifest().load(empty)
    assert loaded.datasets == {}
```

- [ ] **Step 2: Run the new tests to verify they fail**

Run: `uv run pytest tests/unit/test_schema.py -v`
Expected: FAIL (`ImportError: cannot import name 'manifest_json_schema' from 'geomake'`)

- [ ] **Step 3: Implement schema metadata and `manifest_json_schema()` in `src/geomake/schema.py` and re-export in `src/geomake/__init__.py`**

In `src/geomake/schema.py`:
- Add clear `Field(description=...)` descriptions to all fields on `StepModel` (`run`, `out`, `id`), `DatasetModel` (`attribution`, `source`, `steps`), and `ManifestModel` (`datasets`), preserving existing field types and Pydantic validators so existing `ManifestError` messages in `tests/unit/test_pipeline.py` remain unchanged.
- Implement `manifest_json_schema() -> dict[str, Any]`:
  - Starts from `ManifestModel.model_json_schema()`.
  - Sets `"$schema": "https://json-schema.org/draft/2020-12/schema"`, `"$id": "https://docs.jmrecondo.com/geomake/schema.json"`, `"title": "Geomake Manifest"`, `"description": "Manifest declaring geospatial datasets, their sources, and ordered cached CLI steps."`.
  - Post-processes `$defs` so the schema accurately encodes:
    - `StepModel.run`: `minLength: 1`.
    - `StepModel.out` string branch: `minLength: 1`, `pattern: "^[^/]+$"`.
    - `StepModel.id` string branch: `pattern: r"^[A-Za-z_]\w*$"`, `not: {"enum": ["in", "out"]}`.
    - `DatasetModel.source`: removes invalid top-level `minLength` on the `anyOf` wrapper (Pydantic emits `minLength` at the union level when `Field(min_length=1)` is on `str | dict[str, str]`), puts `minLength: 1` on the string branch, and puts `minProperties: 1`, `propertyNames: {"pattern": r"^[A-Za-z_]\w*$", "not": {"enum": ["in", "out"]}}`, and `additionalProperties: {"type": "string", "minLength": 1}` on the object branch.
- In `src/geomake/__init__.py`, import and re-export `manifest_json_schema` in `__all__ = ["build", "manifest_json_schema"]`.

- [ ] **Step 4: Wrap `yaml.YAMLError` in `src/geomake/manifest.py`**

In `YamlManifest.load(self, path: Path) -> "YamlManifest"`:
- Catch `yaml.YAMLError as exc` around `yaml.safe_load(manifest_path.read_text())` and raise `ManifestError(f"{manifest_path}: invalid YAML: {exc}") from None`.
- Let `ManifestModel.model_validate(config)` handle non-mapping roots (when `config` is `None`, substitute `{}` as today; when `config` is a list/scalar, pass it straight to `model_validate`, which raises `ValidationError` and formats into `ManifestError` with `"invalid manifest"`).

- [ ] **Step 5: Generate `docs/schema.json`**

Run: `uv run python -c "import json; from pathlib import Path; from geomake import manifest_json_schema; Path('docs/schema.json').write_text(json.dumps(manifest_json_schema(), indent=2, sort_keys=True) + '\n')"`
Expected: `docs/schema.json` created with deterministic formatting.

- [ ] **Step 6: Run tests and ruff check**

Run: `uv run pytest tests/unit/test_schema.py tests/unit/test_pipeline.py -v && uv run ruff check src/geomake tests/unit/test_schema.py`
Expected: All tests PASS and ruff reports zero issues.

- [ ] **Step 7: Commit**

```bash
git add src/geomake/schema.py src/geomake/manifest.py src/geomake/__init__.py docs/schema.json tests/unit/test_schema.py
git commit -m "feat(schema): generate JSON Schema for manifest.yml and wrap YAML errors"
```

---

### Task 2: Manifest Inspection & Validation API (`src/geomake/inspect.py`)

**Files:**
- Create: `src/geomake/inspect.py`
- Test: `tests/unit/test_inspect.py`

**Interfaces:**
- Consumes: `YamlManifest`, `ManifestError`, `DatasetSpec` from `geomake.manifest` / `geomake.types`
- Produces (all in `geomake.inspect`):
  - `IssueKind = Literal["manifest", "unknown_dataset", "missing_source", "missing_tool"]`
  - `@dataclass(frozen=True) class DatasetSummary`: fields `name: str`, `sources: dict[str, Path]`, `steps: int`, `tools: tuple[str, ...]`, `out: str`, `output_path: Path`, `attribution: str`; method `to_dict() -> dict[str, Any]`
  - `@dataclass(frozen=True) class ValidationIssue`: fields `kind: IssueKind`, `message: str`, `dataset: str | None = None`, `source: str | None = None`, `path: str | None = None`, `step: int | None = None`, `tool: str | None = None`; method `to_dict() -> dict[str, Any]` (includes `kind`, `message`, plus any non-`None` optional fields)
  - `@dataclass(frozen=True) class ValidationReport`: fields `manifest: Path`, `datasets: tuple[str, ...]`, `check_sources: bool`, `check_tools: bool`, `errors: tuple[ValidationIssue, ...]`; `@property def ok(self) -> bool`; method `to_dict() -> dict[str, Any]` returning `{"ok": self.ok, "manifest": str(self.manifest), "datasets": list(self.datasets), "checks": {"sources": self.check_sources, "tools": self.check_tools}, "errors": [e.to_dict() for e in self.errors]}`
  - `list_datasets(manifest: str | Path = "manifest.yml", *, output_dir: str | Path | None = None) -> list[DatasetSummary]`
  - `validate_manifest(*names: str, manifest: str | Path = "manifest.yml", check_sources: bool = False, check_tools: bool = False) -> ValidationReport`

- [ ] **Step 1: Write failing tests in `tests/unit/test_inspect.py`**

```python
"""Unit tests for read-only manifest inspection and validation."""

import os
from pathlib import Path

import pytest
import yaml

from geomake.inspect import list_datasets, validate_manifest


def write_manifest(path: Path, datasets: dict) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump({"datasets": datasets}, sort_keys=False))
    return path


def test_list_datasets_returns_summaries_in_declaration_order(tmp_path: Path) -> None:
    manifest = write_manifest(
        tmp_path / "pipelines" / "geomake.yml",
        {
            "second": {
                "attribution": "Test Attr",
                "source": "raw/b.geojson",
                "steps": [
                    {"run": "mapshaper -i {in} -o {out}"},
                    {"run": "mapshaper -i {in} -clean -o {out}"},
                    {"run": "tippecanoe -o {out} {in}", "out": "second.pmtiles"},
                ],
            },
            "first": {
                "source": {"a": "raw/a.json", "b": "raw/b.json"},
                "steps": [
                    {"run": "tile-join -o {out} {a} {b}", "out": "first.pmtiles"},
                ],
            },
        },
    )

    summaries = list_datasets(manifest)

    assert [s.name for s in summaries] == ["second", "first"]
    assert summaries[0].steps == 3
    assert summaries[0].tools == ("mapshaper", "tippecanoe")
    assert summaries[0].out == "second.pmtiles"
    assert summaries[0].output_path == (
        tmp_path / "pipelines" / "data" / "processed" / "second.pmtiles"
    )
    assert summaries[0].sources == {"source": tmp_path / "pipelines" / "raw" / "b.geojson"}
    assert summaries[0].attribution == "Test Attr"
    assert summaries[1].sources == {
        "a": tmp_path / "pipelines" / "raw" / "a.json",
        "b": tmp_path / "pipelines" / "raw" / "b.json",
    }


def test_list_datasets_respects_custom_output_dir(tmp_path: Path) -> None:
    manifest = write_manifest(
        tmp_path / "manifest.yml",
        {
            "a": {
                "source": "in.json",
                "steps": [{"run": "tool {in} -o {out}", "out": "a.pmtiles"}],
            }
        },
    )
    custom = tmp_path / "tiles"

    [summary] = list_datasets(manifest, output_dir=custom)

    assert summary.output_path == custom / "a.pmtiles"
    assert summary.to_dict()["output_path"] == str(custom / "a.pmtiles")


def test_validate_manifest_schema_only_passes_without_sources_or_tools(
    tmp_path: Path,
) -> None:
    manifest = write_manifest(
        tmp_path / "manifest.yml",
        {
            "demo": {
                "source": "missing.geojson",
                "steps": [{"run": "nonexistent-tool {in} -o {out}", "out": "demo.pmtiles"}],
            }
        },
    )

    report = validate_manifest(manifest=manifest)

    assert report.ok is True
    assert report.datasets == ("demo",)
    assert report.errors == ()


def test_validate_manifest_missing_file_reports_manifest_error(tmp_path: Path) -> None:
    missing = tmp_path / "nope.yml"

    report = validate_manifest(manifest=missing)

    assert report.ok is False
    assert report.datasets == ()
    assert len(report.errors) == 1
    assert report.errors[0].kind == "manifest"


def test_validate_manifest_collects_unknown_datasets_and_checks_valid_ones(
    tmp_path: Path,
) -> None:
    manifest = write_manifest(
        tmp_path / "pipelines" / "manifest.yml",
        {
            "demo": {
                "source": "raw/missing.geojson",
                "steps": [
                    {"run": "no-such-tool-1 {in} -o {out}"},
                    {"run": "no-such-tool-2 {in} -o {out}", "out": "demo.pmtiles"},
                ],
            }
        },
    )

    report = validate_manifest(
        "demo",
        "typo1",
        "typo2",
        manifest=manifest,
        check_sources=True,
        check_tools=True,
    )

    assert report.ok is False
    assert report.datasets == ("demo",)
    kinds = [e.kind for e in report.errors]
    assert kinds.count("unknown_dataset") == 2
    assert kinds.count("missing_source") == 1
    assert kinds.count("missing_tool") == 2
    assert {e.step for e in report.errors if e.kind == "missing_tool"} == {1, 2}


def test_validate_manifest_check_sources_handles_globs_and_directories(
    tmp_path: Path,
) -> None:
    (tmp_path / "raw" / "only_dirs" / "sub").mkdir(parents=True)
    (tmp_path / "raw" / "files").mkdir(parents=True)
    (tmp_path / "raw" / "files" / "a.json").write_text("{}")

    manifest = write_manifest(
        tmp_path / "manifest.yml",
        {
            "good": {
                "source": "raw/files/*.json",
                "steps": [{"run": "tool {in} -o {out}", "out": "good.pmtiles"}],
            },
            "dir_only": {
                "source": "raw/only_dirs/*",
                "steps": [{"run": "tool {in} -o {out}", "out": "dir_only.pmtiles"}],
            },
            "no_match": {
                "source": "raw/files/*.shp",
                "steps": [{"run": "tool {in} -o {out}", "out": "no_match.pmtiles"}],
            },
        },
    )

    report = validate_manifest(manifest=manifest, check_sources=True)

    assert report.ok is False
    assert report.datasets == ("good", "dir_only", "no_match")
    missing = {(e.dataset, e.source) for e in report.errors}
    assert missing == {("dir_only", "source"), ("no_match", "source")}


def test_validate_manifest_check_tools_handles_explicit_paths_and_non_executables(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    exec_tool = bin_dir / "mytool"
    exec_tool.write_text("#!/bin/sh\nexit 0\n")
    exec_tool.chmod(0o755)

    non_exec = bin_dir / "not_exec"
    non_exec.write_text("plain file")
    non_exec.chmod(0o644)

    monkeypatch.setattr("shutil.which", lambda cmd: "/usr/bin/fake" if cmd == "onpath" else (
        cmd if os.path.isfile(cmd) and os.access(cmd, os.X_OK) else None
    ))

    manifest = write_manifest(
        tmp_path / "manifest.yml",
        {
            "ok_ds": {
                "source": "a.json",
                "steps": [
                    {"run": f"{exec_tool} {{in}} -o {{out}}"},
                    {"run": "onpath {in} -o {out}", "out": "ok.pmtiles"},
                ],
            },
            "bad_ds": {
                "source": "a.json",
                "steps": [
                    {"run": f"{non_exec} {{in}} -o {{out}}"},
                    {"run": f"{bin_dir} {{in}} -o {{out}}", "out": "bad.pmtiles"},
                ],
            },
        },
    )

    report = validate_manifest(manifest=manifest, check_tools=True)

    assert report.ok is False
    assert [(e.dataset, e.step, e.kind) for e in report.errors] == [
        ("bad_ds", 1, "missing_tool"),
        ("bad_ds", 2, "missing_tool"),
    ]
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/unit/test_inspect.py -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'geomake.inspect'`)

- [ ] **Step 3: Implement `src/geomake/inspect.py`**

Implement the dataclasses and functions matching the Interfaces block above:
- `list_datasets(manifest, *, output_dir=None)`:
  - Loads via `YamlManifest().load(Path(manifest))`.
  - Computes `resolved_out = Path(output_dir) if output_dir is not None else manifest_path.parent / "data" / "processed"`.
  - For each `DatasetSpec` in `loaded.datasets.values()`, extracts unique ordered `tools` via `dict.fromkeys(shlex.split(step.run)[0] for step in spec.steps)`, final `out = spec.steps[-1].out or ""`, and `output_path = resolved_out / out`.
- `validate_manifest(*names, manifest="manifest.yml", check_sources=False, check_tools=False)`:
  - Attempts `YamlManifest().load(manifest_path)`; on `(FileNotFoundError, ManifestError) as exc`, returns a `ValidationReport` with `datasets=()` and one `ValidationIssue(kind="manifest", message=str(exc))`.
  - Resolves target datasets: if `names` is empty, targets are all `loaded.datasets.values()`; otherwise iterates `names`, appending `ValidationIssue(kind="unknown_dataset", dataset=name, message=...)` for unknown names and collecting valid `DatasetSpec`s (preserving order, deduplicating repeated names).
  - If `check_sources`: for each target spec and `(key, path)` in `spec.sources.items()`, when `has_magic(str(path))` requires at least one `Path(p).is_file()` in `glob(str(path))`, else requires `path.is_file()`; appends `ValidationIssue(kind="missing_source", dataset=spec.name, source=key, path=str(path), message=...)` on failure.
  - If `check_tools`: for each target spec and `(index, step)` in `enumerate(spec.steps, start=1)`, extracts `tool = shlex.split(step.run)[0]`; checks `shutil.which(tool)` (using `import shutil` so `shutil.which` is monkeypatchable; `shutil.which` checks both `PATH` and explicit executable paths and rejects directories/non-executables); appends `ValidationIssue(kind="missing_tool", dataset=spec.name, step=index, tool=tool, message=...)` when `None`.

- [ ] **Step 4: Run tests and ruff check**

Run: `uv run pytest tests/unit/test_inspect.py -v && uv run ruff check src/geomake/inspect.py tests/unit/test_inspect.py`
Expected: All tests PASS and ruff reports zero issues.

- [ ] **Step 5: Commit**

```bash
git add src/geomake/inspect.py tests/unit/test_inspect.py
git commit -m "feat(inspect): add manifest list_datasets and validate_manifest helpers"
```

---

### Task 3: Agent-Friendly CLI Commands (`schema`, `list`, `validate`)

**Files:**
- Modify: `src/geomake/cli.py`
- Test: `tests/unit/test_cli_inspect.py`

**Interfaces:**
- Consumes:
  - `manifest_json_schema()` from `geomake.schema`
  - `list_datasets()`, `validate_manifest()` from `geomake.inspect`
  - `ManifestError` from `geomake.manifest`
- Produces CLI subcommands on `geomake.cli:app`:
  - `geomake schema`
  - `geomake list [--manifest/-m PATH] [--output-dir/-o PATH] [--json]`
  - `geomake validate [DATASET...] [--manifest/-m PATH] [--check-sources] [--check-tools] [--json]`

- [ ] **Step 1: Write failing tests in `tests/unit/test_cli_inspect.py`**

```python
"""CLI tests for `geomake schema`, `geomake list`, and `geomake validate`."""

import json
from pathlib import Path

import yaml
from typer.testing import CliRunner

from geomake.cli import app
from geomake.schema import manifest_json_schema

runner = CliRunner()


def write_manifest(path: Path, datasets: dict) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump({"datasets": datasets}, sort_keys=False))
    return path


def test_cli_schema_outputs_valid_json_schema() -> None:
    result = runner.invoke(app, ["schema"])

    assert result.exit_code == 0, result.output
    assert json.loads(result.output) == manifest_json_schema()


def test_cli_list_json_and_human(tmp_path: Path) -> None:
    manifest = write_manifest(
        tmp_path / "sub" / "geomake.yml",
        {
            "alpha": {
                "source": "raw/a.geojson",
                "steps": [{"run": "mapshaper -i {in} -o {out}", "out": "alpha.geojson"}],
            }
        },
    )

    json_res = runner.invoke(app, ["list", "-m", str(manifest), "--json"])
    assert json_res.exit_code == 0, json_res.output
    payload = json.loads(json_res.output)
    assert payload["ok"] is True
    assert payload["manifest"] == str(manifest)
    assert payload["output_dir"] == str(tmp_path / "sub" / "data" / "processed")
    assert len(payload["datasets"]) == 1
    assert payload["datasets"][0]["name"] == "alpha"
    assert payload["datasets"][0]["tools"] == ["mapshaper"]
    assert payload["datasets"][0]["out"] == "alpha.geojson"

    human_res = runner.invoke(app, ["list", "-m", str(manifest)])
    assert human_res.exit_code == 0, human_res.output
    assert "alpha" in human_res.output
    assert "alpha.geojson" in human_res.output


def test_cli_list_error_returns_json_when_requested(tmp_path: Path) -> None:
    missing = tmp_path / "missing.yml"

    res = runner.invoke(app, ["list", "-m", str(missing), "--json"])

    assert res.exit_code == 1
    payload = json.loads(res.output)
    assert payload["ok"] is False
    assert payload["manifest"] == str(missing)
    assert payload["error"]


def test_cli_list_empty_manifest_succeeds(tmp_path: Path) -> None:
    empty = tmp_path / "manifest.yml"
    empty.write_text("# empty\n")

    res = runner.invoke(app, ["list", "-m", str(empty), "--json"])

    assert res.exit_code == 0, res.output
    assert json.loads(res.output)["datasets"] == []


def test_cli_validate_passes_and_fails_with_json(tmp_path: Path) -> None:
    (tmp_path / "raw").mkdir()
    (tmp_path / "raw" / "a.geojson").write_text("{}")
    manifest = write_manifest(
        tmp_path / "manifest.yml",
        {
            "alpha": {
                "source": "raw/a.geojson",
                "steps": [{"run": "definitely-not-installed {in} -o {out}", "out": "a.pmtiles"}],
            }
        },
    )

    ok_res = runner.invoke(app, ["validate", "-m", str(manifest), "--check-sources", "--json"])
    assert ok_res.exit_code == 0, ok_res.output
    ok_payload = json.loads(ok_res.output)
    assert ok_payload == {
        "ok": True,
        "manifest": str(manifest),
        "datasets": ["alpha"],
        "checks": {"sources": True, "tools": False},
        "errors": [],
    }

    fail_res = runner.invoke(
        app,
        ["validate", "alpha", "unknown", "-m", str(manifest), "--check-tools", "--json"],
    )
    assert fail_res.exit_code == 1
    fail_payload = json.loads(fail_res.output)
    assert fail_payload["ok"] is False
    assert fail_payload["datasets"] == ["alpha"]
    assert {e["kind"] for e in fail_payload["errors"]} == {"unknown_dataset", "missing_tool"}


def test_cli_validate_human_output_on_malformed_yaml(tmp_path: Path) -> None:
    bad = tmp_path / "manifest.yml"
    bad.write_text("datasets: [\n")

    res = runner.invoke(app, ["validate", "-m", str(bad)])

    assert res.exit_code == 1
    assert "invalid YAML" in res.output
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/unit/test_cli_inspect.py -v`
Expected: FAIL (unknown commands `schema`, `list`, `validate`)

- [ ] **Step 3: Add `schema`, `list`, and `validate` commands in `src/geomake/cli.py`**

Using Typer `Annotated[...]` declarations matching `build`:
- `@app.command() def schema() -> None:` prints `json.dumps(manifest_json_schema(), indent=2, sort_keys=True)` via `typer.echo(...)`.
- `@app.command("list") def list_cmd(...) -> None:` accepts `manifest` (`-m`), `output_dir` (`-o`), `json_output` (`--json`). Resolves `resolved_output_dir = output_dir or manifest.parent / "data" / "processed"`. Calls `list_datasets(manifest, output_dir=output_dir)`.
  - On `(FileNotFoundError, ManifestError) as exc`: if `json_output`, prints `json.dumps({"ok": False, "manifest": str(manifest), "error": str(exc)}, indent=2)` to stdout; else prints error to stderr via `typer.echo(str(exc), err=True)`; raises `typer.Exit(1)`.
  - On success: if `json_output`, prints `{"ok": True, "manifest": str(manifest), "output_dir": str(resolved_output_dir), "datasets": [s.to_dict() for s in summaries]}`; else prints concise readable lines (or `No datasets declared in <manifest>.` when empty).
- `@app.command() def validate(...) -> None:` accepts optional `names: Annotated[list[str] | None, typer.Argument(metavar="DATASET", ...)] = None`, `manifest` (`-m`), `check_sources` (`--check-sources`), `check_tools` (`--check-tools`), `json_output` (`--json`).
  - Calls `validate_manifest(*(names or ()), manifest=manifest, check_sources=check_sources, check_tools=check_tools)`.
  - If `json_output`: prints `json.dumps(report.to_dict(), indent=2)` to stdout.
  - Else: if `report.ok`, prints `OK: {manifest} ({len(report.datasets)} dataset(s))`; else prints each error to stderr (`typer.echo(f"- {issue.message}", err=True)`).
  - If not `report.ok`, raises `typer.Exit(1)`.

- [ ] **Step 4: Run full unit test suite and ruff check**

Run: `uv run pytest tests/unit/ -v && uv run ruff check src/geomake tests/`
Expected: All tests PASS and ruff reports zero issues.

- [ ] **Step 5: Commit**

```bash
git add src/geomake/cli.py tests/unit/test_cli_inspect.py
git commit -m "feat(cli): add schema, list, and validate commands with JSON output"
```

---

### Task 4: Dual-Channel Agent Skill & `.agents/skills/` Repo Hygiene

**Files:**
- Modify: `.gitignore`
- Create: `src/geomake/.agents/skills/geomake/SKILL.md`
- Create: `skills/geomake/SKILL.md`
- Test: `tests/unit/test_skill.py`

**Interfaces:**
- Consumes: CLI commands (`build`, `validate`, `list`, `schema`) and JSON Schema URL `https://docs.jmrecondo.com/geomake/schema.json` from Tasks 1–3
- Produces:
  - `src/geomake/.agents/skills/geomake/SKILL.md` (bundled into PyPI wheels by `uv_build` for `uvx library-skills`)
  - `skills/geomake/SKILL.md` (byte-identical copy for `npx skills add jmrec/geomake` / `skills.sh`)
  - `.agents/skills/` untracked from git and ignored in `.gitignore`

- [ ] **Step 1: Write failing tests in `tests/unit/test_skill.py`**

```python
"""Tests for the bundled and repo-root geomake Agent Skill."""

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
WHEEL_SKILL = ROOT / "src" / "geomake" / ".agents" / "skills" / "geomake" / "SKILL.md"
REPO_SKILL = ROOT / "skills" / "geomake" / "SKILL.md"


def _parse_frontmatter(text: str) -> dict:
    assert text.startswith("---\n"), "SKILL.md must start with YAML frontmatter"
    _, fm, _body = text.split("---\n", 2)
    return yaml.safe_load(fm)


def test_skill_files_exist_and_are_byte_identical() -> None:
    assert WHEEL_SKILL.is_file()
    assert REPO_SKILL.is_file()
    assert not REPO_SKILL.is_symlink()
    assert WHEEL_SKILL.read_bytes() == REPO_SKILL.read_bytes()


def test_skill_frontmatter_and_core_references() -> None:
    content = WHEEL_SKILL.read_text()
    fm = _parse_frontmatter(content)

    assert fm["name"] == "geomake"
    assert isinstance(fm["description"], str) and len(fm["description"].strip()) > 30
    assert "geomake validate" in content
    assert "geomake list" in content
    assert "geomake schema" in content
    assert "geomake build" in content
    assert "https://docs.jmrecondo.com/geomake/schema.json" in content
    assert "https://docs.jmrecondo.com/geomake/llms.txt" in content
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/unit/test_skill.py -v`
Expected: FAIL (`AssertionError` on `WHEEL_SKILL.is_file()`)

- [ ] **Step 3: Author `src/geomake/.agents/skills/geomake/SKILL.md` and copy byte-identically to `skills/geomake/SKILL.md`**

Write a concise, high-signal `SKILL.md` (~120–180 lines) following `agentskills.io` conventions:
- Frontmatter: `name: geomake`, trigger-oriented `description` covering building geospatial datasets (GeoJSON, Shapefiles, GeoParquet, PMTiles, MLT) from a `manifest.yml` of cached CLI steps (`mapshaper`, `tippecanoe`, `tile-join`, `duckdb`, `mlt`), writing/validating manifests, and invoking the `geomake` CLI or Python API.
- Sections:
  1. **Install & prerequisites** (`pip install geomake` / `uv add geomake`; external CLI tools must be on `PATH`).
  2. **Recommended agent workflow**:
     - `geomake schema` (inspect exact JSON Schema)
     - `geomake list --json` (inspect declared datasets)
     - `geomake validate --check-sources --check-tools --json` (verify before running heavy builds)
     - `geomake build <dataset> --log-format json` (run build; stdout prints `<path>  <sha256>`)
  3. **Manifest rules & pitfalls**:
     - Top header: `# yaml-language-server: $schema=https://docs.jmrecondo.com/geomake/schema.json`
     - Strict schema (`extra="forbid"` — no unknown keys)
     - Sources: single path/glob or mapping of identifier -> path/glob; relative paths resolve from manifest's folder; globs merge into GeoJSON FeatureCollection in `.cache/build/raw/<dataset>/` (cleaned up unless `--keep-intermediates`)
     - Steps: every step must use `{out}` and read `{in}` or a named source / earlier step `id`; step 1 cannot use `{in}` when dataset has multiple sources; `id` must be a plain identifier not `in`/`out` and not colliding with source names or another step `id`; `out` is filename-only (no `/`), required on the last step, and unique across datasets
  4. **Caching rules**: step reruns on input hash change, command text change, or `<tool> --version` change; downstream steps skip if upstream bytes didn't change.
  5. **Recipes**: compact examples for (a) linear `mapshaper` -> `tippecanoe` PMTiles pipeline, (b) branched `tile-join` pipeline with named sources and `id`s, (c) DuckDB GeoParquet export.
  6. **Python API**: `from geomake import build` (`Artifact.path`, `Artifact.sha256`, error types `ManifestError`, `ToolError`, `StepError`, `FileNotFoundError`).
  7. **References**: `geomake schema` and `https://docs.jmrecondo.com/geomake/llms.txt`.

Copy `src/geomake/.agents/skills/geomake/SKILL.md` verbatim to `skills/geomake/SKILL.md`.

- [ ] **Step 4: Untrack repo-root `.agents/skills/` and add to `.gitignore`**

- Append `.agents/skills/` to `.gitignore`.
- Run: `git rm -r --cached .agents/skills` (keeps local contributor files on disk while removing them from git index so `npx skills add jmrec/geomake` only sees `skills/geomake/SKILL.md`).

- [ ] **Step 5: Verify tests and wheel contents**

Run:
```bash
uv run pytest tests/unit/test_skill.py -v
uv build --wheel --out-dir /tmp/geomake-wheel-check
uv run python -c "import zipfile, glob; whl = glob.glob('/tmp/geomake-wheel-check/geomake-*.whl')[0]; names = zipfile.ZipFile(whl).namelist(); assert 'geomake/.agents/skills/geomake/SKILL.md' in names, names; print('OK:', whl)"
rm -rf /tmp/geomake-wheel-check
```
Expected: `test_skill.py` PASSES and `geomake/.agents/skills/geomake/SKILL.md` is confirmed inside the built `.whl`.

- [ ] **Step 6: Commit**

```bash
git add .gitignore src/geomake/.agents/skills/geomake/SKILL.md skills/geomake/SKILL.md tests/unit/test_skill.py
git commit -m "feat(skill): bundle geomake agent skill for library-skills and skills.sh"
```
*(Note: `.agents/skills` removals are already staged by `git rm -r --cached`.)*

---

### Task 5: Discovery Metadata, `context7.json`, and Documentation Refresh

**Files:**
- Create: `context7.json`
- Create: `docs/agents.md`
- Modify: `zensical.toml`
- Modify: `docs/index.md`
- Modify: `docs/schema.md`
- Modify: `docs/diagrams.md`
- Modify: `README.md`
- Modify: `pyproject.toml`
- Modify: `manifest.example.yml`
- Test: `tests/unit/test_discovery.py`

**Interfaces:**
- Consumes: `docs/schema.json` (Task 1), CLI commands `schema`/`list`/`validate` (Task 3), skill paths (Task 4)
- Produces: accurate `llms.txt` + `schema.json` + `agents.md` on Zensical build, `context7.json`, refreshed README/docs/PyPI keywords

- [ ] **Step 1: Write failing tests in `tests/unit/test_discovery.py`**

```python
"""Sanity checks for AI-agent discovery configs and metadata."""

import json
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_context7_json_is_valid() -> None:
    data = json.loads((ROOT / "context7.json").read_text())

    assert data["$schema"] == "https://context7.com/schema/context7.json"
    assert data["projectTitle"] == "Geomake"
    assert "geospatial" in data["description"].lower()
    assert "docs" in data["folders"]
    assert isinstance(data["rules"], list) and len(data["rules"]) >= 3


def test_zensical_descriptions_are_general_and_include_agents_page() -> None:
    cfg = tomllib.loads((ROOT / "zensical.toml").read_text())
    project = cfg["project"]

    assert "philippine" not in project["site_description"].lower()
    llmstxt = project["plugins"]["llmstxt"]
    assert "philippine" not in llmstxt["markdown_description"].lower()
    assert "martin" not in llmstxt["markdown_description"].lower()

    nav_files = [next(iter(entry.values())) for entry in project["nav"]]
    assert "agents.md" in nav_files
    doc_entries = llmstxt["sections"]["Documentation"]
    llms_files = [next(iter(entry.keys())) for entry in doc_entries]
    assert "agents.md" in llms_files
    assert (ROOT / "docs" / "agents.md").is_file()


def test_manifest_example_references_json_schema() -> None:
    first_line = (ROOT / "manifest.example.yml").read_text().splitlines()[0]
    assert first_line == (
        "# yaml-language-server: $schema=https://docs.jmrecondo.com/geomake/schema.json"
    )
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/unit/test_discovery.py -v`
Expected: FAIL (`FileNotFoundError` for `context7.json`)

- [ ] **Step 3: Create `context7.json` and `docs/agents.md`**

- `context7.json`:
  - `"$schema": "https://context7.com/schema/context7.json"`
  - `"projectTitle": "Geomake"`
  - `"description": "Python library and CLI for building geospatial datasets (GeoJSON, Shapefiles, GeoParquet, PMTiles, MLT) from a manifest.yml of cached, ordered CLI steps."`
  - `"folders": ["docs"]`
  - `"rules"`: 5 concise rules covering strict manifest keys (`extra="forbid"`), `{out}` required on every step, `{in}` disallowed on step 1 with multiple sources, `out` filename-only (no `/`) and unique across datasets, and running `geomake validate --check-sources --check-tools --json` before `geomake build`.
- `docs/agents.md`:
  - Frontmatter with `icon: lucide/bot` and a clear `description`.
  - Sections: Installing the skill (`uvx library-skills` and `npx skills add jmrec/geomake`), Reading documentation (`https://docs.jmrecondo.com/geomake/llms.txt` and Context7), JSON Schema (`https://docs.jmrecondo.com/geomake/schema.json` and `geomake schema`), and Machine-readable CLI workflow (`geomake list --json`, `geomake validate --check-sources --check-tools --json`, `geomake build <dataset> --log-format json`).

- [ ] **Step 4: Update `zensical.toml`, `docs/index.md`, `docs/schema.md`, `docs/diagrams.md`, `README.md`, `pyproject.toml`, and `manifest.example.yml`**

- `zensical.toml`:
  - `site_description = "Build geospatial datasets from a manifest of cached, ordered CLI steps."`
  - `[project.plugins.llmstxt]` `markdown_description`: general geospatial pipeline summary (GeoJSON, Shapefiles, GeoParquet, PMTiles, MLT, cached CLI steps with `mapshaper`, `tippecanoe`, `tile-join`, `duckdb`, `mlt`).
  - Add `{ "Using with AI agents" = "agents.md" }` to `nav` and `{ "agents.md" = "Installing the Geomake agent skill, llms.txt, JSON Schema, and agent CLI workflow" }` to `[project.plugins.llmstxt.sections]."Documentation"`.
- `docs/index.md`: generalize frontmatter `description` (remove Philippine boundary phrasing), add concise CLI inspection commands (`geomake list`, `geomake validate`, `geomake schema`) under "Building with the CLI", and link to `agents.md`.
- `docs/schema.md`: add a short "JSON Schema & validation" section with `https://docs.jmrecondo.com/geomake/schema.json`, `# yaml-language-server: $schema=...`, `geomake schema`, and `geomake validate`.
- `docs/diagrams.md`: generalize frontmatter `description` (`"Sequence diagram of the cached step-by-step geospatial build pipeline."`).
- `README.md`: add brief bullets/snippet for `geomake validate` / `geomake list` / `geomake schema`, JSON Schema header, and a short "Using with AI agents" section (`uvx library-skills`, `npx skills add jmrec/geomake`, `llms.txt`).
- `pyproject.toml`: add keywords `shapefile`, `geoparquet`, `duckdb`, `tile-join`, `caching`, `build-tool`, `cli` (keep existing keywords/classifiers/deps intact).
- `manifest.example.yml`: prepend `# yaml-language-server: $schema=https://docs.jmrecondo.com/geomake/schema.json` on line 1.

- [ ] **Step 5: Run full verification (tests, ruff, Zensical site build, and `llms.txt` / `schema.json` check)**

Run:
```bash
uv run ruff check
uv run pytest
uv run zensical build --clean
test -f site/schema.json && cat site/llms.txt
```
Expected:
- `ruff check` exits 0
- `pytest` passes all unit & integration tests
- `zensical build --clean` exits 0 with no `meta-descriptions` errors
- `site/schema.json` exists and `site/llms.txt` shows the updated general description and `agents.md` link

- [ ] **Step 6: Commit**

```bash
git add context7.json docs/agents.md zensical.toml docs/index.md docs/schema.md docs/diagrams.md README.md pyproject.toml manifest.example.yml tests/unit/test_discovery.py
git commit -m "docs: refresh discovery metadata, add context7.json and AI agents guide"
```

---

## Post-Merge Maintainer Follow-Ups (Outside Repo)

1. Update GitHub repo description and topics on `jmrec/geomake` to match the general positioning.
2. Submit `https://github.com/jmrec/geomake` on Context7 so it indexes `context7.json` and `docs/`.
3. After GitHub Pages deploys, verify `https://docs.jmrecondo.com/geomake/llms.txt` and `https://docs.jmrecondo.com/geomake/schema.json` are live.
4. After the next PyPI release, verify `uvx library-skills` discovers `geomake` and `npx skills add jmrec/geomake` offers only `geomake`.
