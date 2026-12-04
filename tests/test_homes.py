import json
import xml.etree.ElementTree as ET

import pytest

from gxr_tools.manager.core.homes import (
    FREEZE_TIMESTAMP_MS,
    HOME_APK_DIR,
    HOME_DATA_DIR,
    HOME_PREFS_DIR,
    SAMPLE_PACKAGE,
    DeployMetadata,
    HomeConflict,
    HomesService,
    HomeUnavailable,
)


def _service(tmp_path):
    return HomesService(serial="fake", reports_dir=str(tmp_path / "reports"), adb_factory=lambda **_: None)


def test_deploy_metadata_from_dict_preserves_known_fields():
    meta = DeployMetadata.from_dict(
        {
            "package": "dev.gxr.homes.demo",
            "environment": "demo",
            "signature": "sig",
            "versionCode": 3,
            "thumbnail": "demo.png",
            "displayName": "Demo",
            "sha256": "a" * 64,
            "apk_path": "/tmp/home.apk",
            "thumbnail_path": "/tmp/demo.png",
            "unknown": "kept",
        }
    )
    assert meta.package == "dev.gxr.homes.demo"
    assert meta.version_code == 3
    assert meta.display_name == "Demo"
    assert meta.extra["unknown"] == "kept"


def test_sample_apk_matches_metadata(tmp_path):
    service = _service(tmp_path)
    meta = service._sample_metadata()
    apk = service._verify_sample(meta)
    assert apk.name == "blackvoid.apk"
    assert meta["package"] == SAMPLE_PACKAGE
    assert meta["versionCode"] == 1
    assert meta["signature"]


def test_pick_state_merge_preserves_store_entries(tmp_path):
    service = _service(tmp_path)
    captured = {}

    def capture(remote, text, *, mode, reference):
        captured["remote"] = remote
        captured["text"] = text
        captured["mode"] = mode

    service._write_text_file = capture  # type: ignore[method-assign]
    root = ET.fromstring(
        '<map><string name="server_data">'
        '[{"packageName":"com.samsung.android.app.xr.home.wallpaper_01",'
        '"productName":"Desert sands","thumbnail":"store.png","versionCode":7}]'
        '</string><long name="last_update_time" value="123" /></map>'
    )
    service._write_pick_state(
        root,
        [
            {
                "packageName": "com.samsung.android.app.xr.home.wallpaper_01",
                "productName": "Desert sands",
                "thumbnail": "store.png",
                "versionCode": 7,
            },
            {
                "packageName": SAMPLE_PACKAGE,
                "productName": "blackvoid",
                "thumbnail": "blackvoid.png",
                "versionCode": 1,
            },
        ],
        FREEZE_TIMESTAMP_MS,
    )
    parsed = ET.fromstring(captured["text"])
    data = json.loads(parsed.find("./string[@name='server_data']").text)
    assert [item["packageName"] for item in data] == [
        "com.samsung.android.app.xr.home.wallpaper_01",
        SAMPLE_PACKAGE,
    ]
    assert parsed.find("./long[@name='last_update_time']").get("value") == str(FREEZE_TIMESTAMP_MS)


def test_environment_rows_marks_sample_and_store(tmp_path):
    service = _service(tmp_path)
    service._installed_env_packages = lambda: []  # type: ignore[method-assign]
    pick = {
        "entries": [
            {
                "packageName": SAMPLE_PACKAGE,
                "productName": "blackvoid",
                "thumbnail": "blackvoid.png",
                "versionCode": 1,
            },
            {
                "packageName": "com.samsung.android.app.xr.home.wallpaper_01",
                "productName": "Desert sands",
                "thumbnail": "store.png",
                "versionCode": 7,
            },
        ]
    }
    rows = service._environment_rows(
        {"installed": False, "apk_path": ""},
        {"packageName": SAMPLE_PACKAGE, "envName": "blackvoid"},
        pick,
    )
    by_package = {row["package"]: row for row in rows}
    assert by_package[SAMPLE_PACKAGE]["source"] == "custom"
    assert by_package[SAMPLE_PACKAGE]["display_name"] == "Black Void"
    assert by_package[SAMPLE_PACKAGE]["applied"] is True
    assert by_package[SAMPLE_PACKAGE]["removable"] is True
    assert by_package["com.samsung.android.app.xr.home.wallpaper_01"]["source"] == "store"


