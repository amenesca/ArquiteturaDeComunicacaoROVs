#!/usr/bin/env bash
# =============================================================================
# Sincroniza automaticamente a versão mais recente do servidor + Cockpit para o
# Raspberry Pi 3 (`artur@192.168.18.165`), reinicia `rpi_servidor_borda.py` na
# porta 8095 pedindo a senha SSH APENAS UMA VEZ e abre o Firefox no Desktop!
# =============================================================================
set -euo pipefail

RPI_USER="${1:-artur}"
RPI_IP="${2:-192.168.18.165}"
PORTA="${3:-8095}"
URL_COCKPIT="http://${RPI_IP}:${PORTA}"
PASTA_LOCAL="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SSH_SOCK="/tmp/ssh_rov_${RPI_USER}_${RPI_IP}"
SSH_OPTS=(-o ControlMaster=auto -o "ControlPath=${SSH_SOCK}" -o ControlPersist=180s)

# Remove eventual socket antigo travado antes de iniciar
ssh -O exit -o "ControlPath=${SSH_SOCK}" "${RPI_USER}@${RPI_IP}" >/dev/null 2>&1 || true
rm -f "${SSH_SOCK}" >/dev/null 2>&1 || true

echo "========================================================================="
echo " 🚀 Atualizando e iniciando Gateway no Raspberry Pi (${RPI_USER}@${RPI_IP}:${PORTA})"
echo "    (Digite a senha SSH apenas 1 vez; os arquivos serão sincronizados e"
echo "     o servidor iniciará automaticamente!)"
echo "========================================================================="

# Passo 1: Encerra eventual instância Python anterior (usando ^python3 p/ nunca
# matar o próprio shell bash do SSH!) e extrai os arquivos novos
tar -czf - -C "$PASTA_LOCAL" \
  rpi_servidor_borda.py \
  cockpit_occ_desktop.html \
  configurar_tc_netem_rpi.sh \
  ARQUITETURA_CONEXAO_E_ESPECIFICACAO.md \
  | ssh "${SSH_OPTS[@]}" "${RPI_USER}@${RPI_IP}" \
    "pkill -f '^python3.*rpi_servidor_borda' >/dev/null 2>&1 || true; mkdir -p ~/rov_bancada && tar -xzf - -C ~/rov_bancada && chmod +x ~/rov_bancada/rpi_servidor_borda.py ~/rov_bancada/configurar_tc_netem_rpi.sh"

# Aguarda em background até o Raspberry Pi responder HTTP na porta 8095 para abrir o Firefox
(
  sleep 1.2
  for _ in $(seq 1 60); do
    if curl -sf --max-time 1 "${URL_COCKPIT}/api/state" >/dev/null 2>&1; then
      xdg-open "${URL_COCKPIT}" >/dev/null 2>&1 || true
      exit 0
    fi
    sleep 0.5
  done
) &
PID_WAIT_BROWSER=$!
trap 'kill "$PID_WAIT_BROWSER" 2>/dev/null || true' EXIT

# Passo 2: Executa diretamente o servidor Python reaproveitando a conexão SSH já autenticada
ssh -t "${SSH_OPTS[@]}" "${RPI_USER}@${RPI_IP}" \
  "python3 -u ~/rov_bancada/rpi_servidor_borda.py --port ${PORTA}"
