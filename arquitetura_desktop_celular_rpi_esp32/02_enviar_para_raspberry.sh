#!/usr/bin/env bash
# =============================================================================
# Envia todos os arquivos necessários do Desktop Ubuntu para o Raspberry Pi 3
# (`artur@192.168.18.165:~/rov_bancada/`) compartilhando sessão SSH (ControlMaster)
# =============================================================================
set -euo pipefail

RPI_USER="${1:-artur}"
RPI_IP="${2:-192.168.18.165}"
PASTA_LOCAL="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SSH_SOCK="/tmp/ssh_rov_${RPI_USER}_${RPI_IP}"
SSH_OPTS=(-o ControlMaster=auto -o "ControlPath=${SSH_SOCK}" -o ControlPersist=180s)

echo "========================================================================="
echo " 📦 Enviando servidor SD-WAN e Cockpit para ${RPI_USER}@${RPI_IP}:~/rov_bancada"
echo "========================================================================="

tar -czf - -C "$PASTA_LOCAL" \
  rpi_servidor_borda.py \
  cockpit_occ_desktop.html \
  configurar_tc_netem_rpi.sh \
  ARQUITETURA_CONEXAO_E_ESPECIFICACAO.md \
  | ssh "${SSH_OPTS[@]}" "${RPI_USER}@${RPI_IP}" \
    "mkdir -p ~/rov_bancada && tar -xzf - -C ~/rov_bancada && chmod +x ~/rov_bancada/rpi_servidor_borda.py ~/rov_bancada/configurar_tc_netem_rpi.sh && echo '' && echo '[OK] Arquivos atualizados em ~/rov_bancada:' && ls -lh ~/rov_bancada"

echo ""
echo "✅ Próximo passo: inicie (ou reinicie) o servidor remoto rodando:"
echo "   bash arquitetura_desktop_celular_rpi_esp32/03_iniciar_remoto_e_abrir_cockpit.sh"
