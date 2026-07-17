"""Запуск Финна: голосовой персонаж на дисплее DSP840.

    python run_finn.py                     — спросит индекс микрофона
    python run_finn.py --device 1          — микрофон по индексу
    python run_finn.py --any-speaker       — без обращения «Финн»
    python run_finn.py --vad energy        — детектор речи: auto/webrtc/energy/off
    python run_finn.py --wake-window 8     — окно готовности после «Финн», сек
    python run_finn.py --walls round       — стенки головы: round/thin/thick
    python run_finn.py --log-level DEBUG   — подробная консоль (файл всегда DEBUG)

Команды: «Финн, радуйся / грусти / злись / умиляйся / удивляйся / успокойся»,
«Финн, поставь таймер на пять минут», «Финн, верни/отмени таймер».
Просто «Финн» — режим слушания: внимательное лицо, бегающий пиксель,
5 секунд на команду.
"""
import argparse
import queue
import time

import numpy as np
import onnx_asr
import serial
import sounddevice as sd

from display import face, set_ser
from display.udc import clear, select_cyrillic
from finn import log as finn_log
from finn.audio import AudioPipeline
from finn.config import Config
from finn.core import Finn
from finn.skills import default_skills


def parse_args() -> Config:
    p = argparse.ArgumentParser(description="Финн — голосовой персонаж на DSP840")
    p.add_argument("--device", type=int, default=None, help="индекс микрофона")
    p.add_argument("--port", default="COM3", help="COM-порт дисплея")
    p.add_argument("--any-speaker", action="store_true",
                   help="реагировать без обращения по имени")
    p.add_argument("--vad", choices=["auto", "webrtc", "energy", "off"],
                   default="auto", help="детектор речи")
    p.add_argument("--wake-window", type=float, default=5.0,
                   help="сколько секунд ждать команду после «Финн»")
    p.add_argument("--walls", choices=list(face.WALL_STYLES), default=None,
                   help="стиль стенок головы")
    p.add_argument("--log-level", default="INFO", help="уровень логов консоли")
    a = p.parse_args()
    return Config(port=a.port, device=a.device, require_name=not a.any_speaker,
                  vad=a.vad, wake_window=a.wake_window, wall_style=a.walls,
                  log_level=a.log_level)


if __name__ == "__main__":
    cfg = parse_args()
    log = finn_log.setup(cfg.log_level, cfg.log_file)
    log.info("=== запуск Финна ===")
    log.info("конфигурация: %s", cfg)

    log.info("загружаю модель %s...", cfg.model_name)
    t0 = time.time()
    model = onnx_asr.load_model(cfg.model_name)
    log.info("модель загружена за %.2f с, прогреваю...", time.time() - t0)
    dummy = np.zeros(cfg.sample_rate, dtype=np.float32)
    model.recognize(dummy, sample_rate=cfg.sample_rate)
    model.recognize(dummy, sample_rate=cfg.sample_rate)

    if cfg.device is None:
        print(sd.query_devices())
        chosen = input("Индекс микрофона (Enter = по умолчанию): ").strip()
        cfg.device = int(chosen) if chosen else None
    log.info("микрофон: %s", "по умолчанию" if cfg.device is None else cfg.device)

    ser = serial.Serial(cfg.port, cfg.baudrate, bytesize=8, parity="N",
                        stopbits=1, timeout=1)
    set_ser(ser)

    texts: queue.Queue = queue.Queue()
    pipeline = AudioPipeline(model, cfg, texts)
    finn = Finn(cfg, default_skills())

    try:
        select_cyrillic()
        clear()
        pipeline.start()
        log.info("Финн слушает")
        finn.run(texts)
    except KeyboardInterrupt:
        log.info("остановлен пользователем")
    finally:
        pipeline.stop()
        clear()
        ser.close()
