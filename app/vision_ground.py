"""Phase 7 vision grounding: OCR text location, screen diff, cloud gate.

Ladder position: a11y tree first; OCR boxes second (this module); cloud
vision last and ONLY after an explicit user approval record (ask-first,
locked rule). Confidence threshold is enforced here: below it the result
says escalate=True / click_allowed=False — callers must never blind-click.

No Pillow/numpy dependency (lightweight budget): OCR is tesseract TSV,
screen-diff decodes PNG with stdlib zlib + unfiltering.
"""
import re
import shutil
import struct
import subprocess
import zlib

from . import db

DEFAULT_CONFIDENCE_THRESHOLD = 80.0  # tesseract conf is 0..100


# ---------------------------------------------------------------- OCR ----
def ocr_words(image_bytes: bytes, lang: str = "eng", psm: int = 3) -> dict:
    # PSM 3 (auto page segmentation) measured best on UI screenshots in
    # VM: sparse modes (11/12) missed bordered button text entirely.
    """Word boxes + confidence from tesseract TSV. Honest error if the
    binary/language is missing — never fabricated boxes."""
    exe = shutil.which("tesseract")
    if not exe:
        return {"ok": False, "words": [],
                "error": "tesseract not installed — OCR NOT TESTED here. "
                         "Install: sudo pacman -S tesseract tesseract-data-eng "
                         "tesseract-data-hin (Arch)."}
    try:
        out = subprocess.run(
            [exe, "stdin", "stdout", "-l", lang, "--psm", str(psm), "tsv"],
            input=image_bytes, capture_output=True, timeout=60)
    except (subprocess.TimeoutExpired, OSError) as e:
        return {"ok": False, "words": [], "error": f"tesseract failed: {e}"}
    if out.returncode != 0:
        return {"ok": False, "words": [],
                "error": "tesseract error: "
                         + out.stderr.decode(errors="replace")[:300]}
    words = []
    lines = out.stdout.decode(errors="replace").splitlines()
    for line in lines[1:]:
        parts = line.split("\t")
        if len(parts) < 12 or parts[0] != "5":  # level 5 = word
            continue
        text = parts[11].strip()
        try:
            conf = float(parts[10])
            left, top, width, height = (int(float(parts[i])) for i in (6, 7, 8, 9))
        except ValueError:
            continue
        if not text or conf < 0:
            continue
        words.append({"text": text, "confidence": round(conf, 1),
                      "left": left, "top": top, "width": width,
                      "height": height,
                      "block": parts[2], "par": parts[3], "line": parts[4]})
    return {"ok": True, "words": words, "lang": lang, "engine": "tesseract"}


def _norm(text: str) -> str:
    return re.sub(r"[^\w\u0900-\u097F]+", "", text or "", flags=re.UNICODE).lower()


