from pathlib import Path

from PIL import Image

from app.catalog import gypsy_cards, tarot_cards
from app.services.images import render_card
from app.services.seed import ASSETS


def test_every_card_has_an_illustration():
    for deck, cards in (("tarot", tarot_cards()), ("gypsy", gypsy_cards())):
        for card in cards:
            path = ASSETS / deck / f"{card['slug']}.webp"
            assert path.is_file() and path.stat().st_size > 10_000, card["slug"]
    for slug in ("tarot", "gypsy"):
        back = ASSETS / "backs" / f"{slug}.webp"
        assert back.is_file() and back.stat().st_size > 10_000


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
