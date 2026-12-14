import pytest


@pytest.fixture(autouse=True)
def _isolate_shared_state(tmp_path, monkeypatch):
    """Keep runtime files out of the repository."""
    monkeypatch.setenv("GXR_RUNTIME_DIR", str(tmp_path / "gxr-runtime"))
