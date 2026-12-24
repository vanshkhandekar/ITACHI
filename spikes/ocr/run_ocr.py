#!/usr/bin/env python3
"""Spike F: Tesseract OCR accuracy on rendered EN + Hindi UI text."""
import subprocess, time, glob
from PIL import Image, ImageDraw, ImageFont

EN = ["Open VS Code", "Fix Bug", "Save File", "Run Tests", "Settings",
      "Project Explorer", "Search Files", "Terminal", "Git Commit", "Verify Result"]
HI = ["परियोजना खोलें", "बग ठीक करें", "फ़ाइल सहेजें", "परीक्षण चलाएँ",
      "सेटिंग्स", "खोजें", "टर्मिनल खोलें", "परिणाम देखें"]

def find_font(patterns):
    for p in patterns:
        hits = glob.glob(p, recursive=True)
        if hits:
            return hits[0]
    return None

en_font = find_font(["/usr/share/fonts/**/DejaVuSans.ttf"])
hi_font = find_font(["/usr/share/fonts/**/NotoSansDevanagari-Regular.ttf",
                     "/usr/share/fonts/**/NotoSansDevanagari*.ttf"])
print("en_font:", en_font)
print("hi_font:", hi_font)

def render(lines, font_path, size, out):
    font = ImageFont.truetype(font_path, size)
    img = Image.new("RGB", (900, 60 * len(lines) + 40), "white")
    d = ImageDraw.Draw(img)
    for i, line in enumerate(lines):
        d.text((30, 30 + i * 60), line, fill="black", font=font)
    img.save(out)
    return out

def ocr(path, lang):
    t0 = time.time()
    r = subprocess.run(["tesseract", path, "stdout", "-l", lang],
                       capture_output=True, text=True)
    return r.stdout, time.time() - t0

def word_accuracy(truth_lines, ocr_text):
    truth = " ".join(truth_lines).split()
    got = ocr_text.split()
    correct = sum(1 for w in truth if w in got)
    return correct, len(truth)

for size in (20, 28):
    p = render(EN, en_font, size, f"/tmp/ocr_en_{size}.png")
    text, dt = ocr(p, "eng")
    c, n = word_accuracy(EN, text)
    print(f"EN size={size} words={c}/{n} acc={100*c/n:.0f}% time={dt:.2f}s")
    print("  ocr:", " | ".join(text.splitlines()[:3]))

if hi_font:
    for size in (20, 28):
        p = render(HI, hi_font, size, f"/tmp/ocr_hi_{size}.png")
        text, dt = ocr(p, "hin")
        c, n = word_accuracy(HI, text)
        print(f"HI size={size} words={c}/{n} acc={100*c/n:.0f}% time={dt:.2f}s")
        print("  ocr:", " | ".join(text.splitlines()[:3]))
else:
    print("HI: no Devanagari font found - PARTIAL")
