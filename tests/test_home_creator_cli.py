import json
from pathlib import Path

import pytest
from PIL import Image
from typer.testing import CliRunner

from gxr_tools.home_creator.cli import app as cli_module
from gxr_tools.home_creator.cli.app import app


def _image(path: Path) -> Path:
    Image.new("RGB", (1024, 512), (40, 80, 120)).save(path, format="JPEG", quality=90)
    return path


def test_main_help_does_not_create_layout(monkeypatch, tmp_path):
    monkeypatch.setenv("GXR_RUNTIME_DIR", str(tmp_path))
    with pytest.raises(SystemExit):
        cli_module.main(["--help"])
    assert not (tmp_path / "homes").exists()


def test_cli_pano_build_and_inspect(tmp_path):
    image = _image(tmp_path / "pano.jpg")
    target = tmp_path / "cli.gxrhome"
    runner = CliRunner()
    result = runner.invoke(
        app,
        [
            "pano",
            str(image),
            "--name",
            "CLI Home",
            "--size",
            "4k",
            "--key-dir",
            str(tmp_path / "keys"),
            "-o",
            str(target),
            "--no-previews",
        ],
    )
    assert result.exit_code == 0, result.output
    assert target.is_file()

    inspected = runner.invoke(app, ["inspect", str(target)])
    assert inspected.exit_code == 0, inspected.output
    assert "dev.gxr.homes.clihome" in inspected.output


def test_cli_validate_project(tmp_path):
    image = _image(tmp_path / "pano.jpg")
    project = {
        "schema": 1,
        "package": "dev.gxr.homes.cliproject",
        "environment": "cliproject",
        "name": "CLI Project",
        "variants": {"day": {"panorama": str(image)}},
        "size": 1024,
    }
    path = tmp_path / "project.json"
    path.write_text(json.dumps(project), encoding="utf-8")
    result = CliRunner().invoke(app, ["validate", str(path)])
    assert result.exit_code == 0, result.output
    assert "ok" in result.output