def _deploy_service(tmp_path, *, fail_signature=False):
    service = _service(tmp_path)
    state = {"written": [], "restored": [], "started": 0, "stopped": 0, "root_calls": []}
    root = ET.fromstring(
        '<map><string name="server_data">'
        '[{"packageName":"com.samsung.android.app.xr.home.wallpaper_01",'
        '"productName":"Desert sands","thumbnail":"store.png","versionCode":7}]'
        '</string><long name="last_update_time" value="123" /></map>'
    )

    service._require_root = lambda: {"active": True}  # type: ignore[method-assign]
    service._home_info = lambda: {  # type: ignore[method-assign]
        "installed": True,
        "apk_path": "/system/priv-app/VSTHome/VSTHome.apk",
        "version_name": "1.0.02.4",
        "version_code": 100204000,
    }
    service._package_installed = lambda package: False  # type: ignore[method-assign]
    service._backup_prefs = lambda label: {"dir": str(tmp_path / "backup"), "files": {}}  # type: ignore[method-assign]
    service._restore_prefs = lambda backup: state["restored"].append(backup)  # type: ignore[method-assign]
    service._stop_home = lambda: state.__setitem__("stopped", state["stopped"] + 1)  # type: ignore[method-assign]
    service._start_home = lambda: state.__setitem__("started", state["started"] + 1)  # type: ignore[method-assign]
    service._read_environment = lambda **_: {}  # type: ignore[method-assign]
    service._ensure_apk_dir = lambda: None  # type: ignore[method-assign]
    service._backup_remote_paths = lambda backup_dir, items: []  # type: ignore[method-assign]
    service._restore_remote_paths = lambda saved: state.__setitem__("restored_files", saved)  # type: ignore[method-assign]

    def install(local, remote, *, mode, reference):
        state["written"].append((str(local), remote, mode))

    service._install_file = install  # type: ignore[method-assign]

    def write_sig(package, signature):
        if fail_signature:
            raise HomeUnavailable("signature write failed")
        state["written"].append(("signature", package, signature))

    service._write_signature_pref = write_sig  # type: ignore[method-assign]
    service._read_pick_state = lambda **_: {  # type: ignore[method-assign]
        "entries": [
            {
                "packageName": "com.samsung.android.app.xr.home.wallpaper_01",
                "productName": "Desert sands",
                "thumbnail": "store.png",
                "versionCode": 7,
            }
        ],
        "last_update_time": 123,
        "root": root,
    }
    service._write_pick_state = lambda root_node, entries, last_update: state.__setitem__(
        "pick", (entries, last_update)
    )  # type: ignore[method-assign]
    service._open_picker = lambda: {"ok": True}  # type: ignore[method-assign]

    def fake_root(script, timeout=30.0):
        state["root_calls"].append(script)
        return "yes"

    service._root = fake_root  # type: ignore[method-assign]
    return service, state


def test_deploy_sample_merges_metadata_and_freezes(tmp_path):
    service, state = _deploy_service(tmp_path)
    result = service.deploy_sample(confirm=True, freeze=True, open_picker=False)
    assert result["ok"] is True
    assert result["package"] == SAMPLE_PACKAGE
    entries, last_update = state["pick"]
    assert any(item["packageName"] == SAMPLE_PACKAGE for item in entries)
    assert any(item["packageName"].endswith("wallpaper_01") for item in entries)
    assert last_update == FREEZE_TIMESTAMP_MS
    assert state["stopped"] == 1
    assert state["started"] == 1
    assert any(remote.endswith(f"/{SAMPLE_PACKAGE}.apk") for _, remote, _ in state["written"])


def test_deploy_sample_rolls_back_on_failure(tmp_path):
    service, state = _deploy_service(tmp_path, fail_signature=True)
    with pytest.raises(HomeUnavailable):
        service.deploy_sample(confirm=True, freeze=True, open_picker=False)
    assert state["restored"]
    assert any("rm -f" in call and SAMPLE_PACKAGE in call for call in state["root_calls"])
    assert state["started"] >= 1


