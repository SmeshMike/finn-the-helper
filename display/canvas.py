"""Пиксельный холст поверх знакомест дисплея.

Дисплей адресует только знакоместа, а пользовательских символов прошивка
держит ровно пять (probe3/probe5: лимит жёсткий, выживают первые пять,
коды только 0x20..0x7E, пакет-диапазон не работает — шлём по одному).

Модель: виртуальная плоскость во весь экран (100x14 пикселей), рисовать
можно где угодно, но видны только «окна» 5x7, поставленные на знакоместа.

Окон может быть БОЛЬШЕ пяти: лимит — пять уникальных рисунков в кадре.
flush() сам склеивает одинаковые плитки в один слот (оба глаза — один
символ), а пустые плитки печатает встроенным пробелом, не тратя слотов.
"""
from .udc import CHAR_W, CHAR_H, UDC_SLOTS, SLOT_CODES, define_char, enable_udc, cursor
from .display import get_ser

SCREEN_COLS, SCREEN_ROWS = 20, 2
PLANE_W = SCREEN_COLS * CHAR_W      # 100
PLANE_H = SCREEN_ROWS * CHAR_H      # 14

_BLANK = (0,) * CHAR_W
_SPACE = 0x20


def cell_box(col: int, row: int) -> tuple[int, int, int, int]:
    """Область плоскости, которую занимает знакоместо (col, row), нумерация с 1."""
    x0 = (col - 1) * CHAR_W
    y0 = (row - 1) * CHAR_H
    return x0, y0, x0 + CHAR_W - 1, y0 + CHAR_H - 1


class Canvas:
    def __init__(self, windows: list[tuple[int, int]]):
        """windows — знакоместа (col, row), в которых живут пиксели."""
        self.windows = list(windows)
        self.px = [[0] * PLANE_W for _ in range(PLANE_H)]
        self._slot_patterns: list[tuple | None] = [None] * UDC_SLOTS
        self._cell_codes: list[int | None] = [None] * len(self.windows)

    # --- рисование по плоскости -----------------------------------------

    def clear(self):
        for row in self.px:
            for x in range(PLANE_W):
                row[x] = 0

    def set(self, x: int, y: int, on: int = 1):
        if 0 <= x < PLANE_W and 0 <= y < PLANE_H:
            self.px[y][x] = 1 if on else 0

    def hline(self, x0: int, x1: int, y: int, on: int = 1):
        for x in range(min(x0, x1), max(x0, x1) + 1):
            self.set(x, y, on)

    def vline(self, x: int, y0: int, y1: int, on: int = 1):
        for y in range(min(y0, y1), max(y0, y1) + 1):
            self.set(x, y, on)

    def rect(self, x0: int, y0: int, x1: int, y1: int, on: int = 1):
        for y in range(min(y0, y1), max(y0, y1) + 1):
            self.hline(x0, x1, y, on)

    def curve(self, x0: int, x1: int, y: int, bend: float, on: int = 1):
        """Дуга от x0 до x1 на уровне y. bend > 0 — концы вверх (улыбка),
        bend < 0 — концы вниз (грусть), 0 — прямая."""
        span = max(1, (x1 - x0) / 2)
        cx = (x0 + x1) / 2
        for x in range(x0, x1 + 1):
            t = (x - cx) / span                  # -1..1 от центра к краям
            self.set(x, y - round(bend * t * t), on)

    # --- вывод на дисплей -----------------------------------------------

    def _tile(self, i: int) -> tuple:
        """Окно i как 5 байт: бит 6 — верхняя точка, бит 0 — нижняя,
        первый байт — левый столбец (проверено зондами на железе)."""
        x0, y0, _, _ = cell_box(*self.windows[i])
        cols = []
        for dx in range(CHAR_W):
            value = 0
            for dy in range(CHAR_H):
                if self.px[y0 + dy][x0 + dx]:
                    value |= 1 << (CHAR_H - 1 - dy)
            cols.append(value)
        return tuple(cols)

    def place(self):
        """Первичная расстановка: включить UDC и вывести всё принудительно."""
        enable_udc(True)
        self.flush(force=True)

    def flush(self, force: bool = False):
        """Отправить кадр: раздать уникальным плиткам слоты, переопределить
        изменившиеся глифы, перепечатать коды в окнах, где они сменились."""
        tiles = [self._tile(i) for i in range(len(self.windows))]

        unique = []
        for t in tiles:
            if t != _BLANK and t not in unique:
                unique.append(t)
        if len(unique) > UDC_SLOTS:
            raise ValueError(
                f"в кадре {len(unique)} разных плиток, дисплей держит {UDC_SLOTS}")

        # Раздача слотов: узор, уже лежащий в каком-то слоте, остаётся там —
        # тогда обновление сводится к нулю байт. Новичкам — свободные слоты.
        assign: dict[tuple, int] = {}
        if not force:
            for t in unique:
                if t in self._slot_patterns:
                    assign[t] = self._slot_patterns.index(t)
        taken = set(assign.values())
        for t in unique:
            if t not in assign:
                slot = next(s for s in range(UDC_SLOTS) if s not in taken)
                taken.add(slot)
                assign[t] = slot

        for t, slot in assign.items():
            if force or self._slot_patterns[slot] != t:
                define_char(SLOT_CODES[slot], list(t))
                self._slot_patterns[slot] = t

        for i, t in enumerate(tiles):
            code = _SPACE if t == _BLANK else SLOT_CODES[assign[t]]
            if force or self._cell_codes[i] != code:
                cursor(*self.windows[i])
                get_ser().write(bytes([code]))
                self._cell_codes[i] = code

    # --- отладка без железа ---------------------------------------------

    def to_ascii(self, x0: int = 25, x1: int = 75) -> str:
        """Плоскость в терминале. '#' — видимый пиксель, '·' — пустое место
        внутри окна, '?' — нарисовано мимо окон и на экран НЕ попадёт."""
        boxes = [cell_box(c, r) for c, r in self.windows]

        def inside(x, y):
            return any(bx0 <= x <= bx1 and by0 <= y <= by1
                       for bx0, by0, bx1, by1 in boxes)

        out = []
        for y in range(PLANE_H):
            if y and y % CHAR_H == 0:
                out.append("-" * (x1 - x0))
            line = []
            for x in range(x0, x1):
                on, vis = self.px[y][x], inside(x, y)
                line.append("#" if (on and vis) else
                            "?" if on else
                            "·" if vis else " ")
            out.append("".join(line))
        return "\n".join(out)
