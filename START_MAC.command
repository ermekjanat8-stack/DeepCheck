#!/bin/bash
set -euo pipefail
ROOT="$(cd -- "$(dirname "$0")" && pwd -P)"
cd "$ROOT"
finish() {
  rc=$?
  trap - EXIT
  if [ "$rc" -ne 0 ]; then
    printf '\nНе удалось запустить DeepCheck. Сохраните текст ошибки из этого окна.\n'
  fi
  if [ -t 0 ] && [ "${DEEPCHECK_NO_PAUSE:-0}" != "1" ]; then
    read -r -p "Нажмите Enter, чтобы закрыть окно… " unused || true
  fi
  exit "$rc"
}
trap finish EXIT
if [ "$(uname -s)" != "Darwin" ]; then
  echo "Этот файл запуска предназначен для macOS."
  exit 1
fi
if [ ! -x ".venv-mac/bin/python" ]; then
  DEEPCHECK_NO_PAUSE=1 /bin/bash "$ROOT/INSTALL_MAC.command"
elif ! ".venv-mac/bin/python" mac_support.py verify; then
  echo "Окружение требует проверки. Запускаем установщик…"
  DEEPCHECK_NO_PAUSE=1 /bin/bash "$ROOT/INSTALL_MAC.command"
fi
echo "Запускаем локальный сайт. Оставьте это окно открытым. Остановка: Control+C."
".venv-mac/bin/python" launch_local.py --port 8765
