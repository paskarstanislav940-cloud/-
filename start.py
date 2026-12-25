"""Меню запуска: само ставит зависимости, спрашивает настройки и запускает сбор.

Открывается двойным кликом по start.bat (Windows) или start.command (macOS).
"""

import hashlib
import os
import re
import shutil
import subprocess
import sys
import venv
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ENV_FILE = ROOT / ".env"
VENV = ROOT / ".venv"
VENV_PYTHON = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
TOKEN_URL = "https://github.com/settings/personal-access-tokens/new"


def run(command: list) -> int:
    """Ctrl+C останавливает программу, но не меню: она успевает всё сохранить."""
    process = subprocess.Popen([str(c) for c in command], cwd=ROOT)
    while True:
        try:
            return process.wait()
        except KeyboardInterrupt:
            pass


def install() -> None:
    requirements = ROOT / "requirements.txt"
    version = hashlib.sha256(requirements.read_bytes()).hexdigest()
    marker = VENV / "installed.txt"
    if VENV_PYTHON.exists() and marker.exists() and marker.read_text() == version:
        return
    print("Первый запуск: устанавливаю всё нужное, это около минуты...")
    # clear: папка могла остаться от прерванной установки
    venv.create(VENV, with_pip=True, clear=True)
    pip = [VENV_PYTHON, "-m", "pip", "install", "-q", "--disable-pip-version-check"]
    if run([*pip, "-r", requirements]) != 0:
        sys.exit("Не удалось установить библиотеки. Проверьте интернет и запустите ещё раз.")
    marker.write_text(version)


def set_env(name: str, value: str) -> None:
    text = ENV_FILE.read_text(encoding="utf-8")
    line = f"{name}={value}"
    text, count = re.subn(rf"^{name}=.*$", lambda _: line, text, flags=re.M)
    if not count:
        text = text.rstrip("\n") + f"\n{line}\n"
    ENV_FILE.write_text(text, encoding="utf-8")


def setup_token() -> None:
    print("\n--- Токен GitHub (бесплатный, ускоряет поиск в 3 раза) ---")
    print("Сейчас откроется страница GitHub. Нужно: вписать любое имя в Token name,")
    print("внизу нажать Generate token и скопировать результат (github_pat_...).")
    webbrowser.open(TOKEN_URL)
    token = input("Вставьте токен и нажмите Enter (или просто Enter, чтобы пропустить): ").strip()
    if token:
        set_env("GITHUB_TOKEN", token)
        print("Токен сохранён.")


def setup_llm() -> None:
    print("\n--- Описания на русском ---")
    print("1. Без нейросети: быстро, описания на языке оригинала")
    print("2. Ollama: бесплатно, на этом компьютере (модель 3,4 ГБ)")
    print("3. OpenAI: нужен платный ключ, примерно $0,3-1 за 2000 проектов")
    choice = input("Выберите 1, 2 или 3: ").strip()
    if choice == "2":
        if not shutil.which("ollama"):
            webbrowser.open("https://ollama.com/download")
            print("Ollama не найдена. Установите её с открывшейся страницы, закройте это окно,")
            print("запустите снова и выберите в меню пункт 6.")
            set_env("SUMMARIZE_ENABLED", "False")
            return
        if run(["ollama", "pull", "gemma3:4b"]) != 0:
            print("Модель не скачалась. Откройте программу Ollama и повторите пункт 6.")
            set_env("SUMMARIZE_ENABLED", "False")
            return
        set_env("LLM_PROVIDER", "ollama")
        set_env("OLLAMA_MODEL", "gemma3:4b")
    elif choice == "3":
        key = input("Вставьте ключ OpenAI (sk-...): ").strip()
        if not key:
            print("Ключ не введён, настройки не изменены.")
            return
        set_env("LLM_PROVIDER", "openai")
        set_env("OPENAI_API_KEY", key)
    elif choice != "1":
        print("Настройки не изменены.")
        return
    set_env("SUMMARIZE_ENABLED", "False" if choice == "1" else "True")
    print("Сохранено.")


def open_result(name: str) -> None:
    path = ROOT / f"{name}.csv"
    if not path.exists():
        print("Файла с результатом пока нет.")
        return
    print(f"Результат: {path}")
    try:
        if os.name == "nt":
            os.startfile(path)
        else:
            subprocess.call(["open" if sys.platform == "darwin" else "xdg-open", str(path)])
    except OSError:
        print("Не получилось открыть автоматически, откройте этот файл в Excel.")


def main() -> None:
    if sys.version_info < (3, 10):
        sys.exit("Нужен Python 3.10 или новее: https://www.python.org/downloads/")
    install()
    if not ENV_FILE.exists():
        shutil.copyfile(ROOT / ".env.example", ENV_FILE)
        set_env("SUMMARIZE_ENABLED", "False")
        setup_token()
        setup_llm()
    collector = [VENV_PYTHON, ROOT / "github_collector.py"]
    while True:
        print("\n========== Сбор проектов с GitHub ==========")
        print("1. Проба: 20 проектов")
        print("2. Полный сбор (или продолжить прерванный)")
        print("3. Дописать описания нейросетью")
        print("4. Открыть результат")
        print("5. Сменить токен GitHub")
        print("6. Настроить описания на русском")
        print("0. Выход")
        choice = input("Введите номер и нажмите Enter: ").strip()
        if choice == "1":
            # Отдельный файл, чтобы проба не смешалась с полным сбором
            if run([*collector, "--output", "test", "--target", "20"]) == 0:
                open_result("test")
        elif choice == "2":
            print("Остановить можно через Ctrl+C, собранное сохранится.")
            if run([*collector, "--output", "github_repos"]) == 0:
                open_result("github_repos")
        elif choice == "3":
            run([*collector, "--output", "github_repos", "--resummarize"])
        elif choice == "4":
            open_result("github_repos")
        elif choice == "5":
            setup_token()
        elif choice == "6":
            setup_llm()
        elif choice == "0":
            return


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print()
