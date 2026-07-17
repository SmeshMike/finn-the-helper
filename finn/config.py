"""Параметры запуска Финна. Всё в одном месте, чтобы логгер мог напечатать
конфигурацию целиком и любые запуски были воспроизводимы по логу."""
from dataclasses import dataclass, field


@dataclass
class Config:
    # железо
    port: str = "COM3"
    baudrate: int = 38400
    device: int | None = None       # индекс микрофона, None = спросить/дефолт

    # распознавание
    model_name: str = "gigaam-v3-e2e-ctc"
    sample_rate: int = 16000

    # VAD: "auto" — webrtcvad, если установлен, иначе энергетический;
    # "webrtc" / "energy" — принудительно; "off" — резать фиксированными
    # окнами с перекрытием, как раньше.
    vad: str = "auto"
    vad_aggressiveness: int = 2     # 0..3, выше = строже к шуму
    frame_ms: int = 30              # кадр VAD (webrtcvad: 10/20/30)
    silence_ms: int = 450           # столько тишины закрывает фразу
    min_speech_ms: int = 250        # короче — не считаем фразой
    pre_roll_ms: int = 500          # прицеп записи перед началом фразы: тихая
                                    # «Ф» в «Финн» стартует раньше, чем VAD
                                    # замечает речь — даём ASR это начало
    max_segment_s: float = 8.0      # длиннее — режем принудительно

    # режим --vad off (прежняя нарезка)
    chunk_seconds: float = 2.0
    overlap_seconds: float = 0.3

    # поведение
    require_name: bool = True       # ждать обращения «Финн»
    wake_window: float = 5.0        # сколько секунд Финн готов к команде
    wall_style: str | None = None   # стенки головы: round / thin / thick

    # логирование
    log_file: str = "finn.log"
    log_level: str = "INFO"         # уровень консоли; файл всегда DEBUG
