package com.cyberfranky.itachi.standalone;

import android.content.ContentValues;
import android.content.Context;
import android.database.Cursor;
import android.database.sqlite.SQLiteDatabase;
import android.database.sqlite.SQLiteOpenHelper;

import org.json.JSONArray;
import org.json.JSONObject;

/**
 * On-device SQLite store for ITACHI memory, conversation history and
 * preferences (no server, no local LLM). All CRUD/search methods
 * return JSON strings so the bundled JS core can consume them
 * directly through {@link AndroidBridge}.
 *
 * Timestamps ({@code created_at}, {@code updated_at}, {@code ts})
 * are epoch milliseconds. {@code pinned} is a JSON boolean in
 * results (stored as 0/1). {@code tags} is a plain string column;
 * a JSON array passed to {@link #memoryPut(String)} is stored
 * comma-joined and returned as that string.
 */
public class MemoryDb extends SQLiteOpenHelper {
    private static final String DB_NAME = "itachi_memory.db";
    private static final int DB_VERSION = 1;

    private static final String[] MEMORY_COLUMNS = {
            "id", "kind", "title", "content", "tags", "source",
            "pinned", "created_at", "updated_at"
    };

    public MemoryDb(Context context) {
        super(context.getApplicationContext(), DB_NAME, null, DB_VERSION);
    }

    @Override
    public void onCreate(SQLiteDatabase db) {
        db.execSQL("CREATE TABLE IF NOT EXISTS memory ("
                + "id INTEGER PRIMARY KEY AUTOINCREMENT, "
                + "kind TEXT NOT NULL DEFAULT 'note', "
                + "title TEXT NOT NULL DEFAULT '', "
                + "content TEXT NOT NULL DEFAULT '', "
                + "tags TEXT NOT NULL DEFAULT '', "
                + "source TEXT NOT NULL DEFAULT '', "
                + "pinned INTEGER NOT NULL DEFAULT 0, "
                + "created_at INTEGER NOT NULL DEFAULT 0, "
                + "updated_at INTEGER NOT NULL DEFAULT 0)");
        db.execSQL("CREATE TABLE IF NOT EXISTS conversations ("
                + "id INTEGER PRIMARY KEY AUTOINCREMENT, "
                + "role TEXT NOT NULL DEFAULT '', "
                + "content TEXT NOT NULL DEFAULT '', "
                + "ts INTEGER NOT NULL DEFAULT 0)");
        db.execSQL("CREATE TABLE IF NOT EXISTS preferences ("
                + "key TEXT PRIMARY KEY, "
                + "value TEXT NOT NULL DEFAULT '')");
        db.execSQL("CREATE INDEX IF NOT EXISTS idx_memory_updated "
                + "ON memory(updated_at)");
        db.execSQL("CREATE INDEX IF NOT EXISTS idx_conversations_ts "
                + "ON conversations(ts)");
    }

    @Override
    public void onUpgrade(SQLiteDatabase db, int oldVersion,
            int newVersion) {
        // Version 1 is the first schema; creating missing tables is
        // enough until a future version needs a real migration.
        onCreate(db);
    }

    // ---- memory ----------------------------------------------------

    /** All memories, pinned first, then most recently updated. */
    public synchronized String memoryAll() {
        try {
            JSONArray out = new JSONArray();
            Cursor c = getReadableDatabase().query("memory",
                    MEMORY_COLUMNS, null, null, null, null,
                    "pinned DESC, updated_at DESC, id DESC");
            try {
                while (c.moveToNext()) {
                    out.put(memoryRow(c));
                }
            } finally {
                c.close();
            }
            return out.toString();
        } catch (Exception e) {
            return errorJson(e);
        }
    }

    /** One memory by id, or {@code {"ok":false,...}} if absent. */
    public synchronized String memoryGet(long id) {
        try {
            JSONObject row = memoryRowById(id);
            if (row == null) {
                return notFoundJson(id);
            }
            return row.toString();
        } catch (Exception e) {
            return errorJson(e);
        }
    }

