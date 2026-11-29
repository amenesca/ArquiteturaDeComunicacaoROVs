#!/usr/bin/env bash
# =============================================================================
# Configura a porta RJ45 (`eth0`) do Raspberry Pi 3 para LIGAÇÃO DIRETA por cabo
# Ethernet no adaptador USB-RJ45 do Laptop Windows (192.168.50.2/24):
#   1. Mantém o IP 192.168.50.2/24 persistente (mesmo puxando/replugando o cabo
#      ao vivo durante o Pitch ou reiniciando o Raspberry Pi!);
#   2. NÃO define Gateway Padrão em eth0 (`never-default` / `nogateway`), para
#      que o Wi-Fi do Celular Satélite (`wlan0`) continue 100% independente;
#   3. Se `dnsmasq` estiver disponível (ou puder ser instalado), entrega IP
#      automático (192.168.50.10–50 SEM gateway) para o adaptador USB-RJ45 do
#      Windows funcionar Plug-and-Play mesmo sem Administrador!
#
# Uso (rodar 1 única vez no Raspberry Pi 3):
#   sudo bash ~/rov_bancada/configurar_cabo_direto_rpi.sh
# =============================================================================
set -euo pipefail

IF_CABO="${1:-eth0}"
IP_CIDR="${2:-192.168.50.2/24}"
IP_PURO="${IP_CIDR%/*}"

if [[ "${EUID:-$(id -u)}" -ne 0 ]]; then
  echo "[AVISO] Reexecutando com sudo..."
  exec sudo bash "$0" "$@"
fi

if ! ip link show "$IF_CABO" >/dev/null 2>&1; then
  echo "[ERRO] Interface '$IF_CABO' não encontrada no Raspberry Pi 3."
  ip -br link
  exit 1
fi

echo "=== 1/3 Configurando IP fixo persistente ($IP_CIDR) em $IF_CABO ==="
if command -v nmcli >/dev/null 2>&1 && systemctl is-active --quiet NetworkManager; then
  CON_NAME="rov-cabo-direto"
  if nmcli -t -f NAME connection show | grep -Fxq "$CON_NAME"; then
    nmcli connection modify "$CON_NAME" \
      connection.interface-name "$IF_CABO" \
      ipv4.method manual \
      ipv4.addresses "$IP_CIDR" \
      ipv4.never-default yes \
      ipv6.method ignore \
      connection.autoconnect yes \
      connection.autoconnect-priority 100
  else
    nmcli connection add type ethernet con-name "$CON_NAME" ifname "$IF_CABO" \
      ipv4.method manual \
      ipv4.addresses "$IP_CIDR" \
      ipv4.never-default yes \
      ipv6.method ignore \
      connection.autoconnect yes \
      connection.autoconnect-priority 100
  fi
  nmcli connection modify "Wired connection 1" connection.autoconnect no >/dev/null 2>&1 || true
  nmcli connection up "$CON_NAME" >/dev/null 2>&1 || true
  echo "[OK] Perfil persistente NetworkManager '$CON_NAME' salvo ($IP_CIDR sem gateway)."
elif [[ -f /etc/dhcpcd.conf ]]; then
  if ! grep -q "# ROV_CABO_DIRETO_ETH0" /etc/dhcpcd.conf; then
    cat >> /etc/dhcpcd.conf <<EOF

# ROV_CABO_DIRETO_ETH0
interface ${IF_CABO}
static ip_address=${IP_CIDR}
nogateway
EOF
    systemctl restart dhcpcd >/dev/null 2>&1 || true
  fi
  echo "[OK] IP estático persistente salvo em /etc/dhcpcd.conf ($IP_CIDR nogateway)."
fi

# Garante aplicação imediata na interface física mesmo se o cabo ainda estiver solto
ip link set "$IF_CABO" up || true
ip addr replace "$IP_CIDR" dev "$IF_CABO"

echo "=== 2/3 Verificando DHCP local sem gateway p/ Adaptador USB-RJ45 (Plug-and-Play) ==="
if ! command -v dnsmasq >/dev/null 2>&1; then
  echo "[INFO] Tentando instalar dnsmasq p/ entregar IP automático ao adaptador USB-RJ45..."
  apt-get update -qq >/dev/null 2>&1 && apt-get install -y -qq dnsmasq >/dev/null 2>&1 || true
fi

if command -v dnsmasq >/dev/null 2>&1; then
  mkdir -p /etc/dnsmasq.d
  cat > /etc/dnsmasq.d/rov-cabo-eth0.conf <<EOF
# Entrega IP automatico somente no cabo RJ45 direto com o Laptop Windows
interface=${IF_CABO}
bind-dynamic
port=0
dhcp-range=192.168.50.10,192.168.50.50,255.255.255.0,12h
# Opcoes 3 e 6 vazias = NAO envia Gateway nem DNS p/ nao afetar o Wi-Fi do Windows!
dhcp-option=3
dhcp-option=6
EOF
  systemctl enable dnsmasq >/dev/null 2>&1 || true
  systemctl restart dnsmasq >/dev/null 2>&1 || true
  echo "[OK] Plug-and-Play ativo! Ao plugar o adaptador USB-RJ45 no Windows, ele ganha IP 192.168.50.x sozinho (mesmo sem Admin!)."
else
  echo "[INFO] dnsmasq não instalado (sem internet agora). Use 01_configurar_cabo_direto_windows.ps1 no Windows (192.168.50.1)."
fi

echo "=== 3/3 Estado atual das interfaces do Raspberry Pi 3 ==="
ip -4 -br addr
echo ""
echo "[PRONTO] Pelo cabo USB-RJ45, acesse no Windows: http://${IP_PURO}:8095"
