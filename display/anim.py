"""Анимация эмоций: ключевые кадры, сглаживания, настроения.

Move — «двигайся к такому-то выражению за столько-то секунд с таким-то
сглаживанием». play() проигрывает цепочку Move, интерполируя параметры
Expression; сглаживание back_out даёт перелёт за цель с пружинящим
возвратом (t выходит за 1, lerp экстраполирует).

Mood связывает выражение с характером движения: enter(cur) — как войти в
настроение, idle(cur) — один случайный «жест» жизни внутри него (моргание,
покачивание улыбки, подмигивание...). Оба возвращают список Move.
"""
import random
import time
from dataclasses import dataclass, replace
from typing import Callable

from . import face
from .face import Expression

FPS = 40


# --- сглаживания -----------------------------------------------------------

def linear(t: float) -> float:
    return t

def ease_out(t: float) -> float:
    return 1 - (1 - t) ** 2

def ease_in_out(t: float) -> float:
    return t * t * (3 - 2 * t)

def back_out(t: float, k: float = 2.5) -> float:
    """Перелёт за цель и пружинящий возврат (максимум ~1.1 при k=2.5)."""
    t -= 1
    return 1 + t * t * ((k + 1) * t + k)


@dataclass
class Move:
    target: Expression
    dur: float
    ease: Callable[[float], float] = ease_in_out


def play(c, layout, cur: Expression, moves: list[Move]) -> Expression:
    """Проиграть цепочку движений, вернуть конечное выражение."""
    for m in moves:
        start = time.time()
        while True:
            t = (time.time() - start) / m.dur if m.dur > 0 else 1.0
            if t >= 1.0:
                break
            face.draw(c, face.lerp(cur, m.target, m.ease(t)), layout)
            c.flush()
            time.sleep(1 / FPS)
        face.draw(c, m.target, layout)
        c.flush()
        cur = m.target
    return cur


# --- жесты, общие для всех настроений --------------------------------------

def blink(cur: Expression) -> list[Move]:
    closed = replace(cur, eye_open=0.0)
    return [Move(closed, 0.05, ease_out), Move(cur, 0.08)]


def _basic_enter(target: Expression, dur: float = 0.35):
    def enter(cur: Expression) -> list[Move]:
        return [Move(target, dur)]
    return enter


# --- настроения ------------------------------------------------------------

@dataclass
class Mood:
    name: str
    expr: Expression
    enter: Callable[[Expression], list[Move]]
    idle: Callable[[Expression], list[Move]] = blink


# РАДОСТЬ: большие открытые глаза, без щёк. Вход с отскоком — улыбка и глаза
# перелетают шире нормы и пружинят назад. В простое: моргание, покачивание
# улыбки, изредка подмигивание.

def _happy_enter(cur: Expression) -> list[Move]:
    over = replace(face.HAPPY, mouth_bend=3.0, eye_open=1.2)
    return [
        Move(over, 0.20, ease_out),          # перелёт
        Move(face.HAPPY, 0.14, ease_in_out), # пружинящий возврат
    ]


def _happy_idle(cur: Expression) -> list[Move]:
    r = random.random()
    if r < 0.45:
        return blink(cur)
    if r < 0.80:                             # качнуть улыбкой
        wide = replace(cur, mouth_bend=2.9)
        return [Move(wide, 0.12, ease_out), Move(cur, 0.16)]
    wink = replace(cur, wink=True)           # подмигнуть и подержать
    return [Move(wink, 0.06, ease_out), Move(wink, 0.30, linear), Move(cur, 0.08)]


# УМИЛЕНИЕ: глаза-дуги ^ и румянец. Всё мягкое и небыстрое: улыбка не
# пружинит, а «расцветает», моргания медленные, подмигивание долгое.

def _tender_enter(cur: Expression) -> list[Move]:
    half = replace(face.TENDER, mouth_bend=1.2)
    return [
        Move(half, 0.25, ease_in_out),
        Move(face.TENDER, 0.28, ease_out),   # улыбка доцветает
    ]


def _tender_idle(cur: Expression) -> list[Move]:
    r = random.random()
    if r < 0.5:                              # медленное моргание
        closed = replace(cur, eye_open=0.0)
        return [Move(closed, 0.10, ease_in_out), Move(cur, 0.16)]
    if r < 0.85:                             # тихо качнуть улыбкой
        wide = replace(cur, mouth_bend=2.5)
        return [Move(wide, 0.25, ease_in_out), Move(cur, 0.30)]
    wink = replace(cur, wink=True)           # долгое подмигивание
    return [Move(wink, 0.10, ease_in_out), Move(wink, 0.45, linear), Move(cur, 0.14)]


# Служебное состояние «слушаю» — не в MOODS, чтобы не попадать в случайный
# пул настроений face_demo и в команды: им управляет только ядро Финна.
LISTENING = Mood("listening", face.LISTENING, _basic_enter(face.LISTENING, 0.15))

MOODS = {
    "neutral": Mood("neutral", face.NEUTRAL, _basic_enter(face.NEUTRAL)),
    "happy": Mood("happy", face.HAPPY, _happy_enter, _happy_idle),
    "tender": Mood("tender", face.TENDER, _tender_enter, _tender_idle),
    # Эти три пока входят плавно и в простое только моргают —
    # их характер прорабатывается следующим.
    "sad": Mood("sad", face.SAD, _basic_enter(face.SAD, dur=0.6)),
    "surprised": Mood("surprised", face.SURPRISED, _basic_enter(face.SURPRISED, dur=0.15)),
    "angry": Mood("angry", face.ANGRY, _basic_enter(face.ANGRY, dur=0.2)),
}
