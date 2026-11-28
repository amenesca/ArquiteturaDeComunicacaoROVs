#!/usr/bin/env bash
# =============================================================================
# Compila, faz Upload para o ESP32 e opcionalmente abre o Monitor Serial
# Uso:
#   bash CodigosTestes/upload_e_monitor.sh
#   bash CodigosTestes/upload_e_monitor.sh --monitor
#   bash CodigosTestes/upload_e_monitor.sh CodigosTestes/teste_simples_esp32 --monitor
# =============================================================================
set -euo pipefail

export PATH="$HOME/.local/bin:$PATH"
FQBN="${ESP32_FQBN:-esp32:esp32:esp32}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SKETCH_DIR="$SCRIPT_DIR/teste_simples_esp32"
ABRIR_MONITOR=0
PORTA=""

for arg in "$@"; do
  case "$arg" in
    --monitor|-m)
      ABRIR_MONITOR=1
      ;;
    /dev/tty*)
      PORTA="$arg"
      ;;
    *)
      if [[ -d "$arg" ]]; then
        SKETCH_DIR="$(cd "$arg" && pwd)"
      fi
      ;;
  esac
done

if ! command -v arduino-cli >/dev/null 2>&1; then
  echo "[ERRO] arduino-cli não encontrado em $HOME/.local/bin."
  exit 1
fi

echo "=== [1/3] Compilando sketch: $SKETCH_DIR (Placa: $FQBN) ==="
arduino-cli compile --fqbn "$FQBN" "$SKETCH_DIR"

if [[ -z "$PORTA" ]]; then
  PORTA="$(ls /dev/ttyUSB* /dev/ttyACM* 2>/dev/null | head -n 1 || true)"
fi

if [[ -z "$PORTA" ]]; then
  echo ""
  echo "[AVISO] Nenhuma placa ESP32 detectada em /dev/ttyUSB* ou /dev/ttyACM*."
  echo "        - Plugue o cabo USB de DADOS no ESP32 (cabo só de energia não funciona)."
  echo "        - Se aparecer e sumir rapidamente, rode: bash CodigosTestes/configurar_permissoes_ubuntu.sh"
  echo "        - A compilação acima foi concluída com SUCESSO! Quando plugar o ESP32, rode novamente."
  exit 0
fi

if [[ ! -r "$PORTA" || ! -w "$PORTA" ]]; then
  echo "[ERRO] Sem permissão de leitura/escrita em $PORTA."
  echo "       Execute: bash CodigosTestes/configurar_permissoes_ubuntu.sh"
  echo "       E depois reinicie a sessão do Ubuntu (ou teste temporariamente com sudo)."
  exit 1
fi

echo ""
echo "=== [2/3] Fazendo Upload para $PORTA ==="
echo "DICA: Se ficar preso em 'Connecting.....____', segure o botão BOOT do ESP32 por 2 segundos."
arduino-cli upload -p "$PORTA" --fqbn "$FQBN" "$SKETCH_DIR"

echo ""
echo "=== [OK] Upload concluído com sucesso em $PORTA! ==="

if [[ "$ABRIR_MONITOR" -eq 1 ]]; then
  echo "=== [3/3] Abrindo Monitor Serial (115200 bps) - Ctrl+C para sair ==="
  arduino-cli monitor -p "$PORTA" -c baudrate=115200
fi
