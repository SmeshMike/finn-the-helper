import time
import random

import serial

PORT = "COM3"
BAUDRATE = 38400

LINE_WIDTH = 20
SCREEN_WIDTH = 40  # 2 строки по 20

ser = None

proverbs = [
    "Чем дороже дача, gimme gimme acha acha",
    "Шла Саша по шоссе, а водитель виноват...",
    "Чем дальше в лес, ох бля, зря я туда полез",
    "Время не птица, твои слова водица",
    "Кто не работает, тот отдыхает",
    "Друг познается в очке",
    "Левый - боковой, правый - сигма бой",
    "Терпение и труд, все перекур",
    "Искал медь, насрал медведь",
    "Жизнь одна, а дота 2, отца тоже 2",
    "В здоровом теле - здоровый нож",
    "Что сердцу натужно, то нахуй не нужно",
    "Полетели из пизды тефтели",
    "То конь устал, то хуй не встал",
    "Дареному коню в зубы летит молоток",
]


def clear_display():
    """Очистить весь экран (DSP840: 0x0C = Clear Screen)."""
    ser.write(b"\x0C")


def move_cursor(row: int, col: int = 0):
    """Переместить курсор в (row, col), row = 0 или 1, col = 0..19."""
    addr = row * 20 + col                    # линейная адресация 1..40
    ser.write(b"\x1B\x3D" + bytes([addr]))   # ESC '=' addr


def write_text(text: str):
    ser.write(text.encode("cp866"))


def render_frame(line1: str, line2: str):
    """Отрисовать обе строки целиком, дополняя/обрезая до 20 символов."""
    move_cursor(0, 0)
    write_text(line1.ljust(LINE_WIDTH)[:LINE_WIDTH])
    move_cursor(1, 0)
    write_text(line2.ljust(LINE_WIDTH)[:LINE_WIDTH])


def _static_two_lines(text: str) -> bool:
    """
    Пытаемся разместить text статически на двух строках по 20,
    перенося по пробелу. Возвращает True, если получилось.
    """
    text = text.strip()
    if len(text) <= LINE_WIDTH:
        # Вся поговорка влезает в первую строку
        render_frame(text, "")
        return True
    if len(text) > SCREEN_WIDTH:
        return False  # даже по длине не помещается

    # Ищем пробел для переноса так, чтобы обе части <= 20
    split_pos = text.rfind(" ", 0, LINE_WIDTH + 1)
    if split_pos == -1:
        return False

    line1 = text[:split_pos]
    line2 = text[split_pos + 1:]
    if len(line2) > LINE_WIDTH:
        return False

    render_frame(line1, line2)
    return True


def _scroll_two_rows(header: str | None, text: str, duration: float, scroll_delay: float):
    """
    Если header is None: скролл по обеим строкам (ширина 40).
    Если header задан: первая строка статична, скролл только во второй (ширина 20).
    """
    if header is None:
        width = SCREEN_WIDTH
        # Сначала пробуем статическую разметку
        if _static_two_lines(text):
            time.sleep(duration)
            return
    else:
        width = LINE_WIDTH
        # Статично во второй строке, если влезает целиком
        if len(text) <= LINE_WIDTH:
            start = time.time()
            while time.time() - start < duration:
                render_frame(header, text)
                time.sleep(scroll_delay)
            return

    # Дальше — режим бегущей строки до истечения duration
    buf = " " * width + text + " " * width
    steps = len(buf) - width + 1

    start = time.time()
    pos = 0
    while time.time() - start < duration:
        chunk = buf[pos:pos + width]
        if header is None:
            # Разбиваем на две строки по 20
            render_frame(chunk[:LINE_WIDTH], chunk[LINE_WIDTH:])
        else:
            render_frame(header, chunk)

        pos = (pos + 1) % steps
        time.sleep(scroll_delay)


def show_proverbs(
    proverbs: list[str],
    static_header: str | None = None,   # None = поговорка занимает обе строки
    duration: float = 5.0,
    scroll_delay: float = 0.1,
):
    shuffled = proverbs[:]
    random.shuffle(shuffled)

    for proverb in shuffled:
        _scroll_two_rows(static_header, proverb, duration, scroll_delay)


def process_text(text: str):
    print(text)
    _scroll_two_rows(None, text, 5.0, 0.2)


if __name__ == "__main__":
    from RealtimeSTT import AudioToTextRecorder

    start = time.time()
    try:
        recorder = AudioToTextRecorder(
            model="base",                # размер модели
            language="en",               # язык (уберите для автодетекта)
            device="cpu",                # "cuda" если есть NVIDIA GPU
            enable_realtime_transcription=True,
            realtime_model_type="base",  # быстрая модель для live-режима
            input_device_index=1,
        )
        print("Говорите...")
        ser = serial.Serial(PORT, BAUDRATE, bytesize=8, parity="N", stopbits=1, timeout=1)
        try:
            while True:
                recorder.text(process_text)
        except KeyboardInterrupt:
            print("\nОстановлено.")
    finally:
        print("Result:", time.time() - start)
        if ser is not None:
            clear_display()
            ser.close()
