"""
Низкоуровневые операции с видео через ffmpeg/ffprobe.
Никакой облачной обработки — всё работает локально.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path


class FFmpegNotFoundError(RuntimeError):
    pass


def _binary_name(base: str) -> str:
    return f"{base}.exe" if sys.platform == "win32" else base


def _find_bundled(base: str) -> str | None:
    """
    Ищет ffmpeg/ffprobe, которые вшиты внутрь собранного .exe (PyInstaller
    распаковывает такие файлы во временную папку sys._MEIPASS при запуске),
    либо лежат рядом с самим .exe. Это позволяет пользователю просто
    скачать один файл и запустить его без отдельной установки ffmpeg.
    """
    name = _binary_name(base)
    candidates = []

    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(Path(meipass) / name)

    if getattr(sys, "frozen", False):
        candidates.append(Path(sys.executable).parent / name)
    else:
        candidates.append(Path(__file__).resolve().parents[2] / "bin" / name)

    for candidate in candidates:
        if candidate.exists():
            return str(candidate)
    return None


def get_ffmpeg_path() -> str:
    return _find_bundled("ffmpeg") or "ffmpeg"


def get_ffprobe_path() -> str:
    return _find_bundled("ffprobe") or "ffprobe"


def _check_binaries() -> None:
    ffmpeg_ok = get_ffmpeg_path() == "ffmpeg" and shutil.which("ffmpeg") is None
    ffprobe_ok = get_ffprobe_path() == "ffprobe" and shutil.which("ffprobe") is None
    bundled = getattr(sys, "_MEIPASS", None) is not None or getattr(sys, "frozen", False)
    if not bundled and (ffmpeg_ok or ffprobe_ok):
        raise FFmpegNotFoundError(
            "ffmpeg/ffprobe не найдены в PATH. Установи ffmpeg: "
            "https://ffmpeg.org/download.html"
        )


@dataclass
class VideoInfo:
    duration: float
    width: int
    height: int
    fps: float
    has_audio: bool


def get_video_info(path: str | Path) -> VideoInfo:
    """Читает метаданные видео через ffprobe (без полной загрузки файла)."""
    _check_binaries()
    cmd = [
        get_ffprobe_path(), "-v", "error",
        "-print_format", "json",
        "-show_format", "-show_streams",
        str(path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, check=True)
    data = json.loads(result.stdout)

    video_stream = next(s for s in data["streams"] if s["codec_type"] == "video")
    audio_streams = [s for s in data["streams"] if s["codec_type"] == "audio"]

    duration = float(data["format"].get("duration", 0))
    width = int(video_stream["width"])
    height = int(video_stream["height"])

    fps_raw = video_stream.get("avg_frame_rate", "25/1")
    num, den = fps_raw.split("/")
    fps = float(num) / float(den) if float(den) != 0 else 25.0

    return VideoInfo(
        duration=duration,
        width=width,
        height=height,
        fps=fps,
        has_audio=len(audio_streams) > 0,
    )


def extract_audio_wav(
    input_path: str | Path,
    output_path: str | Path,
    sample_rate: int = 16000,
) -> Path:
    """Извлекает моно WAV 16kHz — формат, который любят Whisper и наш анализатор энергии."""
    _check_binaries()
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        get_ffmpeg_path(), "-y", "-i", str(input_path),
        "-vn", "-ac", "1", "-ar", str(sample_rate),
        "-acodec", "pcm_s16le",
        str(output_path),
    ]
    subprocess.run(cmd, capture_output=True, check=True)
    return output_path


def cut_segment(
    input_path: str | Path,
    output_path: str | Path,
    start: float,
    end: float,
) -> Path:
    """Вырезает кусок [start, end] без перекодирования звука/видео (быстро, но режет по ключевым кадрам)."""
    _check_binaries()
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    duration = max(0.1, end - start)
    cmd = [
        get_ffmpeg_path(), "-y",
        "-ss", f"{start:.3f}",
        "-i", str(input_path),
        "-t", f"{duration:.3f}",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
        "-c:a", "aac", "-b:a", "160k",
        str(output_path),
    ]
    subprocess.run(cmd, capture_output=True, check=True)
    return output_path


def crop_to_vertical(
    input_path: str | Path,
    output_path: str | Path,
    target_w: int = 1080,
    target_h: int = 1920,
    mode: str = "blur",
    focus_x_ratio: float | None = None,
) -> Path:
    """
    Приводит видео к вертикальному формату 9:16.

    mode="crop" — обрезает по центру (или по focus_x_ratio, если задан) до 9:16.
    mode="blur" — вписывает исходный кадр целиком, а пустые поля сверху/снизу
                  заполняет размытой увеличенной копией того же кадра (популярный
                  стиль в Reels/Shorts, не обрезает важные детали по бокам).
    """
    _check_binaries()
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    if mode == "crop":
        if focus_x_ratio is None:
            crop_filter = (
                f"crop='min(iw,ih*{target_w}/{target_h})':'min(ih,iw*{target_h}/{target_w})',"
                f"scale={target_w}:{target_h}"
            )
        else:
            # Смещаем окно кропа к focus_x_ratio (0..1) по горизонтали — полезно,
            # когда спикер стоит не по центру кадра.
            crop_filter = (
                f"crop=w='min(iw,ih*{target_w}/{target_h})':h='min(ih,iw*{target_h}/{target_w})':"
                f"x='(iw-out_w)*{focus_x_ratio}':y='(ih-out_h)/2',"
                f"scale={target_w}:{target_h}"
            )
        vf = crop_filter
    else:  # blur padding
        vf = (
            f"split=2[bg][fg];"
            f"[bg]scale={target_w}:{target_h}:force_original_aspect_ratio=increase,"
            f"crop={target_w}:{target_h},gblur=sigma=20[bg2];"
            f"[fg]scale={target_w}:{target_h}:force_original_aspect_ratio=decrease[fg2];"
            f"[bg2][fg2]overlay=(W-w)/2:(H-h)/2"
        )

    cmd = [
        get_ffmpeg_path(), "-y", "-i", str(input_path),
        "-vf", vf,
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
        "-c:a", "copy",
        str(output_path),
    ]
    subprocess.run(cmd, capture_output=True, check=True)
    return output_path


def burn_subtitles(
    input_path: str | Path,
    ass_path: str | Path,
    output_path: str | Path,
) -> Path:
    """Вшивает .ass субтитры прямо в кадры (жёсткие сабы — надёжно работают на всех площадках)."""
    _check_binaries()
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    # Экранируем путь для фильтра ffmpeg (особенно важно на Windows из-за ':')
    ass_escaped = str(ass_path).replace("\\", "/").replace(":", r"\:")
    cmd = [
        get_ffmpeg_path(), "-y", "-i", str(input_path),
        "-vf", f"ass={ass_escaped}",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
        "-c:a", "copy",
        str(output_path),
    ]
    subprocess.run(cmd, capture_output=True, check=True)
    return output_path
