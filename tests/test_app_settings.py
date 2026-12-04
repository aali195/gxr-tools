import json

from gxr_tools.core.app_settings import AppSettings, settings_path


def _read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_settings_path_uses_the_runtime_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("GXR_RUNTIME_DIR", str(tmp_path))
    assert settings_path() == tmp_path / "settings.json"


def test_missing_file_reads_as_empty(tmp_path):
    settings = AppSettings(tmp_path / "settings.json")
    assert settings.read() == {}
    assert settings.get("device", "host") is None
    assert settings.section("device") == {}


def test_set_and_update_round_trip_between_instances(tmp_path):
    path = tmp_path / "settings.json"
    settings = AppSettings(path)
    settings.set("device", "host", "192.168.0.2")
    settings.update("device", {"port": 5555})
    settings.set("ui", "runSort", "oldest")

    assert _read(path) == {
        "device": {"host": "192.168.0.2", "port": 5555},
        "ui": {"runSort": "oldest"},
    }

    reopened = AppSettings(path)
    assert reopened.get("device", "host") == "192.168.0.2"
    assert reopened.get("device", "port") == 5555
    assert reopened.get("ui", "runSort") == "oldest"


def test_update_preserves_other_sections(tmp_path):
    settings = AppSettings(tmp_path / "settings.json")
    settings.set("ui", "runSort", "oldest")
    settings.update("device", {"host": "192.168.0.2", "port": 5555})

    assert settings.get("ui", "runSort") == "oldest"


def test_corrupt_or_non_object_file_is_ignored(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text("{not json", encoding="utf-8")
    assert AppSettings(path).read() == {}

    path.write_text(json.dumps(["not", "an", "object"]), encoding="utf-8")
    assert AppSettings(path).read() == {}
