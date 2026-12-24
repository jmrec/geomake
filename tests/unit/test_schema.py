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
