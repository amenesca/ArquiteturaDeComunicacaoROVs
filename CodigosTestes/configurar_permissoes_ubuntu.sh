#!/usr/bin/env bash
# =============================================================================
# Script único de permissão USB/Serial para ESP32 no Ubuntu
# Execute UMA VEZ no terminal com:
#   bash CodigosTestes/configurar_permissoes_ubuntu.sh
# =============================================================================
set -euo pipefail

echo "========================================================================"
echo "  PREPARANDO PERMISSÕES DO UBUNTU PARA UPLOAD NO ESP32"
echo "========================================================================"

if id -nG "$USER" | grep -qw "dialout"; then
  echo "[OK] Usuário '$USER' já pertence ao grupo 'dialout'."
else
  echo "[1/3] Adicionando usuário '$USER' ao grupo 'dialout' (pede senha sudo)..."
  sudo usermod -aG dialout "$USER"
  echo "[OK] Usuário adicionado ao grupo 'dialout'."
fi

if id -nG "$USER" | grep -qw "plugdev"; then
  echo "[OK] Usuário '$USER' já pertence ao grupo 'plugdev'."
else
  sudo usermod -aG plugdev "$USER"
fi

# No Ubuntu, o serviço brltty costuma sequestrar chips USB-Serial CH340/CP2102 usados no ESP32
if dpkg -l brltty 2>/dev/null | grep -q "^ii"; then
  echo ""
  echo "[2/3] Detectado pacote 'brltty' instalado no Ubuntu."
  echo "      AVISO: O 'brltty' (leitor Braille) desconecta automaticamente placas ESP32"
  echo "      com chip CH340/CP2102 logo após plugar na USB!"
  read -r -p "      Deseja desativar/remover o brltty para evitar queda da porta /dev/ttyUSB0? [s/N] " resp
  if [[ "${resp,,}" == "s" || "${resp,,}" == "sim" ]]; then
    sudo systemctl stop brltty-udev.service 2>/dev/null || true
    sudo systemctl mask brltty-udev.service 2>/dev/null || true
    sudo apt-get remove -y brltty
    echo "[OK] brltty removido."
  else
    echo "[AVISO] brltty mantido. Se o /dev/ttyUSB0 sumir sozinho ao plugar o ESP32, remova-o."
  fi
fi

# Garante que ~/.local/bin esteja no PATH em novos terminais
if [[ ":$PATH:" != *":$HOME/.local/bin:"* ]]; then
  if ! grep -qs 'export PATH="$HOME/.local/bin:$PATH"' "$HOME/.bashrc"; then
    echo '' >> "$HOME/.bashrc"
    echo '# Arduino CLI (ESP32)' >> "$HOME/.bashrc"
    echo 'export PATH="$HOME/.local/bin:$PATH"' >> "$HOME/.bashrc"
    echo "[3/3] Adicionado ~/.local/bin ao ~/.bashrc."
  fi
fi

echo ""
echo "========================================================================"
echo "  CONCLUÍDO!"
echo "  IMPORTANTE: Feche e reabra a sessão (ou reinicie o PC) se você acabou"
echo "  de entrar no grupo 'dialout', para que a permissão passe a valer."
echo "========================================================================"
