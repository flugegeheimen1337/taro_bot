from pathlib import Path

from PIL import Image

from app.services.images import render_card


def test_card_image_draws_cyrillic_title(tmp_path: Path):
    target = tmp_path / "three.webp"
    render_card(target, "Тройка пентаклей", "тестовая карта", hue=40)
    assert target.stat().st_size > 6_000
    image = Image.open(target).convert("RGB")
    # Полоса заголовка не должна остаться пустым градиентом.
    bright = 0
    for y in range(270, 310):
        for x in range(40, 320, 2):
            red, green, blue = image.getpixel((x, y))
            if red > 220 and green > 210 and blue > 200:
                bright += 1
    assert bright > 40
