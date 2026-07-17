"""Скилл таймера: постановка голосом, обратный отсчёт в поле статуса,
скрытие при других командах и возврат по «Финн, верни таймер»."""
import logging
import math
import re
import time

from ..nlu import Utterance, fuzzy
from .base import Skill

log = logging.getLogger("finn.skills.timer")

NUM_WORDS = {
    "один": 1, "одна": 1, "одну": 1, "два": 2, "две": 2, "три": 3,
    "четыре": 4, "пять": 5, "шесть": 6, "семь": 7, "восемь": 8, "девять": 9,
    "десять": 10, "одиннадцать": 11, "двенадцать": 12, "тринадцать": 13,
    "четырнадцать": 14, "пятнадцать": 15, "шестнадцать": 16,
    "семнадцать": 17, "восемнадцать": 18, "девятнадцать": 19,
    "двадцать": 20, "тридцать": 30, "сорок": 40, "пятьдесят": 50,
    "шестьдесят": 60, "семьдесят": 70, "восемьдесят": 80, "девяносто": 90,
    "сто": 100,
}
CANCEL_STEMS = ("отмен", "сброс", "стоп", "убер", "выключ")
SHOW_STEMS = ("верн", "возобнов", "покаж", "выведи")
START_STEMS = ("постав", "заведи", "запусти", "засеки")


# «на 14 часов» ASR записывает как «14:00» (форма времени суток), а
# нормализация выбросила бы двоеточие, превратив это в 14 минут — поэтому
# форму Ч:ММ ловим по сырому тексту до нормализации.
_CLOCK = re.compile(r"(\d{1,2})[:.](\d{2})")


def parse_clock(raw: str) -> float | None:
    m = _CLOCK.search(raw)
    if not m:
        return None
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60


def parse_duration(words: list[str]) -> float | None:
    """Длительность из фразы: «на пять минут», «полтора часа», «на 90»,
    «час двадцать». Числительные складываются («двадцать пять»), число без
    единицы считается минутами."""
    total, num = 0.0, 0.0
    for w in words:
        if w == "полчаса":
            total += 1800
        elif w == "полминуты":
            total += 30
        elif w in ("полтора", "полторы"):
            num += 1.5
        elif w.isdigit():
            num += float(w)
        elif w in NUM_WORDS:
            num += NUM_WORDS[w]
        elif w.startswith("час"):
            total += (num or 1) * 3600
            num = 0.0
        elif w.startswith("минут"):
            total += (num or 1) * 60
            num = 0.0
        elif w.startswith("секунд"):
            total += (num or 1)
            num = 0.0
    total += num * 60
    return total or None


def format_remaining(seconds: float) -> str:
    s = int(math.ceil(seconds))
    h, m, sec = s // 3600, (s % 3600) // 60, s % 60
    return f"{h}:{m:02d}:{sec:02d}" if h else f"{m:02d}:{sec:02d}"


class TimerSkill(Skill):
    name = "timer"

    def __init__(self):
        self.end: float | None = None
        self.visible = False

    # --- разбор ---------------------------------------------------------

    def match(self, utt: Utterance) -> tuple[str, float | None] | None:
        words = utt.words
        if not any(w.startswith("тайм") or fuzzy(w, "таймер") for w in words):
            return None
        if any(w.startswith(s) for w in words for s in CANCEL_STEMS):
            return ("cancel", None)
        if any(w.startswith(s) for w in words for s in SHOW_STEMS):
            return ("show", None)
        duration = parse_clock(utt.raw) or parse_duration(words)
        if duration:
            return ("start", duration)
        if any(w.startswith(s) for w in words for s in START_STEMS):
            return ("start", None)      # «поставь таймер» без времени
        return ("show", None)           # просто «Финн, таймер»

    # --- выполнение -----------------------------------------------------

    def execute(self, finn, command: tuple[str, float | None]) -> None:
        kind, seconds = command
        if kind == "start" and seconds:
            self.end = time.time() + seconds
            self.visible = True
            log.info("старт на %s", format_remaining(seconds))
            # Отклика не нужно: титул «таймер» и отсчёт появляются сразу.
        elif kind == "start":
            log.info("старт без времени — переспрашиваю")
            finn.say("сколько")
        elif kind == "cancel":
            self.end = None
            self.visible = False
            log.info("отменён")
            finn.say("отменил")
        elif self._running():           # show
            self.visible = True
            log.info("показываю отсчёт")
        else:
            log.info("просят показать, но таймер не идёт")
            finn.say("не идёт")

    def tick(self, finn) -> None:
        if self.end is not None and time.time() >= self.end:
            self.end = None
            self.visible = False
            log.info("время вышло")
            finn.set_mood("surprised")
            finn.say("время", hold=8.0)
            finn.set_title(None)
            finn.set_background(None)
            return
        if self._running() and self.visible:
            finn.set_title("таймер")
            finn.set_background(format_remaining(self.end - time.time()))
        else:
            finn.set_title(None)
            finn.set_background(None)

    def on_other_command(self, finn) -> None:
        # Эмоция (или другой скилл) забирает поле статуса; отсчёт продолжает
        # идти скрытно, вернуть его — «Финн, верни таймер».
        if self.visible:
            log.debug("отсчёт скрыт другой командой")
        self.visible = False

    def _running(self) -> bool:
        return self.end is not None and time.time() < self.end
