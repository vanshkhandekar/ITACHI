"""0.5.1 in-tool updater: mock update server end-to-end."""
import asyncio
import hashlib
import io
import json
import os
import tarfile
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

_tmp = tempfile.mkdtemp(prefix="venom-test051upd-")
os.environ.setdefault("VENOM_DATA_DIR", _tmp)
os.environ.setdefault("VENOM_DB_PATH", str(Path(_tmp) / "test.db"))

from app import updater  # noqa: E402


def _make_package(tmp: Path, version="9.9.9") -> tuple[bytes, str]:
    root = tmp / f"ITACHI-{version}-Linux-App"
    (root / "app").mkdir(parents=True)
    (root / "app" / "__init__.py").write_text(
        f'__version__ = "{version}"\n')
    (root / "static").mkdir()
    (root / "static" / "index.html").write_text("<h1>new</h1>")
    (root / "data").mkdir()
    (root / "data" / "evil.txt").write_text("must not overwrite")
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        tar.add(root, arcname=root.name)
    data = buf.getvalue()
    return data, hashlib.sha256(data).hexdigest()


def _serve(manifest: dict, package: bytes):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/update.json":
                body = json.dumps(manifest).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
            elif self.path == "/pkg.tar.gz":
                body = package
                self.send_response(200)
            else:
                self.send_response(404); body = b""
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_port}"


def test_update_end_to_end_preserves_data(tmp_path):
    package, sha = _make_package(tmp_path)
    manifest = {"version": "9.9.9", "notes": "test",
                "package_url": "", "sha256": sha}
    server, base = _serve(manifest, package)
    manifest["package_url"] = base + "/pkg.tar.gz"  # handler reads live dict
    try:
        app_root = tmp_path / "installed"
        (app_root / "app").mkdir(parents=True)
        (app_root / "app" / "__init__.py").write_text(
            '__version__ = "0.5.1"\n')
        (app_root / "data").mkdir()
        (app_root / "data" / "keep.txt").write_text("my keys and data")
        info = asyncio.run(updater.check_for_updates(base + "/update.json"))
        assert info["update_available"] is True
        result = asyncio.run(updater.download_and_install(
            base + "/update.json", app_root=app_root))
        assert result["installed"] is True
        assert result["restart_required"] is True
        assert "9.9.9" in (app_root / "app" / "__init__.py").read_text()
        # data preserved, package data/ ignored
        assert (app_root / "data" / "keep.txt").read_text() == \
            "my keys and data"
        assert not (app_root / "data" / "evil.txt").exists()
        assert Path(result["backup_path"]).is_dir()
        # rollback restores previous version
        updater.rollback(result["backup_path"], app_root=app_root)
        assert "0.5.1" in (app_root / "app" / "__init__.py").read_text()
    finally:
        server.shutdown()


def test_sha_mismatch_refused(tmp_path):
    package, _ = _make_package(tmp_path)
    manifest = {"version": "9.9.9", "package_url": "", "sha256": "0" * 64}
    server, base = _serve(manifest, package)
    manifest["package_url"] = base + "/pkg.tar.gz"
    try:
        import pytest
        with pytest.raises(ValueError):
            asyncio.run(updater.download_and_install(
                base + "/update.json", app_root=tmp_path / "x"))
    finally:
        server.shutdown()


def test_https_required():
    import pytest
    with pytest.raises(ValueError):
        asyncio.run(updater.check_for_updates(
            "http://example.com/update.json"))


def _serve_redirects(manifest, package):
    """GitHub-style: manifest 302 -> /real.json, package 302 -> 307 -> file."""
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/update.json":
                self.send_response(302)
                self.send_header("Location", "/real.json")
                body = b""
            elif self.path == "/real.json":
                body = json.dumps(manifest).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
            elif self.path == "/pkg.tar.gz":
                self.send_response(302)
                self.send_header("Location", "/assets/pkg.tar.gz?sig=abc")
                body = b""
            elif self.path.startswith("/assets/pkg.tar.gz"):
                self.send_response(307)
                self.send_header("Location", "/final/pkg.tar.gz")
                body = b""
            elif self.path == "/final/pkg.tar.gz":
                body = package
                self.send_response(200)
            elif self.path == "/loop.json":
                self.send_response(302)
                self.send_header("Location", "/loop.json")
                body = b""
            else:
                self.send_response(404); body = b""
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_port}"


def test_redirect_chain_302_installs(tmp_path):
    """0.5.10: GitHub 302 to release-assets must be followed (photo bug)."""
    package, sha = _make_package(tmp_path)
    manifest = {"version": "9.9.9", "package_url": "", "sha256": sha}
    server, base = _serve_redirects(manifest, package)
    manifest["package_url"] = base + "/pkg.tar.gz"
    try:
        app_root = tmp_path / "installed"
        (app_root / "app").mkdir(parents=True)
        (app_root / "app" / "__init__.py").write_text('__version__="0.5.9"\n')
        result = asyncio.run(updater.download_and_install(
            base + "/update.json", app_root=app_root))
        assert result["installed"] is True
        assert "9.9.9" in (app_root / "app" / "__init__.py").read_text()
    finally:
        server.shutdown()


def test_redirect_loop_refused(tmp_path):
    import pytest
    server, base = _serve_redirects({}, b"")
    try:
        with pytest.raises(ValueError, match="Too many redirects"):
            asyncio.run(updater.check_for_updates(base + "/loop.json"))
    finally:
        server.shutdown()


def test_redirect_downgrade_to_http_refused():
    import pytest

    class Resp:
        status_code = 302
        headers = {"location": "http://evil.example.com/pkg.tar.gz"}

    with pytest.raises(ValueError, match="HTTPS"):
        updater._redirect_target(
            "https://github.com/x/releases/download/v1/pkg.tar.gz", Resp())
    # https hop (GitHub -> release-assets) is allowed
    Resp.headers = {"location":
                    "https://release-assets.githubusercontent.com/a?sig=1"}
    assert updater._redirect_target("https://github.com/x", Resp()) \
        .startswith("https://release-assets.")
