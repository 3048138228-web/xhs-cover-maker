#!/usr/bin/env python3
"""
xhs-cover-maker: Deterministic 3:4 HD (1242x1660) Xiaohongshu cover & mobile feed preview renderer.

Renders real-photo collages and editorial single-hero covers using HTML/CSS + headless
Chrome/Chromium with Pillow image preprocessing (EXIF transpose, normalized crops,
optional watermark-safe bottom cropping, subtle overcast tone lift, and exact pixel framing).

Usage:
  python3 render_cover.py --config job.json --output-dir ./out --feed-preview
"""
from __future__ import annotations

import argparse
import html as html_lib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from PIL import Image, ImageEnhance, ImageOps, ImageFont, ImageDraw

COVER_W = 1242
COVER_H = 1660

# Strictly <= 3-color palettes matching vertical-presets.md
PALETTES = {
    "lotus_blackgold": {
        "bg": "#0B0D11",
        "fg": "#FFFFFF",
        "accent": "#F5C800",
        "accent_fg": "#0B0D11",
    },
    "editorial_yellow": {
        "bg": "#F7F7F4",
        "fg": "#111316",
        "accent": "#F5C800",
        "accent_fg": "#111316",
    },
    "festive_red": {
        "bg": "#111316",
        "fg": "#FFFFFF",
        "accent": "#D61F26",
        "accent_fg": "#FFFFFF",
    },
    "beauty_soft": {
        "bg": "#FAF7F5",
        "fg": "#1E1B1A",
        "accent": "#E8A0A8",
        "accent_fg": "#1E1B1A",
    },
    "fashion_mono": {
        "bg": "#F5F5F3",
        "fg": "#121212",
        "accent": "#E6482E",
        "accent_fg": "#FFFFFF",
    },
    "food_warm": {
        "bg": "#FBF7EF",
        "fg": "#2B1F16",
        "accent": "#E8A317",
        "accent_fg": "#2B1F16",
    },
    "career_navy": {
        "bg": "#0E1A2B",
        "fg": "#FFFFFF",
        "accent": "#E5B84B",
        "accent_fg": "#0E1A2B",
    },
}

DEFAULT_TEMPLATE_PALETTES = {
    "blackgold_collage": "lotus_blackgold",
    "editorial_white": "editorial_yellow",
    "festive_split": "festive_red",
    "hero_single": "editorial_yellow",
}


def find_browser(explicit: str | None = None) -> str:
    candidates = []
    if explicit:
        candidates.append(explicit)
    env_bin = os.environ.get("XHS_CHROME_BIN")
    if env_bin:
        candidates.append(env_bin)

    candidates.extend([
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Chromium.app/Contents/MacOS/Chromium",
        "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
        "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser",
        shutil.which("google-chrome") or "",
        shutil.which("google-chrome-stable") or "",
        shutil.which("chromium") or "",
        shutil.which("chromium-browser") or "",
        shutil.which("msedge") or "",
    ])

    for c in candidates:
        if c and Path(c).exists():
            return str(c)

    raise RuntimeError(
        "No headless Chromium/Chrome/Edge browser found. "
        "Install Google Chrome/Chromium or set XHS_CHROME_BIN=/path/to/chrome."
    )


def resolve_palette(spec, template_name: str) -> dict[str, str]:
    if not spec:
        key = DEFAULT_TEMPLATE_PALETTES.get(template_name, "editorial_yellow")
        return PALETTES[key].copy()
    if isinstance(spec, str):
        if spec not in PALETTES:
            raise ValueError(f"Unknown palette '{spec}'. Available: {', '.join(PALETTES.keys())}")
        return PALETTES[spec].copy()
    if isinstance(spec, dict):
        base = PALETTES[DEFAULT_TEMPLATE_PALETTES.get(template_name, "editorial_yellow")].copy()
        base.update({k: v for k, v in spec.items() if k in base and v})
        return base
    raise ValueError("palette must be a preset name string or {bg, fg, accent, accent_fg} dict")


def esc(text: str | None) -> str:
    return html_lib.escape(str(text or ""))


def count_visible_chars(text: str) -> int:
    return len(re.sub(r"\s+", "", text or ""))


def hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    h = hex_color.strip().lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def font_css(custom_font_path: str | None = None) -> str:
    custom_rule = ""
    heavy_stack = "'LTHeavy', 'SHSBold', 'NotoSansSCBlack', 'PingFang SC', 'Hiragino Sans GB', 'Microsoft YaHei', sans-serif"
    if custom_font_path:
        fp = Path(custom_font_path).expanduser().resolve()
        if fp.exists():
            custom_rule = f"""
@font-face {{
  font-family: 'CustomHeroFont';
  src: url('file://{fp}');
  font-weight: 900;
}}"""
            heavy_stack = "'CustomHeroFont', " + heavy_stack

    return f"""
{custom_rule}
@font-face {{
  font-family: 'LTHeavy';
  src: local('FZLTTHK--GBK1-0'), local('Lantinghei SC Heavy'),
       local('SourceHanSansCN-Heavy'), local('NotoSansCJKsc-Black'),
       local('AlibabaPuHuiTi-Heavy'), local('SourceHanSansCN-Bold'),
       local('HiraginoSansGB-W6'), local('PingFangSC-Semibold');
  font-weight: 900;
}}
@font-face {{
  font-family: 'SHSBold';
  src: local('SourceHanSansCN-Bold'), local('Source Han Sans CN Bold'),
       local('NotoSansCJKsc-Bold'), local('PingFangSC-Semibold'),
       local('HiraginoSansGB-W6'), local('Microsoft YaHei Bold');
  font-weight: 700;
}}
@font-face {{
  font-family: 'PFMedium';
  src: local('PingFangSC-Medium'), local('SourceHanSansCN-Medium'),
       local('NotoSansCJKsc-Medium'), local('Microsoft YaHei');
  font-weight: 500;
}}
:root {{
  --font-heavy: {heavy_stack};
  --font-bold: 'SHSBold', 'PingFang SC', 'Microsoft YaHei', sans-serif;
  --font-medium: 'PFMedium', 'PingFang SC', 'Microsoft YaHei', sans-serif;
}}
* {{ box-sizing: border-box; margin: 0; padding: 0; }}
html, body {{ margin: 0; padding: 0; background: #000; }}
"""


