"""Ядро Финна: дисплей, настроения, режим слушания, главный цикл.

Эмоции (настроения, анимации, отклики) — часть ядра; скиллы дергают их
через интерфейс: set_mood / say / set_background.

Поле статуса (правая половина, вторая строка) делится по приоритету:
    отклик say() > фон скилла (отсчёт таймера) > «слушает» до первой команды.

Режим слушания: услышав имя без команды, Финн делает внимательное лицо и
гоняет пиксель по периметру квадрата 5x5 на «лбу» — свободной плитке между
глазами. Через cfg.wake_window секунд без команды возвращается в нейтраль.
"""
import logging
import queue
import random
import time

from display import Canvas, face
from display.anim import LISTENING, MOODS, Move, play
from display.canvas import cell_box
from display.display import write_text
from display.udc import cursor

from .config import Config
from . import nlu

log = logging.getLogger("finn.core")

NAME = "Финн"
TITLE_AT = (12, 1)          # верхняя строка правой половины («таймер»)
STATUS_AT = (12, 2)         # нижняя — отклики и обратный отсчёт
STATUS_W = 9
RUNNER_PERIOD = 0.08        # шаг бегающего пикселя
# Периметр квадрата 5x5 по часовой стрелке (внутри плитки «лба»).
RUNNER_PATH = ([(x, 0) for x in range(5)] + [(4, y) for y in range(1, 5)]
               + [(x, 4) for x in range(3, -1, -1)] + [(0, y) for y in range(3, 0, -1)])

# Отклики на эмоции. Без символов ! " # $ % — эти коды заняты
# пиксельными плитками и нарисуют куски лица.
ACK = {
    "neutral": "спокоен",
    "happy": "радуюсь",
    "tender": "умиляюсь",
    "sad": "грущу",
    "angry": "злюсь",
    "surprised": "удивлён",
}


