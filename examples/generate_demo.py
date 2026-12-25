#!/usr/bin/env python3
"""
End-to-end smoke test & copyright-free demo generator for xhs-cover-maker.
Synthesizes 4 clean geometric/gradient sample images (zero PII/copyright),
runs inspect_photos.py and render_cover.py, and outputs examples/demo_feed_preview.png.
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
EXAMPLES_DIR = REPO_ROOT / "examples"


def make_gradient(size: tuple[int, int], c1: tuple[int, int, int], c2: tuple[int, int, int], vertical=True) -> Image.Image:
    w, h = size
    im = Image.new("RGB", size)
    px = im.load()
    denom = max(1, (h - 1) if vertical else (w - 1))
    for y in range(h):
        for x in range(w):
            t = (y if vertical else x) / denom
            r = int(c1[0] + (c2[0] - c1[0]) * t)
            g = int(c1[1] + (c2[1] - c1[1]) * t)
            b = int(c1[2] + (c2[2] - c1[2]) * t)
            px[x, y] = (r, g, b)
    return im


def create_synthetic_photos(tmp: Path) -> dict[str, Path]:
    paths = {}

    # 1. Track speed motion blur mockup (landscape 1440x960)
    im = make_gradient((1440, 960), (28, 34, 46), (16, 18, 24), vertical=True)
    d = ImageDraw.Draw(im)
    # Speed streaks
    for i, y in enumerate(range(120, 420, 28)):
        col = (210, 175, 40) if i % 3 == 0 else (72, 82, 96)
        d.rectangle([0, y, 1440, y + 10], fill=col)
    # Track asphalt + red/white curb
    d.rectangle([0, 440, 1440, 720], fill=(42, 46, 54))
    for x in range(0, 1440, 140):
        d.rectangle([x, 700, x + 70, 726], fill=(214, 38, 42))
        d.rectangle([x + 70, 700, x + 140, 726], fill=(238, 238, 236))
    d.rectangle([0, 726, 1440, 960], fill=(56, 98, 44))
    im = im.filter(ImageFilter.GaussianBlur(radius=6))
    d = ImageDraw.Draw(im)
    # Sleek abstract GT racecar silhouette in center
    d.polygon([(390, 595), (520, 505), (790, 488), (1020, 535), (1065, 610), (365, 622)], fill=(18, 20, 26))
    d.polygon([(535, 515), (765, 502), (855, 548), (525, 550)], fill=(120, 155, 185))
    d.line([(410, 588), (1035, 578)], fill=(245, 200, 0), width=12)
    d.ellipse([475, 560, 585, 670], fill=(26, 28, 34), outline=(245, 200, 0), width=8)
    d.ellipse([865, 560, 975, 670], fill=(26, 28, 34), outline=(245, 200, 0), width=8)
    p1 = tmp / "demo_track.jpg"
    im.save(p1, quality=94)
    paths["track"] = p1

    # 2. Warm minimalist coastal cafe / lifestyle studio shot (portrait 1200x1600)
    im = make_gradient((1200, 1600), (235, 239, 244), (195, 204, 214), vertical=True)
    d = ImageDraw.Draw(im)
    # Minimalist architecture diagonal
    d.polygon([(0, 680), (1200, 920), (1200, 1600), (0, 1600)], fill=(140, 144, 150))
    for i in range(6):
        x = 60 + i * 195
        d.polygon([(x, 860 + i * 28), (x + 150, 885 + i * 28), (x + 130, 1280 + i * 12), (x - 15, 1250 + i * 12)],
                  fill=[(245, 198, 0), (168, 164, 156), (188, 42, 46), (48, 52, 60), (46, 126, 212), (242, 242, 238)][i])
    p2 = tmp / "demo_lineup.jpg"
    im.save(p2, quality=94)
    paths["lineup"] = p2

    # 3. Festive crimson stage / paddock exhibition mockup (landscape 1440x1080)
    im = make_gradient((1440, 1080), (218, 224, 230), (146, 154, 166), vertical=True)
    d = ImageDraw.Draw(im)
    d.rectangle([0, 560, 1440, 1080], fill=(92, 98, 110))
    # Red exhibition wall
    d.polygon([(780, 180), (1380, 140), (1360, 680), (770, 650)], fill=(214, 34, 42))
    d.polygon([(400, 260), (720, 240), (710, 630), (410, 620)], fill=(202, 30, 38))
    # Sleek red/white formula silhouette
    d.polygon([(260, 810), (540, 690), (960, 650), (1180, 725), (1080, 845), (300, 865)], fill=(224, 32, 38))
    d.polygon([(520, 718), (940, 688), (990, 760), (480, 785)], fill=(244, 245, 248))
    d.ellipse([485, 755, 625, 895], fill=(26, 28, 32), outline=(66, 70, 78), width=10)
    d.ellipse([960, 710, 1090, 840], fill=(26, 28, 32), outline=(66, 70, 78), width=10)
    p3 = tmp / "demo_red_expo.jpg"
    im.save(p3, quality=94)
    paths["red_expo"] = p3

    # 4. Rainy dramatic pit-lane dark tone mockup (landscape 1440x960)
    im = make_gradient((1440, 960), (76, 86, 98), (32, 36, 42), vertical=True)
    d = ImageDraw.Draw(im)
    d.rectangle([0, 540, 1440, 960], fill=(48, 52, 58))
    # Rain reflections
    for x in range(120, 1320, 160):
        d.line([(x, 560), (x - 40, 940)], fill=(96, 104, 114), width=5)
    # White & crimson pit car
    d.polygon([(350, 640), (470, 390), (970, 390), (1090, 640), (1040, 730), (400, 730)], fill=(242, 243, 245))
    d.polygon([(495, 425), (945, 425), (995, 535), (445, 535)], fill=(42, 50, 62))
    d.rectangle([490, 415, 950, 452], fill=(245, 200, 0))
    d.rectangle([420, 690, 1020, 725], fill=(214, 34, 42))
    p4 = tmp / "demo_rain_pit.jpg"
    im.save(p4, quality=94)
    paths["rain_pit"] = p4

    return paths


def main():
    with tempfile.TemporaryDirectory(prefix="xhs_demo_") as tmp_str:
        tmp = Path(tmp_str)
        photos = create_synthetic_photos(tmp)

        print("1) Running inspect_photos.py smoke test...")
        subprocess.run(
            [sys.executable, str(SCRIPTS_DIR / "inspect_photos.py"), str(tmp)],
            check=True,
        )

        cfg = {
            "feed_author": "小红书封面模板示例",
            "feed_tab": "探索",
            "covers": [
                {
                    "output": "demo_01_blackgold.png",
                    "label": "模板 1 · 黑金三格拼图",
                    "note_title": "双节好去处！周末高燃赛车现场实拍体验",
                    "template": "blackgold_collage",
                    "palette": "lotus_blackgold",
                    "eyebrow_highlight": "双节同庆",
                    "eyebrow_text": "周末好去处",
                    "hero_line1": "城市赛车",
                    "hero_line2": "年度收官",
                    "sub_bar": "实拍直击 · 2026年度收官之战",
                    "photos": [
                        {"path": str(photos["track"]), "object_position": "50% 45%"},
                        {"path": str(photos["rain_pit"]), "object_position": "50% 50%"},
                        {"path": str(photos["lineup"]), "crop": [0.0, 0.45, 1.0, 0.98]},
                    ],
                },
                {
                    "output": "demo_02_editorial.png",
                    "label": "模板 2 · 极简白底杂志",
                    "note_title": "2026周末去哪玩？极简留白封面模板示范",
                    "template": "editorial_white",
                    "palette": "editorial_yellow",
                    "eyebrow_badge": "双节同庆",
                    "eyebrow_text": "2026 周末去哪玩",
                    "eyebrow_right": "高点击模板",
                    "hero_line1": "城市赛车",
                    "hero_line2": "收官之战",
                    "sub_bar": "极简留白 · 统一账号风格模板",
                    "photos": [
                        {"path": str(photos["track"])},
                        {"path": str(photos["lineup"]), "crop": [0.0, 0.48, 1.0, 0.96]},
                        {"path": str(photos["red_expo"])},
                    ],
                },
                {
                    "output": "demo_03_festive.png",
                    "label": "模板 3 · 红黑正中双拼",
                    "note_title": "强对比上下双拼！视觉正中爆破吸睛示范",
                    "template": "festive_split",
                    "palette": "festive_red",
                    "eyebrow": "双节同庆 · 城市好去处",
                    "hero_line1": "赛车节",
                    "hero_line2": "年度收官战",
                    "sub_bar": "2026 周末去哪玩 ｜ 现场反差实拍",
                    "photos": [
                        {"path": str(photos["red_expo"]), "object_position": "50% 55%"},
                        {"path": str(photos["rain_pit"]), "object_position": "50% 45%"},
                    ],
                },
                {
                    "output": "demo_04_single.png",
                    "label": "模板 4 · 极简单图大片",
                    "note_title": "单图大留白封面！原生背景直接叠大字",
                    "template": "hero_single",
                    "palette": "editorial_yellow",
                    "eyebrow_badge": "双节同庆",
                    "eyebrow_text": "好去处 · 实拍直击",
                    "hero_line1": "城市赛车",
                    "hero_line2": "收官之战",
                    "sub_bar": "单图主体 · 2026周末去哪玩",
                    "footer_left": "国际赛车场",
                    "footer_right": "2026 FINALE",
                    "photos": [
                        {"path": str(photos["lineup"]), "object_position": "50% 60%"},
                    ],
                },
            ],
        }

        cfg_path = tmp / "demo_config.json"
        cfg_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
        out_dir = tmp / "out"

        print("\n2) Running render_cover.py end-to-end test...")
        subprocess.run(
            [
                sys.executable,
                str(SCRIPTS_DIR / "render_cover.py"),
                "--config",
                str(cfg_path),
                "--output-dir",
                str(out_dir),
                "--feed-preview",
            ],
            check=True,
        )

        # Save lightweight showcase feed preview for README
        EXAMPLES_DIR.mkdir(parents=True, exist_ok=True)
        feed_src = out_dir / "xhs_feed_preview.png"
        with Image.open(feed_src) as im:
            im.save(EXAMPLES_DIR / "demo_feed_preview.png", optimize=True)
        print(f"\n[DONE] Saved showcase preview to {EXAMPLES_DIR / 'demo_feed_preview.png'}")


if __name__ == "__main__":
    main()
