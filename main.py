import time
import serial
import random

PORT = "COM3"
BAUDRATE = 38400

ser = None
from display import show_proverbs, clear_display, set_ser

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
 "Дареному коню в зубы летит молоток"]

long_proverbs = [
    "Чем дороже дача, gimme gimme acha acha",
    "Чем дальше в лес, ох бля, зря я туда полез",
]

# Пример использования
if __name__ == '__main__':
    try:
        ser = serial.Serial(PORT, BAUDRATE, bytesize=8, parity='N', stopbits=1, timeout=1)
        set_ser(ser)
        start = time.time()
        # show_static_and_scroll(
        #     static_text="Дорогая мама,",
        #     scrolling_text="Желаю тебе хорошего дня, пускай на все свершения будут силы, а если их не будет, то ты не дури и иди отдыхать, работа не волк, от тебя уже давно не отходит, потому что ручная!",
        #     # delay=0.15,
        #     cycles=1
        # )
        # show_static_and_scroll(
        #     static_text="Автор идеи:",
        #     scrolling_text="Михаил Коченюк. При поддержке антидепрессантов.",
        #     cycles=1
        # )
        show_proverbs(proverbs=proverbs, duration=5.0, scroll_delay=0.1)
        time.sleep(0.2)
    except KeyboardInterrupt:
        print("Пока")
    finally:
        finish = time.time()
        print("Result:", finish - start)
        clear_display()
        ser.close()
        