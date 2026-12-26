"""Android in-app update flow (0.5.10): manifest fields, bridge, UI."""
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent


def read(p):
    return (ROOT / p).read_text(encoding="utf-8")


def test_update_manifest_has_android_fields():
    m = json.loads(read("update.json"))
    assert "android_url" in m and "android_sha256" in m
    if m["android_url"]:
        assert m["android_url"].endswith(".apk")
        assert len(m["android_sha256"]) == 64


def test_bridge_downloads_verifies_and_installs():
    src = read("packaging/android-standalone/src/com/cyberfranky/"
               "itachi/standalone/AndroidBridge.java")
    assert "downloadAndInstallUpdate" in src
    assert "DownloadManager" in src
    assert "canRequestPackageInstalls" in src
    assert "ACTION_MANAGE_UNKNOWN_APP_SOURCES" in src
    assert "sha256Of" in src
    assert "application/vnd.android.package-archive" in src


def test_manifest_requests_install_permission():
    src = read("packaging/android-standalone/AndroidManifest.xml")
    assert "REQUEST_INSTALL_PACKAGES" in src
    assert 'android:versionCode="510"' in src
    assert 'android:versionName="0.5.10"' in src


def test_local_core_install_uses_bridge_not_501():
    src = read("packaging/android-standalone/local-core.js")
    assert "bridge.downloadAndInstallUpdate" in src
    assert "im.android_url" in src
    assert "In-app package install is a PC feature" not in src
    assert 'var VERSION = "0.5.10"' in src


def test_ui_shows_android_download_status():
    src = read("static/app.js")
    assert "res.android" in src
    assert "install screen will open" in src
