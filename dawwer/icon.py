"""The app icon, drawn in code: a magnifier over lines of text."""

from PIL import Image, ImageDraw

INK = (31, 42, 68)
ACCENT = (255, 207, 92)


def make_icon(size: int = 256) -> Image.Image:
    s = 4
    big = size * s
    image = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    d = ImageDraw.Draw(image)
    d.rounded_rectangle([0, 0, big - 1, big - 1], radius=big * 0.22, fill=INK)
    line = round(big * 0.05)
    for i, length in enumerate((0.56, 0.44, 0.50)):
        y = big * (0.27 + i * 0.12)
        d.rounded_rectangle([big * 0.20, y, big * (0.20 + length), y + line], radius=line / 2, fill=(255, 255, 255, 110))
    cx, cy, r = big * 0.53, big * 0.56, big * 0.18
    ring = round(big * 0.065)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=INK)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=ACCENT, width=ring)
    d.line([(cx + r * 0.72, cy + r * 0.72), (big * 0.82, big * 0.85)], fill=ACCENT, width=ring)
    d.ellipse([big * 0.82 - ring / 2, big * 0.85 - ring / 2, big * 0.82 + ring / 2, big * 0.85 + ring / 2], fill=ACCENT)
    return image.resize((size, size), Image.Resampling.LANCZOS)


if __name__ == "__main__":
    import sys

    make_icon(256).save(sys.argv[1] if len(sys.argv) > 1 else "icon.ico",
                        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
