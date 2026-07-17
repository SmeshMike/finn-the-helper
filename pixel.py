"""Запуск мордочки. Вся логика — в face_demo.py и пакете display."""
import serial

from display import Canvas, face, set_ser
from display.udc import clear, select_cyrillic
from face_demo import run

PORT = "COM3"
BAUDRATE = 38400  # требует DIP в Group C: включены 2,3,6,7,8,9,10

if __name__ == '__main__':
    ser = serial.Serial(PORT, BAUDRATE, bytesize=8, parity='N', stopbits=1, timeout=1)
    set_ser(ser)
    try:
        select_cyrillic()   # без этого подпись рисуется глифами PC437
        clear()
        run(Canvas(face.SPLIT.windows), face.SPLIT)
    except KeyboardInterrupt:
        print("Пока")
    finally:
        clear()
        ser.close()
