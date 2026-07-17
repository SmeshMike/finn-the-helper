"""Параметрическая мордочка.

Эмоции задаются параметрами (раскрытие глаз, изгиб рта, брови), а не готовыми
картинками — поэтому между ними можно плавно интерполировать.

Раскладка отделена от рисования: Layout говорит, в каких знакоместах сидят
плитки и декор, а рисовалки берут оттуда координаты.

Бюджет прошивки — 5 уникальных плиток в кадре, поэтому у больших раскладок
оба глаза — один рисунок (Canvas склеит их в один слот), рот не шире трёх
знакомест, а неподвижный декор (щёки, стенки головы) набран встроенной
CP866-псевдографикой и слотов не тратит вовсе.
"""
from dataclasses import dataclass

from .canvas import cell_box
from .display import write_text
from .udc import CHAR_W, cursor

EYE_W = 4           # ширина глаза в пикселях (знакоместо — 5)
EYE_BOTTOM_DY = 5   # нижняя кромка глаза внутри своего знакоместа
BROW_DY = 1
MOUTH_DY = 3        # уровень рта внутри своего знакоместа


@dataclass
class Layout:
    """Знакоместа под плитки и декор. Плиток может быть и больше пяти —
    важно лишь, чтобы уникальных рисунков в кадре выходило не больше пяти."""
    eyes: tuple[tuple[int, int], tuple[int, int]]
    mouth: tuple[tuple[int, int], ...]
    wall_left: tuple[tuple[int, int], ...] = ()    # знакоместа левой стенки
    wall_right: tuple[tuple[int, int], ...] = ()
    cheeks: tuple[tuple[int, int], ...] = ()       # где рисовать румянец
    name_at: tuple[int, int] | None = None         # откуда печатать подпись
    extra: tuple[tuple[int, int], ...] = ()        # запасные пиксельные окна
                                                   # (индикатор слушания и т.п.)

    @property
    def windows(self) -> list[tuple[int, int]]:
        return list(self.eyes) + list(self.mouth) + list(self.extra)


# Стенки — встроенные глифы, их форму не изменить (в этой прошивке "▐" —
# 3x7). Выбирать можно только сам глиф: (левый, правый).
WALL_STYLES = {
    "thick": ("▐", "▌"),   # полублоки 3x7
    "thin": ("│", "│"),    # линия в 1 пиксель во всю высоту
    "round": ("(", ")"),   # скобки — круглые «щёки», не во всю высоту
}

# Большое лицо: глаза разведены на 6 знакомест, рот из трёх. Вместе с
# декором лицо занимает до 11 знакомест (~2/3 ширины дисплея) при тех же
# пяти слотах: глаза склеиваются в один слот, рот берёт максимум три,
# пятый остаётся на подмигивание и брови.
BIG = Layout(
    eyes=((7, 1), (13, 1)),
    mouth=((9, 2), (10, 2), (11, 2)),
    wall_left=((5, 1), (5, 2)),
    wall_right=((15, 1), (15, 2)),
    cheeks=((6, 2), (14, 2)),
)

# Экран пополам: лицо прижато к левому краю (знакоместа 1..9 вместе со
# стенками), правая половина свободна под подпись/текст. Структура та же,
# что у BIG, только сжатая — бюджет слотов не меняется.
SPLIT = Layout(
    eyes=((3, 1), (7, 1)),
    mouth=((4, 2), (5, 2), (6, 2)),
    wall_left=((1, 1), (1, 2)),
    wall_right=((9, 1), (9, 2)),
    cheeks=((2, 2), (8, 2)),
    name_at=(14, 1),          # «Финн» (4 знака) по центру правой половины
    extra=((5, 1),),          # «лоб» между глазами — индикатор слушания
)

# Прежние раскладки — без декора.
WIDE = Layout(eyes=((9, 1), (12, 1)), mouth=((10, 2), (11, 2)))
COMPACT = Layout(eyes=((10, 1), (11, 1)), mouth=((10, 2), (11, 2)))


