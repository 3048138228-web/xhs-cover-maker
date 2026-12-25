#!/usr/bin/env python3
"""
Inspect candidate real photos for Xiaohongshu cover creation.
Reports EXIF-corrected dimensions, aspect ratio, orientation, brightness/contrast
hints, and resolution warnings.

Usage:
  python3 inspect_photos.py /path/to/photo1.jpg /path/to/photo2.jpg
  python3 inspect_photos.py /path/to/photos_folder --json
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from PIL import Image, ImageOps, ImageStat

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".heic", ".bmp", ".tiff"}


def collect_paths(inputs: list[str]) -> list[Path]:
    paths: list[Path] = []
    for raw in inputs:
        p = Path(raw).expanduser().resolve()
        if p.is_dir():
            for child in sorted(p.iterdir()):
                if child.is_file() and child.suffix.lower() in IMAGE_EXTS:
                    paths.append(child)
        elif p.is_file():
            paths.append(p)
        else:
            print(f"[warn] Path not found: {raw}", file=sys.stderr)
    return paths


def inspect_one(path: Path) -> dict:
    with Image.open(path) as raw:
        exif = raw.getexif()
        orient = int(exif.get(274, 1)) if exif else 1
        im = ImageOps.exif_transpose(raw).convert("RGB")
        w, h = im.size
        ratio = round(w / h, 3)

        # Quick luminance & contrast check on downscaled thumbnail
        thumb = im.resize((200, max(1, int(200 * h / w))))
        gray = thumb.convert("L")
        stat = ImageStat.Stat(gray)
        mean_luma = round(stat.mean[0], 1)
        std_luma = round(stat.stddev[0], 1)

        if ratio < 0.9:
            orientation = "portrait"
        elif ratio > 1.1:
            orientation = "landscape"
        else:
            orientation = "square"

        notes = []
        if min(w, h) < 800:
            notes.append("LOW_RES (<800px short edge; risk of blurry cover)")
        if std_luma < 42:
            notes.append("FLAT_CONTRAST (overcast/dim; recommend subtle enhance=true)")
        if mean_luma < 85:
            notes.append("DARK_EXPOSURE (check brightness)")
        if orientation == "portrait" and 0.68 <= ratio <= 0.82:
            notes.append("NATIVE_3_4 (great fit for hero_single)")

        return {
            "file": path.name,
            "path": str(path),
            "width": w,
            "height": h,
            "aspect_ratio": ratio,
            "orientation": orientation,
            "exif_orientation": orient,
            "mean_luma": mean_luma,
            "contrast_std": std_luma,
            "notes": notes,
        }


def main():
    parser = argparse.ArgumentParser(description="Inspect candidate photos for Xiaohongshu covers.")
    parser.add_argument("inputs", nargs="+", help="Image file paths or directories")
    parser.add_argument("--json", action="store_true", help="Output JSON")
    args = parser.parse_args()

    paths = collect_paths(args.inputs)
    if not paths:
        print("No images found.", file=sys.stderr)
        sys.exit(1)

    results = []
    for p in paths:
        try:
            results.append(inspect_one(p))
        except Exception as e:
            results.append({"file": p.name, "path": str(p), "error": str(e)})

    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
        return

    print(f"Inspected {len(results)} photo(s):\n")
    for idx, r in enumerate(results, 1):
        if "error" in r:
            print(f"  {idx:02d}. {r['file']} — ERROR: {r['error']}")
            continue
        flag_str = f" | {', '.join(r['notes'])}" if r["notes"] else ""
        print(
            f"  {idx:02d}. {r['file']} — {r['width']}x{r['height']} "
            f"({r['orientation']}, ratio={r['aspect_ratio']:.2f}, "
            f"luma={r['mean_luma']}, std={r['contrast_std']}){flag_str}"
        )
    print("\nReminder: Visually inspect candidate photos to catch corner platform watermarks and clutter.")


if __name__ == "__main__":
    main()