def test_remove_current_sample_is_blocked(tmp_path):
    service = _service(tmp_path)
    service._require_root = lambda: {"active": True}  # type: ignore[method-assign]
    service._read_environment = lambda **_: {"packageName": SAMPLE_PACKAGE, "envName": "blackvoid"}  # type: ignore[method-assign]
    with pytest.raises(HomeConflict):
        service.remove_sample(confirm=True)


def test_freeze_updates_timestamp(tmp_path):
    service = _service(tmp_path)
    state = {}
    root = ET.fromstring('<map><string name="server_data">[]</string><long name="last_update_time" value="1" /></map>')
    service._require_root = lambda: {"active": True}  # type: ignore[method-assign]
    service._backup_prefs = lambda label: {"dir": str(tmp_path / "backup"), "files": {}}  # type: ignore[method-assign]
    service._restore_prefs = lambda backup: None  # type: ignore[method-assign]
    service._stop_home = lambda: None  # type: ignore[method-assign]
    service._start_home = lambda: None  # type: ignore[method-assign]
    service._read_pick_state = lambda **_: {"entries": [], "last_update_time": 1, "root": root}  # type: ignore[method-assign]
    service._write_pick_state = lambda root_node, entries, last_update: state.update(
        entries=entries, last_update=last_update
    )  # type: ignore[method-assign]
    service.set_freeze(enabled=True, confirm=True)
    assert state["last_update"] == FREEZE_TIMESTAMP_MS


def test_strict_pref_reads_raise_instead_of_returning_empty(tmp_path):
    service = _service(tmp_path)
    service._remote_file_exists = lambda path, *, strict=False: True  # type: ignore[method-assign]
    service._read_text = lambda path: "<map><broken"  # type: ignore[method-assign]
    # Snapshot/scan reads stay tolerant ...
    assert service._read_pick_state()["entries"] == []
    assert service._read_environment() == {}
    # ... but mutations must not overwrite prefs they could not read.
    with pytest.raises(HomeUnavailable):
        service._read_pick_state(strict=True)
    with pytest.raises(HomeUnavailable):
        service._read_environment(strict=True)

    service._read_text = lambda path: '<map><string name="server_data">not json</string></map>'
    assert service._read_pick_state()["entries"] == []
    with pytest.raises(HomeUnavailable):
        service._read_pick_state(strict=True)


def test_failed_freeze_keeps_tracking_for_rollback(tmp_path, monkeypatch):
    service = _service(tmp_path)
    monkeypatch.setattr("gxr_tools.manager.core.homes.time.sleep", lambda _seconds: None)
    service._root = lambda *args, **kwargs: ""  # type: ignore[method-assign]
    service._process_state = lambda pid: "R"  # type: ignore[method-assign]
    with pytest.raises(HomeConflict):
        service._freeze_pids([4321])
    assert service._home_frozen_pids == [4321]


def test_failed_freeze_stop_still_restarts_home(tmp_path):
    service = _service(tmp_path)
    calls = []
    service._require_root = lambda: {"active": True}  # type: ignore[method-assign]
    service._backup_prefs = lambda label: {"dir": str(tmp_path / "backup"), "files": {}}  # type: ignore[method-assign]
    service._restore_prefs = lambda backup: None  # type: ignore[method-assign]
    service._start_home = lambda: calls.append("start")  # type: ignore[method-assign]

    def fail_stop():
        service._home_frozen_pids = [4321]
        raise HomeConflict("freeze failed")

    service._stop_home = fail_stop  # type: ignore[method-assign]
    with pytest.raises(HomeConflict):
        service.set_freeze(enabled=True, confirm=True)
    assert calls == ["start"]
    assert service._home_frozen_pids == [4321]


def test_exec_bytes_rejects_failed_adb_reads(tmp_path):
    class FakeProc:
        returncode = 1

        def communicate(self, timeout=None):
            return b"", b""

        def kill(self):
            pass

    class FakeAdb:
        def exec_out(self, args):
            return FakeProc()

    service = _service(tmp_path)
    service._adb = lambda: FakeAdb()  # type: ignore[method-assign]
    with pytest.raises(HomeUnavailable):
        service._exec_bytes(["cat", "/data/test"], root=True)