@dataclass
class Expression:
    eye_open: float = 1.0    # 0 — закрыт, 1 — раскрыт (можно >1 для перелёта)
    wink: bool = False       # прикрыт только левый глаз
    brow: float = 0.0        # высота бровей: -1 опущены, +1 подняты
    brow_slant: float = 0.0  # наклон: <0 злость (внутренние концы вниз),
                             #         >0 печаль (внутренние концы вверх)
    mouth_bend: float = 1.0  # >0 улыбка, <0 грусть, 0 прямая
    mouth_open: float = 0.0  # 0 — линия, 1 — раскрытый рот
    mouth_grit: float = 0.0  # 1 — стиснутые зубы (перебивает bend/open)
    eye_arc: float = 0.0     # 1 — «счастливый» глаз-дуга ^ вместо прямоугольника
    offset_x: float = 0.0    # сдвиг всего лица в пикселях (дрожь, взгляды)
    cheeks: bool = False     # румянец (декор, применяется отдельно от кадров)


NEUTRAL = Expression(mouth_bend=0.0)
HAPPY = Expression(mouth_bend=2.0, eye_open=1.0)
TENDER = Expression(mouth_bend=2.0, eye_open=0.7, eye_arc=1.0, cheeks=True)
SAD = Expression(mouth_bend=-1.5, brow_slant=0.8, eye_open=0.7)
SURPRISED = Expression(eye_open=1.0, brow=1.0, mouth_open=1.0, mouth_bend=0.0)
ANGRY = Expression(brow_slant=-1.0, eye_open=0.8, mouth_grit=1.0, mouth_bend=0.0)
BLINK = Expression(eye_open=0.0, mouth_bend=1.0)
WINK = Expression(wink=True, mouth_bend=2.0, eye_arc=1.0, cheeks=True)
# Внимательное «слушаю»: глаза распахнуты, брови подняты, рот — маленькое
# приоткрытое «о». Дёшево по плиткам: глаза 2 (зеркальные) + рот 2 = 4 из 5,
# пятый слот остаётся под бегающий пиксель индикатора слушания.
LISTENING = Expression(eye_open=1.0, brow=0.6, mouth_open=0.5, mouth_bend=0.0)


def _eye_span(cell, is_left: bool) -> tuple[int, int, int]:
    """Глаз 4px в знакоместе 5px не центрируется — прижимаем оба глаза
    к центру лица зеркально, чтобы сохранить симметрию."""
    x0, y0, _, _ = cell_box(*cell)
    left = x0 + (CHAR_W - EYE_W if is_left else 0)
    return left, left + EYE_W - 1, y0


def _draw_eye(c, cell, openness: float, arc: float, is_left: bool, dx: int = 0):
    left, right, y0 = _eye_span(cell, is_left)
    left, right = left + dx, right + dx
    bottom = y0 + EYE_BOTTOM_DY
    if openness <= 0:
        c.hline(left, right, bottom)       # закрытый глаз — просто черта
        return
    if arc >= 0.5:
        # Счастливый глаз-дуга ^: концы внизу, середина приподнята.
        c.set(left, bottom)
        c.hline(left + 1, right - 1, bottom - 1)
        c.set(right, bottom)
        return
    height = max(1, min(5, round(openness * 4)))
    c.rect(left, bottom - height + 1, right, bottom)


def _draw_brow(c, cell, brow: float, slant: float, is_left: bool, dx: int = 0):
    if brow == 0 and abs(slant) < 0.5:
        return                              # нейтральные брови не рисуем
    left, right, y0 = _eye_span(cell, is_left)
    left, right = left + dx, right + dx
    y = y0 + BROW_DY - round(brow)
    if abs(slant) < 0.5:
        c.hline(left, right, y)             # ровная черта (подняты/опущены)
        return
    # Наклонная бровь из двух ступенек. slant<0 — злость: половина у центра
    # лица опущена; slant>0 — печаль: наоборот, к центру приподнята.
    for x in range(left, right + 1):
        rel = (x - left) / (right - left)   # 0 у левого края, 1 у правого
        to_center = rel if is_left else 1 - rel
        lowered = (slant < 0) == (to_center >= 0.5)
        c.set(x, y + (1 if lowered else 0))


