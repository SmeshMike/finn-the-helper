"""Логгер Финна: консоль — на выбранном уровне, файл — всегда DEBUG.

По файлу можно восстановить запуск целиком: конфигурация, устройство,
сегменты VAD, распознанные фразы, сработавшие скиллы.
"""
import logging


def setup(level: str = "INFO", file: str = "finn.log") -> logging.Logger:
    root = logging.getLogger("finn")
    root.setLevel(logging.DEBUG)
    root.handlers.clear()

    fmt = logging.Formatter("%(asctime)s %(levelname)-7s %(name)s: %(message)s")

    fh = logging.FileHandler(file, encoding="utf-8")
    fh.setLevel(logging.DEBUG)
    fh.setFormatter(fmt)
    root.addHandler(fh)

    ch = logging.StreamHandler()
    ch.setLevel(getattr(logging, level.upper()))
    ch.setFormatter(logging.Formatter("%(levelname)-7s %(name)s: %(message)s"))
    root.addHandler(ch)

    return root