def test_plan_deploy_lists_commands(tmp_path):
    service = _service(tmp_path)
    plan = service.plan("deploy", freeze=True)
    labels = [step["label"] for step in plan["steps"]]
    commands = "\n".join(command for step in plan["steps"] for command in step["commands"])
    assert plan["action"] == "deploy"
    assert any("am force-stop" in command for command in commands.splitlines())
    assert f"{HOME_APK_DIR}/{SAMPLE_PACKAGE}.apk" in commands
    assert f"{HOME_PREFS_DIR}/mds_pick_data.xml" in commands
    assert str(FREEZE_TIMESTAMP_MS) in "\n".join(labels)
    assert any("Open the environment picker" in label for label in labels)
    assert plan["notes"]


def test_plan_remove_and_freeze_list_commands(tmp_path):
    service = _service(tmp_path)
    remove = service.plan("remove")
    remove_text = "\n".join(command for step in remove["steps"] for command in step["commands"])
    assert f"rm -f {HOME_APK_DIR}/{SAMPLE_PACKAGE}.apk" in remove_text
    assert f"{HOME_PREFS_DIR}/{SAMPLE_PACKAGE}.xml" in remove_text
    assert "restore-0-apk" in remove_text

    freeze = service.plan("freeze", freeze=False)
    freeze_labels = "\n".join(step["label"] for step in freeze["steps"])
    assert "last_update_time=0" in freeze_labels
    assert service.plan("freeze", freeze=True)["steps"][2]["label"].startswith("Set last_update_time=")

    with pytest.raises(HomeConflict):
        service.plan("erase")


def test_thumbnail_rejects_invalid_package_and_name(tmp_path):
    service = _service(tmp_path)
    with pytest.raises(HomeConflict):
        service.thumbnail(
            source="custom",
            package="dev.gxr.homes.../etc",
            environment="home",
            thumbnail="thumb.png",
        )
    with pytest.raises(HomeConflict):
        service.thumbnail(
            source="custom",
            package="dev.gxr.homes.demo",
            environment="home",
            thumbnail="../thumb.png",
        )


def test_retention_prunes_thumbnails_backups_and_log(tmp_path, monkeypatch):
    from gxr_tools.manager.core import homes as homes_module

    service = _service(tmp_path)
    service.thumb_cache_dir = tmp_path / "thumbs"
    service.thumb_cache_dir.mkdir()
    for index in range(5):
        (service.thumb_cache_dir / f"{index}.png").write_bytes(b"x" * 16)
    monkeypatch.setattr(homes_module, "THUMB_CACHE_MAX_FILES", 2)
    service._prune_thumbnail_cache()
    assert len(list(service.thumb_cache_dir.glob("*.png"))) == 2

    service.backup_dir = tmp_path / "backups"
    service.backup_dir.mkdir()
    for index in range(5):
        (service.backup_dir / f"backup-{index}").mkdir()
    monkeypatch.setattr(homes_module, "BACKUP_KEEP", 2)
    service._prune_backups()
    assert len(list(service.backup_dir.iterdir())) == 2

    monkeypatch.setattr(homes_module, "ACTION_LOG_MAX_BYTES", 200)
    monkeypatch.setattr(homes_module, "ACTION_LOG_KEEP_LINES", 2)
    for index in range(10):
        homes_module._append_action_log(str(tmp_path), "home-actions.jsonl", {"index": index})
    lines = (tmp_path / "home-actions.jsonl").read_text(encoding="utf-8").splitlines()
    assert 1 <= len(lines) <= 3


def test_deploy_blocks_updating_the_applied_environment(tmp_path):
    service, _state = _deploy_service(tmp_path)
    service._read_environment = lambda **_: {"packageName": SAMPLE_PACKAGE}  # type: ignore[method-assign]
    with pytest.raises(HomeConflict):
        service.deploy_sample(confirm=True, freeze=True, open_picker=False)


def test_remove_blocks_the_applied_environment(tmp_path):
    service = _service(tmp_path)
    service._require_root = lambda: {"active": True}  # type: ignore[method-assign]
    service._read_environment = lambda **_: {"packageName": "dev.gxr.homes.demo"}  # type: ignore[method-assign]
    with pytest.raises(HomeConflict, match="switch to another environment"):
        service.remove_environment(package="dev.gxr.homes.demo", confirm=True)


