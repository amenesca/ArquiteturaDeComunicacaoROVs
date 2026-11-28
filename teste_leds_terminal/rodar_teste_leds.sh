#!/usr/bin/env bash
# =============================================================================
# Compila, grava leds_serial_simples.ino no ESP32 e abre o terminal interativo
# Uso:
#   bash teste_leds_terminal/rodar_teste_leds.sh
# =============================================================================
set -euo pipefail

export PATH="$HOME/.local/bin:$PATH"
DIR_ATUAL="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SKETCH_DIR="$DIR_ATUAL/leds_serial_simples"
FQBN="${ESP32_FQBN:-esp32:esp32:esp32}"

echo "=== [1/3] Compilando $SKETCH_DIR ==="
arduino-cli compile --fqbn "$FQBN" "$SKETCH_DIR"

PORTA="$(ls /dev/ttyUSB* /dev/ttyACM* 2>/dev/null | head -n 1 || true)"
if [[ -z "$PORTA" ]]; then
  echo "[ERRO] Nenhum ESP32 detectado em /dev/ttyUSB* ou /dev/ttyACM*."
  exit 1
fi

if pgrep -f "ponte_usb_desktop.py" >/dev/null 2>&1; then
  echo "[INFO] Liberando $PORTA (encerrando ponte_usb_desktop.py)..."
  pkill -f "ponte_usb_desktop.py" || true
  sleep 0.5
fi

echo "=== [2/3] Gravando em $PORTA ==="
arduino-cli upload -p "$PORTA" --fqbn "$FQBN" "$SKETCH_DIR"

echo "=== [3/3] Abrindo terminal interativo para testar os LEDs ==="
python3 "$DIR_ATUAL/terminal_leds.py" "$PORTA"
