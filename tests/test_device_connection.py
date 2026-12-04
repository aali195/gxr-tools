import pytest

from gxr_tools.core import device_connection
from gxr_tools.core.adb import AdbError
from gxr_tools.core.app_settings import AppSettings


def _settings(tmp_path):
    return AppSettings(tmp_path / "settings.json")


def test_connect_pairs_before_connecting(monkeypatch, tmp_path):
    calls = []

    def fake_pair(host, port, code):
        calls.append(("pair", host, port, code))
        return {"address": f"{host}:{port}", "output": "Successfully paired"}

    def fake_connect(host, port, *, serial=None):
        calls.append(("connect", host, port, serial))
        return {"address": f"{host}:{port}", "serial": "ready"}

    monkeypatch.setattr(device_connection, "adb_pair", fake_pair)
    monkeypatch.setattr(device_connection, "adb_connect", fake_connect)
    monkeypatch.setattr(
        device_connection,
        "device_status",
        lambda serial=None: {"connected": True, "serial": "ready", "error": ""},
    )

    service = device_connection.DeviceConnectionService(settings=_settings(tmp_path))
    result = service.connect("192.168.0.2", 5555, pair_port=41234, pairing_code="123456")
    assert calls == [
        ("pair", "192.168.0.2", 41234, "123456"),
        ("connect", "192.168.0.2", 5555, None),
    ]
    assert result["serial"] == "ready"


def test_connect_rejects_incomplete_pairing_and_unready_device(monkeypatch, tmp_path):
    service = device_connection.DeviceConnectionService(settings=_settings(tmp_path))
    with pytest.raises(AdbError, match="pairing port"):
        service.connect("192.168.0.2", 5555, pairing_code="123456")
    with pytest.raises(AdbError, match="pairing code"):
        service.connect("192.168.0.2", 5555, pair_port=41234)

    monkeypatch.setattr(
        device_connection,
        "adb_connect",
        lambda host, port, *, serial=None: {"address": "192.168.0.2:5555", "serial": "ready"},
    )
    monkeypatch.setattr(
        device_connection,
        "device_status",
        lambda serial=None: {"connected": False, "serial": "", "error": "device is offline"},
    )
    with pytest.raises(AdbError, match="offline"):
        service.connect("192.168.0.2", 5555)
    assert service.settings.read() == {}


def test_connect_remembers_the_target(monkeypatch, tmp_path):
    monkeypatch.setattr(
        device_connection,
        "adb_connect",
        lambda host, port, *, serial=None: {"address": f"{host}:{port}", "serial": "ready"},
    )
    monkeypatch.setattr(
        device_connection,
        "device_status",
        lambda serial=None: {"connected": True, "serial": "ready", "error": ""},
    )
    settings = _settings(tmp_path)
    service = device_connection.DeviceConnectionService(settings=settings)

    result = service.connect("192.168.0.2", 5555)

    assert settings.get("device", "host") == "192.168.0.2"
    assert settings.get("device", "port") == 5555
    assert result["status"]["last_device"] == {"host": "192.168.0.2", "port": 5555}


def test_status_includes_the_saved_target(monkeypatch, tmp_path):
    settings = _settings(tmp_path)
    settings.update("device", {"host": "192.168.0.2", "port": 5555})
    monkeypatch.setattr(
        device_connection,
        "device_status",
        lambda serial=None: {"connected": True, "serial": "ready", "error": ""},
    )
    service = device_connection.DeviceConnectionService(settings=settings)

    assert service.status()["last_device"] == {"host": "192.168.0.2", "port": 5555}


def test_status_ignores_an_invalid_saved_target(monkeypatch, tmp_path):
    settings = _settings(tmp_path)
    settings.update("device", {"host": "", "port": 5555})
    monkeypatch.setattr(device_connection, "device_status", lambda serial=None: {"connected": False})
    service = device_connection.DeviceConnectionService(settings=settings)

    assert service.status()["last_device"] == {"host": "", "port": None}