def preprocess_photo(photo_spec: dict | str, base_dir: Path, prep_dir: Path, idx: int) -> dict:
    if isinstance(photo_spec, str):
        photo_spec = {"path": photo_spec}

    raw_path = Path(photo_spec["path"]).expanduser()
    if not raw_path.is_absolute():
        raw_path = (base_dir / raw_path).resolve()
    if not raw_path.exists():
        raise FileNotFoundError(f"Photo not found: {raw_path}")

    im = Image.open(raw_path)
    im = ImageOps.exif_transpose(im).convert("RGB")
    w, h = im.size

    # Optional shortcut to strip bottom Xiaohongshu watermark band (~bottom 16%)
    if photo_spec.get("strip_xhs_watermark"):
        im = im.crop((0, 0, w, int(h * 0.84)))
        w, h = im.size

    # Optional normalized crop [x1, y1, x2, y2] in 0.0..1.0
    crop = photo_spec.get("crop")
    if crop and len(crop) == 4:
        x1 = max(0, min(w - 1, int(round(w * float(crop[0])))))
        y1 = max(0, min(h - 1, int(round(h * float(crop[1])))))
        x2 = max(x1 + 1, min(w, int(round(w * float(crop[2])))))
        y2 = max(y1 + 1, min(h, int(round(h * float(crop[3])))))
        im = im.crop((x1, y1, x2, y2))

    # Subtle overcast enhancement (enabled by default unless enhance=false)
    enhance = photo_spec.get("enhance", True)
    if enhance:
        cfg = enhance if isinstance(enhance, dict) else {}
        im = ImageEnhance.Contrast(im).enhance(float(cfg.get("contrast", 1.12)))
        im = ImageEnhance.Color(im).enhance(float(cfg.get("color", 1.14)))
        im = ImageEnhance.Brightness(im).enhance(float(cfg.get("brightness", 1.03)))
        im = ImageEnhance.Sharpness(im).enhance(float(cfg.get("sharpness", 1.16)))

    out_file = prep_dir / f"prep_{idx:02d}_{raw_path.stem}.jpg"
    im.save(out_file, quality=96)

    return {
        "uri": f"file://{out_file}",
        "object_position": photo_spec.get("object_position", "50% 50%"),
    }


def auto_hero_size(line1: str, line2: str, base_size: int = 188) -> int:
    max_len = max(count_visible_chars(line1), count_visible_chars(line2), 1)
    if max_len <= 4:
        return base_size
    if max_len == 5:
        return int(base_size * 0.90)
    if max_len == 6:
        return int(base_size * 0.78)
    return int(base_size * 0.68)


