"""Микрофон -> VAD-сегментация -> распознавание -> очередь фраз.

Вместо нарезки потока фиксированными окнами речь сегментируется детектором
голоса: фраза распознаётся целиком от начала речи до паузы, поэтому команды
не рвутся на границах окон, а ASR не гоняется вхолостую по тишине.

Детектор — webrtcvad, если установлен (pip install webrtcvad-wheels); иначе
энергетический с адаптивным порогом. Режим --vad off возвращает прежнюю
нарезку окнами с перекрытием.
"""
import logging
import queue
import threading

import numpy as np
import sounddevice as sd

log = logging.getLogger("finn.audio")


class EnergyVAD:
    """Запасной детектор: RMS кадра против адаптивного шумового пола."""

    def __init__(self, ratio: float = 3.5, floor_min: float = 0.005):
        self.ratio = ratio
        self.floor_min = floor_min
        self.floor: float | None = None

    def __call__(self, frame_i16: np.ndarray) -> bool:
        rms = float(np.sqrt(np.mean((frame_i16.astype(np.float32) / 32768.0) ** 2)))
        if self.floor is None:
            self.floor = max(rms, self.floor_min)
        speech = rms > max(self.floor * self.ratio, self.floor_min)
        if not speech:   # пол учится только на тишине
            self.floor = 0.95 * self.floor + 0.05 * rms
        return speech


def make_vad(cfg):
    """Вернуть детектор кадров речи или None для режима «off»."""
    if cfg.vad == "off":
        log.info("VAD выключен: нарезка окнами %.1f с / перекрытие %.1f с",
                 cfg.chunk_seconds, cfg.overlap_seconds)
        return None
    if cfg.vad in ("auto", "webrtc"):
        try:
            import webrtcvad
            vad = webrtcvad.Vad(cfg.vad_aggressiveness)
            log.info("VAD: webrtcvad, агрессивность %d", cfg.vad_aggressiveness)
            rate = cfg.sample_rate
            return lambda frame: vad.is_speech(frame.tobytes(), rate)
        except ImportError:
            if cfg.vad == "webrtc":
                raise
            log.warning("webrtcvad не установлен (pip install webrtcvad-wheels), "
                        "перехожу на энергетический VAD")
    log.info("VAD: энергетический")
    return EnergyVAD()


class AudioPipeline:
    """Поток микрофона и рабочий поток «сегментация + распознавание».

    Распознанные фразы кладутся строками в out_q; всё остальное — детали.
    """

    def __init__(self, model, cfg, out_q: queue.Queue):
        self.model = model
        self.cfg = cfg
        self.out_q = out_q
        self.frames: queue.Queue = queue.Queue()
        self.stop_event = threading.Event()
        self.frame_samples = cfg.sample_rate * cfg.frame_ms // 1000
        self._stream: sd.InputStream | None = None

    # --- публичное ------------------------------------------------------

    def start(self):
        threading.Thread(target=self._worker, daemon=True).start()
        self._stream = sd.InputStream(
            samplerate=self.cfg.sample_rate, channels=1, dtype=np.float32,
            device=self.cfg.device, blocksize=self.frame_samples,
            callback=self._on_audio,
        )
        self._stream.start()
        log.info("микрофон открыт: устройство=%s, кадр %d мс",
                 self.cfg.device, self.cfg.frame_ms)

    def stop(self):
        self.stop_event.set()
        if self._stream is not None:
            self._stream.stop()
            self._stream.close()

    # --- внутренности ---------------------------------------------------

    def _on_audio(self, indata, frames, time_info, status):
        if status:
            log.warning("аудиопоток: %s", status)
        self.frames.put(indata[:, 0].copy())

    def _recognize(self, audio: np.ndarray):
        text = self.model.recognize(audio, sample_rate=self.cfg.sample_rate).strip()
        if text:
            log.info("сегмент %.2f с -> %r", len(audio) / self.cfg.sample_rate, text)
            self.out_q.put(text)
        else:
            log.debug("сегмент %.2f с распознан пустым",
                      len(audio) / self.cfg.sample_rate)

    def _worker(self):
        vad = make_vad(self.cfg)
        if vad is None:
            self._worker_chunks()
        else:
            self._worker_vad(vad)

    def _worker_vad(self, vad):
        cfg = self.cfg
        silence_frames = max(1, cfg.silence_ms // cfg.frame_ms)
        min_frames = max(1, cfg.min_speech_ms // cfg.frame_ms)
        pre_frames = max(1, cfg.pre_roll_ms // cfg.frame_ms)
        max_frames = int(cfg.max_segment_s * 1000 / cfg.frame_ms)

        pre_roll: list[np.ndarray] = []    # хвост тишины перед фразой
        segment: list[np.ndarray] = []
        quiet = 0

        while not self.stop_event.is_set():
            try:
                frame = self.frames.get(timeout=0.2)
            except queue.Empty:
                continue
            i16 = (np.clip(frame, -1.0, 1.0) * 32767).astype(np.int16)
            speech = vad(i16)

            if not segment:
                if speech:
                    segment = pre_roll + [frame]
                    pre_roll, quiet = [], 0
                    log.debug("речь началась")
                else:
                    pre_roll.append(frame)
                    if len(pre_roll) > pre_frames:
                        pre_roll.pop(0)
                continue

            segment.append(frame)
            quiet = 0 if speech else quiet + 1

            if quiet >= silence_frames or len(segment) >= max_frames:
                voiced = len(segment) - quiet
                if voiced >= min_frames:
                    self._recognize(np.concatenate(segment))
                else:
                    log.debug("сегмент короче %d мс — шум, пропускаю",
                              self.cfg.min_speech_ms)
                segment, quiet = [], 0

    def _worker_chunks(self):
        """Прежний режим: окна фиксированной длины с перекрытием."""
        cfg = self.cfg
        buffer = np.empty(0, dtype=np.float32)
        chunk = int(cfg.chunk_seconds * cfg.sample_rate)
        overlap = int(cfg.overlap_seconds * cfg.sample_rate)

        while not self.stop_event.is_set():
            try:
                buffer = np.concatenate((buffer, self.frames.get(timeout=0.2)))
            except queue.Empty:
                continue
            while len(buffer) >= chunk:
                part = buffer[:chunk]
                buffer = buffer[chunk - overlap:]
                self._recognize(part)