def test_remove_environment_uses_generic_paths(tmp_path):
    service = _service(tmp_path)
    root = ET.fromstring(
        '<map><string name="server_data">'
        '[{"packageName":"dev.gxr.homes.demo","productName":"demo","thumbnail":"demo.png"},'
        '{"packageName":"com.samsung.android.app.xr.home.wallpaper_01","productName":"Desert sands",'
        '"thumbnail":"store.png"}]'
        '</string><long name="last_update_time" value="4102444800000" /></map>'
    )
    state = {"entries": None, "removed": [], "files": []}
    service._require_root = lambda: {"active": True}  # type: ignore[method-assign]
    service._read_environment = lambda **_: {"packageName": "com.other.home"}  # type: ignore[method-assign]
    service._backup_prefs = lambda label: {"dir": str(tmp_path / "backup"), "files": {}}  # type: ignore[method-assign]
    service._restore_prefs = lambda backup: None  # type: ignore[method-assign]
    service._stop_home = lambda: None  # type: ignore[method-assign]
    service._start_home = lambda: None  # type: ignore[method-assign]
    service._read_pick_state = lambda **_: {
        "entries": [
            {"packageName": "dev.gxr.homes.demo", "productName": "demo", "thumbnail": "demo.png"},
            {
                "packageName": "com.samsung.android.app.xr.home.wallpaper_01",
                "productName": "Desert sands",
                "thumbnail": "store.png",
            },
        ],
        "last_update_time": FREEZE_TIMESTAMP_MS,
        "root": root,
    }
    service._backup_remote_paths = lambda backup_dir, items: state["files"].extend(items) or []  # type: ignore[method-assign]
    service._restore_remote_paths = lambda saved: None  # type: ignore[method-assign]
    service._write_pick_state = lambda root_node, entries, last_update: state.update(entries=entries)  # type: ignore[method-assign]
    service._root = lambda script, timeout=30, check=True: state["removed"].append(script) or ""  # type: ignore[method-assign]

    result = service.remove_environment(package="dev.gxr.homes.demo", confirm=True)
    assert result["ok"] is True
    assert [item.get("packageName") for item in state["entries"]] == ["com.samsung.android.app.xr.home.wallpaper_01"]
    assert any("dev.gxr.homes.demo.apk" in item[0] for item in state["files"])
    assert any("dev.gxr.homes.demo.xml" in item[0] for item in state["files"])
    assert any("demo.png" in item[0] for item in state["files"])
    assert any("rm -f" in script and "dev.gxr.homes.demo.apk" in script for script in state["removed"])


def test_thumbnail_disk_cache_and_clear(tmp_path):
    service = _service(tmp_path)
    service.thumb_cache_dir = tmp_path / "thumbs"
    reads = {"count": 0}

    service._home_info = lambda: {"installed": True, "apk_path": "/system/priv-app/VSTHome/VSTHome.apk"}  # type: ignore[method-assign]

    def read_asset(apk_path, asset, *, root=False, timeout=30.0):
        reads["count"] += 1
        return b"\x89PNG\r\n\x1a\n" + b"x" * 32

    service._read_apk_asset_bytes = read_asset  # type: ignore[method-assign]
    first = service.thumbnail(source="builtin", environment="sna", thumbnail="sna.png", cache_version="v1")
    assert first.startswith(b"\x89PNG")
    assert reads["count"] == 1
    service._thumbnail_cache.clear()
    second = service.thumbnail(source="builtin", environment="sna", thumbnail="sna.png", cache_version="v1")
    assert second == first
    assert reads["count"] == 1
    service.thumbnail(source="builtin", environment="sna", thumbnail="sna.png", cache_version="v2")
    assert reads["count"] == 2
    info = service.thumbnail_cache_info()
    assert info["files"] == 2
    cleared = service.clear_thumbnail_cache()
    assert cleared["removed"] == 2
    assert service.thumbnail_cache_info()["files"] == 0


def test_snapshot_cache_reuses_and_can_be_invalidated(tmp_path, monkeypatch):
    import gxr_tools.manager.core.homes as homes_mod

    service = _service(tmp_path)
    calls = {"count": 0}

    def home_info():
        calls["count"] += 1
        return {"installed": False, "apk_path": "", "version_name": "", "version_code": None}

    service._home_info = home_info  # type: ignore[method-assign]
    monkeypatch.setattr(homes_mod, "root_info", lambda adb, active: {"active": False})

    service.snapshot()
    service.snapshot()
    assert calls["count"] == 1
    service._invalidate_snapshot()
    service.snapshot()
    assert calls["count"] == 2