def render_blackgold_collage(cover: dict, photos: list[dict], pal: dict, fcss: str) -> str:
    if len(photos) < 2:
        raise ValueError("Template 'blackgold_collage' requires 2 or 3 photos.")
    r, g, b = hex_to_rgb(pal["bg"])
    l1 = cover.get("hero_line1", "")
    l2 = cover.get("hero_line2", "")
    h_size = int(cover.get("hero_font_size") or auto_hero_size(l1, l2, 188))

    eyebrow_hl = esc(cover.get("eyebrow_highlight") or cover.get("eyebrow_badge", ""))
    eyebrow_txt = esc(cover.get("eyebrow_text", ""))
    if not eyebrow_hl and not eyebrow_txt and cover.get("eyebrow"):
        eyebrow_hl = esc(cover["eyebrow"])

    eyebrow_html = ""
    if eyebrow_hl and eyebrow_txt:
        eyebrow_html = f'<div class="eyebrow"><span class="hl">{eyebrow_hl}</span><span class="sep"></span><span>{eyebrow_txt}</span></div>'
    elif eyebrow_hl or eyebrow_txt:
        eyebrow_html = f'<div class="eyebrow"><span class="hl">{eyebrow_hl or eyebrow_txt}</span></div>'

    sub_bar = esc(cover.get("sub_bar", ""))
    sub_html = f'<div class="sub-bar">{sub_bar}</div>' if sub_bar else ""

    if len(photos) >= 3:
        bottom_cls = "bottom-grid two-col"
        bottom_html = f"""
        <div class="tile"><img src="{photos[1]['uri']}" style="object-position:{photos[1]['object_position']};" /></div>
        <div class="tile"><img src="{photos[2]['uri']}" style="object-position:{photos[2]['object_position']};" /></div>"""
    else:
        bottom_cls = "bottom-grid one-col"
        bottom_html = f"""
        <div class="tile"><img src="{photos[1]['uri']}" style="object-position:{photos[1]['object_position']};" /></div>"""

    return f"""<!doctype html>
<html><head><meta charset="utf-8"><style>
{fcss}
#canvas {{
  width: {COVER_W}px; height: {COVER_H}px; overflow: hidden;
  background: {pal['bg']}; color: {pal['fg']};
  font-family: var(--font-heavy);
  position: relative;
}}
.top-photo {{
  position: absolute; top: 0; left: 0; width: {COVER_W}px; height: 590px;
  overflow: hidden;
}}
.top-photo img {{
  width: 100%; height: 100%; object-fit: cover;
  object-position: {photos[0]['object_position']};
}}
.top-vignette {{
  position: absolute; inset: 0;
  background: linear-gradient(
    180deg,
    rgba({r},{g},{b},0.12) 0%,
    rgba({r},{g},{b},0.0) 38%,
    rgba({r},{g},{b},0.28) 68%,
    rgba({r},{g},{b},0.94) 90%,
    {pal['bg']} 100%
  );
}}
.center-hero {{
  position: absolute; top: 510px; left: 0; width: {COVER_W}px; height: 575px;
  display: flex; flex-direction: column; align-items: center; justify-content: center;
  text-align: center; z-index: 10; padding: 0 56px;
}}
.eyebrow {{
  display: inline-flex; align-items: center; gap: 18px;
  font-family: var(--font-bold);
  font-size: 42px; letter-spacing: 5px;
  color: {pal['fg']}; margin-bottom: 16px;
}}
.eyebrow .sep {{ width: 9px; height: 9px; background: {pal['accent']}; border-radius: 50%; }}
.eyebrow .hl {{ color: {pal['accent']}; }}
.main-title {{
  font-family: var(--font-heavy);
  font-size: {h_size}px; line-height: 1.07; letter-spacing: 10px;
  padding-left: 10px;
}}
.main-title .line1 {{ color: {pal['fg']}; display: block; }}
.main-title .line2 {{ color: {pal['accent']}; display: block; margin-top: 6px; }}
.sub-bar {{
  margin-top: 28px;
  display: inline-flex; align-items: center;
  background: {pal['accent']}; color: {pal['accent_fg']};
  font-family: var(--font-heavy);
  font-size: 40px; letter-spacing: 3px;
  padding: 13px 40px; border-radius: 8px;
}}
.bottom-grid {{
  position: absolute; bottom: 48px; left: 42px; right: 42px; height: 512px;
  display: grid; gap: 20px; z-index: 8;
}}
.bottom-grid.two-col {{ grid-template-columns: 1fr 1fr; }}
.bottom-grid.one-col {{ grid-template-columns: 1fr; }}
.tile {{
  position: relative; overflow: hidden; border-radius: 16px;
  background: #181B22; border: 1.5px solid rgba(255,255,255,0.09);
}}
.tile img {{ width: 100%; height: 100%; object-fit: cover; display: block; }}
</style></head><body>
<div id="canvas">
  <div class="top-photo">
    <img src="{photos[0]['uri']}" />
    <div class="top-vignette"></div>
  </div>
  <div class="center-hero">
    {eyebrow_html}
    <div class="main-title">
      <span class="line1">{esc(l1)}</span>
      {"<span class='line2'>" + esc(l2) + "</span>" if l2 else ""}
    </div>
    {sub_html}
  </div>
  <div class="{bottom_cls}">
    {bottom_html}
  </div>
</div>
</body></html>"""


