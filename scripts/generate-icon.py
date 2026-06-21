from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter


ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"
BUILD = ROOT / "build"


def rounded_rect_mask(size: int, radius: int) -> Image.Image:
    mask = Image.new("L", (size, size), 0)
    d = ImageDraw.Draw(mask)
    d.rounded_rectangle((0, 0, size - 1, size - 1), radius=radius, fill=255)
    return mask


def paste_shadow(base: Image.Image, layer: Image.Image, xy: tuple[int, int], blur: int, alpha: int) -> None:
    shadow = Image.new("RGBA", layer.size, (0, 0, 0, alpha))
    shadow.putalpha(layer.getchannel("A"))
    shadow = shadow.filter(ImageFilter.GaussianBlur(blur))
    base.alpha_composite(shadow, (xy[0], xy[1] + blur // 2))
    base.alpha_composite(layer, xy)


def make_photo(size: tuple[int, int], hue_shift: int, front: bool = False) -> Image.Image:
    w, h = size
    img = Image.new("RGBA", size, (0, 0, 0, 0))
    mask = Image.new("L", size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w - 1, h - 1), radius=42, fill=255)

    bg = Image.new("RGBA", size)
    px = bg.load()
    for y in range(h):
        for x in range(w):
            t = (x / w * 0.45 + y / h * 0.55)
            r = int(102 + 60 * (1 - t))
            g = int(214 - 48 * t)
            b = int(196 - 76 * t)
            px[x, y] = (max(0, min(255, r + hue_shift)), g, b, 255)
    bg.putalpha(mask)
    img.alpha_composite(bg)

    d = ImageDraw.Draw(img, "RGBA")
    mountains = [
        [(0, h), (0, int(h * 0.74)), (int(w * 0.28), int(h * 0.58)), (int(w * 0.54), h)],
        [(int(w * 0.12), h), (int(w * 0.43), int(h * 0.63)), (int(w * 0.74), h)],
        [(int(w * 0.45), h), (int(w * 0.78), int(h * 0.60)), (w, int(h * 0.78)), (w, h)],
    ]
    colors = [(0, 92, 84, 210), (26, 127, 113, 185), (42, 151, 132, 205)]
    for poly, color in zip(mountains, colors):
        d.polygon(poly, fill=color)
    d.ellipse((int(w * 0.42), int(h * 0.47), int(w * 0.58), int(h * 0.68)), fill=(255, 248, 226, 245))
    if front:
        line = (255, 253, 240, 230)
        lw = 12
        d.line((int(w * 0.15), int(h * 0.22), int(w * 0.22), int(h * 0.22)), fill=line, width=lw)
        d.line((int(w * 0.15), int(h * 0.22), int(w * 0.15), int(h * 0.32)), fill=line, width=lw)
        d.line((int(w * 0.83), int(h * 0.22), int(w * 0.76), int(h * 0.22)), fill=line, width=lw)
        d.line((int(w * 0.83), int(h * 0.22), int(w * 0.83), int(h * 0.32)), fill=line, width=lw)
        d.line((int(w * 0.15), int(h * 0.76), int(w * 0.22), int(h * 0.76)), fill=line, width=lw)
        d.line((int(w * 0.15), int(h * 0.76), int(w * 0.15), int(h * 0.66)), fill=line, width=lw)
        points = [
            (int(w * 0.46), int(h * 0.29)),
            (int(w * 0.55), int(h * 0.22)),
            (int(w * 0.60), int(h * 0.36)),
            (int(w * 0.51), int(h * 0.46)),
        ]
        d.line(points + [points[0]], fill=(255, 253, 238, 210), width=5)
        for x, y in points:
            d.ellipse((x - 12, y - 12, x + 12, y + 12), fill=(255, 255, 246, 255))

    border = Image.new("RGBA", size, (0, 0, 0, 0))
    bd = ImageDraw.Draw(border)
    bd.rounded_rectangle((0, 0, w - 1, h - 1), radius=42, outline=(255, 253, 244, 255), width=28)
    bd.rounded_rectangle((19, 19, w - 20, h - 20), radius=24, outline=(246, 242, 230, 210), width=4)
    img.alpha_composite(border)
    return img


def main() -> None:
    ASSETS.mkdir(exist_ok=True)
    BUILD.mkdir(exist_ok=True)
    size = 1024
    icon = Image.new("RGBA", (size, size), (0, 0, 0, 0))

    shadow = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    sd.rounded_rectangle((100, 100, 924, 924), radius=148, fill=(0, 0, 0, 80))
    shadow = shadow.filter(ImageFilter.GaussianBlur(28))
    icon.alpha_composite(shadow)

    bg = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    mask = rounded_rect_mask(size, 150)
    grad = Image.new("RGBA", (size, size))
    px = grad.load()
    for y in range(size):
        for x in range(size):
            t = y / size
            edge = abs(x - size / 2) / (size / 2)
            r = int(253 - 70 * t - 14 * edge)
            g = int(248 - 8 * t)
            b = int(229 + 12 * t)
            px[x, y] = (r, g, b, 255)
    grad.putalpha(mask)
    bg.alpha_composite(grad)
    d = ImageDraw.Draw(bg, "RGBA")
    d.rounded_rectangle((18, 18, size - 19, size - 19), radius=142, outline=(255, 255, 255, 155), width=8)
    d.arc((180, 150, 880, 890), start=198, end=338, fill=(255, 255, 255, 95), width=26)
    for angle in (25, 82, 146, 214, 288):
        cx, cy, r = 512, 514, 355
        x = cx + math.cos(math.radians(angle)) * r
        y = cy + math.sin(math.radians(angle)) * r
        d.line((cx, cy, x, y), fill=(255, 255, 255, 80), width=12)
    icon.alpha_composite(bg)

    back = make_photo((570, 420), -12)
    mid = make_photo((590, 440), 8)
    front = make_photo((620, 460), 0, True)
    back = back.rotate(-13, expand=True, resample=Image.Resampling.BICUBIC)
    mid = mid.rotate(-5, expand=True, resample=Image.Resampling.BICUBIC)
    paste_shadow(icon, back, (190, 335), 18, 80)
    paste_shadow(icon, mid, (282, 275), 16, 70)
    paste_shadow(icon, front, (265, 330), 20, 90)

    glow = Image.new("RGBA", (310, 310), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow, "RGBA")
    gd.ellipse((15, 15, 295, 295), fill=(255, 224, 120, 95))
    glow = glow.filter(ImageFilter.GaussianBlur(18))
    icon.alpha_composite(glow, (620, 620))

    badge = Image.new("RGBA", (260, 260), (0, 0, 0, 0))
    bd = ImageDraw.Draw(badge, "RGBA")
    bd.ellipse((12, 12, 248, 248), fill=(0, 165, 142, 255), outline=(238, 199, 116, 255), width=12)
    bd.ellipse((24, 24, 236, 236), outline=(255, 250, 228, 170), width=4)
    bd.line((82, 134, 122, 176, 188, 94), fill=(255, 255, 249, 255), width=28, joint="curve")
    badge_shadow = Image.new("RGBA", badge.size, (0, 0, 0, 80))
    badge_shadow.putalpha(badge.getchannel("A"))
    badge_shadow = badge_shadow.filter(ImageFilter.GaussianBlur(10))
    icon.alpha_composite(badge_shadow, (673, 664))
    icon.alpha_composite(badge, (665, 650))

    icon.save(ASSETS / "icon.png")


if __name__ == "__main__":
    main()
