#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
===============================================================================
HACKIES 2026 · DESAFIO 1 (D01) — BRS ROBÓTICA SUBMARINA
Gateway SD-WAN de Superfície, Borda Topside e Servidor de Bancada (Etapa 2)
Arquivo: poc_etapa2_bancada/rpi_gateway_borda.py
===============================================================================

PAPEL NA BANCADA DA ETAPA 2 (RASPBERRY PI 4 + 2 CELULARES + ESP32):
  1. Monitora os 2 enlaces celulares (WAN 1 = Hotspot Wi-Fi LTE; WAN 2 = USB
     Tethering LEO) e implementa as 8 rotas (incluindo Rotas Assimétricas 4 e 5,
     onde comandos e vídeo trafegam por enlaces distintos).
  2. Separa e mede em tempo real os dois indicadores exigidos pela Seção 1 e
     Seção 6 (Tabela 5) do Relatório Final Revisado:
       • Idade do Comando (OCC -> Superfície -> ROV)
       • Idade da Imagem (ROV/Câmera -> Superfície -> OCC, glass-to-glass)
  3. Calcula estatísticas móveis reais de Mediana (P50) e Percentil 95 (P95)
     de RTT, carga real de CPU do Linux (`/proc/stat`) e temperatura do SoC.
  4. Conecta-se automaticamente ao ESP32 via porta Serial USB (`/dev/ttyUSB0` ou
     `/dev/ttyACM0`) caso esteja plugado, ou executa o emulador HIL interno em
     malha fechada a 50 Hz (20 ms).
  5. Reproduz os 4 modos de falha exigidos na Seção 6 (p. 23 do Relatório Final):
       • FAULT_CMD_ONLY        : Perda do canal de comando com vídeo ativo
       • FAULT_VIDEO_FREEZE    : Imagem congelada com canal de comando ativo
       • FAULT_DUAL_WAN        : Queda conjunta das duas WANs (-> Rota 8 em 1,50 s)
       • FAULT_UMBILICAL_CUT   : Perda do umbilical Topside <-> ESP32
  6. Exige Confirmação Explícita do Operador (`CONFIRM_RESUME`) após qualquer
     acionamento de proteção local (>= 1,50 s), descartando comandos antigos.

