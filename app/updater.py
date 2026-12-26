"""ITACHI in-tool updater (0.5.1).

Flow: Settings -> About -> Check for updates -> manifest JSON fetched
from a configurable URL -> version compared -> package downloaded ->
SHA256 verified -> current app backed up (rollback) -> new files
installed preserving data/keys/settings (data dir is never touched)
-> restart prompt.

Manifest format (host it anywhere HTTPS, e.g. GitHub Releases):
{
  "version": "0.6.0",
  "notes": "What changed",
  "package_url": "https://.../ITACHI-0.6.0-Linux-App.tar.gz",
  "sha256": "<hex sha256 of the package file>",
  "appimage_url": "https://.../ITACHI-0.6.0-x86_64.AppImage",
  "appimage_sha256": "<hex>"
}
package_url (tar.gz of the app tree) is what self-install uses;
AppImage is offered as a download for double-click installs.

Safety: HTTPS required (http only for localhost test servers),
redirects followed manually (max 5 hops, every hop re-validated
HTTPS/localhost — GitHub release assets 302 to
release-assets.githubusercontent.com),
SHA256 must match or nothing is installed, tar members are jailed
(no absolute paths / .. / symlinks escaping), data/keys/settings
live outside the replaced app files, previous app tree is kept as
a rollback backup, downgrade is refused unless explicitly forced.
"""
import hashlib
import json
import os
import re
import shutil
import tarfile
import tempfile
import time
import urllib.parse
from pathlib import Path

from . import __version__, config
from .http_client import async_client as make_client

DEFAULT_MANIFEST_URL = os.environ.get(
    "ITACHI_UPDATE_MANIFEST_URL",
    "https://raw.githubusercontent.com/vanshkhandekar/ITACHI/main/update.json")
# Directories/files inside the app tree that an update must never touch.
PRESERVE = {"data", ".venv", "workspace_files", "reports", "screenshots"}


def _ver_tuple(v: str):
    parts = re.findall(r"\d+", str(v or ""))
    return tuple(int(p) for p in parts[:4]) or (0,)


def _url_allowed(url: str) -> bool:
    u = urllib.parse.urlparse(url or "")
    if u.scheme == "https":
        return bool(u.hostname)
    if u.scheme == "http" and u.hostname in ("127.0.0.1", "localhost", "::1"):
        return True  # local mock/test server only
    return False


MAX_REDIRECTS = 5
_REDIRECT_CODES = {301, 302, 303, 307, 308}


def _redirect_target(current: str, resp) -> str | None:
    """Validated next URL for a redirect response, else None.

    GitHub release downloads answer 302 to a signed
    release-assets.githubusercontent.com URL; httpx does not follow
    redirects by default, which broke Download & install (0.5.9).
    Every hop is re-validated: HTTPS only (http only localhost), so a
    redirect can never downgrade the update channel to plain http.
    """
    if resp.status_code not in _REDIRECT_CODES:
        return None
    location = resp.headers.get("location") or ""
    if not location:
        raise ValueError("Update server sent a redirect with no location.")
    target = urllib.parse.urljoin(current, location)
    if not _url_allowed(target):
        raise ValueError("Update redirect refused: target must be HTTPS "
                         "(http allowed only for localhost).")
    return target


async def fetch_manifest(url: str = "") -> dict:
    url = (url or DEFAULT_MANIFEST_URL).strip()
    if not _url_allowed(url):
        raise ValueError("Update manifest URL must be HTTPS "
                         "(http allowed only for localhost).")
    async with make_client(timeout=20) as client:
        current = url
        for _ in range(MAX_REDIRECTS + 1):
            resp = await client.get(current)
            target = _redirect_target(current, resp)
            if target is None:
                break
            current = target
        else:
            raise ValueError("Too many redirects fetching update manifest.")
        resp.raise_for_status()
        manifest = resp.json()
    if not isinstance(manifest, dict) or not manifest.get("version"):
        raise ValueError("Update manifest has no version.")
    return manifest


async def check_for_updates(url: str = "") -> dict:
    manifest = await fetch_manifest(url)
    latest = str(manifest["version"])
    return {
        "current_version": __version__,
        "latest_version": latest,
        "update_available": _ver_tuple(latest) > _ver_tuple(__version__),
        "notes": str(manifest.get("notes") or ""),
        "package_url": str(manifest.get("package_url") or ""),
        "sha256": str(manifest.get("sha256") or ""),
        "appimage_url": str(manifest.get("appimage_url") or ""),
        "manifest_url": (url or DEFAULT_MANIFEST_URL),
    }