def test_snapshot_is_read_only_during_recording(tmp_path, monkeypatch):
    import gxr_tools.manager.core.homes as homes_mod

    service = _service(tmp_path)
    service.busy_check = lambda: True
    service._home_info = lambda: {"installed": False, "apk_path": "", "version_name": "", "version_code": None}  # type: ignore[method-assign]
    monkeypatch.setattr(homes_mod, "root_info", lambda adb, active: {"active": False})
    data = service.snapshot()
    assert data["home"]["installed"] is False
    assert data["environments"] == []


def test_mutations_are_blocked_while_recording(tmp_path):
    service = _service(tmp_path)
    service.busy_check = lambda: True
    with pytest.raises(HomeConflict):
        service.deploy_sample(confirm=True)
    with pytest.raises(HomeConflict):
        service.remove_sample(confirm=True)
    with pytest.raises(HomeConflict):
        service.set_freeze(enabled=True, confirm=True)


def test_root_command_errors_raise(tmp_path):
    class BadAdb:
        def shell(self, script, timeout=25.0):
            return "Permission denied"

    service = _service(tmp_path)
    service._adb = lambda: BadAdb()  # type: ignore[method-assign]
    with pytest.raises(HomeUnavailable):
        service._root("true")
    assert service._root("true", check=False) == "Permission denied"


def test_root_uses_exit_status_not_output_words(tmp_path):
    class GoodAdb:
        def shell(self, script, timeout=25.0):
            marker = "__GXR_HOME_EXIT_" + script.split("__GXR_HOME_EXIT_", 1)[1].split("%s", 1)[0]
            return f"an error-looking but successful report\n{marker}0\n"

    class BadAdb:
        def shell(self, script, timeout=25.0):
            marker = "__GXR_HOME_EXIT_" + script.split("__GXR_HOME_EXIT_", 1)[1].split("%s", 1)[0]
            return f"command failed\n{marker}1\n"

    service = _service(tmp_path)
    service._adb = lambda: GoodAdb()  # type: ignore[method-assign]
    assert service._root("true") == "an error-looking but successful report"

    service._adb = lambda: BadAdb()  # type: ignore[method-assign]
    with pytest.raises(HomeUnavailable):
        service._root("true")


def test_deploy_restores_existing_custom_files_on_failure(tmp_path):
    service, state = _deploy_service(tmp_path, fail_signature=True)
    existing = {
        "remote": f"{HOME_APK_DIR}/{SAMPLE_PACKAGE}.apk",
        "local": str(tmp_path / "old.apk"),
        "mode": "600",
        "reference": HOME_DATA_DIR,
    }
    calls = []
    service._backup_remote_paths = lambda backup_dir, items: [existing]  # type: ignore[method-assign]
    service._restore_remote_paths = lambda saved: calls.append(saved)  # type: ignore[method-assign]

    with pytest.raises(HomeUnavailable):
        service.deploy_sample(confirm=True, freeze=True, open_picker=False)
    assert calls and calls[0] == [existing]


def test_remove_fails_before_deleting_when_pick_state_is_unreadable(tmp_path):
    service = _service(tmp_path)
    calls = []
    service._require_root = lambda: {"active": True}  # type: ignore[method-assign]
    service._read_environment = lambda **_: {"packageName": "com.other.home"}  # type: ignore[method-assign]
    service._backup_prefs = lambda label: {"dir": str(tmp_path / "backup"), "files": {}}  # type: ignore[method-assign]
    service._stop_home = lambda: None  # type: ignore[method-assign]
    service._start_home = lambda: None  # type: ignore[method-assign]
    service._read_pick_state = lambda **_: {"entries": [], "last_update_time": 0, "root": None}  # type: ignore[method-assign]
    service._root = lambda script, timeout=30, check=True: calls.append(script) or ""  # type: ignore[method-assign]

    with pytest.raises(HomeUnavailable):
        service.remove_environment(package="dev.gxr.homes.demo", confirm=True)
    assert not any("rm -f" in call for call in calls)
