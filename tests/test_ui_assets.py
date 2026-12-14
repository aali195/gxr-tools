from pathlib import Path

from gxr_tools.manager.server.web_modules import MANAGER_JS_FILES
from gxr_tools.profiler.server.web_modules import PROFILER_JS_FILES

ROOT = Path(__file__).parents[1]
PROFILER_WEB = ROOT / "gxr_tools" / "profiler" / "server" / "web"
MANAGER_WEB = ROOT / "gxr_tools" / "manager" / "server" / "web"
COMMON_WEB = ROOT / "gxr_tools" / "core" / "web_common"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_app_shells_reference_all_js_and_css():
    for web_dir, modules in ((PROFILER_WEB, PROFILER_JS_FILES), (MANAGER_WEB, MANAGER_JS_FILES)):
        html = _read(web_dir / "index.html")
        assert "/common/common.css" in html
        assert "/common/common.js" in html
        assert "/static/styles.css" in html
        for name in modules:
            assert f"/static/{name}" in html


def test_critical_ui_markers_are_present():
    profiler = _read(PROFILER_WEB / "index.html")
    for marker in ('data-tab="live"', 'data-tab="run"', 'data-tab="compare"', 'id="viewtools"'):
        assert marker in profiler
    for marker in ('id="device-banner"', 'id="device-connect-btn"', 'id="device-retry-btn"', 'id="device-dismiss-btn"'):
        assert marker in profiler

    manager = _read(MANAGER_WEB / "index.html")
    assert 'id="device-banner"' in manager
    assert 'id="recording-banner"' not in manager


def test_shared_assets_expose_connection_and_toast_helpers():
    js = _read(COMMON_WEB / "common.js")
    css = _read(COMMON_WEB / "common.css")
    for marker in (
        "showToast",
        "initDeviceConnection",
        "refreshDeviceStatus",
        "/api/device/status",
        "/api/device/connect",
    ):
        assert marker in js
    for marker in (".toast-region", ".toast-error", ".device-banner", ".device-modal-backdrop"):
        assert marker in css
