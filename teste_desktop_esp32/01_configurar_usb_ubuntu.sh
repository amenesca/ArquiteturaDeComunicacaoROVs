#!/usr/bin/env bash
# =============================================================================
# 01 — Configura permissões USB no Ubuntu para gravar e conversar com o ESP32
# Execute UMA ÚNICA VEZ com:
#   bash teste_desktop_esp32/01_configurar_usb_ubuntu.sh
# =============================================================================
set -euo pipefail

echo "========================================================================"
echo "  CONFIGURAÇÃO ÚNICA USB / SERIAL NO UBUNTU PARA ESP32"
echo "========================================================================"

if id -nG "$USER" | grep -qw "dialout"; then
  echo "[OK] Usuário '$USER' já pertence ao grupo 'dialout'."
else
  echo "[1/2] Adicionando '$USER' ao grupo 'dialout' (pede senha sudo)..."
  sudo usermod -aG dialout "$USER"
  echo "[OK] Adicionado ao grupo 'dialout'."
fi

if dpkg -l brltty 2>/dev/null | grep -q "^ii"; then
  echo ""
  echo "[2/2] Pacote 'brltty' detectado neste Ubuntu."
  echo "      Em chips CH340/CP2102 de ESP32, o 'brltty' costuma derrubar /dev/ttyUSB0."
  read -r -p "      Deseja remover o brltty agora? [s/N] " resp
  if [[ "${resp,,}" == "s" || "${resp,,}" == "sim" ]]; then
    sudo systemctl stop brltty-udev.service 2>/dev/null || true
    sudo systemctl mask brltty-udev.service 2>/dev/null || true
    sudo apt-get remove -y brltty
    echo "[OK] brltty removido."
  else
    echo "[AVISO] brltty mantido."
  fi
fi

echo ""
echo "========================================================================"
echo "  PRONTO! Se você acabou de entrar no grupo 'dialout', encerre e abra"
echo "  novamente sua sessão no Ubuntu antes de rodar o upload."
echo "========================================================================"
