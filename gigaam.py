import time
import numpy as np
import sounddevice as sd
import onnx_asr

import serial
from display import show_proverbs, clear_display, set_ser

PORT = "COM3"
BAUDRATE = 38400
MODEL_NAME = "gigaam-v3-e2e-ctc"
SAMPLE_RATE = 16000
RECORD_SECONDS = 5
    

# Пример использования
if __name__ == '__main__':
    print(f"Загружаю модель {MODEL_NAME}...")
    t0 = time.time()
    model = onnx_asr.load_model(MODEL_NAME)
    print(f"Модель загружена за {time.time() - t0:.2f} сек")

    # Прогрев — первые вызовы существенно медленнее
    print("Прогрев модели...")
    dummy = np.zeros(SAMPLE_RATE, dtype=np.float32)
    model.recognize(dummy, sample_rate=SAMPLE_RATE)
    model.recognize(dummy, sample_rate=SAMPLE_RATE)

    print("\nДоступные устройства ввода:")
    print(sd.query_devices())
    input_device = input("\nВведите индекс микрофона (Enter = по умолчанию): ").strip()
    device_index = int(input_device) if input_device else None
    try:
        ser = serial.Serial(PORT, BAUDRATE, bytesize=8, parity='N', stopbits=1, timeout=1)
        set_ser(ser)
        start = time.time()
        while True:
            print(f"\nЗапись {RECORD_SECONDS} сек. Говорите...")
            audio = sd.rec(
                int(RECORD_SECONDS * SAMPLE_RATE),
                samplerate=SAMPLE_RATE,
                channels=1,
                dtype=np.float32,
                device=device_index
            )
            sd.wait()
            print("Запись завершена, распознаю...")

            audio_flat = audio.flatten()

            t0 = time.time()
            text = model.recognize(audio_flat, sample_rate=SAMPLE_RATE)
            elapsed = time.time() - t0

            show_proverbs(proverbs=[text], duration=5.0, scroll_delay=0.1)

            print(f"\nРезультат ({elapsed:.2f} сек): {text}")
            print(f"Realtime factor: {RECORD_SECONDS / elapsed:.1f}x")
        
            
            time.sleep(0.2)
    except KeyboardInterrupt:
        print("Пока")
    finally:
        finish = time.time()
        print("Result:", finish - start)
        clear_display()
        ser.close()