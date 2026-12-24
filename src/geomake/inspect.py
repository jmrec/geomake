"""Read-only manifest inspection and validation, for humans and agents."""

import shlex
import shutil
from dataclasses import dataclass
from glob import glob, has_magic
from pathlib import Path
from typing import Any, Literal

from geomake.manifest import ManifestError, YamlManifest
from geomake.types import DatasetSpec

IssueKind = Literal["manifest", "unknown_dataset", "missing_source", "missing_tool"]

_OPTIONAL_ISSUE_FIELDS = ("dataset", "source", "path", "step", "tool")


@dataclass(frozen=True)
class DatasetSummary:
    """What one dataset in a manifest builds, without running anything."""

    name: str
    sources: dict[str, Path]
    steps: int
    tools: tuple[str, ...]
    out: str
    output_path: Path
    attribution: str

    def to_dict(self) -> dict[str, Any]:
        """A JSON-friendly view of this summary."""
        return {
            "name": self.name,
            "sources": {key: str(path) for key, path in self.sources.items()},
            "steps": self.steps,
            "tools": list(self.tools),
            "out": self.out,
            "output_path": str(self.output_path),
            "attribution": self.attribution,
        }


@dataclass(frozen=True)
class ValidationIssue:
    """One problem found while validating a manifest."""

    kind: IssueKind
    message: str
    dataset: str | None = None
    source: str | None = None
    path: str | None = None
    step: int | None = None
    tool: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """`kind` and `message`, plus any optional field that is set."""
        issue: dict[str, Any] = {"kind": self.kind, "message": self.message}
        for field_name in _OPTIONAL_ISSUE_FIELDS:
            value = getattr(self, field_name)
            if value is not None:
                issue[field_name] = value
        return issue


@dataclass(frozen=True)
class ValidationReport:
    """The outcome of validating a manifest, with every issue collected."""

    manifest: Path
    datasets: tuple[str, ...]
    check_sources: bool
    check_tools: bool
    errors: tuple[ValidationIssue, ...]

    @property
    def ok(self) -> bool:
        return not self.errors

    def to_dict(self) -> dict[str, Any]:
        """A JSON-friendly view of this report."""
        return {
            "ok": self.ok,
            "manifest": str(self.manifest),
            "datasets": list(self.datasets),
            "checks": {"sources": self.check_sources, "tools": self.check_tools},
            "errors": [issue.to_dict() for issue in self.errors],
        }


def list_datasets(
    manifest: str | Path = "manifest.yml", *, output_dir: str | Path | None = None
) -> list[DatasetSummary]:
    """Summaries for every dataset in `manifest`, in declaration order."""
    manifest_path = Path(manifest)
    loaded = YamlManifest().load(manifest_path)
    resolved_out = (
        Path(output_dir)
        if output_dir is not None
        else manifest_path.parent / "data" / "processed"
    )
    return [_summarize(spec, resolved_out) for spec in loaded.datasets.values()]


def validate_manifest(
    *names: str,
    manifest: str | Path = "manifest.yml",
    check_sources: bool = False,
    check_tools: bool = False,
) -> ValidationReport:
    """Validate a manifest's shape, and optionally its sources and tools.

    Without `names`, every dataset in the manifest is checked. `names` may
    name a subset; unknown names are reported instead of raising.
    """
    manifest_path = Path(manifest)
    try:
        loaded = YamlManifest().load(manifest_path)
    except (OSError, UnicodeDecodeError, ManifestError) as exc:
        return ValidationReport(
            manifest=manifest_path,
            datasets=(),
            check_sources=check_sources,
            check_tools=check_tools,
            errors=(ValidationIssue(kind="manifest", message=str(exc)),),
        )

    errors: list[ValidationIssue] = []
    targets = _resolve_targets(loaded, names, errors)
    if check_sources:
        _check_sources(targets, errors)
    if check_tools:
        _check_tools(targets, errors)

    return ValidationReport(
        manifest=manifest_path,
        datasets=tuple(spec.name for spec in targets),
        check_sources=check_sources,
        check_tools=check_tools,
        errors=tuple(errors),
    )


def _summarize(spec: DatasetSpec, resolved_out: Path) -> DatasetSummary:
    out = spec.steps[-1].out or ""
    return DatasetSummary(
        name=spec.name,
        sources=dict(spec.sources),
        steps=len(spec.steps),
        tools=tuple(dict.fromkeys(shlex.split(step.run)[0] for step in spec.steps)),
        out=out,
        output_path=resolved_out / out,
        attribution=spec.attribution,
    )


def _resolve_targets(
    loaded: YamlManifest, names: tuple[str, ...], errors: list[ValidationIssue]
) -> list[DatasetSpec]:
    if not names:
        return list(loaded.datasets.values())
    targets: list[DatasetSpec] = []
    seen: set[str] = set()
    for name in names:
        if name in seen:
            continue
        try:
            spec = loaded.get(name)
        except ManifestError as exc:
            errors.append(
                ValidationIssue(kind="unknown_dataset", dataset=name, message=str(exc))
            )
            continue
        seen.add(name)
        targets.append(spec)
    return targets


def _check_sources(targets: list[DatasetSpec], errors: list[ValidationIssue]) -> None:
    for spec in targets:
        for key, path in spec.sources.items():
            pattern = str(path)
            if has_magic(pattern):
                found = any(Path(match).is_file() for match in glob(pattern))
                detail = "matched no files"
            else:
                found = path.is_file()
                detail = "is missing"
            if not found:
                errors.append(
                    ValidationIssue(
                        kind="missing_source",
                        dataset=spec.name,
                        source=key,
                        path=pattern,
                        message=f"dataset '{spec.name}' source '{key}' {detail}: {path}",
                    )
                )


def _check_tools(targets: list[DatasetSpec], errors: list[ValidationIssue]) -> None:
    for spec in targets:
        for index, step in enumerate(spec.steps, start=1):
            tool = shlex.split(step.run)[0]
            if shutil.which(tool) is None:
                errors.append(
                    ValidationIssue(
                        kind="missing_tool",
                        dataset=spec.name,
                        step=index,
                        tool=tool,
                        message=(
                            f"dataset '{spec.name}' step {index} runs unknown "
                            f"tool '{tool}'"
                        ),
                    )
                )
