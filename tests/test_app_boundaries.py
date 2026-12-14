from fastapi.testclient import TestClient

from gxr_tools.core.app_settings import AppSettings
from gxr_tools.manager.server.app import create_manager_app
from gxr_tools.manager.server.settings import SettingsService
from gxr_tools.profiler.server.app import create_app


def test_profiler_and_manager_route_surfaces_are_separate(tmp_path):
    profiler = TestClient(create_app(str(tmp_path / "runs"), serial="fake"))
    manager = TestClient(create_manager_app(serial="fake"))

    assert profiler.get("/api/runs").status_code == 200
    assert profiler.get("/api/apps").status_code == 404
    assert profiler.get("/api/settings").status_code == 404
    assert profiler.get("/api/debug/status").status_code == 404
    assert profiler.get("/api/apps/install/state").status_code == 404

    assert manager.get("/api/runs").status_code == 404
    assert manager.get("/api/record/status").status_code == 404
    assert manager.get("/api/spec").status_code == 404
    assert manager.get("/api/apps").status_code != 404
    assert manager.get("/api/recording").status_code == 404


def test_manager_keeps_settings_and_app_settings_separate():
    app = create_manager_app(serial="fake")
    assert isinstance(app.state.settings, SettingsService)
    assert isinstance(app.state.app_settings, AppSettings)
