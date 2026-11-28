#!/usr/bin/env bash
# =============================================================================
# 01 — Compila e grava o firmware de 8 LEDs no ESP32 (/dev/ttyUSB0)
# Uso:
#   bash teste_cameracelular_desktop_esp32/01_upload_esp32.sh
# =============================================================================
set -euo pipefail

export PATH="$HOME/.local/bin:$PATH"
DIR_ATUAL="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SKETCH_DIR="$DIR_ATUAL/esp32_rov_leds_camera"
FQBN="${ESP32_FQBN:-esp32:esp32:esp32}"

echo "=== [1/2] Compilando $SKETCH_DIR ==="
arduino-cli compile --fqbn "$FQBN" "$SKETCH_DIR"

PORTA="$(ls /dev/ttyUSB* /dev/ttyACM* 2>/dev/null | head -n 1 || true)"
if [[ -z "$PORTA" ]]; then
  echo "[ERRO] Nenhum ESP32 detectado em /dev/ttyUSB* ou /dev/ttyACM*."
  exit 1
fi

for proc in "servidor_camera_esp32.py" "ponte_usb_desktop.py" "terminal_leds.py"; do
  if pgrep -f "$proc" >/dev/null 2>&1; then
    echo "[INFO] Encerrando $proc temporariamente para liberar $PORTA..."
    pkill -f "$proc" || true
    sleep 0.4
  fi
done

echo "=== [2/2] Gravando em $PORTA ==="
arduino-cli upload -p "$PORTA" --fqbn "$FQBN" "$SKETCH_DIR"
echo "=== [OK] Firmware gravado em $PORTA! ==="
echo ">>> Agora rode: bash teste_cameracelular_desktop_esp32/02_iniciar_cockpit_camera.sh"
