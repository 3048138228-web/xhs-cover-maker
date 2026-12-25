"""Typography overlays for the photo renderer. All coordinates use 1242 x 1660."""
import math
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageFilter

STYLES = ("stage", "outing", "sport")


def decorate(im, spec, fallback):
    im = im.convert("RGBA")
    folder = Path.home() / "Library/Fonts"
    fonts = {}
    for role, pattern in [("bold", "*SourceHanSansCN-Bold.ttf"),
                          ("brush", "*行楷.ttf"), ("serif", "SourceHanSerifCN-SemiBold.ttf")]:
        path = spec.get("fonts", {}).get(role) or next(folder.glob(pattern), None)
        fonts[role] = str(Path(path).expanduser()) if path else fallback

    def shade(h, rgb, alpha, end=0):
        mask = Image.new("RGBA", im.size)
        draw = ImageDraw.Draw(mask)
        for y in range(h):
            k = (1-y/h)**1.35 if not end else (y/h)**1.3
            draw.line((0, end+y, 1242, end+y), fill=rgb+(int(alpha*k),))
        im.alpha_composite(mask)

    def label(s, x, y, size, width, color="#fffdf4", role="bold", rot=0,
              stroke=1, center=False, slant=0, max_h=300):
        # Measure the rotated ink, not the advance width. Keep clear of the other line.
        for n in range(size, 53, -3):
            font = ImageFont.truetype(fonts[role], n)
            if font.getlength(s) > width + 110:
                continue
            a = Image.new("RGBA", (1850, 520))
            ImageDraw.Draw(a).text((90, 80), s, font=font, anchor="lt",
                                   fill=color, stroke_width=stroke)
            if slant:
                a = a.transform(a.size, Image.Transform.AFFINE, (1, slant, -65, 0, 1, 0),
                                Image.Resampling.BICUBIC)
            a = a.crop(a.getbbox()).rotate(rot, expand=True, resample=Image.Resampling.BICUBIC)
            if a.width <= width and a.height <= max_h:
                break
        else:
            raise ValueError("请缩短封面文字：" + s)
        if center:
            x -= a.width // 2
        shadow = Image.new("RGBA", a.size)
        shadow.putalpha(a.getchannel("A").point(lambda v: int(v*.46)))
        layer = Image.new("RGBA", im.size)
        layer.alpha_composite(shadow, (x+2, y+7))
        im.alpha_composite(layer.filter(ImageFilter.GaussianBlur(10)))
        im.alpha_composite(a, (x, y))
        return a.width

    def line(points, color, w):
        draw = ImageDraw.Draw(im)
        for i in range(101):
            t = i / 100
            x, y = [sum(z*v for z, v in zip(axis, [(1-t)**2, 2*(1-t)*t, t*t]))
                    for axis in zip(*points)]
            b = w*(.25+.75*math.sin(math.pi*t)**.6)
            draw.ellipse((x-b, y-b, x+b, y+b), fill=color)

    mode = spec["template"]
    main = spec.get("hero_line1", "").strip()
    sub = spec.get("hero_line2", "").strip()
    if not main or len(main) > 10 or len(sub) > 14 or any(ch in main+sub for ch in "\n\r"):
        raise ValueError("主句需要 1–10 字，辅句最多 14 字，行内不换行")
    if mode == "stage":
        shade(735, (34, 13, 5), 150)
        gold = spec.get("accent", "#ffdf76")
        label(main, 621, 132, 246, 1100, gold, "brush", 4, 2, True, max_h=326)
        if sub:
            span = label(sub, 621, 440, 82, 1080, "#fffaf0", "serif", center=True, max_h=96)
            x = 621 + round(span*.046)
            line([(x,549), (x+79,523), (x+190,542)], gold, 5)
    elif mode == "outing":
        shade(720, (2, 50, 47), 195)
        accent = spec.get("accent", "#ffec75")
        if sub:
            label(sub, 87, 119, 114, 1060, max_h=130)
        key = spec.get("highlight", main[:2])
        if not key or not main.startswith(key):
            raise ValueError("highlight 必须是主句开头的关键词")
        size = min(175, 1020//len(main))
        split = 80 + len(key)*size + 13
        label(key, 80, 265, size, size*len(key)+10, accent, stroke=3)
        if main[len(key):]:
            label(main[len(key):], split, 265, size, 1170-split, stroke=3)
        y = 292 + size
        line([(82,y), ((82+split)//2+2,y-39), (split+3,y-17)], accent, 8)
        if spec.get("arrow", False):
            line([(1002,442), (1125,542), (964,716)], "#fffdee", 6)
            line([(964,716), (970,688), (963,640)], "#fffdee", 6)
            line([(964,716), (1000,707), (1044,687)], "#fffdee", 6)
    else:
        off = 0 if len(spec["photos"]) == 2 else 524
        shade(410, (6, 11, 22), 176, 614+off)
        accent = spec.get("accent", "#ffdf49")
        if sub:
            label(sub, 87, 700+off, 74, 1080, accent, stroke=2, slant=.2, max_h=90)
        label(main, 72, 800+off, 172, 907, "#ffffff", stroke=4, slant=.21, max_h=195)
        draw = ImageDraw.Draw(im)
        for j in range(3):
            x = 1001+j*55
            draw.polygon([(x,960+off), (x+40,812+off), (x+76,812+off), (x+36,960+off)],
                         fill=[accent, accent, "#ff5945"][j])
    return im.convert("RGB")
