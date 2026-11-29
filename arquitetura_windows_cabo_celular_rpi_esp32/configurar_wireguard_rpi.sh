#!/usr/bin/env bash
# =============================================================================
# Configura o Túnel VPN WireGuard (`wg0`) no Raspberry Pi 3 (Navio RSV):
#   - Rede do Túnel : 10.88.0.2/24 (RPi 3) <-> 10.88.0.1/24 (OCC Windows)
#   - Porta UDP     : 51820 (escuta em 0.0.0.0 -> aceita Cabo eth0 e Satélite wlan0!)
#   - MTU Útil      : 1420 bytes (Overhead WireGuard O_WG = 60 bytes, conforme README)
#   - Criptografia  : ChaCha20-Poly1305 + Curve25519 + Pre-Shared Key (PSK)
#   - Usa diretamente o módulo nativo 'wireguard' do Kernel Linux via Netlink
#     (zero dependência de internet, apt-get ou versão de glibc!)
# =============================================================================
set -euo pipefail

WG_IF="wg0"
WG_PORT="51820"
WG_MTU="1420"
RPI_WG_IP="10.88.0.2/24"
WIN_WG_ALLOWED="10.88.0.1/32"
CABO_ENDPOINT_IP="${1:-192.168.50.2}"
RPI_USER_NAME="${2:-${SUDO_USER:-artur}}"

if [[ "${EUID:-$(id -u)}" -ne 0 ]]; then
  echo "[AVISO] Reexecutando com sudo..."
  exec sudo bash "$0" "$@"
fi

HOME_DIR="$(getent passwd "$RPI_USER_NAME" | cut -d: -f6 || true)"
if [[ -z "$HOME_DIR" || ! -d "$HOME_DIR" ]]; then
  HOME_DIR="/home/${RPI_USER_NAME}"
fi
OUT_DIR="${HOME_DIR}/rov_bancada"
mkdir -p "$OUT_DIR"

# Se tentativa anterior deixou wireguard-tools com glibc incompativel, limpa o estado do dpkg
if command -v wg >/dev/null 2>&1 && ! wg --version >/dev/null 2>&1; then
  echo "[INFO] Limpando pacote wireguard-tools incompativel anterior..."
  dpkg --purge --force-all wireguard-tools >/dev/null 2>&1 || true
fi
rm -f /tmp/wireguard-tools.deb

echo "=== 1/4 Carregando modulo WireGuard nativo do Kernel Linux ==="
modprobe wireguard

CTL_SRC="${OUT_DIR}/wg_kernel_ctl.py"
CTL_BIN="/usr/local/bin/wg_kernel_ctl.py"
sed -i 's/\r$//' "$CTL_SRC"
cp "$CTL_SRC" "$CTL_BIN"
chmod 755 "$CTL_BIN"

echo "=== 2/4 Carregando chaves Curve25519 + PSK ==="
mkdir -p /etc/wireguard
chmod 700 /etc/wireguard

KEYS_ENV="${OUT_DIR}/wg_rpi_keys.env"
if [[ -s "$KEYS_ENV" ]]; then
  sed -i 's/\r$//' "$KEYS_ENV"
  # shellcheck disable=SC1090
  source "$KEYS_ENV"
  umask 077
  printf "%s\n" "$RPI_PRIV" > /etc/wireguard/rpi_private.key
  printf "%s\n" "$RPI_PUB"  > /etc/wireguard/rpi_public.key
  printf "%s\n" "$WIN_PRIV" > /etc/wireguard/win_private.key
  printf "%s\n" "$WIN_PUB"  > /etc/wireguard/win_public.key
  printf "%s\n" "$ROV_PSK"  > /etc/wireguard/rov_psk.key
  rm -f "$KEYS_ENV"
fi

RPI_PRIV="$(tr -d '\r\n' < /etc/wireguard/rpi_private.key)"
WIN_PUB="$(tr -d '\r\n' < /etc/wireguard/win_public.key)"
ROV_PSK="$(tr -d '\r\n' < /etc/wireguard/rov_psk.key)"

echo "=== 3/4 Ativando interface criptografada ${WG_IF} (${RPI_WG_IP}, MTU ${WG_MTU}) ==="
if command -v ufw >/dev/null 2>&1; then
  ufw allow "${WG_PORT}/udp" >/dev/null 2>&1 || true
fi

# Cria script de boot persistente p/ systemd subir wg0 automaticamente em qualquer reinicio
cat > /usr/local/sbin/rov-wg-up.sh <<EOF
#!/usr/bin/env bash
set -euo pipefail
modprobe wireguard
ip link del dev ${WG_IF} 2>/dev/null || true
ip link add dev ${WG_IF} type wireguard
python3 ${CTL_BIN} set ${WG_IF} ${WG_PORT} "\$(tr -d '\r\n' < /etc/wireguard/rpi_private.key)" "\$(tr -d '\r\n' < /etc/wireguard/win_public.key)" "\$(tr -d '\r\n' < /etc/wireguard/rov_psk.key)" "${WIN_WG_ALLOWED}" 15 >/dev/null
ip addr replace ${RPI_WG_IP} dev ${WG_IF}
ip link set mtu ${WG_MTU} up dev ${WG_IF}
EOF
chmod 700 /usr/local/sbin/rov-wg-up.sh

cat > /etc/systemd/system/rov-wireguard.service <<EOF
[Unit]
Description=Tunel VPN WireGuard ROV (OCC Macae <-> Navio RSV)
After=network-online.target
Wants=network-online.target

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/usr/local/sbin/rov-wg-up.sh
ExecStop=/sbin/ip link del dev ${WG_IF}

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload >/dev/null 2>&1 || true
systemctl enable rov-wireguard.service >/dev/null 2>&1 || true
/usr/local/sbin/rov-wg-up.sh

# Permite ao servidor Python consultar o status de handshake/endpoint sem senha sudo
if [[ -d /etc/sudoers.d ]]; then
  cat > /etc/sudoers.d/rov-wg-status <<EOF
${RPI_USER_NAME} ALL=(root) NOPASSWD: /usr/bin/python3 ${CTL_BIN} status ${WG_IF}
EOF
  chmod 0440 /etc/sudoers.d/rov-wg-status
fi

echo "=== 4/4 Confirmando estado do WireGuard no Kernel do Raspberry Pi 3 ==="
python3 "$CTL_BIN" status "$WG_IF"
ip -4 -br addr show dev "$WG_IF"
echo "[OK] WireGuard ativo no RPi 3 em 10.88.0.2:${WG_PORT} (MTU ${WG_MTU})!"
