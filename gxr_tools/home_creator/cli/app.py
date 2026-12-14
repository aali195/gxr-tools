"""``gxr-home-creator`` command line interface."""

from __future__ import annotations

import json
import re
import sys
import tempfile
from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

from ..artifact import ArtifactError, bundle, extract_artifact, manifest_summary, read_artifact
from ..assets import AssetError
from ..audio import AudioError, audio_summary, inspect_ogg
from ..build import build_project
from ..panorama import (
    DEFAULT_JPEG_QUALITY,
    PanoramaError,
    load_equirectangular,
    normalize_width,
    perspective_preview,
)
from ..paths import ensure_layout, exports_dir, keys_dir
from ..project import Project, ProjectError, load_project, parse_size, project_from_panorama, validate_project
from ..signing import load_or_generate_key

app = typer.Typer(
    add_completion=False,
    no_args_is_help=True,
    help="Build signed Galaxy XR home environments and .gxrhome bundles.",
)
console = Console()


def _default_out(environment: str) -> Path:
    return exports_dir() / f"{environment}.gxrhome"


def _default_key_dir() -> Path:
    return keys_dir()


def _fail(exc: Exception) -> None:
    console.print(f"[red]error:[/red] {exc}")
    raise typer.Exit(1) from exc


def _print_build(outcome, *, artifact: Path | None = None, bundle_path: Path | None = None) -> None:
    if artifact is not None:
        console.print(f"artifact: [bold]{artifact}[/bold]")
    if bundle_path is not None:
        console.print(f"bundle: [bold]{bundle_path}[/bold]")
    console.print(
        f"{outcome.manifest.get('displayName')} - {outcome.manifest.get('package')} - "
        f"{outcome.manifest.get('size', 0) / 1024 / 1024:.2f} MB APK"
    )


def _build_to_output(
    project: Project,
    output: Path,
    *,
    unpacked: bool,
    key_dir: Path,
    previews: bool,
    report=None,
):
    if unpacked:
        destination = output if output.suffix.lower() != ".gxrhome" else output.with_suffix("")
        outcome = build_project(
            project,
            destination,
            key_dir=key_dir,
            generate_previews=previews,
            report=report,
        )
        _print_build(outcome, artifact=outcome.artifact_dir)
        return outcome
    with tempfile.TemporaryDirectory(prefix="gxr-home-build-") as work:
        outcome = build_project(
            project,
            work,
            key_dir=key_dir,
            generate_previews=previews,
            report=report,
        )
        target = bundle(outcome.artifact_dir, output)
        _print_build(outcome, bundle_path=target)
        return outcome


def _slug(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "", value.lower()) or "home"
    if not slug[0].isalpha():
        slug = "home" + slug
    slug = slug[:24]
    if len(slug) < 2:
        slug += "home"
    return slug


@app.command()
def pano(
    image: Path = typer.Argument(..., exists=True, dir_okay=False, help="2:1 equirectangular image"),
    name: str = typer.Option("", "--name", help="display name (defaults to the file name)"),
    package: str = typer.Option("", "--package", help="dev.gxr.homes.<name>"),
    environment: str = typer.Option("", "--environment", help="resource folder name"),
    yaw: float = typer.Option(0.0, "--yaw", help="front direction in degrees"),
    size: str = typer.Option("8k", "--size", help="4k or 8k"),
    quality: int = typer.Option(DEFAULT_JPEG_QUALITY, "--quality", min=90, max=100),
    output: Path | None = typer.Option(None, "--output", "-o", help=".gxrhome file or output directory"),
    key_dir: Path | None = typer.Option(None, "--key-dir", help="signing key directory"),
    unpacked: bool = typer.Option(False, "--unpacked", help="write an unpacked artifact directory"),
    previews: bool = typer.Option(True, "--previews/--no-previews"),
) -> None:
    """Build a panorama home in one step."""
    label = name.strip() or image.stem.replace("_", " ").strip() or "My Home"
    slug = _slug(label)
    environment = environment.strip() or slug
    package = package.strip() or f"dev.gxr.homes.{slug}"
    target = output or _default_out(environment)
    try:
        project = project_from_panorama(
            image,
            name=label,
            package=package,
            environment=environment,
            yaw=yaw,
            size=parse_size(size),
            quality=quality,
        )
        report = validate_project(project)
        _build_to_output(
            project,
            target,
            unpacked=unpacked,
            key_dir=key_dir or _default_key_dir(),
            previews=previews,
            report=report,
        )
    except (ProjectError, AssetError, AudioError, PanoramaError, ArtifactError, OSError, ValueError) as exc:
        _fail(exc)


@app.command()
def build(
    project_file: Path = typer.Argument(..., exists=True, dir_okay=False, help="project JSON"),
    output: Path | None = typer.Option(None, "--output", "-o", help=".gxrhome file or output directory"),
    key_dir: Path | None = typer.Option(None, "--key-dir", help="signing key directory"),
    unpacked: bool = typer.Option(False, "--unpacked", help="write an unpacked artifact directory"),
    previews: bool = typer.Option(True, "--previews/--no-previews"),
) -> None:
    """Build a project JSON."""
    try:
        project = load_project(project_file)
        report = validate_project(project)
        target = output or _default_out(project.environment)
        _build_to_output(
            project,
            target,
            unpacked=unpacked,
            key_dir=key_dir or _default_key_dir(),
            previews=previews,
            report=report,
        )
    except (ProjectError, AssetError, AudioError, PanoramaError, ArtifactError, OSError, ValueError) as exc:
        _fail(exc)


