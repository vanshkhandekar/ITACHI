# ITACHI in-tool updates

User flow: Settings → About → **Check for updates** → if a newer
version exists, **Download & install update** → restart ITACHI.
Data, API keys and settings are preserved; the previous version is
kept as a rollback backup. No need to download the file again.

## How it works
1. ITACHI fetches a small manifest JSON from the configured URL
   (Settings → About → Update manifest URL, or env
   `ITACHI_UPDATE_MANIFEST_URL`).
2. Version is compared with the running version.
3. The package (`.tar.gz` app tree) is downloaded and its SHA256
   must match the manifest, otherwise nothing is installed.
4. Current app files are backed up to
   `data/update-backups/app-<version>-<timestamp>/` (rollback).
5. New files replace app files only — `data/`, `.venv`,
   `workspace_files/`, reports and screenshots are never touched,
   so keys/settings/memory survive.
6. Restart ITACHI to run the new version.

Safety: HTTPS only (http allowed only for localhost test servers),
tar path jail (no absolute/`..`/link members), downgrade refused
unless forced, rollback path jailed to update backups.

## Manifest format
```json
{
  "version": "0.6.0",
  "notes": "What changed in this version",
  "package_url": "https://github.com/<owner>/<repo>/releases/download/v0.6.0/ITACHI-0.6.0-Linux-App.tar.gz",
  "sha256": "<sha256 of the tar.gz>",
  "appimage_url": "https://github.com/<owner>/<repo>/releases/download/v0.6.0/ITACHI-0.6.0-x86_64.AppImage",
  "appimage_sha256": "<sha256 of the AppImage>"
}
```
`scripts/build_release.sh <version>` writes `release/update.json`
with the correct hashes — upload the packages + `update.json` to
the release host and point the manifest URL at it.

## Hosting decision (needs owner approval)
Recommended: GitHub Releases on the owner's repo — free, HTTPS,
versioned. Publishing there needs the owner's explicit approval to
push/upload; until then the default manifest URL is a placeholder
and the in-tool checker honestly reports the fetch failure.