def _find_matches(words, target_tokens):
    matches, n = [], len(target_tokens)
    for i in range(len(words) - n + 1):
        window = words[i:i + n]
        if [_norm(w["text"]) for w in window] != target_tokens:
            continue
        if n > 1 and len({(w["block"], w["par"], w["line"]) for w in window}) != 1:
            continue  # phrase must sit on one OCR line
        left = min(w["left"] for w in window)
        top = min(w["top"] for w in window)
        right = max(w["left"] + w["width"] for w in window)
        bottom = max(w["top"] + w["height"] for w in window)
        matches.append({
            "box": {"x": left, "y": top, "width": right - left,
                    "height": bottom - top,
                    "center_x": (left + right) // 2,
                    "center_y": (top + bottom) // 2},
            "confidence": round(min(w["confidence"] for w in window), 1),
            "matched_text": " ".join(w["text"] for w in window)})
    if not matches and n == 1:
        # Substring fallback (e.g. query "Save" inside OCR "SaveChanges"):
        # still confidence-gated, labelled as partial.
        for w in words:
            if target_tokens[0] in _norm(w["text"]):
                matches.append({
                    "box": {"x": w["left"], "y": w["top"],
                            "width": w["width"], "height": w["height"],
                            "center_x": w["left"] + w["width"] // 2,
                            "center_y": w["top"] + w["height"] // 2},
                    "confidence": w["confidence"],
                    "matched_text": w["text"], "partial": True})
    return matches


def _encode_png_gray(width, height, rows) -> bytes:
    def chunk(typ, data):
        body = typ + data
        return (struct.pack(">I", len(data)) + body
                + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF))
    raw = b"".join(b"\x00" + r for r in rows)
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def _preprocess_for_ocr(image_bytes: bytes, scale: int = 2):
    """Upscale + invert-if-dark-background (stdlib PNG decode/encode).
    Measured in VM: raw tesseract misses bordered button text on UI
    screenshots; 2x upscale with dark-theme inversion recovers most of
    it. Returns (png_bytes, scale) or (None, 1) if undecodable."""
    try:
        width, height, rows = _decode_png_gray(image_bytes)
    except (ValueError, zlib.error, struct.error):
        return None, 1
    border = rows[0][::8] + rows[-1][::8]
    invert = sum(border) / max(len(border), 1) < 128
    out = []
    for row in rows:
        line = bytes(255 - v if invert else v for v in row)
        big = b"".join(bytes([v]) * scale for v in line)
        out.extend([big] * scale)
    return _encode_png_gray(width * scale, height * scale, out), scale



def _band_images(image_bytes: bytes, band_h: int = 160, overlap: int = 60):
    """Horizontal band crops (upscaled/inverted) for the final OCR pass.
    Measured in VM: full-frame tesseract layout analysis skips text
    inside colored button rectangles; band crops recover it. Yields
    (y_offset, png_bytes, scale)."""
    try:
        width, height, rows = _decode_png_gray(image_bytes)
    except (ValueError, zlib.error, struct.error):
        return
    border = rows[0][::8] + rows[-1][::8]
    invert = sum(border) / max(len(border), 1) < 128
    y = 0
    while y < height:
        seg = rows[y:y + band_h]
        big = []
        for row in seg:
            line = bytes(255 - v if invert else v for v in row)
            doubled = b"".join(bytes([v]) * 2 for v in line)
            big.extend([doubled] * 2)
        yield y, _encode_png_gray(width * 2, len(seg) * 2, big), 2
        if y + band_h >= height:
            break
        y += band_h - overlap


def locate_text(image_bytes: bytes, text: str, lang: str = "eng",
                threshold: float = DEFAULT_CONFIDENCE_THRESHOLD) -> dict:
    """Locate `text` (word or phrase) in a screenshot via OCR boxes.

    Multi-pass: raw -> upscaled/inverted -> sparse, stopping at the
    first confident unique match; boxes always in original-image
    coordinates. click_allowed only when found AND confidence >=
    threshold AND unambiguous; otherwise escalate (never blind-click)."""
    if threshold <= 1:  # accept 0..1 as well as 0..100
        threshold *= 100
    base = {"query": text, "lang": lang, "threshold": threshold,
            "found": False, "box": None, "confidence": 0.0,
            "click_allowed": False, "escalate": True}
    target_tokens = [_norm(t) for t in text.split() if _norm(t)]
    if not target_tokens:
        return {**base, "reason": "empty query"}
    prepared, scale = _preprocess_for_ocr(image_bytes)
    passes = [("raw", image_bytes, 3, 1)]
    if prepared:
        passes += [("upscaled", prepared, 3, scale),
                   ("upscaled-sparse", prepared, 11, scale)]
    all_matches, words_checked, last_error = [], 0, ""

    def _absorb(pass_name, words):
        nonlocal words_checked
        words_checked += len(words)
        found = _find_matches(words, target_tokens)
        for m in found:
            m["pass"] = pass_name
        for m in found:  # dedupe same element across passes
            if not any(abs(m["box"]["center_x"] - a["box"]["center_x"]) <= 12
                       and abs(m["box"]["center_y"] - a["box"]["center_y"]) <= 12
                       for a in all_matches):
                all_matches.append(m)

    def _confident_unique():
        return len([m for m in all_matches
                    if m["confidence"] >= threshold]) == 1

    for pass_name, img, psm, div in passes:
        ocr = ocr_words(img, lang=lang, psm=psm)
        if not ocr["ok"]:
            last_error = ocr["error"]
            continue
        words = ocr["words"]
        if div != 1:
            words = [{**w, "left": w["left"] // div, "top": w["top"] // div,
                      "width": w["width"] // div,
                      "height": w["height"] // div} for w in words]
        _absorb(pass_name, words)
        if _confident_unique():
            break
    if not _confident_unique():
        # Final fallback: band crops (button-rectangle text recovery).
        for y_off, img, div in _band_images(image_bytes):
            ocr = ocr_words(img, lang=lang, psm=3)
            if not ocr["ok"]:
                last_error = ocr["error"]
                continue
            words = [{**w, "left": w["left"] // div,
                      "top": y_off + w["top"] // div,
                      "width": w["width"] // div,
                      "height": w["height"] // div} for w in ocr["words"]]
            _absorb("band", words)
            if _confident_unique():
                break
    base["words_checked"] = words_checked
    if not all_matches:
        return {**base, "reason": last_error or
                f"'{text}' not found by OCR — escalate, never blind-click"}
    all_matches.sort(key=lambda m: -m["confidence"])
    best = all_matches[0]
    ambiguous = len(all_matches) > 1 and all_matches[1]["confidence"] >= threshold
    allowed = best["confidence"] >= threshold and not ambiguous
    return {**base, "found": True, "box": best["box"],
            "confidence": best["confidence"],
            "matched_text": best["matched_text"],
            "partial": bool(best.get("partial")),
            "ocr_pass": best.get("pass"),
            "match_count": len(all_matches), "ambiguous": ambiguous,
            "click_allowed": allowed, "escalate": not allowed,
            "reason": ("confidence above threshold, unique match" if allowed
                       else "ambiguous OCR matches — escalate" if ambiguous
                       else f"confidence {best['confidence']} below "
                            f"threshold {threshold} — escalate, never blind-click")}


# ---------------------------------------------------------- screen diff ----
def _decode_png_gray(data: bytes):
    """Decode a PNG to (width, height, rows-of-gray-bytes). Stdlib only.
    Supports color types 0/2/3/4/6 at bit depth 8 (16-bit downsampled),
    non-interlaced (Chromium/companion screenshots). Raises ValueError
    with an honest reason otherwise."""
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not a PNG")
    pos, idat, plte = 8, b"", None
    width = height = bit_depth = color_type = interlace = None
    while pos + 8 <= len(data):
        length = struct.unpack(">I", data[pos:pos + 4])[0]
        typ = data[pos + 4:pos + 8]
        chunk = data[pos + 8:pos + 8 + length]
        if typ == b"IHDR":
            width, height, bit_depth, color_type, _c, _f, interlace = \
                struct.unpack(">IIBBBBB", chunk)
        elif typ == b"PLTE":
            plte = chunk
        elif typ == b"IDAT":
            idat += chunk
        elif typ == b"IEND":
            break
        pos += 12 + length
    if width is None:
        raise ValueError("PNG missing IHDR")
    if interlace:
        raise ValueError("interlaced PNG not supported by stdlib decoder")
    if bit_depth not in (8, 16):
        raise ValueError(f"PNG bit depth {bit_depth} not supported (8/16 only)")
    channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}.get(color_type)
    if channels is None:
        raise ValueError(f"PNG color type {color_type} not supported")
    bpp = channels * (bit_depth // 8)
    stride = width * bpp
    raw = zlib.decompress(idat)
    if len(raw) < height * (stride + 1):
        raise ValueError("truncated PNG pixel data")
    # SWAR byte-wise addition (no carries between bytes) for Up/Sub rows.
    mask_lo = int.from_bytes(b"\x7f" * stride, "big")
    mask_hi = int.from_bytes(b"\x80" * stride, "big")

    def byte_add(a: bytes, b: bytes) -> bytes:
        ai, bi = int.from_bytes(a, "big"), int.from_bytes(b, "big")
        return (((ai & mask_lo) + (bi & mask_lo)) ^ ((ai ^ bi) & mask_hi)) \
            .to_bytes(stride, "big")

    rows, prev = [], bytes(stride)
    for y in range(height):
        off = y * (stride + 1)
        filt, line = raw[off], raw[off + 1:off + 1 + stride]
        if filt == 0:
            cur = bytes(line)
        elif filt == 2:  # Up
            cur = byte_add(line, prev)
        elif filt == 1:  # Sub: cumulative sum with bpp lag, by doubling
            cur = bytes(line)
            shift = bpp
            while shift < stride:
                cur = byte_add(cur, b"\x00" * shift + cur[:-shift])
                shift *= 2
        elif filt in (3, 4):  # Average / Paeth: exact per-byte loop
            buf = bytearray(line)
            for i in range(stride):
                a = buf[i - bpp] if i >= bpp else 0
                b = prev[i]
                if filt == 3:
                    pred = (a + b) >> 1
                else:
                    c = prev[i - bpp] if i >= bpp else 0
                    p = a + b - c
                    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                    pred = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                buf[i] = (buf[i] + pred) & 0xFF
            cur = bytes(buf)
        else:
            raise ValueError(f"unknown PNG filter {filt}")
        rows.append(cur)
        prev = cur
    # To grayscale (sampled later); palette/alpha handled here.
    gray_rows = []
    step = bpp
    for cur in rows:
        if color_type == 0:
            gray_rows.append(cur[::step] if bit_depth == 16 else cur)
        elif color_type == 3:
            if plte is None:
                raise ValueError("palette PNG missing PLTE")
            gray_rows.append(bytes(
                (plte[i * 3] * 299 + plte[i * 3 + 1] * 587
                 + plte[i * 3 + 2] * 114) // 1000 if i * 3 + 2 < len(plte) else 0
                for i in cur))
        elif color_type in (2, 6):
            r = cur[0::step]; g = cur[bit_depth // 8::step]
            b = cur[2 * (bit_depth // 8)::step]
            gray_rows.append(bytes(
                (r[i] * 299 + g[i] * 587 + b[i] * 114) // 1000
                for i in range(width)))
        else:  # 4: gray+alpha
            gray_rows.append(cur[0::step])
    return width, height, gray_rows


def screen_diff(a: bytes, b: bytes, pixel_threshold: int = 16,
                changed_fraction: float = 0.001) -> dict:
    """Change detection between two PNG screenshots (stdlib decode).
    changed=True when more than `changed_fraction` of sampled pixels
    (every 2nd pixel/row) differ by > pixel_threshold gray levels."""
    try:
        wa, ha, rows_a = _decode_png_gray(a)
        wb, hb, rows_b = _decode_png_gray(b)
    except (ValueError, zlib.error, struct.error) as e:
        return {"ok": False, "changed": None, "error": str(e)}
    if (wa, ha) != (wb, hb):
        return {"ok": True, "changed": True, "reason": "size changed",
                "size_a": [wa, ha], "size_b": [wb, hb],
                "changed_fraction": 1.0}
    sampled = changed_px = 0
    min_x = min_y = None
    max_x = max_y = 0
    total_abs = 0
    for y in range(0, ha, 2):
        ra, rb = rows_a[y], rows_b[y]
        for x in range(0, wa, 2):
            d = abs(ra[x] - rb[x])
            sampled += 1
            total_abs += d
            if d > pixel_threshold:
                changed_px += 1
                if min_x is None or x < min_x:
                    min_x = x
                if min_y is None or y < min_y:
                    min_y = y
                max_x, max_y = max(max_x, x), max(max_y, y)
    frac = changed_px / sampled if sampled else 0.0
    return {"ok": True, "changed": frac > changed_fraction,
            "changed_fraction": round(frac, 6),
            "mean_abs_diff": round(total_abs / sampled, 3) if sampled else 0,
            "sampled_pixels": sampled, "width": wa, "height": ha,
            "change_bbox": ({"x": min_x, "y": min_y,
                             "width": max_x - min_x + 1,
                             "height": max_y - min_y + 1}
                            if changed_px else None)}


# ------------------------------------------------------- cloud vision gate ----
def cloud_vision_gate(confirmation_id: str | None = None,
                      task_id: str | None = None) -> dict:
    """Ask-first gate for cloud vision grounding (locked rule): a cloud
    call may happen ONLY with an approved cu_confirmations record of
    kind 'cloud_vision' (optionally scoped to a task). Observed content
    can never create/approve that record — only the user's approve API
    call can. Returns {allowed, reason} and audit-logs the decision."""
    if not confirmation_id:
        db.log("warn", "vision_ground",
               "Cloud vision refused: no approval record (ask-first)")
        return {"allowed": False,
                "reason": "Cloud vision is ask-first: user approval record "
                          "required before any screenshot leaves the device."}
    row = db.row("SELECT * FROM cu_confirmations WHERE id=?",
                 (confirmation_id,))
    if not row or row["kind"] != "cloud_vision" or row["status"] != "approved":
        db.log("warn", "vision_ground",
               "Cloud vision refused: approval record missing/not approved")
        return {"allowed": False,
                "reason": "Approval record missing or not approved."}
    if task_id and row["task_id"] != task_id:
        return {"allowed": False,
                "reason": "Approval record belongs to a different task."}
    db.log("info", "vision_ground",
           f"Cloud vision allowed by approval {confirmation_id} "
           "(on-screen indicator required while sending)")
    return {"allowed": True, "confirmation_id": confirmation_id,
            "indicator_required": True,
            "reason": "Approved by user; show 'screen sent to cloud' "
                      "indicator during the call."}
