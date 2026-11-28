#!/usr/bin/env bash
# =============================================================================
# 03 — Sobe a Ponte USB Desktop <-> ESP32 e abre a Interface HTML no navegador
# Uso:
#   bash teste_desktop_esp32/03_iniciar_teste_desktop.sh
# =============================================================================
set -euo pipefail

DIR_ATUAL="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PORTA_HTTP="${HTTP_PORT:-8090}"
URL="http://localhost:${PORTA_HTTP}"

echo "========================================================================"
echo "  TESTE DIRETO DESKTOP UBUNTU <-> ESP32 VIA USB"
echo "========================================================================"

PORTA_USB="$(ls /dev/ttyUSB* /dev/ttyACM* 2>/dev/null | head -n 1 || true)"
if [[ -n "$PORTA_USB" && ( ! -r "$PORTA_USB" || ! -w "$PORTA_USB" ) ]]; then
  echo "[AVISO] ESP32 detectado em $PORTA_USB, mas sem permissão para '$USER'."
  echo "        Rode: bash teste_desktop_esp32/01_configurar_usb_ubuntu.sh"
fi

# Abre o navegador em segundo plano 1 segundo após o servidor subir
(
  sleep 1.2
  if command -v xdg-open >/dev/null 2>&1; then
    xdg-open "$URL" >/dev/null 2>&1 || true
  fi
) &

echo "Iniciando servidor USB/HTTP em $URL ..."
echo "Pressione Ctrl+C aqui no terminal para encerrar."
echo ""
python3 "$DIR_ATUAL/ponte_usb_desktop.py" --port "$PORTA_HTTP"
