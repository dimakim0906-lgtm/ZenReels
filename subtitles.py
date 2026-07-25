"""
Генерация .ass субтитров в популярном для Reels/TikTok стиле:
крупный жирный текст по 2-4 слова на экране, активное слово подсвечено цветом.
"""
from __future__ import annotations

from pathlib import Path

from transcriber import TranscriptSegment, Word

# Стиль можно менять под вкус — это единственное место, которое отвечает за внешний вид.
# Используем обычный Arial + Bold=1 в стиле (см. ниже) вместо "Arial Black" —
# так шрифт гарантированно найдётся на Windows/Mac/Linux и не съедет на дефолтный.
FONT_NAME = "Arial"
FONT_SIZE = 84
PRIMARY_COLOR = "&H00FFFFFF"     # белый — обычный текст
HIGHLIGHT_COLOR = "&H0000D7FF"   # ярко-жёлтый (BGR!) — подсветка активного слова
OUTLINE_COLOR = "&H00000000"     # чёрная обводка
MAX_WORDS_PER_LINE = 4


def _fmt_time(seconds: float) -> str:
    """Формат времени ASS: H:MM:SS.CC"""
    if seconds < 0:
        seconds = 0
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    cs = int(round((seconds - int(seconds)) * 100))
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


_HEADER_TEMPLATE = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{font},{size},{primary},{primary},{outline},&H80000000,1,0,0,0,100,100,0,0,1,5,2,2,60,60,220,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def _group_words(words: list[Word], max_words: int) -> list[list[Word]]:
    groups = []
    current: list[Word] = []
    for w in words:
        current.append(w)
        if len(current) >= max_words:
            groups.append(current)
            current = []
    if current:
        groups.append(current)
    return groups


def generate_ass(
    segments: list[TranscriptSegment],
    output_path: str | Path,
    clip_start_offset: float = 0.0,
    clip_end: float | None = None,
) -> Path:
    """
    Строит .ass файл под конкретный клип. Тайминги пересчитываются относительно
    начала клипа (clip_start_offset вычитается из всех таймкодов).
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    lines = [_HEADER_TEMPLATE.format(
        font=FONT_NAME, size=FONT_SIZE, primary=PRIMARY_COLOR, outline=OUTLINE_COLOR,
    )]

    for seg in segments:
        rel_start = seg.start - clip_start_offset
        rel_end = seg.end - clip_start_offset
        if rel_end < 0:
            continue
        if clip_end is not None and rel_start > (clip_end - clip_start_offset):
            continue

        words_in_clip = [
            Word(text=w.text, start=w.start - clip_start_offset, end=w.end - clip_start_offset)
            for w in seg.words
            if (w.start - clip_start_offset) >= -0.05
        ]
        if not words_in_clip:
            continue

        for group in _group_words(words_in_clip, MAX_WORDS_PER_LINE):
            group_start = group[0].start
            group_end = group[-1].end

            # Для каждого слова в группе создаём отдельное событие-кадр,
            # где именно это слово подсвечено — получается эффект "плашка появляется,
            # активное слово ярче остальных" (классика коротких видео).
            for i, active_word in enumerate(group):
                frame_start = active_word.start
                frame_end = group[i + 1].start if i + 1 < len(group) else group_end
                if frame_end <= frame_start:
                    frame_end = frame_start + 0.15

                text_parts = []
                for j, w in enumerate(group):
                    if j == i:
                        text_parts.append(
                            r"{\c" + HIGHLIGHT_COLOR.replace("&H00", "&H") + r"}" + w.text + r"{\c" + PRIMARY_COLOR.replace("&H00", "&H") + r"}"
                        )
                    else:
                        text_parts.append(w.text)
                text = " ".join(text_parts)

                lines.append(
                    f"Dialogue: 0,{_fmt_time(frame_start)},{_fmt_time(frame_end)},Default,,0,0,0,,{text}"
                )

    output_path.write_text("\n".join(lines), encoding="utf-8")
    return output_path
