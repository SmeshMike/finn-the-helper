"""Мордочка на DSP840: попиксельная отрисовка через пользовательские символы.

Требует DIP в положении Group C + 38400 (включены 2,3,6,7,8,9,10).

    python face_demo.py            — Финн слева, правая половина под текст
    python face_demo.py --emotion happy — стенд одной эмоции (вход-жизнь-выход)
    python face_demo.py --walls round   — стенки головы: round / thin / thick
    python face_demo.py --big      — большое лицо на весь экран, без подписи
    python face_demo.py --wide     — раскладка поменьше, без декора
    python face_demo.py --compact  — компактный квадрат 2x2
    python face_demo.py --preview  — то же в терминале, без железа
    python face_demo.py --bench    — замер реальной частоты кадров
"""
import random
import sys
import time

import serial

from display import Canvas, face, set_ser
from display.anim import MOODS, play
from display.udc import clear, select_cyrillic

PORT = "COM3"
BAUDRATE = 38400
NAME = "Финн"


def _setup(c: Canvas, layout: face.Layout, wall_style: str | None):
    face.draw_walls(layout, wall_style)
    face.draw_label(layout, NAME)
    cur = MOODS["neutral"].expr
    face.draw(c, cur, layout)
    c.place()
    face.set_cheeks(layout, cur.cheeks)
    return cur


def run(c: Canvas, layout: face.Layout, wall_style: str | None = None):
    cur = _setup(c, layout, wall_style)
    mood = MOODS["neutral"]

    while True:
        # Живём в текущем настроении: паузы и случайные жесты.
        until = time.time() + random.uniform(3.0, 6.0)
        while time.time() < until:
            time.sleep(random.uniform(1.2, 3.0))
            cur = play(c, layout, cur, mood.idle(cur))

        nxt = random.choice([m for m in MOODS.values() if m is not mood])
        cur = play(c, layout, cur, nxt.enter(cur))
        face.set_cheeks(layout, nxt.expr.cheeks)
        mood = nxt


def showcase(c: Canvas, layout: face.Layout, name: str,
             wall_style: str | None = None):
    """Стенд одной эмоции: нейтраль -> вход -> немного жизни -> назад, по кругу."""
    cur = _setup(c, layout, wall_style)
    mood = MOODS[name]
    neutral = MOODS["neutral"]

    while True:
        time.sleep(0.8)
        cur = play(c, layout, cur, mood.enter(cur))
        face.set_cheeks(layout, mood.expr.cheeks)
        for _ in range(3):
            time.sleep(random.uniform(0.8, 1.6))
            cur = play(c, layout, cur, mood.idle(cur))
        time.sleep(0.8)
        cur = play(c, layout, cur, neutral.enter(cur))
        face.set_cheeks(layout, neutral.expr.cheeks)


def preview(layout: face.Layout):
    # Окно показа — по занятым знакоместам, с полем в одну ячейку по бокам.
    cols = [col for col, _ in layout.windows]
    x0 = max(0, (min(cols) - 2) * 5)
    x1 = min(100, (max(cols) + 1) * 5)
    if layout.name_at:
        print(f"[подпись «{NAME}» в знакоместе {layout.name_at} — за кадром превью]")
    for name in ("NEUTRAL", "HAPPY", "TENDER", "SAD", "SURPRISED", "ANGRY", "BLINK", "WINK"):
        c = Canvas(layout.windows)
        face.draw(c, getattr(face, name), layout)
        print(f"\n=== {name} ===")
        print(c.to_ascii(x0, x1))


def bench(c: Canvas, layout: face.Layout):
    """Сколько кадров в секунду вытягивает связка «порт + прошивка».

    Гоняем полную перерисовку всех плиток — это худший случай; в живой
    анимации обычно меняются одна-две.
    """
    face.draw(c, face.NEUTRAL, layout)
    c.place()
    frames = 60
    start = time.time()
    for i in range(frames):
        face.draw(c, face.lerp(face.NEUTRAL, face.SURPRISED, (i % 20) / 19), layout)
        c.flush(force=True)
    elapsed = time.time() - start
    print(f"{frames} кадров за {elapsed:.2f} с -> {frames / elapsed:.1f} FPS "
          f"(полная перерисовка {len(c.windows)} плиток)")


if __name__ == "__main__":
    layout = (face.COMPACT if "--compact" in sys.argv else
              face.WIDE if "--wide" in sys.argv else
              face.BIG if "--big" in sys.argv else face.SPLIT)

    wall_style = None
    if "--walls" in sys.argv:
        wall_style = sys.argv[sys.argv.index("--walls") + 1]
        if wall_style not in face.WALL_STYLES:
            raise SystemExit(f"--walls: выбери из {', '.join(face.WALL_STYLES)}")

    emotion = None
    if "--emotion" in sys.argv:
        emotion = sys.argv[sys.argv.index("--emotion") + 1]
        if emotion not in MOODS:
            raise SystemExit(f"--emotion: выбери из {', '.join(MOODS)}")

    if "--preview" in sys.argv:
        preview(layout)
        raise SystemExit

    ser = serial.Serial(PORT, BAUDRATE, bytesize=8, parity="N", stopbits=1, timeout=1)
    set_ser(ser)
    canvas = Canvas(layout.windows)
    try:
        select_cyrillic()   # иначе «Финн» рисуется глифами PC437 (ö¿¡¡)
        clear()
        if "--bench" in sys.argv:
            bench(canvas, layout)
        elif emotion:
            showcase(canvas, layout, emotion, wall_style)
        else:
            run(canvas, layout, wall_style)
    except KeyboardInterrupt:
        print("Пока")
    finally:
        clear()
        ser.close()
