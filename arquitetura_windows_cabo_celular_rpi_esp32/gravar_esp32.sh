#!/usr/bin/env bash
# =============================================================================
# Compila e faz o upload da última versão do firmware (`esp32_rov_final.ino`)
# do projeto `arquitetura_windows_cabo_celular_rpi_esp32` para o ESP32.
#
# Uso:
#   bash arquitetura_windows_cabo_celular_rpi_esp32/gravar_esp32.sh
#   bash arquitetura_windows_cabo_celular_rpi_esp32/gravar_esp32.sh /dev/ttyUSB0
# =============================================================================
set -euo pipefail

PASTA_SCRIPT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SKETCH="${PASTA_SCRIPT}/esp32_rov_final"
FQBN="esp32:esp32:esp32"

ARDUINO_BIN="${HOME}/.local/bin/arduino-cli"
if ! command -v "$ARDUINO_BIN" >/dev/null 2>&1; then
  ARDUINO_BIN="$(command -v arduino-cli || true)"
fi

if [[ -z "$ARDUINO_BIN" ]]; then
  echo "[ERRO] arduino-cli não encontrado em ~/.local/bin/arduino-cli nem no PATH."
  exit 1
fi

PORTA="${1:-}"
if [[ -z "$PORTA" ]]; then
  PORTA="$(ls /dev/ttyUSB* /dev/ttyACM* 2>/dev/null | head -n 1 || true)"
fi

echo "=== [1/2] Compilando firmware esp32_rov_final (SLA 150 ms + 8 LEDs + Rota 8) ==="
"$ARDUINO_BIN" compile --fqbn "$FQBN" "$SKETCH"

if [[ -z "$PORTA" ]]; then
  echo ""
  echo "[AVISO] Nenhum ESP32 encontrado em /dev/ttyUSB* ou /dev/ttyACM* neste computador."
  echo "        Plugue o cabo USB do ESP32 neste PC Linux e rode novamente:"
  echo "        bash ${PASTA_SCRIPT}/gravar_esp32.sh"
  exit 1
fi

if [[ ! -r "$PORTA" || ! -w "$PORTA" ]]; then
  echo "[AVISO] Sem permissão direta em ${PORTA}. Tentando corrigir ou use sudo..."
fi

echo "=== [2/2] Fazendo upload para o ESP32 na porta ${PORTA} ==="
"$ARDUINO_BIN" upload -p "$PORTA" --fqbn "$FQBN" "$SKETCH"

echo ""
echo "[SUCESSO] Última versão gravada no ESP32 (${PORTA})!"
echo "         Agora pode plugar o ESP32 de volta no USB do Raspberry Pi 3."

