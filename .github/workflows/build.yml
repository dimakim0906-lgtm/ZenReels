name: Build ZenReels.exe

# Запускается автоматически при каждой загрузке кода в ветку main,
# а также вручную кнопкой "Run workflow" на вкладке Actions на GitHub.
on:
  push:
    branches: [main]
  workflow_dispatch:

jobs:
  build-windows-exe:
    runs-on: windows-latest

    steps:
      - name: Скачиваю код проекта
        uses: actions/checkout@v4

      - name: Устанавливаю Python
        uses: actions/setup-python@v5
        with:
          python-version: "3.11"

      - name: Устанавливаю зависимости
        run: |
          python -m pip install --upgrade pip
          pip install -r requirements.txt
          pip install -r requirements-build.txt

      - name: Скачиваю ffmpeg (чтобы вшить в exe и не требовать установки у пользователя)
        run: |
          Invoke-WebRequest -Uri "https://github.com/BtbN/FFmpeg-Builds/releases/latest/download/ffmpeg-master-latest-win64-gpl.zip" -OutFile ffmpeg.zip
          Expand-Archive ffmpeg.zip -DestinationPath ffmpeg_extracted
          $bin = Get-ChildItem -Path ffmpeg_extracted -Recurse -Filter "ffmpeg.exe" | Select-Object -First 1
          Copy-Item $bin.FullName -Destination .
          $probeBin = Get-ChildItem -Path ffmpeg_extracted -Recurse -Filter "ffprobe.exe" | Select-Object -First 1
          Copy-Item $probeBin.FullName -Destination .

      - name: Собираю ZenReels.exe
        run: |
          pyinstaller --onefile --windowed --name ZenReels `
            --collect-all customtkinter `
            --collect-all faster_whisper `
            --collect-all ctranslate2 `
            --collect-all tokenizers `
            --add-binary "ffmpeg.exe;." `
            --add-binary "ffprobe.exe;." `
            run_gui.py

      - name: Публикую готовый .exe
        uses: actions/upload-artifact@v4
        with:
          name: ZenReels-windows
          path: dist/ZenReels.exe
          retention-days: 30