def render_editorial_white(cover: dict, photos: list[dict], pal: dict, fcss: str) -> str:
    if len(photos) < 1:
        raise ValueError("Template 'editorial_white' requires 1 to 3 photos.")
    l1 = cover.get("hero_line1", "")
    l2 = cover.get("hero_line2", "")
    h_size1 = int(cover.get("hero_font_size") or auto_hero_size(l1, l2, 196))
    h_size2 = int(h_size1 * 0.95)

    badge = esc(cover.get("eyebrow_badge", ""))
    meta_txt = esc(cover.get("eyebrow_text", ""))
    meta_right = esc(cover.get("eyebrow_right", ""))
    sub_bar = esc(cover.get("sub_bar", ""))

    # Adaptive bento grid for 1, 2, or 3 photos
    if len(photos) == 1:
        bento_html = f"""
        <div class="bento-single">
          <img src="{photos[0]['uri']}" style="object-position:{photos[0]['object_position']};" />
        </div>"""
    elif len(photos) == 2:
        bento_html = f"""
        <div class="bento-two">
          <div class="bento-card"><img src="{photos[0]['uri']}" style="object-position:{photos[0]['object_position']};" /></div>
          <div class="bento-card"><img src="{photos[1]['uri']}" style="object-position:{photos[1]['object_position']};" /></div>
        </div>"""
    else:
        bento_html = f"""
        <div class="bento-top">
          <img src="{photos[0]['uri']}" style="object-position:{photos[0]['object_position']};" />
        </div>
        <div class="bento-bottom">
          <div class="bento-card"><img src="{photos[1]['uri']}" style="object-position:{photos[1]['object_position']};" /></div>
          <div class="bento-card"><img src="{photos[2]['uri']}" style="object-position:{photos[2]['object_position']};" /></div>
        </div>"""

    header_html = ""
    if badge or meta_txt or meta_right:
        header_html = f"""
        <div class="meta-row">
          <div class="meta-left">
            {"<span class='badge-dark'>" + badge + "</span>" if badge else ""}
            {"<span class='meta-text'>" + meta_txt + "</span>" if meta_txt else ""}
          </div>
          {"<div class='meta-right'>" + meta_right + "</div>" if meta_right else ""}
        </div>"""

    return f"""<!doctype html>
<html><head><meta charset="utf-8"><style>
{fcss}
#canvas {{
  width: {COVER_W}px; height: {COVER_H}px; overflow: hidden;
  background: {pal['bg']}; color: {pal['fg']};
  font-family: var(--font-heavy);
  padding: 56px 54px 52px 54px;
  display: flex; flex-direction: column;
}}
.meta-row {{
  display: flex; justify-content: space-between; align-items: center;
  padding-bottom: 22px; border-bottom: 4px solid {pal['fg']};
}}
.meta-left {{ display: flex; align-items: center; gap: 18px; }}
.badge-dark {{
  background: {pal['fg']}; color: {pal['accent']};
  font-family: var(--font-heavy);
  font-size: 35px; letter-spacing: 3px;
  padding: 10px 24px; border-radius: 6px;
}}
.meta-text {{
  font-family: var(--font-bold);
  font-size: 37px; letter-spacing: 2px; color: {pal['fg']};
}}
.meta-right {{
  font-family: var(--font-bold);
  font-size: 34px; letter-spacing: 2px; color: {pal['fg']}; opacity: 0.9;
}}
.hero-block {{
  padding: 32px 0 32px 0;
  display: flex; flex-direction: column; align-items: center; text-align: center;
}}
.hero-line1 {{
  font-family: var(--font-heavy);
  font-size: {h_size1}px; line-height: 1.04; letter-spacing: 12px;
  color: {pal['fg']}; padding-left: 12px;
}}
.hero-line2-wrap {{
  margin-top: 16px;
  background: {pal['accent']};
  padding: 8px 40px 14px 52px; border-radius: 10px; display: inline-block;
}}
.hero-line2 {{
  font-family: var(--font-heavy);
  font-size: {h_size2}px; line-height: 1.04; letter-spacing: 12px;
  color: {pal['accent_fg']};
}}
.sub-line {{
  margin-top: 26px;
  font-family: var(--font-heavy);
  font-size: 42px; letter-spacing: 4px; color: {pal['fg']};
}}
.bento {{
  flex: 1; display: flex; flex-direction: column; gap: 18px; min-height: 0;
}}
.bento-single {{
  flex: 1; width: 100%; border-radius: 18px; overflow: hidden;
}}
.bento-single img {{ width: 100%; height: 100%; object-fit: cover; display: block; }}
.bento-two {{
  flex: 1; display: grid; grid-template-columns: 1fr 1fr; gap: 18px; min-height: 0;
}}
.bento-top {{
  height: 452px; width: 100%; border-radius: 18px; overflow: hidden; flex-shrink: 0;
}}
.bento-top img {{ width: 100%; height: 100%; object-fit: cover; display: block; }}
.bento-bottom {{
  flex: 1; display: grid; grid-template-columns: 1fr 1fr; gap: 18px; min-height: 0;
}}
.bento-card {{ border-radius: 18px; overflow: hidden; min-height: 0; }}
.bento-card img {{ width: 100%; height: 100%; object-fit: cover; display: block; }}
</style></head><body>
<div id="canvas">
  {header_html}
  <div class="hero-block">
    <div class="hero-line1">{esc(l1)}</div>
    {"<div class='hero-line2-wrap'><div class='hero-line2'>" + esc(l2) + "</div></div>" if l2 else ""}
    {"<div class='sub-line'>" + sub_bar + "</div>" if sub_bar else ""}
  </div>
  <div class="bento">
    {bento_html}
  </div>
</div>
</body></html>"""


