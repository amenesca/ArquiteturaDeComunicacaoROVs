#!/usr/bin/env bash
# =============================================================================
# HACKIES 2026 · DESAFIO 1 (D01) — BRS ROBÓTICA SUBMARINA
# Script de Emulação de Canal Marítimo (tc netem) e QoS DiffServ (HTB+FQ-CoDel)
# Plataforma: Raspberry Pi 4 (Raspberry Pi OS / Linux) c/ 2 Celulares (Multi-WAN)
# Arquivo: poc_etapa2_bancada/configurar_rede_netem_qos.sh
# =============================================================================
#
# COMO USAR NA RASPBERRY PI 4 COM 2 CELULARES:
#   • Celular 1 (Hotspot Wi-Fi -> interface wlan0) : Emula Enlace 4G/LTE Offshore
#   • Celular 2 (USB Tethering -> interface usb0)  : Emula Enlace Satelital LEO
#
#   Exemplos:
#     sudo ./configurar_rede_netem_qos.sh status
#     sudo ./configurar_rede_netem_qos.sh rota1 wlan0
#     sudo ./configurar_rede_netem_qos.sh rota2 usb0
#     sudo ./configurar_rede_netem_qos.sh rota4 wlan0 usb0
#     sudo ./configurar_rede_netem_qos.sh reset wlan0 usb0
# =============================================================================

set -euo pipefail

MODO="${1:-status}"
IF_WAN1="${2:-wlan0}"
IF_WAN2="${3:-usb0}"

limpar_interface() {
  local dev="$1"
  if ip link show "$dev" >/dev/null 2>&1; then
    tc qdisc del dev "$dev" root 2>/dev/null || true
    echo "[OK] Filas tc/netem removidas de $dev"
  fi
}

aplicar_qos_e_netem() {
  local dev="$1"
  local taxa_up_mbit="$2"
  local atraso_unidir_ms="$3"
  local jitter_ms="$4"
  local perda_pct="$5"

  if ! ip link show "$dev" >/dev/null 2>&1; then
    echo "[AVISO] Interface '$dev' não encontrada neste host. Comando tc equivalente:"
    echo "        tc qdisc replace dev $dev root netem rate ${taxa_up_mbit}mbit delay ${atraso_unidir_ms}ms ${jitter_ms}ms loss ${perda_pct}%"
    return 0
  fi

  tc qdisc del dev "$dev" root 2>/dev/null || true

  # Árvore HTB com 2 classes:
  #   1:10 -> Fila Estrita Prioritária (DSCP 46 EF: Comandos + Heartbeat, reserva 1.5 Mbit/s)
  #   1:20 -> Fila de Vídeo H.265 (AF41) e Telemetria sob FQ-CoDel + Emulação netem
  tc qdisc add dev "$dev" root handle 1: htb default 20
  tc class add dev "$dev" parent 1: classid 1:1 htb rate "${taxa_up_mbit}mbit" ceil "${taxa_up_mbit}mbit"
  tc class add dev "$dev" parent 1:1 classid 1:10 htb rate 1500kbit ceil "${taxa_up_mbit}mbit" prio 1
  tc class add dev "$dev" parent 1:1 classid 1:20 htb rate "$((taxa_up_mbit - 1))mbit" ceil "${taxa_up_mbit}mbit" prio 2

  tc qdisc add dev "$dev" parent 1:10 handle 10: netem delay "${atraso_unidir_ms}ms" "${jitter_ms}ms" loss "${perda_pct}%"
  tc qdisc add dev "$dev" parent 1:20 handle 20: netem delay "${atraso_unidir_ms}ms" "${jitter_ms}ms" loss "${perda_pct}%"

  # Filtro u32 para direcionar pacotes marcados com DSCP 46 (EF -> TOS 0xb8) para a fila 1:10
  tc filter add dev "$dev" protocol ip parent 1:0 prio 1 u32 match ip tos 0xb8 0xfc flowid 1:10

  echo "[OK] Interface $dev configurada -> Taxa=${taxa_up_mbit} Mbps | Delay=${atraso_unidir_ms} ms (±${jitter_ms} ms) | Perda=${perda_pct}% | Fila DSCP 46 EF ativa"
}

case "$MODO" in
  rota1)
    echo "=== Aplicando Perfil ROTA 1 (Fibra + 4G/LTE Offshore: RTT ~60 ms, Up 20 Mbps) em $IF_WAN1 ==="
    aplicar_qos_e_netem "$IF_WAN1" 20 30 4 0.3
    ;;
  rota2)
    echo "=== Aplicando Perfil ROTA 2 (Starlink LEO no RSV: RTT ~115 ms [Op1] / 92 ms [Op2], Up 20 Mbps) em $IF_WAN2 ==="
    aplicar_qos_e_netem "$IF_WAN2" 20 58 9 0.8
    ;;
  rota3)
    echo "=== Aplicando Perfil ROTA 3 (Ponte Starlink FPSO + 4G: RTT ~145 ms, Up 15 Mbps) em $IF_WAN1 ==="
    aplicar_qos_e_netem "$IF_WAN1" 15 73 11 1.0
    ;;
  rota4)
    echo "=== Aplicando Perfil ROTA 4 ASSIMÉTRICA (Ida Comandos via $IF_WAN1 [40 ms] / Volta Vídeo via $IF_WAN2 [90 ms]) ==="
    aplicar_qos_e_netem "$IF_WAN1" 20 40 4 0.3
    aplicar_qos_e_netem "$IF_WAN2" 35 90 8 0.7
    ;;
  rota5)
    echo "=== Aplicando Perfil ROTA 5 ASSIMÉTRICA INVERSA (Ida via $IF_WAN2 [85 ms] / Volta via $IF_WAN1 [45 ms]) ==="
    aplicar_qos_e_netem "$IF_WAN2" 20 85 9 0.8
    aplicar_qos_e_netem "$IF_WAN1" 15 45 5 0.5
    ;;
  reset)
    limpar_interface "$IF_WAN1"
    limpar_interface "$IF_WAN2"
    ;;
  status|*)
    echo "=== Estado Atual das Interfaces de Rede e Filas tc ==="
    ip -br addr
    echo "--- Filas tc em $IF_WAN1 ---"
    tc qdisc show dev "$IF_WAN1" 2>/dev/null || echo "Interface $IF_WAN1 não presente"
    echo "--- Filas tc em $IF_WAN2 ---"
    tc qdisc show dev "$IF_WAN2" 2>/dev/null || echo "Interface $IF_WAN2 não presente"
    ;;
esac