@app.command()
def validate(project_file: Path = typer.Argument(..., exists=True, dir_okay=False)) -> None:
    """Validate a project and inspect its assets."""
    try:
        project = load_project(project_file)
        report = validate_project(project)
    except (ProjectError, AssetError, AudioError, PanoramaError) as exc:
        _fail(exc)
        return
    console.print(f"[bold]{project.name}[/bold] - {project.package} - {project.environment}")
    for variant in project.variants.values():
        details = f"panorama - yaw {variant.yaw:g} deg - {variant.size or project.size}px"
        if variant.ambient:
            details += f" - audio {audio_summary(report.audio[variant.name])}"
        console.print(f"  {variant.name}: {details}")
    for warning in report.warnings:
        console.print(f"[yellow]warning:[/yellow] {warning}")
    console.print("[green]ok[/green]")


@app.command()
def preview(
    project_file: Path = typer.Argument(..., exists=True, dir_okay=False),
    output: Path = typer.Option(Path("preview"), "--output", "-o"),
) -> None:
    """Generate panorama, thumbnail and audio previews."""
    try:
        project = load_project(project_file)
        validate_project(project)
    except (ProjectError, AssetError, AudioError, PanoramaError) as exc:
        _fail(exc)
        return
    output.mkdir(parents=True, exist_ok=True)
    report: dict = {"project": project.package, "variants": {}}
    for variant in project.variants.values():
        entry: dict = {"kind": "panorama"}
        panorama = load_equirectangular(variant.panorama.read_bytes())
        resized = normalize_width(panorama.image, variant.size or project.size)
        (output / f"{variant.name}-view.png").write_bytes(perspective_preview(resized, yaw_deg=variant.yaw, size=768))
        entry.update({"width": resized.width, "height": resized.height, "yaw": variant.yaw})
        if variant.ambient is not None:
            audio = inspect_ogg(variant.ambient)
            entry["audio"] = {
                "codec": audio.codec,
                "sample_rate": audio.sample_rate,
                "channels": audio.channels,
                "duration": audio.duration,
            }
        if variant.thumbnail is not None:
            entry["thumbnail"] = str(variant.thumbnail)
        report["variants"][variant.name] = entry
    (output / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    console.print(f"previews: [bold]{output}[/bold]")


@app.command()
def inspect(target: Path = typer.Argument(..., exists=True)) -> None:
    """Inspect a .gxrhome bundle or unpacked artifact."""
    try:
        artifact = read_artifact(target)
    except (ArtifactError, OSError, ValueError) as exc:
        _fail(exc)
        return
    manifest = artifact.manifest
    table = Table(show_header=False)
    table.add_row("Name", str(manifest.get("displayName")))
    table.add_row("Package", str(manifest.get("package")))
    table.add_row("Environment", str(manifest.get("environment")))
    table.add_row("Version", f"{manifest.get('versionName')} ({manifest.get('versionCode')})")
    table.add_row("APK", f"{manifest.get('size', 0) / 1024 / 1024:.2f} MB")
    table.add_row("SHA-256", str(manifest.get("sha256")))
    table.add_row("Variants", ", ".join(str(item.get("name")) for item in manifest.get("variants") or []))
    console.print(table)
    console.print(manifest_summary(manifest))


@app.command("bundle")
def bundle_command(
    artifact_dir: Path = typer.Argument(..., exists=True, file_okay=False),
    output: Path = typer.Option(..., "--output", "-o"),
) -> None:
    """Pack an unpacked artifact directory into a .gxrhome ZIP."""
    try:
        target = bundle(artifact_dir, output)
    except (ArtifactError, OSError, ValueError) as exc:
        _fail(exc)
        return
    console.print(f"bundle: [bold]{target}[/bold]")


@app.command()
def unpack(
    bundle_file: Path = typer.Argument(..., exists=True, dir_okay=False),
    output: Path = typer.Option(..., "--output", "-o"),
) -> None:
    """Extract a .gxrhome bundle."""
    try:
        target = extract_artifact(bundle_file, output)
    except (ArtifactError, OSError, ValueError) as exc:
        _fail(exc)
        return
    console.print(f"artifact: [bold]{target}[/bold]")


@app.command()
def keygen(key_dir: Path | None = typer.Option(None, "--key-dir")) -> None:
    """Create or load the local signing key."""
    directory = key_dir or _default_key_dir()
    try:
        key = load_or_generate_key(directory / "home-key.pem", directory / "home-cert.pem")
    except Exception as exc:
        _fail(exc)
        return
    console.print(f"key: [bold]{directory / 'home-key.pem'}[/bold] ({type(key).__name__})")


@app.command()
def ui(
    port: int = typer.Option(8768, "--port"),
    browser: bool = typer.Option(False, "--browser", help="open in the default browser"),
    no_open: bool = typer.Option(False, "--no-open", help="print the UI URL without opening a browser"),
) -> None:
    """Launch the creator UI."""
    from ..server.app import run_ui

    run_ui(port=port, browser=browser or no_open, open_browser=not no_open)


@app.command()
def version() -> None:
    """Print the creator version."""
    from gxr_tools import __version__

    console.print(__version__)


def main(argv: list[str] | None = None) -> None:
    args = sys.argv[1:] if argv is None else argv
    try:
        if args and not any(arg in {"--help", "-h"} for arg in args) and args != ["version"]:
            ensure_layout()
        app(args=args)
    except (ProjectError, AssetError, AudioError, PanoramaError, ArtifactError) as exc:
        _fail(exc)


if __name__ == "__main__":
    main()
