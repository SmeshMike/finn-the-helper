"""Разбор распознанной речи: нормализация, пробуждение по имени,
нечёткое сопоставление корней.

Жёстких ключей нет: слово считается совпавшим с корнем, если корень входит
в него подстрокой (закрывает приставочные формы: «порадуйся», «разозлись»)
либо нечётко совпадает со скользящим окном слова — см. fuzzy().
"""
import difflib
import re
from dataclasses import dataclass

MATCH_THRESHOLD = 0.7


@dataclass
class Utterance:
    """Распознанная фраза, подготовленная для скиллов."""
    raw: str
    words: list[str]
    wake: bool              # прозвучало ли обращение к Финну


def normalize(text: str) -> str:
    text = text.lower().replace("ё", "е")
    return re.sub(r"[^а-я0-9 ]+", " ", text)   # цифры нужны таймеру


def fuzzy(word: str, stem: str) -> bool:
    """Нечёткое совпадение корня со скользящими окнами слова.

    Сравнение корня с целым словом (difflib «в лоб») штрафует длинные слова:
    честная ослышка «удевляйся» не добирает порога, зато короткий «лист»
    липнет к «злис». Поэтому сравниваем окна длиной с корень, и у окна
    должны совпадать крайние буквы корня: ослышки ASR обычно коверкают
    середину слова («удЕвляйся»), а не края. Это отсекает и «лист» ~ «злис»
    (л != з), и «сердц» ~ «серди» (ц != и).
    """
    n = len(stem)
    windows = [word[i:i + n] for i in range(max(1, len(word) - n + 1))]
    return any(
        w[0] == stem[0] and w[-1] == stem[-1]
        and difflib.SequenceMatcher(None, w, stem).ratio() >= MATCH_THRESHOLD
        for w in windows
    )


def word_hits(word: str, stems: tuple[str, ...]) -> bool:
    return any(s in word or fuzzy(word, s) for s in stems)


# Хвост имени с оторванным началом: ASR глотает глухую «Ф» на старте фразы,
# и «Финн» превращается в «ин»/«Аин» (видно по finn.log). Не больше одной
# буквы перед «ин», поэтому «один», «камин», «магазин» не подходят.
_CLIPPED_NAME = re.compile(r"[а-я]?инн?[ауыое]?")


def match_wake(words: list[str]) -> bool:
    if not words:
        return False
    if any(w.startswith("фин") or fuzzy(w, "финн") or fuzzy(w, "фим")
           for w in words):
        return True
    # Искажённое имя принимаем только ПЕРВЫМ словом: именно начало фразы
    # страдает — ASR либо глотает «Ф» («ин», «Аин»), либо приклеивает к
    # имени протезный звук («Афина», «Сфина»). Протез — не больше одной
    # буквы, поэтому «фин» должно начинаться не дальше второй буквы слова:
    # это отсекает «дельфинов» и прочие слова с «фин» в середине.
    first = words[0]
    return 0 <= first.find("фин") <= 1 or bool(_CLIPPED_NAME.fullmatch(first))


def parse(text: str) -> Utterance:
    words = normalize(text).split()
    return Utterance(raw=text, words=words, wake=match_wake(words))
