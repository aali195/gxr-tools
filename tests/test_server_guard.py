import sys

import pytest

from gxr_tools.core.server import can_open_browser, is_local_origin


@pytest.mark.parametrize("platform", ["win32", "darwin"])
def test_can_open_browser_on_desktop_platforms(monkeypatch, platform):
    monkeypatch.setattr(sys, "platform", platform)
    assert can_open_browser() is True


def test_can_open_browser_requires_display_on_linux(monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.delenv("DISPLAY", raising=False)
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    assert can_open_browser() is False

    monkeypatch.setenv("DISPLAY", ":0")
    assert can_open_browser() is True


@pytest.mark.parametrize(
    ("origin", "expected"),
    [
        ("http://127.0.0.1:8766", True),
        ("http://localhost:8766", True),
        ("http://LOCALHOST:8766", True),
        ("http://127.0.0.1.evil.com:8766", False),
        ("http://localhost.evil.com", False),
        ("https://127.0.0.1:8766", False),
        ("http://user@127.0.0.1:8766", False),
        ("null", False),
        ("", False),
        ("not a url", False),
    ],
)
def test_local_origin_accepts_only_exact_loopback_hosts(origin, expected):
    assert is_local_origin(origin) is expected