def render_festive_split(cover: dict, photos: list[dict], pal: dict, fcss: str) -> str:
    if len(photos) < 2:
        raise ValueError("Template 'festive_split' requires 2 photos (top and bottom).")
    r, g, b = hex_to_rgb(pal["bg"])
    ar, ag, ab = hex_to_rgb(pal["accent"])
    l1 = cover.get("hero_line1", "")
    l2 = cover.get("hero_line2", "")
    h_size = int(cover.get("hero_font_size") or auto_hero_size(l1, l2, 180))

    top_pill = esc(cover.get("eyebrow") or " · ".join(
        p for p in [cover.get("eyebrow_badge", ""), cover.get("eyebrow_text", "")] if p
    ))
    sub_bar = esc(cover.get("sub_bar", ""))

    return f"""<!doctype html>
<html><head><meta charset="utf-8"><style>
{fcss}
#canvas {{
  width: {COVER_W}px; height: {COVER_H}px; overflow: hidden;
  background: {pal['bg']}; color: {pal['fg']};
  font-family: var(--font-heavy); position: relative;
}}
.half {{ position: absolute; left: 0; width: {COVER_W}px; overflow: hidden; }}
.half-top {{ top: 0; height: 670px; }}
.half-top img {{ width: 100%; height: 100%; object-fit: cover; object-position: {photos[0]['object_position']}; }}
.half-top::after {{
  content: ''; position: absolute; inset: 0;
  background: linear-gradient(180deg, rgba({r},{g},{b},0.08) 0%, rgba({r},{g},{b},0.0) 58%, rgba({r},{g},{b},0.85) 90%, {pal['bg']} 100%);
}}
.half-bottom {{ bottom: 0; height: 645px; }}
.half-bottom img {{ width: 100%; height: 100%; object-fit: cover; object-position: {photos[1]['object_position']}; }}
.half-bottom::after {{
  content: ''; position: absolute; inset: 0;
  background: linear-gradient(0deg, rgba({r},{g},{b},0.18) 0%, rgba({r},{g},{b},0.0) 58%, rgba({r},{g},{b},0.85) 90%, {pal['bg']} 100%);
}}
.center-bg {{
  position: absolute; top: 555px; left: 0; width: {COVER_W}px; height: 555px;
  background: linear-gradient(
    180deg,
    rgba({r},{g},{b},0.0) 0%,
    rgba({r},{g},{b},0.95) 16%,
    {pal['bg']} 30%,
    {pal['bg']} 70%,
    rgba({r},{g},{b},0.95) 84%,
    rgba({r},{g},{b},0.0) 100%
  );
  z-index: 10;
}}
.center-stage {{
  position: absolute; top: 575px; left: 0; width: {COVER_W}px; height: 515px;
  display: flex; flex-direction: column; align-items: center; justify-content: center;
  text-align: center; z-index: 20; padding: 0 54px;
}}
.top-pill {{
  background: {pal['accent']}; color: {pal['accent_fg']};
  font-family: var(--font-heavy);
  font-size: 40px; letter-spacing: 5px;
  padding: 11px 38px; border-radius: 8px; margin-bottom: 18px;
  box-shadow: 0 8px 24px rgba({ar},{ag},{ab},0.42);
}}
.hero-1 {{
  font-family: var(--font-heavy);
  font-size: {h_size}px; line-height: 1.05; letter-spacing: 12px;
  color: {pal['fg']}; padding-left: 12px;
}}
.hero-2-box {{
  margin-top: 8px; display: inline-block;
  border-bottom: 11px solid {pal['accent']}; padding-bottom: 6px;
}}
.hero-2 {{
  font-family: var(--font-heavy);
  font-size: {h_size}px; line-height: 1.05; letter-spacing: 10px;
  color: {pal['fg']}; padding-left: 10px;
}}
.bottom-sub {{
  margin-top: 22px; font-family: var(--font-bold);
  font-size: 38px; letter-spacing: 4px; color: {pal['fg']}; opacity: 0.94;
}}
</style></head><body>
<div id="canvas">
  <div class="half half-top"><img src="{photos[0]['uri']}" /></div>
  <div class="half half-bottom"><img src="{photos[1]['uri']}" /></div>
  <div class="center-bg"></div>
  <div class="center-stage">
    {"<div class='top-pill'>" + top_pill + "</div>" if top_pill else ""}
    <div class="hero-1">{esc(l1)}</div>
    {"<div class='hero-2-box'><div class='hero-2'>" + esc(l2) + "</div></div>" if l2 else ""}
    {"<div class='bottom-sub'>" + sub_bar + "</div>" if sub_bar else ""}
  </div>
</div>
</body></html>"""


def render_hero_single(cover: dict, photos: list[dict], pal: dict, fcss: str) -> str:
    if len(photos) < 1:
        raise ValueError("Template 'hero_single' requires 1 photo.")
    r, g, b = hex_to_rgb(pal["bg"])
    l1 = cover.get("hero_line1", "")
    l2 = cover.get("hero_line2", "")
    h_size = int(cover.get("hero_font_size") or auto_hero_size(l1, l2, 192))

    badge = esc(cover.get("eyebrow_badge", ""))
    kicker_sub = esc(cover.get("eyebrow_text", ""))
    sub_bar = esc(cover.get("sub_bar", ""))
    footer_left = esc(cover.get("footer_left", ""))
    footer_right = esc(cover.get("footer_right", ""))

    footer_html = ""
    if footer_left or footer_right:
        footer_html = f"""
        <div class="bottom-veil"></div>
        <div class="footer-loc">
          <span>{footer_left}</span>
          <span class="hl">{footer_right}</span>
        </div>"""

    return f"""<!doctype html>
<html><head><meta charset="utf-8"><style>
{fcss}
#canvas {{
  width: {COVER_W}px; height: {COVER_H}px; overflow: hidden;
  background: {pal['bg']}; color: {pal['fg']};
  font-family: var(--font-heavy); position: relative;
}}
.bg-photo {{ position: absolute; inset: 0; width: {COVER_W}px; height: {COVER_H}px; }}
.bg-photo img {{
  width: 100%; height: 100%; object-fit: cover;
  object-position: {photos[0]['object_position']};
}}
.sky-veil {{
  position: absolute; top: 0; left: 0; width: {COVER_W}px; height: 840px;
  background: linear-gradient(
    180deg,
    rgba({r},{g},{b},0.94) 0%,
    rgba({r},{g},{b},0.84) 50%,
    rgba({r},{g},{b},0.46) 78%,
    rgba({r},{g},{b},0.0) 100%
  );
}}
.bottom-veil {{
  position: absolute; bottom: 0; left: 0; width: {COVER_W}px; height: 200px;
  background: linear-gradient(0deg, rgba(15,18,23,0.72) 0%, rgba(15,18,23,0.0) 100%);
}}
.top-copy {{
  position: absolute; top: 68px; left: 64px; right: 64px; z-index: 10;
  display: flex; flex-direction: column; align-items: flex-start;
}}
.kicker {{ display: inline-flex; align-items: center; gap: 16px; margin-bottom: 22px; }}
.kicker-pill {{
  background: {pal['fg']}; color: {pal['accent']};
  font-family: var(--font-heavy); font-size: 36px; letter-spacing: 3px;
  padding: 10px 26px; border-radius: 6px;
}}
.kicker-sub {{
  font-family: var(--font-bold); font-size: 38px; letter-spacing: 3px; color: {pal['fg']};
}}
.big-title {{
  font-family: var(--font-heavy);
  font-size: {h_size}px; line-height: 1.07; letter-spacing: 8px; color: {pal['fg']};
}}
.big-title .hl-wrap {{ display: inline-block; position: relative; z-index: 1; }}
.big-title .hl-wrap::before {{
  content: ''; position: absolute; left: -10px; right: -4px; bottom: 8px; height: 78px;
  background: {pal['accent']}; z-index: -1; border-radius: 6px;
}}
.sub-chip {{
  margin-top: 28px; background: rgba(15,18,23,0.93); color: #FFFFFF;
  font-family: var(--font-bold); font-size: 40px; letter-spacing: 4px;
  padding: 15px 34px; border-radius: 8px; border-left: 11px solid {pal['accent']};
}}
.footer-loc {{
  position: absolute; bottom: 44px; left: 64px; right: 64px;
  display: flex; justify-content: space-between; align-items: center; z-index: 10;
  color: #FFFFFF; font-family: var(--font-bold); font-size: 32px; letter-spacing: 3px;
  text-shadow: 0 2px 10px rgba(0,0,0,0.6);
}}
.footer-loc .hl {{ color: {pal['accent']}; }}
</style></head><body>
<div id="canvas">
  <div class="bg-photo"><img src="{photos[0]['uri']}" /></div>
  <div class="sky-veil"></div>
  <div class="top-copy">
    <div class="kicker">
      {"<span class='kicker-pill'>" + badge + "</span>" if badge else ""}
      {"<span class='kicker-sub'>" + kicker_sub + "</span>" if kicker_sub else ""}
    </div>
    <div class="big-title">
      <div>{esc(l1)}</div>
      {"<div><span class='hl-wrap'>" + esc(l2) + "</span></div>" if l2 else ""}
    </div>
    {"<div class='sub-chip'>" + sub_bar + "</div>" if sub_bar else ""}
  </div>
  {footer_html}
</div>
</body></html>"""


