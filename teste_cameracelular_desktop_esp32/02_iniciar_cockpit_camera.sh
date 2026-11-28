#!/usr/bin/env bash
# =============================================================================
# 02 — Inicia o Servidor Integrado (Câmera USB Tethering + ESP32) e abre o Cockpit
# Uso:
#   bash teste_cameracelular_desktop_esp32/02_iniciar_cockpit_camera.sh
# =============================================================================
set -euo pipefail

DIR_ATUAL="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PORTA_HTTP="${HTTP_PORT:-8095}"
URL="http://localhost:${PORTA_HTTP}"

for proc in "ponte_usb_desktop.py" "terminal_leds.py"; do
  if pgrep -f "$proc" >/dev/null 2>&1; then
    echo "[INFO] Liberando porta serial ocupada por $proc..."
    pkill -f "$proc" || true
    sleep 0.4
  fi
done

(
  sleep 1.2
  if command -v xdg-open >/dev/null 2>&1; then
    xdg-open "$URL" >/dev/null 2>&1 || true
  fi
) &

python3 "$DIR_ATUAL/servidor_camera_esp32.py" --port "$PORTA_HTTP"
