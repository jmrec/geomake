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
