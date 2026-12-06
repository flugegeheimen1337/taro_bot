from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

FONT_CANDIDATES = [
    str(Path(__file__).resolve().parents[1] / "fonts" / "DejaVuSans.ttf"),
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
]


def _font(size: int) -> ImageFont.ImageFont:
    for path in FONT_CANDIDATES:
        if Path(path).exists():
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


def _gradient(width: int, height: int, top: tuple[int, int, int], bottom: tuple[int, int, int]) -> Image.Image:
    overlay = Image.new("RGB", (width, height), top)
    base = Image.new("RGB", (width, height), bottom)
    mask = Image.linear_gradient("L").resize((width, height))
    return Image.composite(base, overlay, mask)


def _wrap(text: str, limit: int) -> list[str]:
    words = text.split()
    lines: list[str] = []
    current = ""
    for word in words:
        trial = word if not current else f"{current} {word}"
        if len(trial) <= limit:
            current = trial
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines[:4]


def render_card(path: Path, title: str, subtitle: str, hue: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    width, height = 360, 560
    top = (28 + (hue % 40), 12, 42 + (hue % 50))
    bottom = (48 + (hue % 30), 16 + (hue % 20), 28)
    image = _gradient(width, height, top, bottom)
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((16, 16, width - 16, height - 16), radius=28, outline=(228, 194, 122), width=3)
    draw.ellipse((130, 70, 230, 170), outline=(228, 194, 122), width=3)
    draw.ellipse((168, 86, 214, 132), fill=(244, 226, 180))
    draw.text((width // 2, 210), "ДЕМО", font=_font(22), fill=(228, 194, 122), anchor="ma")
    y = 270
    for line in _wrap(title, 16):
        draw.text((width // 2, y), line, font=_font(28), fill=(246, 241, 231), anchor="ma")
        y += 36
    y += 12
    for line in _wrap(subtitle, 22):
        draw.text((width // 2, y), line, font=_font(16), fill=(210, 196, 176), anchor="ma")
        y += 22
    image.save(path, "WEBP", quality=76, method=4)


def render_back(path: Path, title: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    width, height = 360, 560
    image = _gradient(width, height, (18, 10, 40), (54, 16, 48))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((18, 18, width - 18, height - 18), radius=26, outline=(228, 194, 122), width=4)
    draw.rounded_rectangle((36, 36, width - 36, height - 36), radius=20, outline=(168, 132, 72), width=1)
    cx, cy = width // 2, 210
    draw.ellipse((cx - 54, cy - 54, cx + 54, cy + 54), outline=(228, 194, 122), width=3)
    draw.polygon([(cx, cy - 70), (cx + 16, cy - 16), (cx, cy), (cx - 16, cy - 16)], fill=(228, 194, 122))
    for offset in (-90, 90):
        draw.regular_polygon((cx + offset, cy + 20, 8), 5, rotation=20, fill=(228, 194, 122))
    draw.text((width // 2, 340), title, font=_font(26), fill=(246, 241, 231), anchor="ma")
    draw.text((width // 2, 390), "рубашка", font=_font(18), fill=(228, 194, 122), anchor="ma")
    image.save(path, "WEBP", quality=76, method=4)
