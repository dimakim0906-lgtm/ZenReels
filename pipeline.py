"""
Быстрый способ проверить ядро без GUI:

    python -m zenreels.cli input.mp4 --clips 3 --duration 40 --outdir output
"""
from __future__ import annotations

import argparse
import sys

from pipeline import ProcessingOptions, process_video


def main() -> None:
    parser = argparse.ArgumentParser(description="ZenReels — нарезка видео на вертикальные клипы с субтитрами")
    parser.add_argument("input", help="Путь к исходному видео")
    parser.add_argument("--clips", type=int, default=3, help="Сколько клипов найти (по умолчанию 3)")
    parser.add_argument("--duration", type=float, default=40.0, help="Целевая длина клипа в секундах")
    parser.add_argument("--mode", choices=["blur", "crop"], default="blur", help="Стиль вертикального кропа")
    parser.add_argument("--model", default="base", help="Размер модели whisper: tiny/base/small/medium/large-v3")
    parser.add_argument("--lang", default=None, help="Код языка (ru, en, ...). По умолчанию — автоопределение")
    parser.add_argument("--outdir", default="output", help="Папка для результатов")
    args = parser.parse_args()

    options = ProcessingOptions(
        num_clips=args.clips,
        clip_duration=args.duration,
        vertical_mode=args.mode,
        whisper_model_size=args.model,
        language=args.lang,
        output_dir=args.outdir,
    )

    def report(message: str, progress: float) -> None:
        bar_len = 30
        filled = int(bar_len * progress)
        bar = "#" * filled + "-" * (bar_len - filled)
        print(f"\r[{bar}] {int(progress * 100):3d}%  {message:<45}", end="", flush=True)

    try:
        results = process_video(args.input, options, on_progress=report)
    except Exception as exc:  # noqa: BLE001
        print(f"\nОшибка: {exc}", file=sys.stderr)
        sys.exit(1)

    print("\n\nГотовые клипы:")
    for r in results:
        print(f"  {r.path}  (исходный фрагмент {r.start:.1f}s–{r.end:.1f}s, score={r.score:.2f})")


if __name__ == "__main__":
    main()
