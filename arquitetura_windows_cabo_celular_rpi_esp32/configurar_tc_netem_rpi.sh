#!/usr/bin/env bash
# =============================================================================
# Emulação opcional no kernel Linux (`tc netem`) do Raspberry Pi 3 separando:
#   - eth0  (Rota 1 — Cabo / Fibra direta até a embarcação)
#   - wlan0 (Rota 2 — Celular Sem Fio 4G / Satélite LEO)
# Uso no Raspberry Pi 3:
#   sudo bash ~/rov_bancada/configurar_tc_netem_rpi.sh status
#   sudo bash ~/rov_bancada/configurar_tc_netem_rpi.sh rota1
#   sudo bash ~/rov_bancada/configurar_tc_netem_rpi.sh rota2
#   sudo bash ~/rov_bancada/configurar_tc_netem_rpi.sh rota4
#   sudo bash ~/rov_bancada/configurar_tc_netem_rpi.sh reset
# =============================================================================
set -euo pipefail

MODO="${1:-status}"
IF_CABO="${2:-eth0}"
IF_WIFI="${3:-wlan0}"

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
    echo "=== ROTA 1: Cabo / Fibra Direta (Meta Ideal <= 100 ms) ==="
    limpar "$IF_WIFI"
    aplicar "$IF_CABO" 28 4 0.1
    ;;
  rota2)
    echo "=== ROTA 2: Sem Fio Celular / Satélite LEO (Teto SLA <= 150 ms) ==="
    aplicar "$IF_CABO" 55 10 0.5
    aplicar "$IF_WIFI" 55 10 0.5
    ;;
  rota4)
    echo "=== ROTA 4 ASSIMÉTRICA: Comando Cabo ($IF_CABO) + Vídeo Celular ($IF_WIFI) ==="
    aplicar "$IF_CABO" 28 4 0.1
    aplicar "$IF_WIFI" 65 10 0.5
    ;;
  reset)
    limpar "$IF_CABO"
    limpar "$IF_WIFI"
    ;;
  status|*)
    ip -4 -br addr
    echo "--- Filas tc ativas ---"
    tc qdisc show dev "$IF_CABO" 2>/dev/null || true
    tc qdisc show dev "$IF_WIFI" 2>/dev/null || true
    ;;
esac
