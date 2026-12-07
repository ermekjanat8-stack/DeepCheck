#!/bin/bash
set -euo pipefail
ROOT="$(cd -- "$(dirname "$0")" && pwd -P)"
cd "$ROOT"
finish() {
  rc=$?
  trap - EXIT
  if [ "$rc" -ne 0 ]; then
    printf '\nУстановка не завершена. Сохраните текст ошибки из этого окна.\n'
  fi
  if [ -t 0 ] && [ "${DEEPCHECK_NO_PAUSE:-0}" != "1" ]; then
    read -r -p "Нажмите Enter, чтобы закрыть окно… " unused || true
  fi
  exit "$rc"
}
trap finish EXIT
if [ "$(uname -s)" != "Darwin" ]; then
  echo "Этот установщик предназначен для macOS."
  exit 1
fi
OS_MAJOR="$(sw_vers -productVersion | cut -d. -f1)"
if [ "$OS_MAJOR" -lt 13 ]; then
  echo "Для этой сборки требуется macOS 13 или новее."
  exit 1
fi
PYTHON=""
for candidate in "/Library/Frameworks/Python.framework/Versions/3.12/bin/python3.12" "/opt/homebrew/bin/python3.12" "/usr/local/bin/python3.12" "python3.12"; do
  if command -v "$candidate" >/dev/null 2>&1; then
    if "$candidate" -c 'import sys; raise SystemExit(0 if sys.version_info[:2] == (3,12) else 1)' >/dev/null 2>&1; then
      PYTHON="$candidate"
      break
    fi
  fi
done
if [ -z "$PYTHON" ]; then
  echo "Установите Python 3.12 для macOS, затем снова запустите INSTALL_MAC.command."
  echo "Официальный установщик: https://www.python.org/downloads/macos/"
  exit 1
fi
"$PYTHON" mac_support.py preflight
ARCH="$("$PYTHON" -c 'import platform; print(platform.machine())')"
case "$ARCH" in
  arm64) LOCK="requirements-macos-arm64.lock" ;;
  x86_64) LOCK="requirements-macos-x86_64.lock" ;;
  *) echo "Неподдерживаемая архитектура Python: $ARCH"; exit 1 ;;
esac
if [ -e ".venv-mac" ] && [ ! -x ".venv-mac/bin/python" ]; then
  echo "Папка .venv-mac повреждена или перенесена с другого компьютера."
  echo "Переименуйте только эту папку и запустите установку заново. Базу scanner-data сохраняйте."
  exit 1
fi
if [ -x ".venv-mac/bin/python" ]; then
  if ! ".venv-mac/bin/python" -c 'import platform,sys; assert sys.version_info[:2]==(3,12); assert platform.machine()==sys.argv[1]' "$ARCH"; then
    echo "Существующее окружение использует другой Python или архитектуру. Переименуйте .venv-mac и повторите установку."
    exit 1
  fi
else
  "$PYTHON" -m venv .venv-mac
fi
echo "Устанавливаем библиотеки. На этом шаге нужен интернет…"
".venv-mac/bin/python" -m pip install --upgrade pip
".venv-mac/bin/python" -m pip install --only-binary=:all: -r "$LOCK"
echo "Проверяем целостность включённых моделей…"
".venv-mac/bin/python" mac_support.py models
echo "Проверяем локальные вычисления. Первый запуск может занять некоторое время…"
".venv-mac/bin/python" mac_support.py smoke
".venv-mac/bin/python" mac_support.py record
printf '\nГотово. Теперь откройте START_MAC.command.\n'
