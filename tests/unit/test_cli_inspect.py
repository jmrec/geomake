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
    assert str(tmp_path / "sub" / "data" / "processed" / "alpha.geojson") in human_res.output
    assert str(tmp_path / "sub" / "raw" / "a.geojson") in human_res.output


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


def test_cli_list_and_validate_handle_directory_and_non_utf8_in_json(
    tmp_path: Path,
) -> None:
    bad_bytes = tmp_path / "bad.yml"
    bad_bytes.write_bytes(b"\xff\xfe\x00")

    for target in (tmp_path, bad_bytes):
        list_res = runner.invoke(app, ["list", "-m", str(target), "--json"])
        assert list_res.exit_code == 1
        list_payload = json.loads(list_res.output)
        assert list_payload["ok"] is False
        assert list_payload["error"]

        val_res = runner.invoke(app, ["validate", "-m", str(target), "--json"])
        assert val_res.exit_code == 1
        val_payload = json.loads(val_res.output)
        assert val_payload["ok"] is False
        assert val_payload["errors"][0]["kind"] == "manifest"
