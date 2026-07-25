"""
Локальная транскрипция речи через faster-whisper.
Работает полностью офлайн после первого запуска (модель скачивается один раз и кешируется).
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass
class Word:
    text: str
    start: float
    end: float


@dataclass
class TranscriptSegment:
    text: str
    start: float
    end: float
    words: list[Word]


class Transcriber:
    """
    Ленивая загрузка модели: сама модель (даже 'base' — это ~150МБ) грузится
    в память только при первом вызове transcribe(), а не при импорте модуля.
    """

    def __init__(self, model_size: str = "base", device: str = "auto", compute_type: str = "auto"):
        self.model_size = model_size
        self.device = device
        self.compute_type = compute_type
        self._model = None

    def _ensure_model(self):
        if self._model is None:
            from faster_whisper import WhisperModel  # импорт тут, чтобы не тянуть тяжёлую либу без надобности
            self._model = WhisperModel(
                self.model_size,
                device=self.device,
                compute_type=self.compute_type,
            )
        return self._model

    def transcribe(
        self,
        audio_path: str | Path,
        language: str | None = None,
    ) -> list[TranscriptSegment]:
        """
        Возвращает список сегментов с таймингом на уровне слов —
        это нужно для караоке-стиля субтитров (слово подсвечивается ровно
        когда его произносят — популярный формат в Reels/TikTok).
        """
        model = self._ensure_model()
        segments_iter, _info = model.transcribe(
            str(audio_path),
            language=language,
            word_timestamps=True,
            vad_filter=True,  # встроенный voice-activity-detection, режет "воздух" между фразами
        )

        result: list[TranscriptSegment] = []
        for seg in segments_iter:
            words = [
                Word(text=w.word.strip(), start=w.start, end=w.end)
                for w in (seg.words or [])
                if w.word.strip()
            ]
            result.append(
                TranscriptSegment(text=seg.text.strip(), start=seg.start, end=seg.end, words=words)
            )
        return result
