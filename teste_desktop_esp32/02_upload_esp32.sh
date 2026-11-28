#!/usr/bin/env bash
# =============================================================================
# 02 — Compila e faz Upload do código Arduino para o ESP32 plugado no Desktop
# Uso:
#   bash teste_desktop_esp32/02_upload_esp32.sh
#   bash teste_desktop_esp32/02_upload_esp32.sh --monitor
# =============================================================================
set -euo pipefail

export PATH="$HOME/.local/bin:$PATH"
DIR_ATUAL="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SKETCH_DIR="$DIR_ATUAL/esp32_rov_desktop"
FQBN="${ESP32_FQBN:-esp32:esp32:esp32}"
ABRIR_MONITOR=0
PORTA=""

for arg in "$@"; do
  case "$arg" in
    --monitor|-m) ABRIR_MONITOR=1 ;;
    /dev/tty*) PORTA="$arg" ;;
  esac
done

echo "=== [1/3] Compilando $SKETCH_DIR ==="
arduino-cli compile --fqbn "$FQBN" "$SKETCH_DIR"

if [[ -z "$PORTA" ]]; then
  PORTA="$(ls /dev/ttyUSB* /dev/ttyACM* 2>/dev/null | head -n 1 || true)"
fi

if [[ -z "$PORTA" ]]; then
  echo ""
  echo "[AVISO] Compilação OK! Porém nenhum ESP32 foi detectado em /dev/ttyUSB* ou /dev/ttyACM*."
  echo "        Plugue o ESP32 com um cabo USB de DADOS e rode este script novamente."
  exit 0
fi

if [[ ! -r "$PORTA" || ! -w "$PORTA" ]]; then
  echo "[ERRO] Sem permissão em $PORTA. Rode primeiro:"
  echo "       bash teste_desktop_esp32/01_configurar_usb_ubuntu.sh"
  exit 1
fi

echo ""
if pgrep -f "ponte_usb_desktop.py" >/dev/null 2>&1; then
  echo "[INFO] Encerrando ponte_usb_desktop.py temporariamente para liberar $PORTA..."
  pkill -f "ponte_usb_desktop.py" || true
  sleep 0.5
fi

echo "=== [2/3] Fazendo Upload para $PORTA ==="
echo "DICA: Se aparecer 'Connecting.....____', segure o botão BOOT do ESP32 por 2 segundos."
arduino-cli upload -p "$PORTA" --fqbn "$FQBN" "$SKETCH_DIR"
echo "=== [OK] Upload concluído em $PORTA! ==="
echo ">>> Agora inicie a interface com: bash teste_desktop_esp32/03_iniciar_teste_desktop.sh"

if [[ "$ABRIR_MONITOR" -eq 1 ]]; then
  echo "=== [3/3] Abrindo Monitor Serial (115200 bps) ==="
  arduino-cli monitor -p "$PORTA" -c baudrate=115200
fi
