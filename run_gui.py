"""
Единая точка входа для запуска приложения — и для обычного запуска через
`python run_gui.py`, и как цель для PyInstaller при сборке .exe.
"""
from app import main

if __name__ == "__main__":
    main()
