"""Скилл вызова эмоций. Сами эмоции (настроения, анимации, отклики) живут
в ядре Финна и движке лица — здесь только сопоставление слов с ними."""
import logging

from ..nlu import Utterance, word_hits
from .base import Skill

log = logging.getLogger("finn.skills.emotions")

STEMS = {
    "neutral": ("споко", "успоко", "нейтрал", "расслаб", "отдохн", "выдохн"),
    "happy": ("раду", "радос", "весел", "улыб"),
    "tender": ("умил", "милот", "няш"),
    "sad": ("груст", "печал", "плач", "тоск"),
    "angry": ("злис", "разозл", "серди", "гнев", "бесис", "злой", "злоб"),
    "surprised": ("удив", "изум", "сюрприз", "поража"),
}


class EmotionsSkill(Skill):
    name = "emotions"

    def match(self, utt: Utterance) -> str | None:
        for mood, stems in STEMS.items():
            if any(word_hits(w, stems) for w in utt.words):
                return mood
        return None

    def execute(self, finn, mood_id: str) -> None:
        log.info("эмоция: %s", mood_id)
        finn.set_mood(mood_id, announce=True)
