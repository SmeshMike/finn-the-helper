"""Голосовое управление эмоциями Финна через GigaAM и DSP840.

Микрофон слушается непрерывно, а распознавание идёт перекрывающимися
фрагментами. Команда активируется при похожести распознанного слова
на имя или эмоцию от 60%.

Можно говорить обычной фразой: «Финн, радуйся».
Также допустимо: сначала «Финн», затем эмоция.

Нужны пакеты: numpy, sounddevice, onnx_asr, pyserial
и пакет display из проекта.
"""
import difflib
import queue
import re
import sys
import threading

import numpy as np
import onnx_asr
import serial
import sounddevice as sd

from display import Canvas, face, set_ser
from display.anim import MOODS, play
from display.udc import clear, select_cyrillic


PORT = "COM3"
BAUDRATE = 38400
MODEL_NAME = "gigaam-v3-e2e-ctc"
SAMPLE_RATE = 16000

CHUNK_SECONDS = 1.2
OVERLAP_SECONDS = 0.5

NAME = "Финн"
WALL_STYLE = None

MATCH_THRESHOLD = 0.60
WAKE_WORDS = ("фин", "финн", "ин", "инн")

COMMANDS = {
    "спокой": ("neutral", "Спокойствие"),
    "раду": ("happy", "Радость"),
    "груст": ("sad", "Грусть"),
    "умил": ("tender", "Умиление"),
    "злис": ("angry", "Злость"),
    "серд": ("angry", "Злость"),
    "удив": ("surprised", "Удивление"),
}


def normalize(text: str) -> str:
    """Подготовить распознанный текст к сравнению."""
    text = text.lower().replace("ё", "е")
    return re.sub(r"[^а-я ]+", " ", text)


def similarity(left: str, right: str) -> float:
    """Похожесть слов: 1.0 — совпадение, 0.60 — минимальный порог."""
    return difflib.SequenceMatcher(None, left, right).ratio()


def best_word_match(words, variants) -> float:
    """Максимальная похожесть любого слова на один из вариантов."""
    return max(
        (similarity(word, variant) for word in words for variant in variants),
        default=0.0,
    )


def is_finn_wake_word(text: str) -> bool:
    """Активировать Финна, если имя похоже минимум на 60%."""
    words = normalize(text).split()
    return best_word_match(words, WAKE_WORDS) >= MATCH_THRESHOLD


def recognize_emotion(text: str):
    """Найти эмоцию, если похожесть слова с командой не ниже 60%."""
    words = normalize(text).split()
    best_score = 0.0
    best_emotion = None

    for stem, emotion in COMMANDS.items():
        score = best_word_match(words, (stem,))
        if score > best_score:
            best_score = score
            best_emotion = emotion

    return best_emotion if best_score >= MATCH_THRESHOLD else None


def draw_status(layout, emotion_label: str):
    """Вывести имя Финна и название эмоции справа от лица."""
    face.draw_label(layout, NAME)

    from display import move_cursor, write_text

    move_cursor(1, 10)
    write_text(emotion_label[:10].ljust(10))


def setup(canvas: Canvas, layout: face.Layout):
    """Подготовить дисплей и отобразить нейтральное выражение."""
    face.draw_walls(layout, WALL_STYLE)

    current = MOODS["neutral"].expr
    face.draw(canvas, current, layout)
    canvas.place()

    face.set_cheeks(layout, current.cheeks)
    draw_status(layout, "Спокойствие")

    return current


def animate_emotion(canvas, layout, current, mood_id: str, label: str):
    """Плавно перейти от текущего выражения к новой эмоции."""
    mood = MOODS[mood_id]

    current = play(canvas, layout, current, mood.enter(current))
    face.set_cheeks(layout, mood.expr.cheeks)
    draw_status(layout, label)

    return current


def parse_args():
    port = PORT
    seconds = CHUNK_SECONDS

    if "--port" in sys.argv:
        port = sys.argv[sys.argv.index("--port") + 1]

    if "--seconds" in sys.argv:
        seconds = float(sys.argv[sys.argv.index("--seconds") + 1])

    return port, seconds


def main():
    port, record_seconds = parse_args()

    print(f"Загружаю модель {MODEL_NAME}...")
    model = onnx_asr.load_model(MODEL_NAME)

    print("Прогрев модели...")
    silent = np.zeros(SAMPLE_RATE, dtype=np.float32)
    model.recognize(silent, sample_rate=SAMPLE_RATE)
    model.recognize(silent, sample_rate=SAMPLE_RATE)

    print(sd.query_devices())
    raw_device = input("Индекс микрофона (Enter = по умолчанию): ").strip()
    device = int(raw_device) if raw_device else None

    ser = serial.Serial(
        port,
        BAUDRATE,
        bytesize=8,
        parity="N",
        stopbits=1,
        timeout=1,
    )
    set_ser(ser)

    canvas = Canvas(face.SPLIT.windows)

    try:
        select_cyrillic()
        clear()

        current = setup(canvas, face.SPLIT)

        print(
            "Готово. Микрофон слушается непрерывно: "
            "скажите «Финн, радуйся» в обычном темпе."
        )

        audio_queue = queue.Queue()
        recognized_queue = queue.Queue()
        stop_event = threading.Event()

        def audio_callback(indata, frames, time_info, status):
            if status:
                print(f"Аудио: {status}")

            audio_queue.put(indata[:, 0].copy())

        def recognizer_worker():
            buffer = np.empty(0, dtype=np.float32)

            chunk_samples = int(record_seconds * SAMPLE_RATE)
            overlap_samples = int(OVERLAP_SECONDS * SAMPLE_RATE)

            while not stop_event.is_set():
                try:
                    buffer = np.concatenate(
                        (buffer, audio_queue.get(timeout=0.2))
                    )
                except queue.Empty:
                    continue

                while len(buffer) >= chunk_samples:
                    part = buffer[:chunk_samples]

                    # Оставляем хвост прошлого фрагмента, чтобы не терять
                    # слова, которые оказались на границе двух фрагментов.
                    buffer = buffer[chunk_samples - overlap_samples:]

                    recognized_queue.put(
                        model.recognize(part, sample_rate=SAMPLE_RATE)
                    )

        worker = threading.Thread(
            target=recognizer_worker,
            daemon=True,
        )
        worker.start()

        wake_seen = False

        with sd.InputStream(
            samplerate=SAMPLE_RATE,
            channels=1,
            dtype=np.float32,
            device=device,
            callback=audio_callback,
        ):
            while True:
                text = recognized_queue.get()
                print(f"Распознано: {text}")

                # Команда целиком: «Финн, радуйся».
                if is_finn_wake_word(text):
                    wake_seen = True
                    command = recognize_emotion(text)

                    if command is not None:
                        wake_seen = False
                    else:
                        print("Финн услышан. Жду эмоцию...")

                # Команда произнесена после имени Финна.
                elif wake_seen:
                    command = recognize_emotion(text)
                    wake_seen = command is None

                else:
                    command = None

                if command is None:
                    continue

                mood_id, label = command
                current = animate_emotion(
                    canvas,
                    face.SPLIT,
                    current,
                    mood_id,
                    label,
                )

                print(f"Финн: {label}")

    except KeyboardInterrupt:
        print("Пока")

    finally:
        stop_event.set()
        clear()
        ser.close()


if __name__ == "__main__":
    main()