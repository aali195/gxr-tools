import json
import shutil
from pathlib import Path

import pytest
from PIL import Image

from gxr_tools.home_creator.artifact import bundle
from gxr_tools.home_creator.build import build_project
from gxr_tools.home_creator.project import load_project
from gxr_tools.manager.core.home_library import (
    HomeImportError,
    HomeImportNotFound,
    HomeLibraryService,
)


class FakeHomes:
    def __init__(self):
        self.calls = []
        self.busy_check = None
        self.snapshot_data = {"root": {"active": False}, "server_entries": []}

    def snapshot(self):
        return self.snapshot_data

    def deploy_built(self, **kwargs):
        self.calls.append(("deploy_built", kwargs))
        return {"ok": True, "package": kwargs["meta"]["package"]}


def _bundle(tmp_path: Path) -> Path:
    image = Image.new("RGB", (1024, 512), (40, 90, 120))
    image.save(tmp_path / "pano.jpg", format="JPEG", quality=90)
    project = {
        "schema": 1,
        "package": "dev.gxr.homes.librarytest",
        "environment": "librarytest",
        "name": "Library Test",
        "variants": {"day": {"panorama": str(tmp_path / "pano.jpg")}},
        "size": 1024,
    }
    project_path = tmp_path / "project.json"
    project_path.write_text(json.dumps(project), encoding="utf-8")
    outcome = build_project(
        load_project(project_path),
        tmp_path / "artifact",
        key_dir=tmp_path / "keys",
        generate_previews=False,
    )
    return bundle(outcome.artifact_dir, tmp_path / "home.gxrhome")


def test_import_preview_deploy_and_library(tmp_path):
    source = _bundle(tmp_path)
    homes = FakeHomes()
    library = HomeLibraryService(homes, root=tmp_path / "library-root")
    preview = library.preview(source.read_bytes(), "home.gxrhome")
    assert preview["manifest"]["package"] == "dev.gxr.homes.librarytest"
    assert library.thumbnail(preview["import_id"]).startswith(b"\x89PNG")

    result = library.deploy(preview["import_id"], confirm=True, freeze=True, open_picker=False)
    assert result["ok"] is True
    assert homes.calls[-1][0] == "deploy_built"
    meta = homes.calls[-1][1]["meta"]
    assert meta["package"] == "dev.gxr.homes.librarytest"
    library_dir = tmp_path / "library-root" / "library" / "dev.gxr.homes.librarytest"
    assert (library_dir / "home.apk").is_file()
    assert (library_dir / "thumbnail.png").is_file()
    assert not (tmp_path / "library-root" / "imports" / f"{preview['import_id']}.gxrhome").exists()

    items = library.list_library()
    assert items and items[0]["package"] == "dev.gxr.homes.librarytest"
    assert library.delete_library("dev.gxr.homes.librarytest")["ok"] is True
    assert library.list_library() == []


def test_preview_keeps_only_one_staged_import(tmp_path):
    source = _bundle(tmp_path)
    library = HomeLibraryService(FakeHomes(), root=tmp_path / "library-root")
    first = library.preview(source.read_bytes(), "home.gxrhome")
    second = library.preview(source.read_bytes(), "home.gxrhome")

    staged = list((tmp_path / "library-root" / "imports").glob("*.gxrhome"))
    assert [path.name for path in staged] == [f"{second['import_id']}.gxrhome"]
    with pytest.raises(HomeImportNotFound):
        library.thumbnail(first["import_id"])
    assert library.thumbnail(second["import_id"]).startswith(b"\x89PNG")

    library.cleanup()
    assert not list((tmp_path / "library-root" / "imports").glob("*.gxrhome"))


def test_list_library_skips_malformed_manifests(tmp_path):
    library = HomeLibraryService(FakeHomes(), root=tmp_path / "library-root")
    broken = tmp_path / "library-root" / "library" / "dev.gxr.homes.broken"
    broken.mkdir(parents=True)
    (broken / "home.json").write_text(json.dumps({"variants": {}}), encoding="utf-8")
    assert library.list_library() == []


def test_exports_are_listed_with_status_and_can_be_staged(tmp_path):
    source = _bundle(tmp_path)
    homes = FakeHomes()
    library = HomeLibraryService(homes, root=tmp_path / "library-root")
    exports = tmp_path / "library-root" / "exports"
    exports.mkdir(parents=True)
    export = exports / "librarytest.gxrhome"
    shutil.copy2(source, export)
    package = "dev.gxr.homes.librarytest"

    items = library.list_exports()
    assert [item["name"] for item in items] == ["librarytest.gxrhome"]
    assert items[0]["package"] == package
    assert items[0]["status"] == "unknown"
    assert items[0]["installed"] is False

    homes.snapshot_data = {
        "root": {"active": True},
        "server_entries": [{"packageName": package, "versionCode": 0}],
    }
    items = library.list_exports()
    assert items[0]["status"] == "update"
    assert items[0]["update_available"] is True

    homes.snapshot_data = {
        "root": {"active": True},
        "server_entries": [{"packageName": package, "versionCode": 1}],
    }
    items = library.list_exports()
    assert items[0]["status"] == "installed"
    assert items[0]["update_available"] is False

    assert library.export_thumbnail("librarytest.gxrhome").startswith(b"\x89PNG")
    preview = library.stage_export("librarytest.gxrhome")
    assert preview["import_id"]
    assert library.thumbnail(preview["import_id"]).startswith(b"\x89PNG")
    with pytest.raises(HomeImportError):
        library.stage_export("../escape.gxrhome")