def _draw_mouth(c, cells, bend: float, open_amount: float, grit: float = 0.0,
                dx: int = 0):
    x0, y0, _, _ = cell_box(*cells[0])
    _, _, x1, _ = cell_box(*cells[-1])
    x0, x1 = x0 + dx, x1 + dx
    y = y0 + MOUTH_DY

    if grit >= 0.5:
        # Стиснутые зубы: широкая полоса в 2 ряда с прорезями каждые 3px.
        # Прорези считаем от ближайшего края, чтобы рот был симметричным.
        start, end = x0 + 2, x1 - 2
        for x in range(start, end + 1):
            if min(x - start, end - x) % 3 != 2:
                c.set(x, y - 1)
                c.set(x, y)
        return

    if open_amount > 0:
        # Раскрываем симметрично: при чётной ширине центр лежит на границе
        # пикселей, поэтому считаем от суммы краёв, а не от середины.
        half = max(1, round(open_amount * 2))
        c.rect((x0 + x1 + 1) // 2 - half, y - 1, (x0 + x1) // 2 + half, y + half)
        return
    c.curve(x0 + 1, x1 - 1, y, bend)


def draw(c, e: Expression, layout: Layout = BIG):
    c.clear()
    dx = round(e.offset_x)
    for i, cell in enumerate(layout.eyes):
        is_left = (i == 0)
        openness = 0.0 if (e.wink and is_left) else e.eye_open
        _draw_eye(c, cell, openness, e.eye_arc, is_left, dx)
        _draw_brow(c, cell, e.brow, e.brow_slant, is_left, dx)
    _draw_mouth(c, layout.mouth, e.mouth_bend, e.mouth_open, e.mouth_grit, dx)


# --- декор: встроенная CP866-псевдографика, слотов не тратит --------------

def draw_walls(layout: Layout = BIG, style: str | None = None):
    """Стенки головы. Рисуются один раз после очистки экрана.
    style — ключ из WALL_STYLES либо None (без стенок)."""
    if style is None:
        return
    left, right = WALL_STYLES[style]
    for col, row in layout.wall_left:
        cursor(col, row)
        write_text(left)
    for col, row in layout.wall_right:
        cursor(col, row)
        write_text(right)


def set_cheeks(layout: Layout, on: bool):
    """Румянец '░' — включается на радостных настроениях."""
    for col, row in layout.cheeks:
        cursor(col, row)
        write_text("░" if on else " ")


def draw_label(layout: Layout, text: str):
    """Статическая подпись встроенным шрифтом. Осторожно: пока включён режим
    UDC, коды 0x21..0x25 (! " # $ %) показывают пиксельные плитки — в подписи
    их быть не должно."""
    if layout.name_at and text:
        cursor(*layout.name_at)
        write_text(text)


def lerp(a: Expression, b: Expression, t: float) -> Expression:
    """Промежуточное выражение — для плавных переходов. t может выходить
    за 1 (перелёт при пружинящих сглаживаниях) — числа экстраполируются."""
    m = lambda p, q: p + (q - p) * t
    return Expression(
        eye_open=m(a.eye_open, b.eye_open),
        wink=b.wink if t > 0.5 else a.wink,
        brow=m(a.brow, b.brow),
        brow_slant=m(a.brow_slant, b.brow_slant),
        mouth_bend=m(a.mouth_bend, b.mouth_bend),
        mouth_open=m(a.mouth_open, b.mouth_open),
        mouth_grit=m(a.mouth_grit, b.mouth_grit),
        eye_arc=m(a.eye_arc, b.eye_arc),
        offset_x=m(a.offset_x, b.offset_x),
        cheeks=b.cheeks if t > 0.5 else a.cheeks,
    )
