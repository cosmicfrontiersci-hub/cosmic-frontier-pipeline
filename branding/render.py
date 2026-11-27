"""Render Cosmic Frontier Science branding (logo, banner, watermark) with headless Chrome."""
import pathlib
from playwright.sync_api import sync_playwright
from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parent
SRC = (ROOT / "src" / "brand.html").as_uri()
OUT = ROOT / "out"
OUT.mkdir(exist_ok=True)

JOBS = [
    ("logo", 800, 800, "cfs_logo_800.png", False),
    ("banner", 2560, 1440, "cfs_banner_2560x1440.png", False),
    ("watermark", 300, 300, "cfs_watermark_300.png", True),
]

with sync_playwright() as p:
    browser = p.chromium.launch(channel="chrome", headless=True)
    for mode, w, h, name, transparent in JOBS:
        page = browser.new_page(viewport={"width": w, "height": h}, device_scale_factor=1)
        page.goto(f"{SRC}?mode={mode}")
        page.wait_for_function("window.__ready === true")
        page.wait_for_timeout(300)
        if mode == "banner":
            box = page.evaluate("window.__textBox")
            ok = box["l"] >= 507 and box["r"] <= 2053 and box["t"] >= 508 and box["b"] <= 931
            print("banner text box", {k: round(v) for k, v in box.items()}, "inside safe area" if ok else "OUTSIDE SAFE AREA")
        page.locator("#stage").screenshot(path=str(OUT / name), omit_background=transparent)
        page.close()
    browser.close()

# Banner as high-quality JPEG (keeps the file small for upload).
Image.open(OUT / "cfs_banner_2560x1440.png").convert("RGB").save(OUT / "cfs_banner_2560x1440.jpg", quality=92, optimize=True)
for f in sorted(OUT.iterdir()):
    print(f.name, Image.open(f).size, f"{f.stat().st_size/1024:.0f} KB")