class Finn:
    def __init__(self, cfg: Config, skills, layout: face.Layout = face.SPLIT):
        self.cfg = cfg
        self.skills = skills
        self.layout = layout
        self.canvas = Canvas(layout.windows)
        self.mood = MOODS["neutral"]
        self.cur = self.mood.expr

        self._transient_until = 0.0     # пока в будущем — статус занят say()
        self._background: str | None = None
        self._shown_status: str | None = None
        self._title: str | None = None
        self._shown_title = ""          # на старте верхнюю строку занимает имя
        self._first_command_done = False

        self._listening_until = 0.0
        self._runner_i = 0
        self._runner_next = 0.0

        self._next_gesture = time.time() + random.uniform(1.2, 3.0)

    # --- интерфейс для скиллов ------------------------------------------

    def say(self, text: str, hold: float = 5.0):
        """Короткий отклик в поле статуса; через hold секунд поле вернётся
        фону (отсчёту) или очистится."""
        log.debug("отклик: %r на %.1f с", text, hold)
        self._draw_status(text)
        self._transient_until = time.time() + hold

    def set_background(self, text: str | None):
        """Фоновый текст поля статуса (отсчёт таймера). Рисуется, когда нет
        активного отклика, и только при изменении."""
        self._background = text

    def set_title(self, text: str | None):
        """Титул в верхней строке правой половины («таймер» над отсчётом)."""
        self._title = text

    def set_mood(self, mood_id: str, announce: bool = False):
        """Сменить настроение с анимацией входа. Вызов гасит режим слушания."""
        self._listening_until = 0.0
        self.mood = MOODS[mood_id]
        log.info("настроение: %s", mood_id)
        self.cur = play(self.canvas, self.layout, self.cur, self.mood.enter(self.cur))
        face.set_cheeks(self.layout, self.mood.expr.cheeks)
        if announce:
            self.say(ACK[mood_id])
        self._next_gesture = time.time() + random.uniform(1.5, 3.0)

    # --- жизненный цикл --------------------------------------------------

    def run(self, texts: queue.Queue):
        self._setup()
        log.info("главный цикл запущен")
        while True:
            try:
                text = texts.get(timeout=0.05)
            except queue.Empty:
                text = None
            if text:
                self._handle(text)
            for skill in self.skills:
                skill.tick(self)
            self._listening_tick()
            self._status_tick()
            self._gesture_tick()

    # --- обработка фраз --------------------------------------------------

    def _handle(self, text: str):
        utt = nlu.parse(text)
        log.info("распознано: %r (wake=%s)", text, utt.wake)

        woke = (not self.cfg.require_name) or utt.wake
        if not (woke or self._listening_active()):
            log.debug("без обращения и вне окна слушания — пропускаю")
            return

        for skill in self.skills:
            command = skill.match(utt)
            if command is None:
                continue
            log.info("скилл %s: %s", skill.name, command)
            self._exit_listening()
            skill.execute(self, command)
            for other in self.skills:
                if other is not skill:
                    other.on_other_command(self)
            if not self._first_command_done:
                # Вся надпись «Финн слушает» освобождает правую половину.
                self._first_command_done = True
                self._clear_name()
                self._shown_status = None
            return

        # Имя прозвучало, а команды нет — Финн переходит в режим слушания.
        if utt.wake:
            self._enter_listening()

    # --- режим слушания --------------------------------------------------

    def _listening_active(self) -> bool:
        return time.time() < self._listening_until

    def _enter_listening(self):
        log.info("слушаю: жду команду %.1f с", self.cfg.wake_window)
        self._listening_until = time.time() + self.cfg.wake_window
        self._runner_i = 0
        self.cur = play(self.canvas, self.layout, self.cur, LISTENING.enter(self.cur))
        face.set_cheeks(self.layout, False)

    def _exit_listening(self):
        """Тихо вернуть лицо текущему настроению (без анимации входа-объявления)."""
        if not self._listening_active() and self._listening_until == 0.0:
            return
        self._listening_until = 0.0
        self.cur = play(self.canvas, self.layout, self.cur,
                        [Move(self.mood.expr, 0.15)])

    def _listening_tick(self):
        if self._listening_until == 0.0:
            return
        if not self._listening_active():
            log.info("команды не дождался — возвращаюсь в нейтраль")
            self.set_mood("neutral")      # сбрасывает listening и пиксель
            return
        now = time.time()
        if now < self._runner_next:
            return
        self._runner_next = now + RUNNER_PERIOD
        face.draw(self.canvas, face.LISTENING, self.layout)
        x0, y0, _, _ = cell_box(*self.layout.extra[0])
        dx, dy = RUNNER_PATH[self._runner_i % len(RUNNER_PATH)]
        self._runner_i += 1
        self.canvas.set(x0 + dx, y0 + dy)
        self.canvas.flush()

    # --- дисплей ---------------------------------------------------------

    def _clear_name(self):
        if self.layout.name_at:
            cursor(*self.layout.name_at)
            write_text(" " * len(NAME))

    def _setup(self):
        face.draw_walls(self.layout, self.cfg.wall_style)
        face.draw_label(self.layout, NAME)
        face.draw(self.canvas, self.cur, self.layout)
        self.canvas.place()
        face.set_cheeks(self.layout, self.cur.cheeks)
        self._status_tick()               # покажет «слушает»

    def _draw_field(self, at: tuple[int, int], text: str):
        cursor(*at)
        write_text(text.center(STATUS_W)[:STATUS_W])

    def _draw_status(self, text: str):
        self._draw_field(STATUS_AT, text)

    def _status_tick(self):
        # Титул: пока он пуст и не был нарисован — строку не трогаем,
        # на старте там живёт имя «Финн».
        title = self._title or ""
        if title != self._shown_title:
            self._draw_field(TITLE_AT, title)
            self._shown_title = title

        if self._transient_until:
            if time.time() < self._transient_until:
                return                     # поле занято откликом
            self._transient_until = 0.0
            self._shown_status = None
        if self._background is not None:
            base = self._background
        elif not self._first_command_done:
            base = "слушает"              # вместе с именем: «Финн слушает»
        else:
            base = ""
        if base != self._shown_status:
            self._draw_status(base)
            self._shown_status = base

    def _gesture_tick(self):
        if self._listening_active():
            return                         # в режиме слушания жестов нет
        if time.time() >= self._next_gesture:
            self.cur = play(self.canvas, self.layout, self.cur,
                            self.mood.idle(self.cur))
            self._next_gesture = time.time() + random.uniform(1.2, 3.0)
