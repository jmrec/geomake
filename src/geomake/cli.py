import json
from pathlib import Path
from typing import Annotated

import structlog
import typer

from geomake.api import build as api_build
from geomake.build import StepError, ToolError
from geomake.inspect import list_datasets, validate_manifest
from geomake.logs import LogFormat, configure_logging
from geomake.manifest import ManifestError
from geomake.schema import manifest_json_schema

app = typer.Typer(
    help="Build geospatial datasets from a manifest of cached, ordered CLI steps."
)


@app.callback()
def main() -> None:
    """Build geospatial datasets from a manifest of cached, ordered CLI steps."""


@app.command()
def build(
    names: Annotated[
        list[str],
        typer.Argument(
            metavar="DATASET",
            help="One or more dataset names declared in the manifest",
        ),
    ],
    manifest: Annotated[
        Path,
        typer.Option(
            "--manifest", "-m", help="Manifest file to read; any .yml or .yaml path"
        ),
    ] = Path("manifest.yml"),
    output_dir: Annotated[
        Path | None,
        typer.Option(
            "--output-dir",
            "-o",
            help="Where built artifacts go (default: <manifest dir>/data/processed)",
        ),
    ] = None,
    workspace: Annotated[
        Path,
        typer.Option(
            "--workspace",
            "-w",
            help="Scratch directory for intermediates and the build cache",
        ),
    ] = Path(".cache/build"),
    keep_intermediates: Annotated[
        bool,
        typer.Option(
            "--keep-intermediates",
            help="Keep the merged GeoJSON built from a glob source",
        ),
    ] = False,
    log_format: Annotated[
        LogFormat,
        typer.Option(
            "--log-format",
            help="console: readable lines; json: one JSON object per line",
        ),
    ] = LogFormat.console,
    quiet: Annotated[
        bool,
        typer.Option(
            "--quiet", "-q", help="Show only the built artifacts, not the logs"
        ),
    ] = False,
) -> None:
    """Run every step declared for each dataset, in order."""
    configure_logging(log_format, quiet=quiet)
    try:
        artifacts = api_build(
            *names,
            manifest=manifest,
            output_dir=output_dir,
            workspace=workspace,
            keep_intermediates=keep_intermediates,
            stream=not quiet,
        )
    except (ManifestError, ToolError, StepError, FileNotFoundError) as exc:
        structlog.get_logger().error("build_failed", datasets=names, error=str(exc))
        raise typer.Exit(1) from exc
    for artifact in artifacts:
        typer.echo(f"{artifact.path}  {artifact.sha256}")


@app.command()
def schema() -> None:
    """Print the JSON Schema that manifest.yml files must follow."""
    typer.echo(json.dumps(manifest_json_schema(), indent=2, sort_keys=True))


@app.command("list")
def list_cmd(
    manifest: Annotated[
        Path,
        typer.Option(
            "--manifest", "-m", help="Manifest file to read; any .yml or .yaml path"
        ),
    ] = Path("manifest.yml"),
    output_dir: Annotated[
        Path | None,
        typer.Option(
            "--output-dir",
            "-o",
            help="Where built artifacts go (default: <manifest dir>/data/processed)",
        ),
    ] = None,
    json_output: Annotated[
        bool,
        typer.Option("--json", help="Print pure JSON to stdout, for agents and scripts"),
    ] = False,
) -> None:
    """List every dataset a manifest declares, without building anything."""
    resolved_output_dir = output_dir or manifest.parent / "data" / "processed"
    try:
        summaries = list_datasets(manifest, output_dir=output_dir)
    except (OSError, UnicodeDecodeError, ManifestError) as exc:
        if json_output:
            typer.echo(
                json.dumps(
                    {"ok": False, "manifest": str(manifest), "error": str(exc)},
                    indent=2,
                )
            )
        else:
            typer.echo(str(exc), err=True)
        raise typer.Exit(1) from exc
    if json_output:
        typer.echo(
            json.dumps(
                {
                    "ok": True,
                    "manifest": str(manifest),
                    "output_dir": str(resolved_output_dir),
                    "datasets": [summary.to_dict() for summary in summaries],
                },
                indent=2,
            )
        )
        return
    if not summaries:
        typer.echo(f"No datasets declared in {manifest}.")
        return
    for summary in summaries:
        sources = ", ".join(
            str(path)
            if key == "source" and len(summary.sources) == 1
            else f"{key}={path}"
            for key, path in summary.sources.items()
        )
        typer.echo(
            f"{summary.name}: {summary.output_path} ({summary.steps} step(s), "
            f"tools: {', '.join(summary.tools)}, sources: {sources})"
        )


@app.command()
def validate(
    names: Annotated[
        list[str] | None,
        typer.Argument(
            metavar="DATASET",
            help="One or more dataset names declared in the manifest",
        ),
    ] = None,
    manifest: Annotated[
        Path,
        typer.Option(
            "--manifest", "-m", help="Manifest file to read; any .yml or .yaml path"
        ),
    ] = Path("manifest.yml"),
    check_sources: Annotated[
        bool,
        typer.Option(
            "--check-sources", help="Also check that every source file exists"
        ),
    ] = False,
    check_tools: Annotated[
        bool,
        typer.Option(
            "--check-tools", help="Also check that every step's tool is installed"
        ),
    ] = False,
    json_output: Annotated[
        bool,
        typer.Option("--json", help="Print pure JSON to stdout, for agents and scripts"),
    ] = False,
) -> None:
    """Check a manifest's shape, and optionally its sources and tools."""
    report = validate_manifest(
        *(names or ()),
        manifest=manifest,
        check_sources=check_sources,
        check_tools=check_tools,
    )
    if json_output:
        typer.echo(json.dumps(report.to_dict(), indent=2))
    elif report.ok:
        typer.echo(f"OK: {manifest} ({len(report.datasets)} dataset(s))")
    else:
        for issue in report.errors:
            typer.echo(f"- {issue.message}", err=True)
    if not report.ok:
        raise typer.Exit(1)


if __name__ == "__main__":
    app()
