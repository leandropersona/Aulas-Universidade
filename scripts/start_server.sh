#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

if [ -d .venv ]; then
  source .venv/bin/activate
elif [ -d ../.servidor ]; then
  source ../.servidor/bin/activate
fi

if [ -z "${CLASSYNC_PASSWORD:-}" ]; then
  echo "Defina CLASSYNC_PASSWORD com uma senha forte antes de iniciar o ClassSync." >&2
  echo "Exemplo: export CLASSYNC_PASSWORD='uma-senha-longa-e-unica'" >&2
  exit 1
fi

IP="$(python - <<'PY'
import socket
try:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.connect(("10.255.255.255", 1))
        print(sock.getsockname()[0])
except OSError:
    print("127.0.0.1")
PY
)"

echo "Iniciando ClassSync em http://${IP}:8000"
echo "O servidor também está escutando em todas as interfaces na porta 8000."
exec python app/main.py
