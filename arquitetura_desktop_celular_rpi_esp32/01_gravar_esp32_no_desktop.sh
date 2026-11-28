#!/usr/bin/env bash
# =============================================================================
# Compila e grava `esp32_rov_final.ino` quando o ESP32 estiver plugado no Desktop
# (Observação: se o seu ESP32 já estava rodando o código dos 8 LEDs da etapa
#  anterior, NÃO precisa regravar — ele já é 100% compatível no Raspberry Pi 3!)
# =============================================================================
set -euo pipefail

PASTA_SCRIPT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SKETCH="${PASTA_SCRIPT}/esp32_rov_final"
ARDUINO_BIN="${HOME}/.local/bin/arduino-cli"
if ! command -v "$ARDUINO_BIN" >/dev/null 2>&1; then
  ARDUINO_BIN="arduino-cli"
fi

PORTA="${1:-}"
if [[ -z "$PORTA" ]]; then
  PORTA="$(ls /dev/ttyUSB* /dev/ttyACM* 2>/dev/null | head -n 1 || true)"
fi

echo "=== [1/2] Compilando firmware esp32_rov_final (ESP32 + 8 LEDs + Rota 8) ==="
"$ARDUINO_BIN" compile --fqbn esp32:esp32:esp32 "$SKETCH"

if [[ -z "$PORTA" ]]; then
  echo ""
  echo "[AVISO] Nenhum ESP32 detectado nas portas USB deste Desktop agora"
  echo "        (provavelmente ele já está plugado lá no Raspberry Pi 3!)."
  echo "        Se precisar regravá-lo, plugue-o rapidamente no Desktop e rode novamente:"
  echo "        bash arquitetura_desktop_celular_rpi_esp32/01_gravar_esp32_no_desktop.sh"
  exit 0
fi

echo "=== [2/2] Gravando no ESP32 em ${PORTA} ==="
"$ARDUINO_BIN" upload -p "$PORTA" --fqbn esp32:esp32:esp32 "$SKETCH"
echo ""
echo "[SUCESSO] Firmware gravado! Agora conecte o cabo USB do ESP32 no Raspberry Pi 3."
