import time
import random

_ser = None
LINE_WIDTH = 20
SCREEN_WIDTH = 40  # 2 строки по 20

def set_ser(ser):
    global _ser
    _ser = ser

def get_ser():
    return _ser

def show_proverbs(proverbs: list[str], duration: float = 5.0, scroll_delay: float = 0.2):
    """
    proverbs    – список поговорок
    duration    – сколько секунд показывать каждую поговорку
    scroll_delay – скорость прокрутки (сек между шагами)
    """
    shuffled = proverbs[:]
    random.shuffle(shuffled)

    for proverb in shuffled:
        if len(proverb) <= 20:
            # Короткая — показываем статично на второй строке
            set_line2(proverb)
            time.sleep(duration)
        else:
            # Длинная — прокручиваем одним проходом
            width = 20
            buf = " " * width + proverb + " " * width
            steps = len(buf) - width + 1

            start = time.time()
            i = 0
            while time.time() - start < duration:
                chunk = buf[i % steps:i % steps + width]
                move_cursor(1, 0)
                write_text(chunk)
                i += 1
                time.sleep(scroll_delay)

def show_static_and_scroll(static_text, scrolling_text, delay=0.2):
    static = static_text.ljust(20)[:20]

    clear_display()

    width = 20
    buf = " " * width + scrolling_text + " " * width

    while True:
        for i in range(len(buf) - width + 1):
            chunk = buf[i:i + width]

            # Всегда заново рисуем обе строки
            move_cursor(0, 0)
            write_text(static)

            move_cursor(1, 0)
            write_text(chunk)

            time.sleep(delay)

def clear_display():
    # CLR: очистка всего экрана, без заставки
    get_ser().write(b'\x0C')  # 0x0C по мануалу DSP840 = Clear Screen [cite:web:4]

def move_cursor(row: int, col: int = 0):
    """Переместить курсор в (row, col), row = 0 или 1, col = 0..19.

    Group C (CD5220): ESC l x y, нумерация с единицы. Раньше здесь был
    ESC = addr — это «выбор периферийного устройства», а не курсор; команда
    молча игнорировалась, и текст ложился на две строки только за счёт
    автопереноса.
    """
    get_ser().write(bytes([0x1B, 0x6C, col + 1, row + 1]))  # ESC 'l' x y

def write_text(text: str):
    get_ser().write(text.encode('cp866'))

def set_line1(text: str):
    """Статический текст в первой строке."""
    line = text.ljust(20)[:20]           # ровно 20 символов
    move_cursor(0, 0)
    write_text(line)

def set_line2(text: str):
    """Статический текст во второй строке."""
    line = text.ljust(20)[:20]
    move_cursor(1, 0)
    write_text(line)

def clear_line(row):
    # Чистим только выбранную строку, не трогая вторую
    move_cursor(row, 0)
    write_text(" " * 20)

def render_frame(line1: str, line2: str):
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
        # сначала пробуем статическую разметку
        if _static_two_lines(text):
            time.sleep(duration)
            return
    else:
        width = LINE_WIDTH
        # статично во второй строке, если влезает целиком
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
            # разбиваем на две строки по 20
            line1 = chunk[:LINE_WIDTH]
            line2 = chunk[LINE_WIDTH:]
            render_frame(line1, line2)
        else:
            render_frame(header, chunk)

        pos = (pos + 1) % steps
        time.sleep(scroll_delay)

def show_proverbs(
    proverbs: list[str],
    static_header: str | None = None,   # None = поговорка занимается обе строки
    duration: float = 5.0,
    scroll_delay: float = 0.1,
):
    shuffled = proverbs[:]
    random.shuffle(shuffled)

    for proverb in shuffled:
        _scroll_two_rows(static_header, proverb, duration, scroll_delay)

def process_text(text):
    print(text)
    _scroll_two_rows(None, text, 5.0, 0.2)

def render_frame(line1: str, line2: str):
    move_cursor(0, 0)
    write_text(line1.ljust(LINE_WIDTH)[:LINE_WIDTH])
    move_cursor(1, 0)
    write_text(line2.ljust(LINE_WIDTH)[:LINE_WIDTH])