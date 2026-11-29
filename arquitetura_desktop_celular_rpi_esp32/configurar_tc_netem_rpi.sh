#!/usr/bin/env bash
# =============================================================================
# Script opcional p/ rodar no Raspberry Pi 3 com sudo caso queira emular atraso
# diretamente no kernel Linux (`tc netem`) nas interfaces wlan0 e usb0/enx*
# Uso no Raspberry Pi 3:
#   sudo bash ~/rov_bancada/configurar_tc_netem_rpi.sh status
#   sudo bash ~/rov_bancada/configurar_tc_netem_rpi.sh rota1
#   sudo bash ~/rov_bancada/configurar_tc_netem_rpi.sh rota2
#   sudo bash ~/rov_bancada/configurar_tc_netem_rpi.sh rota4
#   sudo bash ~/rov_bancada/configurar_tc_netem_rpi.sh reset
# =============================================================================
set -euo pipefail

MODO="${1:-status}"
IF_WIFI="${2:-wlan0}"
IF_USB="$(ip -br link | awk '{print $1}' | grep -E '^(usb|enx|rndis)' | head -n 1 || true)"
IF_USB="${3:-${IF_USB:-usb0}}"

limpar() {
  local dev="$1"
  if ip link show "$dev" >/dev/null 2>&1; then
    tc qdisc del dev "$dev" root 2>/dev/null || true
    echo "[OK] tc netem limpo em $dev"
  fi
}

aplicar() {
  local dev="$1" delay="$2" jit="$3" loss="$4"
  if ip link show "$dev" >/dev/null 2>&1; then
    tc qdisc replace dev "$dev" root netem delay "${delay}ms" "${jit}ms" loss "${loss}%"
    echo "[OK] $dev -> delay=${delay}ms ±${jit}ms | loss=${loss}%"
  else
    echo "[AVISO] Interface $dev não presente no momento."
  fi
}

case "$MODO" in
  rota1)
    echo "=== ROTA 1: Fibra + 4G Offshore (Baixa Latência Simétrica) ==="
    limpar "$IF_USB"
    aplicar "$IF_WIFI" 25 4 0.2
    ;;
  rota2)
    echo "=== ROTA 2: Satélite LEO Simétrico (Margem SLA <= 150 ms) ==="
    aplicar "$IF_WIFI" 55 10 0.5
    aplicar "$IF_USB"  55 10 0.5
    ;;
  rota4)
    echo "=== ROTA 4 ASSIMÉTRICA: Comando Rápido ($IF_WIFI <= 100 ms) + Vídeo LEO ($IF_USB) ==="
    aplicar "$IF_WIFI" 28 4 0.2
    aplicar "$IF_USB"  65 10 0.5
    ;;
  reset)
    limpar "$IF_WIFI"
    limpar "$IF_USB"
    ;;
  status|*)
    ip -br addr
    echo "--- Filas tc ativas ---"
    tc qdisc show dev "$IF_WIFI" 2>/dev/null || true
    tc qdisc show dev "$IF_USB" 2>/dev/null || true
    ;;
esac