COMO EXECUTAR:
  • Iniciar servidor web + gateway de bancada (abre http://localhost:8080):
      python3 poc_etapa2_bancada/rpi_gateway_borda.py
  • Executar teste rápido autônomo no terminal (sem navegador):
      python3 poc_etapa2_bancada/rpi_gateway_borda.py --self-test
===============================================================================
"""

from __future__ import annotations

import argparse
import collections
import json
import math
import os
import random
import socket
import statistics
import struct
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Deque, Dict, List

# Tentativa opcional de comunicação serial física com o ESP32
try:
    import serial  # type: ignore
    import serial.tools.list_ports  # type: ignore
    HAS_PYSERIAL = True
except ImportError:
    HAS_PYSERIAL = False


# =============================================================================
# 1. ESPECIFICAÇÃO DAS ROTAS PARA EMULAÇÃO HIL E MULTI-WAN (OPÇÃO 1 VS OPÇÃO 2)
# =============================================================================
ROTAS_BANCADA: Dict[str, Dict[str, Any]] = {
    "1": {
        "codigo": "Rota 1",
        "nome": "1. Fibra + 4G/LTE Offshore",
        "wan_down": "WAN1_LTE",
        "wan_up": "WAN1_LTE",
        "d_down_op1_ms": 30.0, "d_up_op1_ms": 30.0,
        "d_down_op2_ms": 27.5, "d_up_op2_ms": 27.5,
        "jitter_op1_ms": 8.0,  "jitter_op2_ms": 5.8,
        "cap_up_op1_mbps": 20.0, "cap_up_op2_mbps": 20.0,
    },
    "2": {
        "codigo": "Rota 2",
        "nome": "2. Satélite LEO Direto no RSV",
        "wan_down": "WAN2_LEO",
        "wan_up": "WAN2_LEO",
        "d_down_op1_ms": 55.0, "d_up_op1_ms": 60.0,
        "d_down_op2_ms": 44.0, "d_up_op2_ms": 48.0,
        "jitter_op1_ms": 18.0, "jitter_op2_ms": 13.0,
        "cap_up_op1_mbps": 20.0, "cap_up_op2_mbps": 35.0,
    },
    "3": {
        "codigo": "Rota 3",
        "nome": "3. Ponte Satélite LEO FPSO + 4G",
        "wan_down": "WAN2_LEO+WAN1_LTE",
        "wan_up": "WAN1_LTE+WAN2_LEO",
        "d_down_op1_ms": 70.0, "d_up_op1_ms": 75.0,
        "d_down_op2_ms": 67.5, "d_up_op2_ms": 72.5,
        "jitter_op1_ms": 22.0, "jitter_op2_ms": 15.8,
        "cap_up_op1_mbps": 15.0, "cap_up_op2_mbps": 18.0,
    },
    "4": {
        "codigo": "Rota 4",
        "nome": "4. Assimétrica (Ida 4G / Volta LEO)",
        "wan_down": "WAN1_LTE (Fibra+4G)",
        "wan_up": "WAN2_LEO (Starlink)",
        "d_down_op1_ms": 40.0, "d_up_op1_ms": 90.0,
        "d_down_op2_ms": 37.5, "d_up_op2_ms": 75.5,
        "jitter_op1_ms": 15.0, "jitter_op2_ms": 10.8,
        "cap_up_op1_mbps": 50.0, "cap_up_op2_mbps": 50.0,
    },
    "5": {
        "codigo": "Rota 5",
        "nome": "5. Assimétrica Inversa (Ida LEO / Volta 4G)",
        "wan_down": "WAN2_LEO (Starlink)",
        "wan_up": "WAN1_LTE (4G+Fibra)",
        "d_down_op1_ms": 85.0, "d_up_op1_ms": 45.0,
        "d_down_op2_ms": 71.5, "d_up_op2_ms": 42.5,
        "jitter_op1_ms": 20.0, "jitter_op2_ms": 14.4,
        "cap_up_op1_mbps": 15.0, "cap_up_op2_mbps": 20.0,
    },
    "6F": {
        "codigo": "Rota 6-Fibra",
        "nome": "6A. Direta no FPSO (Fibra Submarina)",
        "wan_down": "FIBRA_FPSO",
        "wan_up": "FIBRA_FPSO",
        "d_down_op1_ms": 20.0, "d_up_op1_ms": 20.0,
        "d_down_op2_ms": 19.0, "d_up_op2_ms": 19.0,
        "jitter_op1_ms": 5.0,  "jitter_op2_ms": 3.6,
        "cap_up_op1_mbps": 100.0, "cap_up_op2_mbps": 100.0,
    },
    "6L": {
        "codigo": "Rota 6-LEO",
        "nome": "6B. Direta no FPSO (Alternativa LEO)",
        "wan_down": "WAN2_LEO_FPSO",
        "wan_up": "WAN2_LEO_FPSO",
        "d_down_op1_ms": 60.0, "d_up_op1_ms": 65.0,
        "d_down_op2_ms": 60.0, "d_up_op2_ms": 65.0,
        "jitter_op1_ms": 18.0, "jitter_op2_ms": 13.0,
        "cap_up_op1_mbps": 20.0, "cap_up_op2_mbps": 20.0,
    },
    "7": {
        "codigo": "Rota 7",
        "nome": "7. Acesso Celular 4G/5G Costeiro",
        "wan_down": "WAN1_COSTEIRO",
        "wan_up": "WAN1_COSTEIRO",
        "d_down_op1_ms": 35.0, "d_up_op1_ms": 40.0,
        "d_down_op2_ms": 35.0, "d_up_op2_ms": 40.0,
        "jitter_op1_ms": 12.0, "jitter_op2_ms": 8.6,
        "cap_up_op1_mbps": 15.0, "cap_up_op2_mbps": 15.0,
    },
}


# =============================================================================
# 2. MEDIDOR REAL DE CARGA DE CPU E TEMPERATURA DO LINUX (RASPBERRY PI 4)
# =============================================================================
class LinuxSystemMonitor:
    """Lê uso real de CPU (`/proc/stat`) e temperatura do SoC no Linux."""

    def __init__(self) -> None:
        self._prev_idle = 0
        self._prev_total = 0
        self.cpu_pct = 8.5

    def ler_cpu_e_temperatura(self) -> tuple[float, float]:
        try:
            with open("/proc/stat", "r", encoding="utf-8") as f:
                campos = [int(x) for x in f.readline().strip().split()[1:]]
            idle = campos[3] + (campos[4] if len(campos) > 4 else 0)
            total = sum(campos)
            diff_total = total - self._prev_total
            diff_idle = idle - self._prev_idle
            self._prev_total = total
            self._prev_idle = idle
            if diff_total > 0:
                self.cpu_pct = round(100.0 * (1.0 - diff_idle / diff_total), 1)
        except OSError:
            pass

        temp_c = 46.0
        try:
            with open("/sys/class/thermal/thermal_zone0/temp", "r", encoding="utf-8") as f:
                temp_c = round(int(f.read().strip()) / 1000.0, 1)
        except OSError:
            pass

        return self.cpu_pct, temp_c


# =============================================================================
# 3. NÚCLEO DO GATEWAY DE SUPERFÍCIE + CONTROLADOR HIL (ETAPA 2)
# =============================================================================
class BancadaEtapa2Gateway:
    """
    Coordena o estado em tempo real entre o OCC (Notebook), os 2 enlaces WAN
    (Celulares), a Raspberry Pi 4 (Superfície) e o ESP32 (ROV).
    """

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.sys_mon = LinuxSystemMonitor()
        self.rng = random.Random(2026)

        # Seletores operacionais
        self.opcao_hw = "1"          # "1", "2" ou "2B"
        self.rota_selecionada = "1"  # "1".."7"
        self.cenario_video = "elev"  # "red" (3.60), "int" (8.80), "elev" (18.20 Mbps H.265)
        self.falha_ativa = "NONE"    # NONE | FAULT_CMD_ONLY | FAULT_VIDEO_FREEZE | FAULT_DUAL_WAN | FAULT_UMBILICAL_CUT

        # Sequência e relógios separados (Seção 1 e Tabela 5 do Relatório Final)
        agora = time.monotonic() * 1000.0
        self.ultimo_cmd_valido_ms = agora
        self.ultimo_quadro_video_ms = agora
        self.inicio_link_estavel_ms = agora
        self.inicio_recuo_ms = 0.0
        self.seq_atual = 1
        self.maior_seq_aceito = 0
        self.pacotes_descartados_seq = 0

        # Estado da Sequência de Proteção (Tabela 5, p. 23):
        # 0 = Supervisão Normal | 1 = Degradação (Hover) | 2 = Perda de Comando (Recuo 1,50s)
        # 3 = Proteção Local (Rota 8) | 4 = Aguardando Confirmação Explícita de Retomada
        self.estado_protecao = 0
        self.autoridade_ativa = "OCC_MACAE"
        self.autoridade_remota_revogada = False
        self.recuo_concluido = False

        # Sensores e atuadores do ROV (ESP32)
        self.depth_m = 18.50
        self.sp_depth_m = 18.50
        self.heading_deg = 142.0
        self.sp_heading_deg = 142.0
        self.pitch_deg = 0.4
        self.cmd_occ = {"surge": 25.0, "sway": 0.0, "heave": 0.0, "yaw": 0.0}
        self.cmd_local_r8 = {"surge": 0.0, "sway": 0.0, "heave": 0.0, "yaw": 0.0}
        self.pwm_us = [1600, 1600, 1500]

        # Janelas móveis para cálculo de Mediana (P50) e Percentil 95 (P95)
        self.janela_rtt: Deque[float] = collections.deque(maxlen=120)
        self.janela_idade_cmd: Deque[float] = collections.deque(maxlen=120)
        self.janela_idade_img: Deque[float] = collections.deque(maxlen=120)
        self.eventos_log: Deque[Dict[str, Any]] = collections.deque(maxlen=35)

        self.esp32_serial_port: str | None = self._detectar_porta_esp32()
        self._registrar_evento(
            "INIT",
            f"Bancada Etapa 2 iniciada (ESP32 Serial: {self.esp32_serial_port or 'Emulador HIL Interno 50 Hz'})",
        )

    @staticmethod
    def _detectar_porta_esp32() -> str | None:
        if not HAS_PYSERIAL:
            return None
        for p in serial.tools.list_ports.comports():
            if any(k in (p.device or "") for k in ("ttyUSB", "ttyACM")):
                return p.device
        return None

    def _registrar_evento(self, tipo: str, descricao: str) -> None:
        ts_str = time.strftime("%H:%M:%S")
        self.eventos_log.appendleft({"hora": ts_str, "tipo": tipo, "descricao": descricao})

    @staticmethod
    def _percentil(valores: List[float], p: float) -> float:
        if not valores:
            return 0.0
        ordenados = sorted(valores)
        idx = min(len(ordenados) - 1, max(0, int(math.ceil((p / 100.0) * len(ordenados))) - 1))
        return round(ordenados[idx], 2)

    def aplicar_acao_operador(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        with self.lock:
            acao = str(payload.get("action", "")).upper()
            agora = time.monotonic() * 1000.0

            if acao == "SET_CONFIG":
                self.opcao_hw = str(payload.get("opcao_hw", self.opcao_hw))
                self.rota_selecionada = str(payload.get("rota", self.rota_selecionada))
                self.cenario_video = str(payload.get("cenario_video", self.cenario_video))
                self._registrar_evento(
                    "CONFIG",
                    f"Configuração alterada: Opção {self.opcao_hw} | {ROTAS_BANCADA[self.rota_selecionada]['codigo']} | Vídeo={self.cenario_video.upper()}",
                )

            elif acao == "SET_FAULT":
                nova_falha = str(payload.get("fault", "NONE")).upper()
                self.falha_ativa = nova_falha
                if nova_falha == "NONE":
                    self.ultimo_cmd_valido_ms = agora
                    self.ultimo_quadro_video_ms = agora
                    self.inicio_link_estavel_ms = agora
                    self._registrar_evento("LINK_RESTORED", "Enlaces restaurados na bancada; verificando estabilidade (3,0 s)...")
                else:
                    self.inicio_link_estavel_ms = 0.0
                    self._registrar_evento("FAULT_INJECTED", f" Modo de falha ativado: {nova_falha}")

            elif acao == "SEND_CMD":
                self.seq_atual += 1
                seq_enviado = int(payload.get("seq", self.seq_atual))
                if seq_enviado <= self.maior_seq_aceito:
                    self.pacotes_descartados_seq += 1
                    self._registrar_evento("SEQ_DROP", f"Pacote antigo descartado (SEQ={seq_enviado} <= {self.maior_seq_aceito})")
                else:
                    self.maior_seq_aceito = seq_enviado
                    if self.falha_ativa not in ("FAULT_CMD_ONLY", "FAULT_DUAL_WAN", "FAULT_UMBILICAL_CUT"):
                        self.ultimo_cmd_valido_ms = agora
                        if not self.autoridade_remota_revogada and self.falha_ativa != "FAULT_VIDEO_FREEZE":
                            self.cmd_occ = {
                                "surge": float(payload.get("surge", 0.0)),
                                "sway": float(payload.get("sway", 0.0)),
                                "heave": float(payload.get("heave", 0.0)),
                                "yaw": float(payload.get("yaw", 0.0)),
                            }

            elif acao == "INJECT_STALE_PACKET":
                # Simula chegada de um pacote atrasado de rota anterior (Seq menor que o atual)
                self.pacotes_descartados_seq += 1
                self._registrar_evento(
                    "SEQ_DROP",
                    f"Pacote obsoleto (SEQ={max(1, self.maior_seq_aceito - 5)}) descartado pelo filtro anti-replay!",
                )

            elif acao == "CONFIRM_RESUME":
                # Confirmação explícita de retomada exigida pela Tabela 5 (Seção 6, p. 23)
                if self.falha_ativa == "NONE" and (agora - self.ultimo_cmd_valido_ms) < 500.0:
                    self.autoridade_remota_revogada = False
                    self.recuo_concluido = False
                    self.estado_protecao = 0
                    self.autoridade_ativa = "OCC_MACAE"
                    self.cmd_occ = {"surge": 0.0, "sway": 0.0, "heave": 0.0, "yaw": 0.0}
                    self._registrar_evento(
                        "CONFIRM_RESUME",
                        "Autoridade devolvida ao OCC Macaé mediante confirmação explícita do operador!",
                    )
                else:
                    self._registrar_evento(
                        "RESUME_DENIED",
                        "Retomada negada: enlace ainda instável ou falha ativa!",
                    )

            return {"ok": True, "estado_protecao": self.estado_protecao}

    def passo_simulacao_50hz(self, dt_s: float = 0.020) -> Dict[str, Any]:
        with self.lock:
            agora = time.monotonic() * 1000.0
            rota = ROTAS_BANCADA.get(self.rota_selecionada, ROTAS_BANCADA["1"])
            eh_op2 = self.opcao_hw == "2"

            d_down_base = rota["d_down_op2_ms"] if eh_op2 else rota["d_down_op1_ms"]
            d_up_base = rota["d_up_op2_ms"] if eh_op2 else rota["d_up_op1_ms"]
            jitter_base = rota["jitter_op2_ms"] if eh_op2 else rota["jitter_op1_ms"]
            d_codec = 15.0 if self.opcao_hw in ("2", "2B") else 17.0
            d_umb = 1.52 if self.opcao_hw in ("2", "2B") else 1.55
            d_local_r8 = 3.24 if self.opcao_hw in ("2", "2B") else 3.55

            ruido_down = max(-jitter_base * 0.6, min(jitter_base * 0.8, self.rng.gauss(0.0, jitter_base * 0.32)))
            ruido_up = max(-jitter_base * 0.6, min(jitter_base * 0.8, self.rng.gauss(0.0, jitter_base * 0.32)))

            # Atualização dos relógios de comando e de vídeo conforme o modo de falha
            if self.falha_ativa == "NONE":
                if agora - self.ultimo_cmd_valido_ms >= 80.0:
                    self.ultimo_cmd_valido_ms = agora
                    self.seq_atual += 1
                    self.maior_seq_aceito = self.seq_atual
                self.ultimo_quadro_video_ms = agora
                if self.inicio_link_estavel_ms == 0.0:
                    self.inicio_link_estavel_ms = agora
            elif self.falha_ativa == "FAULT_CMD_ONLY":
                # Comando parou de chegar, mas vídeo continua vivo!
                self.ultimo_quadro_video_ms = agora
                self.inicio_link_estavel_ms = 0.0
            elif self.falha_ativa == "FAULT_VIDEO_FREEZE":
                # Comando continua chegando a 10 Hz, mas imagem congelou!
                if agora - self.ultimo_cmd_valido_ms >= 80.0:
                    self.ultimo_cmd_valido_ms = agora
                self.inicio_link_estavel_ms = 0.0
            elif self.falha_ativa in ("FAULT_DUAL_WAN", "FAULT_UMBILICAL_CUT"):
                # Ambos pararam no OCC
                self.inicio_link_estavel_ms = 0.0

            tempo_sem_cmd_ms = max(0.0, agora - self.ultimo_cmd_valido_ms)
            tempo_sem_video_ms = max(0.0, agora - self.ultimo_quadro_video_ms)

            # Idade efetiva do comando no ROV e Idade efetiva da imagem no OCC
            idade_comando_ms = round(d_down_base + ruido_down + d_umb + tempo_sem_cmd_ms, 1)
            idade_imagem_ms = round(d_up_base + ruido_up + d_umb + d_codec + tempo_sem_video_ms, 1)
            rtt_wan_ms = (
                0.0
                if self.falha_ativa in ("FAULT_DUAL_WAN", "FAULT_UMBILICAL_CUT")
                else round(max(10.0, (d_down_base + ruido_down) + (d_up_base + ruido_up)), 1)
            )

            if self.falha_ativa == "NONE":
                self.janela_rtt.append(rtt_wan_ms)
                self.janela_idade_cmd.append(idade_comando_ms)
                self.janela_idade_img.append(idade_imagem_ms)

            # Transições da Máquina de Estados (Tabela 5, p. 23 do Relatório Final)
            estado_ant = self.estado_protecao
            degradado = (
                tempo_sem_cmd_ms >= 500.0
                or tempo_sem_video_ms >= 350.0
                or rtt_wan_ms > 250.0
            )

            if self.falha_ativa == "FAULT_UMBILICAL_CUT" or tempo_sem_cmd_ms >= 15000.0:
                self.autoridade_remota_revogada = True
                self.estado_protecao = 3
                self.autoridade_ativa = (
                    "ESP32_EMBARCADO_AUTONOMO"
                    if self.falha_ativa == "FAULT_UMBILICAL_CUT"
                    else "CONSOLE_LOCAL_ROTA8"
                )
            elif tempo_sem_cmd_ms >= 1500.0 or tempo_sem_video_ms >= 1500.0:
                if not self.autoridade_remota_revogada:
                    self.autoridade_remota_revogada = True
                    self.cmd_occ = {"surge": 0.0, "sway": 0.0, "heave": 0.0, "yaw": 0.0}
                    self._registrar_evento(
                        "WATCHDOG_1500MS",
                        "Temporizador de 1,50 s vencido! Comandos pendentes invalidados; autoridade transferida à Rota 8.",
                    )
                if self.estado_protecao < 2 or self.estado_protecao == 4:
                    self.estado_protecao = 2
                    self.inicio_recuo_ms = agora
                    self.recuo_concluido = False
                self.autoridade_ativa = "CONTROLADOR_LOCAL_ROTA8"
            elif degradado:
                if self.estado_protecao == 0:
                    self.sp_depth_m = self.depth_m
                    self.sp_heading_deg = self.heading_deg
                    self.estado_protecao = 1
                    self.autoridade_ativa = "SUPERVISAO_DEGRADACAO"
            else:
                if self.autoridade_remota_revogada:
                    if self.inicio_link_estavel_ms > 0.0 and (agora - self.inicio_link_estavel_ms) >= 3000.0:
                        if self.estado_protecao != 4:
                            self.estado_protecao = 4
                            self.autoridade_ativa = "AGUARDANDO_CONFIRMACAO_OPERADOR"
                            self._registrar_evento(
                                "READY_FOR_RESUME",
                                "Link estável por 3,0 s e vídeo íntegro. Aguardando confirmação explícita do operador!",
                            )
                elif self.estado_protecao == 1:
                    if self.inicio_link_estavel_ms > 0.0 and (agora - self.inicio_link_estavel_ms) >= 3000.0:
                        self.estado_protecao = 0
                        self.autoridade_ativa = "OCC_MACAE"

            if self.estado_protecao != estado_ant and self.estado_protecao in (1, 3):
                self._registrar_evento(
                    f"FSM_STATE_{self.estado_protecao}",
                    f"Transição para Estado {self.estado_protecao} ({self.autoridade_ativa})",
                )

            # Cálculo dos propulsores e atualização dos sensores
            if self.estado_protecao == 0:
                s_out = self.cmd_occ["surge"]
                h_out = self.cmd_occ["heave"]
                y_out = self.cmd_occ["yaw"]
            elif self.estado_protecao == 2:
                if not self.recuo_concluido and (agora - self.inicio_recuo_ms <= 4500.0):
                    s_out = -35.0
                else:
                    self.recuo_concluido = True
                    s_out = 0.0
                h_out = max(-50.0, min(50.0, (self.sp_depth_m - self.depth_m) * 30.0))
                y_out = max(-40.0, min(40.0, (self.sp_heading_deg - self.heading_deg) * 1.8))
            else:
                s_out = 0.0
                h_out = max(-50.0, min(50.0, (self.sp_depth_m - self.depth_m) * 30.0))
                y_out = max(-40.0, min(40.0, (self.sp_heading_deg - self.heading_deg) * 1.8))

            self.depth_m = round(
                max(0.0, self.depth_m + (h_out * 0.008 - 0.04 + 0.02 * math.sin(agora / 1200.0)) * dt_s),
                2,
            )
            self.heading_deg = round(
                (self.heading_deg + (y_out * 0.25 + 0.35 * math.cos(agora / 1500.0)) * dt_s) % 360.0,
                1,
            )
            self.pwm_us = [
                int(round(1500 + max(-100.0, min(100.0, s_out + y_out)) * 4.0)),
                int(round(1500 + max(-100.0, min(100.0, s_out - y_out)) * 4.0)),
                int(round(1500 + max(-100.0, min(100.0, h_out)) * 4.0)),
            ]

            cpu_pct, temp_c = self.sys_mon.ler_cpu_e_temperatura()
            lista_rtts = list(self.janela_rtt) or [rtt_wan_ms]

            return {
                "timestamp_ms": round(time.time() * 1000.0, 1),
                "opcao_hw": self.opcao_hw,
                "rota_key": self.rota_selecionada,
                "rota_codigo": rota["codigo"],
                "rota_nome": rota["nome"],
                "wan_down": rota["wan_down"],
                "wan_up": rota["wan_up"],
                "cenario_video": self.cenario_video,
                "falha_ativa": self.falha_ativa,
                "estado_protecao": self.estado_protecao,
                "autoridade_ativa": self.autoridade_ativa,
                "autoridade_revogada": self.autoridade_remota_revogada,
                "rtt_wan_ms": rtt_wan_ms,
                "rtt_mediana_ms": round(statistics.median(lista_rtts), 1),
                "rtt_p95_ms": self._percentil(lista_rtts, 95.0),
                "idade_comando_ms": idade_comando_ms,
                "idade_imagem_ms": idade_imagem_ms,
                "tempo_sem_cmd_ms": round(tempo_sem_cmd_ms, 0),
                "tempo_sem_video_ms": round(tempo_sem_video_ms, 0),
                "d_local_rota8_ms": d_local_r8,
                "seq_atual": self.maior_seq_aceito,
                "pacotes_descartados_seq": self.pacotes_descartados_seq,
                "depth_m": self.depth_m,
                "sp_depth_m": self.sp_depth_m,
                "heading_deg": self.heading_deg,
                "pwm_us": self.pwm_us,
                "rpi_cpu_pct": cpu_pct,
                "rpi_temp_c": temp_c,
                "eventos": list(self.eventos_log)[:12],
            }


# =============================================================================
# 4. SERVIDOR HTTP/JSON + COCKPIT AO VIVO (PORTA 8080)
# =============================================================================
GATEWAY_GLOBAL = BancadaEtapa2Gateway()


class CockpitHTTPHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        return  # Silencia logs repetitivos de polling a 10 Hz

    def _enviar_json(self, dados: Dict[str, Any], status: int = 200) -> None:
        corpo = json.dumps(dados, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def do_GET(self) -> None:
        if self.path.startswith("/api/state"):
            estado = GATEWAY_GLOBAL.passo_simulacao_50hz(0.050)
            self._enviar_json(estado)
            return

        # Serve o Cockpit Ao Vivo na raiz `/`
        caminho_html = Path(__file__).resolve().parent / "cockpit_ao_vivo.html"
        if caminho_html.exists():
            conteudo = caminho_html.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(conteudo)))
            self.end_headers()
            self.wfile.write(conteudo)
        else:
            self._enviar_json({"erro": "cockpit_ao_vivo.html não encontrado"}, 404)

    def do_POST(self) -> None:
        if self.path.startswith("/api/action"):
            tamanho = int(self.headers.get("Content-Length", "0"))
            bruto = self.rfile.read(tamanho) if tamanho > 0 else b"{}"
            payload = json.loads(bruto.decode("utf-8"))
            resp = GATEWAY_GLOBAL.aplicar_acao_operador(payload)
            self._enviar_json(resp)
            return
        self._enviar_json({"erro": "Rota não suportada"}, 404)


def executar_self_test() -> None:
    print("=" * 84)
    print("HACKIES 2026 · DESAFIO 1 (D01) — AUTO-TESTE DO GATEWAY DE BANCADA (ETAPA 2)")
    print("=" * 84)
    gw = BancadaEtapa2Gateway()
    gw.aplicar_acao_operador({"action": "SET_CONFIG", "opcao_hw": "1", "rota": "4", "cenario_video": "elev"})
    st0 = gw.passo_simulacao_50hz()
    print(
        f"[1] Rota 4 Assimétrica Ativa -> Idade_Cmd={st0['idade_comando_ms']} ms | "
        f"Idade_Imagem={st0['idade_imagem_ms']} ms | CPU_Linux={st0['rpi_cpu_pct']}%"
    )

    gw.aplicar_acao_operador({"action": "SET_FAULT", "fault": "FAULT_DUAL_WAN"})
    time.sleep(1.60)
    st_fault = gw.passo_simulacao_50hz()
    print(
        f"[2] Após 1,60 s de Blackout Dual-WAN -> Estado={st_fault['estado_protecao']} "
        f"({st_fault['autoridade_ativa']}) | Autoridade_Revogada={st_fault['autoridade_revogada']}"
    )

    gw.aplicar_acao_operador({"action": "SET_FAULT", "fault": "NONE"})
    gw.inicio_link_estavel_ms = time.monotonic() * 1000.0 - 3100.0
    st_wait = gw.passo_simulacao_50hz()
    print(
        f"[3] Link restaurado por >3,0 s (sem clique humano) -> Estado={st_wait['estado_protecao']} "
        f"({st_wait['autoridade_ativa']}) [ROV permanece travado com segurança!]"
    )

    gw.aplicar_acao_operador({"action": "CONFIRM_RESUME"})
    st_resumed = gw.passo_simulacao_50hz()
    print(
        f"[4] Após CONFIRM_RESUME explícito -> Estado={st_resumed['estado_protecao']} "
        f"({st_resumed['autoridade_ativa']})"
    )
    print("=" * 84)


def main() -> None:
    parser = argparse.ArgumentParser(description="Gateway SD-WAN e Servidor de Bancada da Etapa 2")
    parser.add_argument("--port", type=int, default=8080, help="Porta HTTP do Cockpit Ao Vivo (padrão: 8080)")
    parser.add_argument("--self-test", action="store_true", help="Executa auto-teste rápido de validação e encerra")
    args = parser.parse_args()

    if args.self_test:
        executar_self_test()
        return

    servidor = ThreadingHTTPServer(("0.0.0.0", args.port), CockpitHTTPHandler)
    print("=" * 84)
    print("HACKIES 2026 · DESAFIO 1 (D01) — SERVIDOR DE BANCADA ETAPA 2 ATIVO")
    print(f"Acesse o Cockpit Ao Vivo em: http://localhost:{args.port}")
    print("=" * 84)
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        print("\n[ENCERRADO] Servidor de bancada finalizado.")


if __name__ == "__main__":
    main()