if __package__:
    from .styled import STYLES, decorate
else:
    from styled import STYLES, decorate

PHOTO_MODES = ("snapshot", "diary", "guide") + STYLES


def face(size, custom=None, serif=False):
    candidates = [custom, "/System/Library/Fonts/Supplemental/Songti.ttc" if serif else None,
                  "/System/Library/Fonts/STHeiti Medium.ttc", "msyh.ttc",
                  "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"]
    for path in candidates:
        if path:
            try:
                return ImageFont.truetype(str(path), size)
            except OSError:
                continue
    raise ValueError("Provide font_path to a Chinese font")


def render_photo(cover, photos, custom):
    mode = cover.get("template", "outing")
    if mode in STYLES:
        background = "guide" if mode == "sport" else "snapshot"
        canvas = render_photo({"template": background}, photos, custom)
        return decorate(canvas, cover, custom or face(80).path)
    if len(photos) != 1 and not (mode == "guide" and len(photos) == 2):
        raise ValueError("Use one photo, or two complementary photos for guide")
    canvas = Image.new("RGB", (COVER_W, COVER_H), "white")
    for ph, y, height in zip(photos, (0, 1032), (COVER_H,) if len(photos)==1 else (1024,628)):
        xy = tuple(float(x.rstrip("%"))/100 for x in ph["object_position"].split())
        if len(xy)!=2 or not all(0<=x<=1 for x in xy):
            raise ValueError("object_position expects two percentages")
        with Image.open(ph["uri"][7:]) as im:
            canvas.paste(ImageOps.fit(im, (COVER_W,height), Image.Resampling.LANCZOS, centering=xy), (0,y))
    lines = [cover.get(k, "").strip() for k in ("hero_line1","hero_line2")]
    lines = [x for x in lines if x]
    if not lines:
        return canvas
    pos = cover.get("anchor", "bottom-left")
    if pos not in ("bottom-left","bottom-right","top-left","top-right"):
        raise ValueError("Invalid anchor")
    light = cover.get("ink", "white") != "dark"
    size = dict(snapshot=78,diary=108,guide=118)[mode]
    font = face(size,custom,mode=="diary")
    scale = min(1,1050/max(font.getlength(x) for x in lines))
    if scale < .55:
        raise ValueError("Shorten headline or split it across two lines")
    size = int(size*scale)
    font = face(size,custom,mode=="diary")
    top = pos.startswith("top")
    y = 115 if top else COVER_H-115-len(lines)*(size+22)
    draw = ImageDraw.Draw(canvas,"RGBA")
    h = 250+len(lines)*(size+22)
    for k in range(h):
        row = k if top else COVER_H-1-k
        draw.line((0,row,COVER_W,row),fill=((0,0,0) if light else (255,255,255))+(int(122*(1-k/h)),))
    for line in lines:
        x = 80 if pos.endswith("left") else COVER_W-80-font.getlength(line)
        draw.text((x,y),line,font=font,anchor="lt",fill="white" if light else "#14232f",stroke_width=int(mode=="guide")*2)
        y += size+22
    return canvas


