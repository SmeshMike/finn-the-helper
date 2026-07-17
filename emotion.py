import time
import serial
from display import render_frame, clear_display, set_ser

PORT = "COM3"
BAUDRATE = 38400

# --- Кадры смайлика (текстовые "мордочки" 20x2) ---

FACE_STATIC = (
    "   O.......O    ",  # верхняя строка — глаза
    "     \\_____/    ",  # нижняя строка — улыбка
)

FACE_WINK_1 = (
    "   -.......O    ",  # левый глаз прикрыт
    "     \\_____/    ",
)

FACE_WINK_2 = (
    "   O.......O    ",
    "     \\_____/    ",
)

FACE_BIGSMILE = (
    "   ^.......^    ",  # прищур
    "    \\_______/   ",  # широкая улыбка
)

FACE_OPENMOUTH = (
    "   O.......O    ",
    "     (ooo)      ",  # рот открыт
)


def show_emotion(static_duration: float = 5.0, anim_delay: float = 0.4, anim_cycles: int = 2):
    """
    Показывает статичную мордочку, затем анимацию (подмигивание + улыбка),
    затем снова статику.
    """
    # 1. Статика — исходное лицо
    render_frame(*FACE_STATIC)
    time.sleep(static_duration)

    # 2. Анимация: подмигивание + широкая улыбка + открытый рот
    frames = [FACE_WINK_1, FACE_WINK_2, FACE_BIGSMILE, FACE_OPENMOUTH, FACE_STATIC]

    for _ in range(anim_cycles):
        for frame in frames:
            render_frame(*frame)
            time.sleep(anim_delay)

    # 3. Снова статика
    render_frame(*FACE_STATIC)
    time.sleep(static_duration)


# --- Запуск ---
if __name__ == '__main__':
    try:
        ser = serial.Serial(PORT, BAUDRATE, bytesize=8, parity='N', stopbits=1, timeout=1)
        set_ser(ser)
        clear_display()
        show_emotion(static_duration=5.0, anim_delay=0.4, anim_cycles=2)
    except KeyboardInterrupt:
        print("Пока")
    finally:
        ser.close()