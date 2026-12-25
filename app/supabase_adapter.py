"""Optional Supabase sync for memory. Local SQLite stays the source of truth;
when SUPABASE_URL + SUPABASE_KEY are set (e.g. after merging into JARVIS,
pointing at JARVIS's existing Supabase project), memory rows are upserted to
the `venom_memory` table (see supabase/schema.sql). Nothing connects anywhere
unless the user configures it."""
import httpx

from . import config, db, http_client


def configured() -> bool:
    return bool(config.SUPABASE_URL and config.SUPABASE_KEY)


def status() -> dict:
    return {"configured": configured(),
            "mode": "supabase-sync" if configured() else "local-only (SQLite)",
            "url_set": bool(config.SUPABASE_URL)}


async def sync_memory() -> dict:
    if not configured():
        return {"ok": False, "error": "Supabase not configured — memory is local-only. "
                                      "Set SUPABASE_URL and SUPABASE_KEY to enable sync."}
    rows = db.rows("SELECT * FROM memory")
    headers = {"apikey": config.SUPABASE_KEY,
               "Authorization": f"Bearer {config.SUPABASE_KEY}",
               "Content-Type": "application/json",
               "Prefer": "resolution=merge-duplicates"}
    async with http_client.async_client(timeout=30) as client:
        r = await client.post(
            f"{config.SUPABASE_URL.rstrip('/')}/rest/v1/venom_memory",
            headers=headers, json=rows)
    if r.status_code >= 400:
        return {"ok": False, "error": f"Supabase HTTP {r.status_code}: {r.text[:300]}"}
    db.log("info", "supabase", f"Synced {len(rows)} memory rows")
    return {"ok": True, "synced": len(rows)}