async def _download(url: str, dest: Path) -> str:
    if not _url_allowed(url):
        raise ValueError("Package URL must be HTTPS "
                         "(http allowed only for localhost).")
    digest = hashlib.sha256()
    async with make_client(timeout=300) as client:
        current = url
        for _ in range(MAX_REDIRECTS + 1):
            async with client.stream("GET", current) as resp:
                target = _redirect_target(current, resp)
                if target is not None:
                    current = target
                    continue
                resp.raise_for_status()
                with open(dest, "wb") as fh:
                    async for chunk in resp.aiter_bytes(262144):
                        fh.write(chunk)
                        digest.update(chunk)
                return digest.hexdigest()
        raise ValueError("Too many redirects downloading update package.")


def _safe_extract(tar_path: Path, dest: Path) -> Path:
    """Extract jailed; returns the app root inside the archive."""
    dest.mkdir(parents=True, exist_ok=True)
    with tarfile.open(tar_path, "r:*") as tar:
        members = tar.getmembers()
        for m in members:
            name = m.name.replace("\\", "/")
            if name.startswith("/") or ".." in Path(name).parts:
                raise ValueError(f"Unsafe path in update package: {m.name}")
            if m.issym() or m.islnk():
                raise ValueError("Links are not allowed in update package.")
        tar.extractall(dest)  # members validated above
    # Package may wrap everything in one top folder.
    entries = [p for p in dest.iterdir() if p.name not in (".", "..")]
    if len(entries) == 1 and entries[0].is_dir() and \
            (entries[0] / "app").is_dir():
        return entries[0]
    if (dest / "app").is_dir():
        return dest
    raise ValueError("Update package has no app/ directory.")


def _backup_current(app_root: Path) -> Path:
    stamp = time.strftime("%Y%m%d-%H%M%S")
    backup = config.DATA_DIR / "update-backups" / f"app-{__version__}-{stamp}"
    backup.mkdir(parents=True, exist_ok=True)
    for entry in app_root.iterdir():
        if entry.name in PRESERVE or entry.name == ".git":
            continue
        target = backup / entry.name
        if entry.is_dir():
            shutil.copytree(entry, target, symlinks=False,
                            ignore=shutil.ignore_patterns("__pycache__"))
        else:
            shutil.copy2(entry, target)
    return backup


def _install_tree(new_root: Path, app_root: Path) -> list:
    installed = []
    for entry in new_root.iterdir():
        if entry.name in PRESERVE or entry.name in (".git", "data"):
            continue
        target = app_root / entry.name
        if entry.is_dir():
            if target.exists():
                shutil.rmtree(target)
            shutil.copytree(entry, target, symlinks=False,
                            ignore=shutil.ignore_patterns("__pycache__"))
        else:
            shutil.copy2(entry, target)
        installed.append(entry.name)
    return installed


async def download_and_install(manifest_url: str = "",
                               force: bool = False,
                               app_root: Path | None = None) -> dict:
    """Check -> download -> verify SHA256 -> backup -> install.

    Data/keys/settings are preserved: the data directory, .venv and
    user files are never replaced. Returns restart_required=True;
    the running process keeps old code until ITACHI is restarted.
    """
    info = await check_for_updates(manifest_url)
    if not info["update_available"] and not force:
        return {**info, "installed": False,
                "message": "ITACHI is already up to date."}
    if _ver_tuple(info["latest_version"]) < _ver_tuple(__version__) \
            and not force:
        raise ValueError("Refusing to downgrade. Use force to override.")
    if not info["package_url"] or not info["sha256"]:
        raise ValueError("Manifest has no package_url/sha256 to install.")
    app_root = Path(app_root or config.ROOT)
    with tempfile.TemporaryDirectory(prefix="itachi-update-") as td:
        pkg = Path(td) / "package.tar.gz"
        got = await _download(info["package_url"], pkg)
        if got.lower() != info["sha256"].strip().lower():
            raise ValueError("SHA256 mismatch — update refused, "
                             "nothing was installed.")
        new_root = _safe_extract(pkg, Path(td) / "extracted")
        backup = _backup_current(app_root)
        try:
            installed = _install_tree(new_root, app_root)
        except Exception:
            _install_tree(backup, app_root)  # rollback
            raise
    return {**info, "installed": True, "restart_required": True,
            "backup_path": str(backup), "installed_entries": installed,
            "message": f"Updated to {info['latest_version']}. "
                       "Restart ITACHI to use the new version. "
                       "Your data, keys and settings were preserved."}


def rollback(backup_path: str, app_root: Path | None = None) -> dict:
    backup = Path(backup_path)
    base = (config.DATA_DIR / "update-backups").resolve()
    if base not in backup.resolve().parents and backup.resolve() != base:
        raise ValueError("Rollback path is outside the update backups.")
    if not backup.is_dir():
        raise ValueError("Rollback backup not found.")
    installed = _install_tree(backup, Path(app_root or config.ROOT))
    return {"rolled_back": True, "restart_required": True,
            "installed_entries": installed,
            "message": "Previous version restored. Restart ITACHI."}