    /**
     * Insert or update a memory from a JSON object with any of
     * {@code id, kind, title, content, tags, source, pinned,
     * created_at}. A positive {@code id} that exists updates that
     * row (preserving its {@code created_at}); otherwise a new row
     * is inserted. Returns the stored row as JSON.
     */
    public synchronized String memoryPut(String json) {
        try {
            JSONObject in = new JSONObject(
                    json == null || json.trim().isEmpty() ? "{}" : json);
            long now = System.currentTimeMillis();
            long id = in.optLong("id", 0);

            ContentValues v = new ContentValues();
            String kind = in.optString("kind", "").trim();
            v.put("kind", kind.isEmpty() ? "note" : kind);
            v.put("title", in.optString("title", ""));
            v.put("content", in.optString("content", ""));
            v.put("tags", tagsToString(in.opt("tags")));
            v.put("source", in.optString("source", ""));
            v.put("pinned", truthy(in.opt("pinned")) ? 1 : 0);
            v.put("updated_at", now);

            SQLiteDatabase db = getWritableDatabase();
            JSONObject existing = id > 0 ? memoryRowById(id) : null;
            if (existing != null) {
                db.update("memory", v, "id=?",
                        new String[]{String.valueOf(id)});
            } else {
                long created = in.optLong("created_at", 0);
                v.put("created_at", created > 0 ? created : now);
                id = db.insertOrThrow("memory", null, v);
            }
            JSONObject row = memoryRowById(id);
            return row != null ? row.toString() : notFoundJson(id);
        } catch (Exception e) {
            return errorJson(e);
        }
    }

    /** Delete one memory. Returns {@code {"ok":bool,"id":..,"deleted":0|1}}. */
    public synchronized String memoryDelete(long id) {
        try {
            int deleted = getWritableDatabase().delete("memory", "id=?",
                    new String[]{String.valueOf(id)});
            JSONObject o = new JSONObject();
            o.put("ok", deleted > 0);
            o.put("id", id);
            o.put("deleted", deleted);
            return o.toString();
        } catch (Exception e) {
            return errorJson(e);
        }
    }

    /**
     * Case-insensitive substring search over kind/title/content/
     * tags/source. Empty query returns all memories.
     */
    public synchronized String memorySearch(String query) {
        String q = query == null ? "" : query.trim();
        if (q.isEmpty()) {
            return memoryAll();
        }
        try {
            String like = "%" + escapeLike(q) + "%";
            JSONArray out = new JSONArray();
            Cursor c = getReadableDatabase().query("memory",
                    MEMORY_COLUMNS,
                    "kind LIKE ? ESCAPE '\\' OR title LIKE ? ESCAPE '\\'"
                            + " OR content LIKE ? ESCAPE '\\'"
                            + " OR tags LIKE ? ESCAPE '\\'"
                            + " OR source LIKE ? ESCAPE '\\'",
                    new String[]{like, like, like, like, like},
                    null, null,
                    "pinned DESC, updated_at DESC, id DESC");
            try {
                while (c.moveToNext()) {
                    out.put(memoryRow(c));
                }
            } finally {
                c.close();
            }
            return out.toString();
        } catch (Exception e) {
            return errorJson(e);
        }
    }

    // ---- conversations ----------------------------------------------

    /** Append one message. Returns {@code {"ok":true,"id":..,"ts":..}}. */
    public synchronized String conversationAdd(String role,
            String content) {
        try {
            long now = System.currentTimeMillis();
            ContentValues v = new ContentValues();
            v.put("role", role == null ? "" : role);
            v.put("content", content == null ? "" : content);
            v.put("ts", now);
            long id = getWritableDatabase()
                    .insertOrThrow("conversations", null, v);
            JSONObject o = new JSONObject();
            o.put("ok", true);
            o.put("id", id);
            o.put("ts", now);
            return o.toString();
        } catch (Exception e) {
            return errorJson(e);
        }
    }

    /**
     * The most recent {@code limit} messages (default 50, max 1000)
     * as a JSON array in chronological order, oldest first.
     */
    public synchronized String conversations(int limit) {
        try {
            int n = limit <= 0 ? 50 : Math.min(limit, 1000);
            JSONArray out = new JSONArray();
            Cursor c = getReadableDatabase().rawQuery(
                    "SELECT id, role, content, ts FROM ("
                            + "SELECT id, role, content, ts "
                            + "FROM conversations ORDER BY id DESC LIMIT ?"
                            + ") ORDER BY id ASC",
                    new String[]{String.valueOf(n)});
            try {
                while (c.moveToNext()) {
                    JSONObject o = new JSONObject();
                    o.put("id", c.getLong(0));
                    o.put("role", nullToEmpty(c.getString(1)));
                    o.put("content", nullToEmpty(c.getString(2)));
                    o.put("ts", c.getLong(3));
                    out.put(o);
                }
            } finally {
                c.close();
            }
            return out.toString();
        } catch (Exception e) {
            return errorJson(e);
        }
    }

