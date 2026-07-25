"""
Поиск пауз в речи — это наши "безопасные" точки для нарезки клипов
(не разрезаем человека на полуслове) и один из сигналов для поиска
удачных моментов (правило хорошего сторителлинга: пауза перед панчлайном).
"""
from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

from video_utils import get_ffmpeg_path


@dataclass
class SilenceInterval:
    start: float
    end: float

    @property
    def duration(self) -> float:
        return self.end - self.start


_SILENCE_START_RE = re.compile(r"silence_start:\s*(-?[\d.]+)")
_SILENCE_END_RE = re.compile(r"silence_end:\s*(-?[\d.]+)")


def detect_silence(
    audio_path: str | Path,
    noise_threshold_db: float = -30.0,
    min_silence_duration: float = 0.35,
) -> list[SilenceInterval]:
    """
    Возвращает список пауз в аудио.

    noise_threshold_db — громкость ниже которой считаем тишиной (чем ближе к 0, тем строже).
    min_silence_duration — минимальная длина паузы в секундах, чтобы её засчитать.
    """
    cmd = [
        get_ffmpeg_path(), "-i", str(audio_path),
        "-af", f"silencedetect=noise={noise_threshold_db}dB:d={min_silence_duration}",
        "-f", "null", "-",
    ]
    # ffmpeg пишет отчёт фильтра в stderr
    result = subprocess.run(cmd, capture_output=True, text=True)
    log = result.stderr

    intervals: list[SilenceInterval] = []
    pending_start: float | None = None

    for line in log.splitlines():
        start_match = _SILENCE_START_RE.search(line)
        if start_match:
            pending_start = float(start_match.group(1))
            continue
        end_match = _SILENCE_END_RE.search(line)
        if end_match and pending_start is not None:
            intervals.append(SilenceInterval(start=pending_start, end=float(end_match.group(1))))
            pending_start = None

    return intervals


def nearest_safe_cut_point(
    target_time: float,
    silences: list[SilenceInterval],
    search_window: float = 3.0,
) -> float:
    """
    Ищет ближайшую к target_time точку внутри паузы (центр паузы),
    в пределах search_window секунд. Если ничего не найдено — возвращает target_time как есть.
    """
    best_point = target_time
    best_distance = search_window

    for s in silences:
        center = (s.start + s.end) / 2
        distance = abs(center - target_time)
        if distance <= best_distance:
            best_distance = distance
            best_point = center

    return best_point
