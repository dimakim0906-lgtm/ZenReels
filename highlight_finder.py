"""
Окно программы ZenReels. Простой интерфейс: выбрал видео -> настроил параметры -> Старт.
Вся тяжёлая обработка идёт в фоновом потоке, чтобы окно не зависало.
"""
from __future__ import annotations

import os
import platform
import subprocess
import sys
import threading
import traceback
from pathlib import Path

import customtkinter as ctk
from tkinter import filedialog, messagebox

from pipeline import ProcessingOptions, process_video, ClipResult
from video_utils import FFmpegNotFoundError

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")


def open_in_file_manager(path: Path) -> None:
    system = platform.system()
    if system == "Windows":
        os.startfile(str(path))  # noqa: S606
    elif system == "Darwin":
        subprocess.run(["open", str(path)])
    else:
        subprocess.run(["xdg-open", str(path)])


class ZenReelsApp(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("ZenReels — нарезка видео на Reels/TikTok")
        self.geometry("640x680")
        self.minsize(560, 620)

        self.selected_file: Path | None = None
        self.output_dir = Path.cwd() / "output"
        self.is_processing = False

        self._build_ui()

    # ---------- UI ----------

    def _build_ui(self) -> None:
        pad = {"padx": 20, "pady": 8}

        header = ctk.CTkLabel(
            self, text="ZenReels", font=ctk.CTkFont(size=28, weight="bold")
        )
        header.pack(pady=(20, 0))

        subtitle = ctk.CTkLabel(
            self, text="Длинное видео → вертикальные клипы с субтитрами",
            font=ctk.CTkFont(size=13), text_color="gray70",
        )
        subtitle.pack(pady=(0, 15))

        # --- выбор файла ---
        file_frame = ctk.CTkFrame(self)
        file_frame.pack(fill="x", **pad)

        self.file_label = ctk.CTkLabel(
            file_frame, text="Файл не выбран", anchor="w", text_color="gray70",
        )
        self.file_label.pack(side="left", fill="x", expand=True, padx=(15, 5), pady=12)

        choose_btn = ctk.CTkButton(file_frame, text="Выбрать видео…", width=140, command=self._choose_file)
        choose_btn.pack(side="right", padx=15, pady=12)

        # --- параметры ---
        options_frame = ctk.CTkFrame(self)
        options_frame.pack(fill="x", **pad)

        ctk.CTkLabel(options_frame, text="Настройки", font=ctk.CTkFont(weight="bold")).grid(
            row=0, column=0, columnspan=2, sticky="w", padx=15, pady=(12, 8)
        )

        ctk.CTkLabel(options_frame, text="Сколько клипов найти:").grid(row=1, column=0, sticky="w", padx=15, pady=6)
        self.num_clips_var = ctk.StringVar(value="3")
        ctk.CTkEntry(options_frame, textvariable=self.num_clips_var, width=80).grid(row=1, column=1, sticky="w", padx=15, pady=6)

        ctk.CTkLabel(options_frame, text="Длина клипа (сек):").grid(row=2, column=0, sticky="w", padx=15, pady=6)
        self.duration_var = ctk.StringVar(value="40")
        ctk.CTkEntry(options_frame, textvariable=self.duration_var, width=80).grid(row=2, column=1, sticky="w", padx=15, pady=6)

        ctk.CTkLabel(options_frame, text="Формат кадра:").grid(row=3, column=0, sticky="w", padx=15, pady=6)
        self.mode_var = ctk.StringVar(value="blur (вписать целиком, поля размыты)")
        ctk.CTkOptionMenu(
            options_frame, variable=self.mode_var,
            values=["blur (вписать целиком, поля размыты)", "crop (обрезать по центру)"],
            width=280,
        ).grid(row=3, column=1, sticky="w", padx=15, pady=6)

        ctk.CTkLabel(options_frame, text="Качество распознавания речи:").grid(row=4, column=0, sticky="w", padx=15, pady=6)
        self.model_var = ctk.StringVar(value="base (баланс скорости и качества)")
        ctk.CTkOptionMenu(
            options_frame, variable=self.model_var,
            values=[
                "tiny (быстро, грубее)",
                "base (баланс скорости и качества)",
                "small (точнее, медленнее)",
                "medium (ещё точнее, заметно медленнее)",
            ],
            width=280,
        ).grid(row=4, column=1, sticky="w", padx=15, pady=(6, 14))

        # --- папка сохранения ---
        out_frame = ctk.CTkFrame(self)
        out_frame.pack(fill="x", **pad)

        self.out_label = ctk.CTkLabel(out_frame, text=f"Сохранять в: {self.output_dir}", anchor="w", text_color="gray70")
        self.out_label.pack(side="left", fill="x", expand=True, padx=(15, 5), pady=12)

        ctk.CTkButton(out_frame, text="Изменить…", width=100, command=self._choose_output_dir).pack(
            side="right", padx=15, pady=12
        )

        # --- старт ---
        self.start_btn = ctk.CTkButton(
            self, text="Начать нарезку", height=44, font=ctk.CTkFont(size=15, weight="bold"),
            command=self._start_processing,
        )
        self.start_btn.pack(fill="x", padx=20, pady=(15, 8))

        # --- прогресс ---
        self.progress_bar = ctk.CTkProgressBar(self)
        self.progress_bar.set(0)
        self.progress_bar.pack(fill="x", padx=20, pady=(4, 4))

        self.status_label = ctk.CTkLabel(self, text="Готов к работе", text_color="gray70")
        self.status_label.pack(pady=(0, 10))

        # --- результаты ---
        self.results_box = ctk.CTkTextbox(self, height=140)
        self.results_box.pack(fill="both", expand=True, padx=20, pady=(0, 15))
        self.results_box.configure(state="disabled")

    # ---------- действия ----------

    def _choose_file(self) -> None:
        path = filedialog.askopenfilename(
            title="Выбери видео",
            filetypes=[("Видео", "*.mp4 *.mov *.mkv *.avi *.webm"), ("Все файлы", "*.*")],
        )
        if path:
            self.selected_file = Path(path)
            self.file_label.configure(text=self.selected_file.name, text_color="white")

    def _choose_output_dir(self) -> None:
        path = filedialog.askdirectory(title="Куда сохранять готовые клипы")
        if path:
            self.output_dir = Path(path)
            self.out_label.configure(text=f"Сохранять в: {self.output_dir}")

    def _start_processing(self) -> None:
        if self.is_processing:
            return
        if self.selected_file is None:
            messagebox.showwarning("ZenReels", "Сначала выбери видеофайл.")
            return

        try:
            num_clips = int(self.num_clips_var.get())
            duration = float(self.duration_var.get())
            if num_clips <= 0 or duration <= 0:
                raise ValueError
        except ValueError:
            messagebox.showwarning("ZenReels", "Число клипов и длина должны быть положительными числами.")
            return

        vertical_mode = "blur" if self.mode_var.get().startswith("blur") else "crop"
        model_size = self.model_var.get().split(" ")[0]

        options = ProcessingOptions(
            num_clips=num_clips,
            clip_duration=duration,
            vertical_mode=vertical_mode,
            whisper_model_size=model_size,
            output_dir=self.output_dir,
        )

        self.is_processing = True
        self.start_btn.configure(state="disabled", text="Обработка…")
        self._clear_results()
        self._set_progress(0.0, "Запускаю обработку…")

        thread = threading.Thread(target=self._run_pipeline, args=(options,), daemon=True)
        thread.start()

    def _run_pipeline(self, options: ProcessingOptions) -> None:
        try:
            results = process_video(
                self.selected_file, options,
                on_progress=lambda msg, prog: self.after(0, self._set_progress, prog, msg),
            )
            self.after(0, self._on_success, results)
        except FFmpegNotFoundError as exc:
            self.after(0, self._on_error, str(exc))
        except Exception as exc:  # noqa: BLE001
            traceback.print_exc()
            self.after(0, self._on_error, f"{exc}")

    # ---------- обновление UI из фонового потока (через .after) ----------

    def _set_progress(self, progress: float, message: str) -> None:
        self.progress_bar.set(progress)
        self.status_label.configure(text=message)

    def _on_success(self, results: list[ClipResult]) -> None:
        self.is_processing = False
        self.start_btn.configure(state="normal", text="Начать нарезку")
        self._set_progress(1.0, f"Готово! Создано клипов: {len(results)}")

        self._clear_results()
        self.results_box.configure(state="normal")
        for r in results:
            self.results_box.insert(
                "end",
                f"✓ {r.path.name}   (исходный фрагмент {r.start:.0f}–{r.end:.0f} сек)\n",
            )
        self.results_box.configure(state="disabled")

        if results:
            open_in_file_manager(results[0].path.parent)

    def _on_error(self, message: str) -> None:
        self.is_processing = False
        self.start_btn.configure(state="normal", text="Начать нарезку")
        self._set_progress(0.0, "Ошибка")
        messagebox.showerror("ZenReels — ошибка", message)

    def _clear_results(self) -> None:
        self.results_box.configure(state="normal")
        self.results_box.delete("1.0", "end")
        self.results_box.configure(state="disabled")


def main() -> None:
    app = ZenReelsApp()
    app.mainloop()


if __name__ == "__main__":
    main()