    // ---- preferences --------------------------------------------------

    /** Stored value for {@code key}, or "" if absent. Plain string. */
    public synchronized String prefGet(String key) {
        if (key == null) {
            return "";
        }
        try {
            Cursor c = getReadableDatabase().query("preferences",
                    new String[]{"value"}, "key=?",
                    new String[]{key}, null, null, null);
            try {
                return c.moveToFirst()
                        ? nullToEmpty(c.getString(0)) : "";
            } finally {
                c.close();
            }
        } catch (Exception e) {
            return "";
        }
    }

    /**
     * Set {@code key} to {@code value}; a null value deletes the
     * key. Returns {@code {"ok":true,"key":..}}.
     */
    public synchronized String prefSet(String key, String value) {
        try {
            if (key == null || key.isEmpty()) {
                JSONObject o = new JSONObject();
                o.put("ok", false);
                o.put("error", "preference key is empty");
                return o.toString();
            }
            SQLiteDatabase db = getWritableDatabase();
            if (value == null) {
                db.delete("preferences", "key=?", new String[]{key});
            } else {
                ContentValues v = new ContentValues();
                v.put("key", key);
                v.put("value", value);
                db.insertWithOnConflict("preferences", null, v,
                        SQLiteDatabase.CONFLICT_REPLACE);
            }
            JSONObject o = new JSONObject();
            o.put("ok", true);
            o.put("key", key);
            return o.toString();
        } catch (Exception e) {
            return errorJson(e);
        }
    }

    // ---- helpers ------------------------------------------------------

    private JSONObject memoryRowById(long id) throws Exception {
        Cursor c = getReadableDatabase().query("memory",
                MEMORY_COLUMNS, "id=?",
                new String[]{String.valueOf(id)}, null, null, null);
        try {
            return c.moveToFirst() ? memoryRow(c) : null;
        } finally {
            c.close();
        }
    }

    private JSONObject memoryRow(Cursor c) throws Exception {
        JSONObject o = new JSONObject();
        o.put("id", c.getLong(0));
        o.put("kind", nullToEmpty(c.getString(1)));
        o.put("title", nullToEmpty(c.getString(2)));
        o.put("content", nullToEmpty(c.getString(3)));
        o.put("tags", nullToEmpty(c.getString(4)));
        o.put("source", nullToEmpty(c.getString(5)));
        o.put("pinned", c.getInt(6) != 0);
        o.put("created_at", c.getLong(7));
        o.put("updated_at", c.getLong(8));
        return o;
    }

    private static String tagsToString(Object tags) {
        if (tags == null || JSONObject.NULL.equals(tags)) {
            return "";
        }
        if (tags instanceof JSONArray) {
            JSONArray arr = (JSONArray) tags;
            StringBuilder sb = new StringBuilder();
            for (int i = 0; i < arr.length(); i++) {
                String t = arr.optString(i, "").trim();
                if (t.isEmpty()) {
                    continue;
                }
                if (sb.length() > 0) {
                    sb.append(",");
                }
                sb.append(t);
            }
            return sb.toString();
        }
        return String.valueOf(tags);
    }

    private static boolean truthy(Object v) {
        if (v instanceof Boolean) {
            return (Boolean) v;
        }
        if (v instanceof Number) {
            return ((Number) v).doubleValue() != 0;
        }
        if (v instanceof String) {
            String s = ((String) v).trim();
            return s.equalsIgnoreCase("true") || s.equals("1");
        }
        return false;
    }

    private static String escapeLike(String s) {
        return s.replace("\\", "\\\\")
                .replace("%", "\\%")
                .replace("_", "\\_");
    }

    private static String nullToEmpty(String s) {
        return s == null ? "" : s;
    }

    private static String notFoundJson(long id) {
        try {
            JSONObject o = new JSONObject();
            o.put("ok", false);
            o.put("id", id);
            o.put("error", "memory not found");
            return o.toString();
        } catch (Exception e) {
            return "{\"ok\":false,\"error\":\"memory not found\"}";
        }
    }

    private static String errorJson(Exception e) {
        try {
            JSONObject o = new JSONObject();
            o.put("ok", false);
            o.put("error", String.valueOf(e.getMessage()));
            return o.toString();
        } catch (Exception ignored) {
            return "{\"ok\":false,\"error\":\"database error\"}";
        }
    }
}
