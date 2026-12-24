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
