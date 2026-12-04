from pathlib import Path

from gxr_tools.home_creator.paths import ensure_layout, exports_dir, keys_dir, projects_dir


def test_creator_layout_is_under_homes(tmp_path, monkeypatch):
    monkeypatch.setenv("GXR_RUNTIME_DIR", str(tmp_path))
    ensure_layout()
    assert keys_dir() == tmp_path / "homes" / "keys"
    assert projects_dir() == tmp_path / "homes" / "projects"
    assert exports_dir() == tmp_path / "homes" / "exports"
    assert keys_dir().is_dir()
    assert projects_dir().is_dir()
    assert exports_dir().is_dir()


def test_legacy_creator_folders_migrate(tmp_path, monkeypatch):
    monkeypatch.setenv("GXR_RUNTIME_DIR", str(tmp_path))
    legacy_key = tmp_path / "keys" / "home-key.pem"
    legacy_key.parent.mkdir()
    legacy_key.write_text("key", encoding="utf-8")
    legacy_project = tmp_path / "projects" / "demo" / "project.json"
    legacy_project.parent.mkdir(parents=True)
    legacy_project.write_text("{}", encoding="utf-8")

    ensure_layout()
    assert (keys_dir() / "home-key.pem").read_text(encoding="utf-8") == "key"
    assert (projects_dir() / "demo" / "project.json").is_file()
    assert not (tmp_path / "keys").exists()
    assert not (tmp_path / "projects").exists()
    assert Path(projects_dir()).is_dir()