def compact_feed(items, custom):
    grid = Image.new("RGB",(382,326*((len(items)+1)//2)),"white")
    draw = ImageDraw.Draw(grid)
    for i,item in enumerate(items):
        x,y = 7+188*(i%2),326*(i//2)
        draw.text((x,y+2),item["label"][:13],font=face(12,custom),fill="#637384")
        with Image.open(Path(item["path"]).with_name(Path(item["path"]).stem+"_thumb.png")) as thumb:
            grid.paste(thumb,(x,y+22))
        title = item["note_title"]
        for j in range(2):
            draw.text((x,y+266+j*21),title[j*12:j*12+12],font=face(14,custom),fill="#191919")
    return grid


TEMPLATE_BUILDERS = {
    **dict.fromkeys(PHOTO_MODES, render_photo),
    "blackgold_collage": render_blackgold_collage,
    "editorial_white": render_editorial_white,
    "festive_split": render_festive_split,
    "hero_single": render_hero_single,
}


def build_feed_preview_html(items: list[dict], fcss: str, feed_author: str, feed_tab: str) -> tuple[str, int, int]:
    rows = max(1, math.ceil(len(items) / 2))
    width = 1120
    # Top header (130) + nav (76) + padding (72) + rows * (label + 3:4 card + text body ~ 890)
    height = 290 + rows * 880

    cards_html = ""
    for item in items:
        cards_html += f"""
        <div class="card-wrap">
          <div class="ver-label">{esc(item['label'])}</div>
          <div class="card">
            <div class="card-img-wrap"><img src="file://{item['path']}" /></div>
            <div class="card-body">
              <div class="card-title">{esc(item['note_title'])}</div>
              <div class="card-meta">
                <div class="author"><span class="avatar"></span><span>{esc(feed_author)}</span></div>
                <div class="likes">♡</div>
              </div>
            </div>
          </div>
        </div>"""

    html_doc = f"""<!doctype html>
<html><head><meta charset="utf-8"><style>
{fcss}
#canvas {{
  width: {width}px; height: {height}px; overflow: hidden;
  background: #F4F5F7; color: #1C1E21;
  font-family: var(--font-bold); padding: 36px 36px 40px 36px;
}}
.header {{ margin-bottom: 24px; padding: 0 6px; }}
.header-title {{ font-family: var(--font-heavy); font-size: 40px; color: #111316; letter-spacing: 1px; }}
.header-sub {{ margin-top: 8px; font-family: var(--font-medium); font-size: 24px; color: #666; }}
.xhs-nav {{
  display: flex; justify-content: center; gap: 56px;
  background: #FFFFFF; border-radius: 18px 18px 0 0;
  padding: 20px 0 16px 0; border-bottom: 1px solid #ECECEC;
  font-size: 28px; color: #888;
}}
.xhs-nav .active {{
  color: #111; font-family: var(--font-heavy);
  border-bottom: 4px solid #FF2442; padding-bottom: 6px;
}}
.phone-feed {{
  background: #F7F7F7; padding: 22px 18px 26px 18px;
  border-radius: 0 0 24px 24px;
  display: grid; grid-template-columns: 1fr 1fr; gap: 22px 18px;
  box-shadow: 0 12px 36px rgba(0,0,0,0.08);
}}
.card-wrap {{ display: flex; flex-direction: column; gap: 10px; }}
.ver-label {{
  align-self: flex-start; background: #111316; color: #F5C800;
  font-family: var(--font-heavy); font-size: 23px; letter-spacing: 1px;
  padding: 7px 16px; border-radius: 8px;
}}
.card {{
  background: #FFFFFF; border-radius: 14px; overflow: hidden;
  box-shadow: 0 2px 10px rgba(0,0,0,0.05);
}}
.card-img-wrap {{ width: 100%; aspect-ratio: 3 / 4; overflow: hidden; }}
.card-img-wrap img {{ width: 100%; height: 100%; object-fit: cover; display: block; }}
.card-body {{ padding: 16px 18px 18px 18px; }}
.card-title {{
  font-family: var(--font-bold); font-size: 25px; line-height: 1.38; color: #1A1A1A;
  height: 70px; overflow: hidden;
}}
.card-meta {{
  margin-top: 10px; display: flex; justify-content: space-between; align-items: center;
  font-size: 22px; color: #888; font-family: var(--font-medium);
}}
.author {{ display: flex; align-items: center; gap: 10px; }}
.avatar {{ width: 26px; height: 26px; border-radius: 50%; background: #D61F26; display: inline-block; }}
</style></head><body>
<div id="canvas">
  <div class="header">
    <div class="header-title">小红书信息流实测对比（双列缩略图视角）</div>
    <div class="header-sub">检验 1 秒抓眼度 · 粗黑体可读性 · 中心视觉聚焦度</div>
  </div>
  <div class="xhs-nav">
    <span>关注</span>
    <span class="active">发现</span>
    <span>{esc(feed_tab)}</span>
  </div>
  <div class="phone-feed">{cards_html}</div>
</div>
</body></html>"""
    return html_doc, width, height


def screenshot_html(
    browser_bin: str,
    profile_dir: Path,
    html_str: str,
    width: int,
    height: int,
    out_path: Path,
    work_dir: Path,
):
    html_file = work_dir / f"{out_path.stem}.html"
    raw_png = work_dir / f"{out_path.stem}_raw.png"
    html_file.write_text(html_str, encoding="utf-8")

    # Add +120px extra window height so macOS Chrome window chrome never causes bottom-edge wrap,
    # then crop exact (0, 0, width, height).
    cmd = [
        browser_bin,
        "--headless=new",
        f"--user-data-dir={profile_dir}",
        "--disable-gpu",
        "--no-sandbox",
        "--disable-crash-reporter",
        "--hide-scrollbars",
        "--force-device-scale-factor=1",
        f"--window-size={width},{height + 120}",
        f"--screenshot={raw_png}",
        f"file://{html_file}",
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    if res.returncode != 0 or not raw_png.exists():
        raise RuntimeError(f"Browser render failed for {out_path.name} (rc={res.returncode}):\n{res.stderr[:600]}")

    with Image.open(raw_png) as raw_im:
        cropped = raw_im.crop((0, 0, width, height))
        cropped.save(out_path)


def main():
    parser = argparse.ArgumentParser(description="Render 3:4 HD Xiaohongshu covers from a JSON config.")
    parser.add_argument("--config", required=True, help="Path to cover job JSON config")
    parser.add_argument("--output-dir", required=True, help="Directory to write output PNGs")
    parser.add_argument("--feed-preview", action="store_true", help="Also generate 2-col Xiaohongshu feed preview")
    parser.add_argument("--browser", default=None, help="Optional explicit path to Chrome/Chromium binary")
    args = parser.parse_args()

    cfg_path = Path(args.config).expanduser().resolve()
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    out_dir = Path(args.output_dir).expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    browser_bin = None
    fcss = font_css(cfg.get("font_path"))
    covers = cfg.get("covers")
    if not covers:
        # Allow single-cover top-level JSON convenience
        covers = [cfg]

    tmp_root = Path(tempfile.mkdtemp(prefix="xhs_cover_"))
    profile_dir = tmp_root / "chrome_profile"
    prep_dir = tmp_root / "prep"
    work_dir = tmp_root / "work"
    profile_dir.mkdir()
    prep_dir.mkdir()
    work_dir.mkdir()

    feed_items = []
    warnings = []
    try:
        for i, cover in enumerate(covers, 1):
            tpl = cover.setdefault("template", "outing" if cover.get("hero_line1") else "snapshot")
            if tpl not in TEMPLATE_BUILDERS:
                raise ValueError(f"Unknown template '{tpl}'. Available: {', '.join(TEMPLATE_BUILDERS.keys())}")

            pal = resolve_palette(cover.get("palette"), tpl)
            hero_chars = count_visible_chars(cover.get("hero_line1", "")) + count_visible_chars(cover.get("hero_line2", ""))
            limit = 10 if tpl in PHOTO_MODES else 8
            if tpl not in STYLES and hero_chars > limit:
                warnings.append(
                    f"[RULE WARN] '{cover.get('name', i)}': hero title has {hero_chars} chars (suggested <= {limit} chars)."
                )

            raw_photos = cover.get("photos", [])
            if tpl in PHOTO_MODES:
                raw_photos = [{"enhance": False, **({"path": x} if isinstance(x, str) else x)}
                              for x in raw_photos]
            prepped = [
                preprocess_photo(ps, cfg_path.parent, prep_dir, i * 10 + j)
                for j, ps in enumerate(raw_photos, 1)
            ]


            out_name = cover.get("output") or f"cover_{i:02d}_{tpl}.png"
            if not out_name.endswith(".png"):
                out_name += ".png"
            out_path = out_dir / out_name

            if tpl in PHOTO_MODES:
                render_photo(cover, prepped, cfg.get("font_path")).save(out_path)
            else:
                browser_bin = browser_bin or find_browser(args.browser)
                html_str = TEMPLATE_BUILDERS[tpl](cover, prepped, pal, fcss)
                screenshot_html(browser_bin, profile_dir, html_str, COVER_W, COVER_H, out_path, work_dir)
            with Image.open(out_path) as check_im:
                if args.feed_preview:
                    thumb = ImageOps.fit(check_im, (180, 240), method=Image.Resampling.LANCZOS)
                    thumb.save(out_path.with_name(out_path.stem + "_thumb.png"))
                print(f"[OK] {out_path.name} ({check_im.size[0]}x{check_im.size[1]}, template={tpl}, hero_chars={hero_chars})")

            feed_items.append({
                "path": str(out_path),
                "label": cover.get("label") or f"方案 {i} · {tpl}",
                "note_title": cover.get("note_title") or f"{cover.get('hero_line1', '')}{cover.get('hero_line2', '')}",
            })

        if args.feed_preview and len(feed_items) >= 1:
            if not browser_bin:
                compact_feed(feed_items, cfg.get("font_path")).save(out_dir / "xhs_feed_preview.png")
        if args.feed_preview and browser_bin:
            feed_html, fw, fh = build_feed_preview_html(
                feed_items,
                fcss,
                feed_author=cfg.get("feed_author", "小红书创作者"),
                feed_tab=cfg.get("feed_tab", "同城"),
            )
            feed_path = out_dir / "xhs_feed_preview.png"
            screenshot_html(browser_bin, profile_dir, feed_html, fw, fh, feed_path, work_dir)
            print(f"[OK] {feed_path.name} ({fw}x{fh}, {len(feed_items)} cards)")

        if warnings:
            print("\nCompliance Warnings:")
            for w in warnings:
                print(" ", w)
        print("\nNext step: Visually inspect every generated PNG before delivering to the user.")
    finally:
        shutil.rmtree(tmp_root, ignore_errors=True)


if __name__ == "__main__":
    main()
