"""Связные трактовки из карточных текстов и шаблонов. LLM не требуется.

Точка расширения: если позже появится LLM_API_URL, сюда можно добавить провайдера,
не меняя сохранение снимка в истории. MVP всегда использует шаблоны.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.services.content import DISCLAIMER

OPENINGS = {
    "love": "В теме отношений карты складываются не в вердикт, а в разговор о том, что уже чувствуется.",
    "career": "В рабочей теме расклад показывает нагрузку и следующий посильный шаг, а не карьерный приговор.",
    "finance": "В денежной теме карты помогают отделить факты от тревоги. Они не обещают доход и не предсказывают потерю.",
    "future": "Ближайшее время здесь — это тенденция, на которую стоит обратить внимание, а не расписание событий.",
    "advice": "Совет дня собран как ориентир для саморефлексии, а не как указание, что именно произойдёт.",
    "question": "Вы не вводили текст вопроса, поэтому расклад отвечает углом зрения: что в ситуации просит внимания.",
    "general": "Общий расклад собирает текущую картину в три спокойных акцента.",
}

BRIDGES = [
    "С этого и начинается прочтение.",
    "Рядом с этим звучит вторая карта.",
    "Третья карта не спорит с первыми, а добавляет ещё один слой.",
]


@dataclass
class PlacedCard:
    name: str
    position: str
    text: str
    advice: str


class TemplateInterpreter:
    def domain_text(self, domain: str, general: str, love: str, finance: str, career: str, advice: str) -> str:
        if domain == "love":
            return love
        if domain == "finance":
            return finance
        if domain == "career":
            return career
        if domain == "advice":
            return advice
        return general

    def compose(self, domain: str, spread_title: str, cards: list[PlacedCard]) -> tuple[str, list[str]]:
        opening = OPENINGS.get(domain, OPENINGS["general"])
        paragraphs = [f"{opening} Тема расклада — «{spread_title}»."]
        per_card: list[str] = []
        for index, card in enumerate(cards):
            bridge = BRIDGES[index] if index < len(BRIDGES) else "Дальше карта уточняет картину."
            piece = (
                f"{bridge} Позиция «{card.position}» открылась картой «{card.name}». {card.text}"
            )
            per_card.append(piece)
            paragraphs.append(piece)
        names = ", ".join(f"«{card.name}»" for card in cards)
        paragraphs.append(
            f"Вместе {names} не складываются в инструкцию. "
            "Они показывают, где вы уже знаете больше, чем успели себе сформулировать, "
            "и где вывод лучше отложить, пока нет фактов."
        )
        if cards:
            paragraphs.append(f"Если оставить себе одну фразу, пусть это будет совет последней карты: {cards[-1].advice}")
        paragraphs.append(DISCLAIMER)
        return "\n\n".join(paragraphs), per_card


interpreter = TemplateInterpreter()
