"""Unit tests for read-only manifest inspection and validation."""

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

    path_dir = tmp_path / "path_bin"
    path_dir.mkdir()
    onpath = path_dir / "onpath"
    onpath.write_text("#!/bin/sh\nexit 0\n")
    onpath.chmod(0o755)

    monkeypatch.setenv("PATH", str(path_dir))
    monkeypatch.chdir(tmp_path)

    manifest = write_manifest(
        tmp_path / "manifest.yml",
        {
            "ok_ds": {
                "source": "a.json",
                "steps": [
                    {"run": f"{exec_tool} {{in}} -o {{out}}"},
                    {"run": "./bin/mytool {in} -o {out}"},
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


def test_validate_manifest_directory_and_non_utf8_report_manifest_error(
    tmp_path: Path,
) -> None:
    bad_bytes = tmp_path / "bad.yml"
    bad_bytes.write_bytes(b"\xff\xfe\x00")

    for target in (tmp_path, bad_bytes):
        report = validate_manifest(manifest=target)
        assert report.ok is False
        assert report.datasets == ()
        assert len(report.errors) == 1
        assert report.errors[0].kind == "manifest"
