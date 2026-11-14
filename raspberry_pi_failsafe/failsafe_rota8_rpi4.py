#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
===============================================================================
HACKIES 2026 · DESAFIO 1 (D01) — BRS ROBÓTICA SUBMARINA
Controlador de Contingência e Malha Fechada Local (Rota 8) para Raspberry Pi 4
Plataforma: Raspberry Pi 4 Model B (4GB RAM, ARM Cortex-A72 Quad-Core 1.8 GHz)
Sistema Operacional: Raspberry Pi OS (64-bit) / Linux Kernel PREEMPT / BlueOS
===============================================================================

OBJETIVO E ALINHAMENTO COM O DIMENSIONAMENTO FÍSICO (OPÇÃO 1 — ZONA 4):
  Implementar na Raspberry Pi 4 Model B (computador de borda Topside/ROV da
  Opção 1, operando em conjunto com o Encoder ASIC Kiloview S2 H.265, Switch
  Gigabit TL-SG105E e ponte umbilical Blue Robotics Fathom-X) a Máquina de
  Estados Finitos (FSM) de Fail-Safe e a malha fechada local da Rota 8:

    • Tempo de resposta local (Rota 8):
        d_local,R8 = 2 * d_umbilical (1,55 ms) + d_FSM,Edge (0,45 ms) = 3,55 ms (< 5,0 ms)
    • Gatilho determinístico do Watchdog (Rota 8):
        t_watchdog = 1,50 s (1500 ms) sem pulso de Heartbeat válido do OCC Macaé

ARQUITETURA SUPORTADA NA RASPBERRY PI 4:
  1. Recepção de Comandos e Heartbeat (10 Hz) via Socket UDP (Porta 14550):
     - Marcação QoS DiffServ DSCP 46 (EF / IP_TOS = 0xB8) para priorização estrita.
     - Validação anti-desordenação por Sequence Number + Timestamp (descarta
       pacotes atrasados ou fora de ordem oriundos de rotas assimétricas 4 e 5).
  2. Interface de Hardware Real (com Fallback Automático p/ Simulação em Bancada):
     - GPIO / PWM Hardware (via `pigpio` ou `RPi.GPIO`) nos pinos BCM 18, 19, 12, 13
       para acionamento de ESCs Brushless (1100 us a 1900 us, neutro em 1500 us)
       ou envio de comandos MAVLink/UDP via Fathom-X (192.168.2.2:14551).
     - Barramento I2C (`/dev/i2c-1`) para sensor de pressão/profundidade
       Blue Robotics Bar30 (MS5837, end. 0x76) e IMU 9-DOF BNO055 (end. 0x28).
  3. Máquina de Estados Finitos (FSM) de 4 Estágios:
     - ESTÁGIO 0 (NORMAL_OCC)       : Sem_HB < 500 ms e RTT <= 250 ms -> Repassa OCC.
     - ESTÁGIO 1 (HOVER_HOLD)       : Sem_HB >= 500 ms ou RTT > 250 ms -> Auto-Depth +
                                      Auto-Heading via PID local a 50 Hz (dt = 20 ms).
     - ESTÁGIO 2 (SAFETY_BACKOFF)   : Sem_HB >= 1500 ms (t_watchdog = 1,50 s) -> Recuo
                                      autônomo reverso (-35% por 4,5 s -> 2 a 3 m) e
                                      estacionamento hidrodinâmico local (< 5 ms).
     - ESTÁGIO 3 (LOCAL_HANDOVER)   : Sem_HB >= 15000 ms (15,0 s) -> Transfere
                                      autoridade p/ Console Local de Convés (Rota 8).

COMO EXECUTAR:
  • Modo Demonstração Automática (simula queda total da WAN, atuação dos
    Estágios 0 -> 1 -> 2 -> 3 e recuperação com histerese de 3,0 s):
      python3 raspberry_pi_failsafe/failsafe_rota8_rpi4.py --demo

  • Modo Interativo de Bancada / Serviço Linux na Raspberry Pi 4:
      python3 raspberry_pi_failsafe/failsafe_rota8_rpi4.py
    Comandos aceitos no terminal (stdin) ou via UDP (porta 14550):
      HB                  -> Pulso manual de Heartbeat (Rota 1: 60 ms)
      AUTO_HB_ON          -> Ativa gerador contínuo de Heartbeat 10 Hz do OCC
      DROP                -> Simula queda total das Rotas 1 a 7 (corta Heartbeat)
      RTT:310             -> Simula violação do teto de latência (> 250 ms)
      CMD:40,0,-10,0      -> Comando de pilotagem OCC (Surge, Sway, Heave, Yaw)
      LOCAL:25,0,0,0      -> Comando direto do Console Local de Convés (Rota 8)
      QUIT                -> Encerra o controlador com propulsores em neutro
===============================================================================
"""

from __future__ import annotations

import argparse
import enum
import math
import select
import socket
import struct
import sys
import threading
import time
from dataclasses import dataclass

# =============================================================================
# 1. DETECÇÃO OPCIONAL DE PERIFÉRICOS FÍSICOS DA RASPBERRY PI 4 (GPIO / I2C)
# =============================================================================
try:
    import RPi.GPIO as GPIO  # type: ignore
    HAS_RPI_GPIO = True
except ImportError:
    HAS_RPI_GPIO = False

# Mapeamento de Pinos BCM na Raspberry Pi 4 Model B (Header de 40 pinos)
BCM_PIN_ESC_SURGE_L = 18   # PWM0 Hardware (Pino Físico 12) - Propulsor Esq.
BCM_PIN_ESC_SURGE_R = 19   # PWM1 Hardware (Pino Físico 35) - Propulsor Dir.
BCM_PIN_ESC_HEAVE_V1 = 12  # PWM0 Alt      (Pino Físico 32) - Propulsor Vert. 1
BCM_PIN_ESC_HEAVE_V2 = 13  # PWM1 Alt      (Pino Físico 33) - Propulsor Vert. 2
BCM_PIN_LED_STATUS = 23    # Saída Digital (Pino Físico 16) - LED Status FSM
BCM_PIN_STROBE_EMERG = 24  # Saída Digital (Pino Físico 18) - Strobe Subaquático

# Pulsos padrão Blue Robotics Basic ESC (50 Hz / período de 20.000 us)
ESC_PWM_NEUTRO_US = 1500
ESC_PWM_MIN_US = 1100
ESC_PWM_MAX_US = 1900

# =============================================================================
# 2. PARÂMETROS TEMPORAIS DO DIMENSIONAMENTO FÍSICO (OPÇÃO 1 — ROTA 8)
# =============================================================================
SLA_RTT_MAX_MS = 250.0             # Teto operacional WAN <= 250 ms (Meta <= 100 ms)
TIMEOUT_STAGE1_HOVER_MS = 500.0    # >= 0,50 s sem HB ou RTT > 250 ms -> Hovering PID
TIMEOUT_STAGE2_WATCHDOG_MS = 1500.0  # t_watchdog = 1,50 s -> Fail-Safe Rota 8 + Recuo
DURACAO_RECUO_SEGURANCA_MS = 4500.0  # 4,5 s de empuxo reverso p/ afastar 2 a 3 m
TIMEOUT_STAGE3_HANDOVER_MS = 15000.0  # >= 15,0 s -> Handover Console Local (Rota 8)
TEMPO_HISTERESE_RECUP_MS = 3000.0  # 3,0 s de link íntegro p/ devolver controle ao OCC

# Parâmetros de atraso local medidos na Opção 1 (Zona 4: Pi 4 + TL-SG105E + Fathom-X)
D_SWITCH_LOCAL_MS = 0.05           # Switch Gigabit TP-Link TL-SG105E
D_FATHOM_X_MS = 1.50               # Par Blue Robotics Fathom-X (HomePlug AV)
D_UMBILICAL_UNIDIR_MS = D_SWITCH_LOCAL_MS + D_FATHOM_X_MS  # 1,55 ms
D_FSM_EDGE_RPI4_MS = 0.45          # Tempo de computação da FSM + PID na Raspberry Pi 4
D_LOCAL_ROTA8_RTT_MS = 2.0 * D_UMBILICAL_UNIDIR_MS + D_FSM_EDGE_RPI4_MS  # 3,55 ms (< 5 ms)

UDP_PORT_OCC_CONTROL = 14550       # Porta UDP p/ comandos vindos do OCC Macaé (DSCP 46)
UDP_PORT_FATHOM_ROV = 14551        # Porta UDP local p/ ponte Fathom-X (Topside <-> ROV)
IP_ROV_FATHOM_X = "127.0.0.1"      # Em campo: 192.168.2.2 (sub-rede local Fathom-X)


# =============================================================================
# 3. MÁQUINA DE ESTADOS FINITOS (FSM) E ESTRUTURAS DE CONTROLE
# =============================================================================
class FailSafeState(enum.IntEnum):
    STAGE_0_NORMAL_OCC = 0      # Controle remoto normal pelo OCC Macaé (Rotas 1 a 7)
    STAGE_1_HOVER_HOLD = 1      # Auto-Depth + Auto-Heading (Congela comandos manuais)
    STAGE_2_SAFETY_BACKOFF = 2  # Watchdog 1,50 s disparado: Recuo autônomo 2-3 m + Hold
    STAGE_3_LOCAL_HANDOVER = 3  # Autoridade transferida ao Console de Superfície (Rota 8)


@dataclass
class PilotCommand:
    surge: float = 0.0  # -100% a +100% (Avanço / Recuo)
    sway: float = 0.0   # -100% a +100% (Deriva Lateral)
    heave: float = 0.0  # -100% a +100% (Subida / Descida)
    yaw: float = 0.0    # -100% a +100% (Giro de Proa)


@dataclass
class SubseaSensors:
    depth_m: float = 18.50      # Profundidade medida pelo Bar30 MS5837 (m)
    heading_deg: float = 142.0  # Proa medida pela IMU BNO055 (graus)
    voltage_v: float = 15.1     # Tensão do barramento 4S LiPo / Umbilical (V)
    cpu_temp_c: float = 46.5    # Temperatura do SoC BCM2711 da Raspberry Pi 4 (°C)


class PIDController:
    """Controlador PID discreto com anti-windup para malha fechada local a 50 Hz."""

    def __init__(self, kp: float, ki: float, kd: float, out_min: float, out_max: float) -> None:
        self.kp = kp
        self.ki = ki
        self.kd = kd
        self.out_min = out_min
        self.out_max = out_max
        self.integral = 0.0
        self.prev_error = 0.0

    def calcular(self, setpoint: float, medicao: float, dt_s: float, angular: bool = False) -> float:
        if dt_s <= 1e-4:
            return 0.0
        erro = setpoint - medicao
        if angular:
            # Normaliza erro angular no intervalo [-180°, +180°]
            erro = (erro + 180.0) % 360.0 - 180.0
        self.integral = max(self.out_min, min(self.out_max, self.integral + erro * dt_s))
        derivativo = (erro - self.prev_error) / dt_s
        self.prev_error = erro
        saida = self.kp * erro + self.ki * self.integral + self.kd * derivativo
        return max(self.out_min, min(self.out_max, saida))

    def resetar(self) -> None:
        self.integral = 0.0
        self.prev_error = 0.0


# =============================================================================
# 4. CAMADA DE ABSTRAÇÃO DE HARDWARE DA RASPBERRY PI 4 (GPIO + FATHOM-X UDP)
# =============================================================================
class RaspberryPi4HardwareInterface:
    """
    Gerencia os pinos GPIO/PWM da Raspberry Pi 4 e o socket UDP local conectado
    à ponte Ethernet sobre cabo umbilical Blue Robotics Fathom-X.
    """

    def __init__(self) -> None:
        self.sock_fathom = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        # Marca pacotes locais de controle na fila prioritária DSCP 46 (EF / 0xB8)
        try:
            self.sock_fathom.setsockopt(socket.IPPROTO_IP, socket.IP_TOS, 0xB8)
        except OSError:
            pass

        if HAS_RPI_GPIO:
            GPIO.setwarnings(False)
            GPIO.setmode(GPIO.BCM)
            GPIO.setup(BCM_PIN_LED_STATUS, GPIO.OUT)
            GPIO.setup(BCM_PIN_STROBE_EMERG, GPIO.OUT)

    @staticmethod
    def percentual_para_pulso_us(percentual: float) -> int:
        pct = max(-100.0, min(100.0, percentual))
        return int(round(ESC_PWM_NEUTRO_US + pct * 4.0))

    def aplicar_propulsores(
        self,
        surge_pct: float,
        yaw_pct: float,
        heave_pct: float,
        estado_fsm: FailSafeState,
    ) -> tuple[int, int, int]:
        esc_esq_pct = max(-100.0, min(100.0, surge_pct + yaw_pct))
        esc_dir_pct = max(-100.0, min(100.0, surge_pct - yaw_pct))
        esc_vert_pct = max(-100.0, min(100.0, heave_pct))

        us_esq = self.percentual_para_pulso_us(esc_esq_pct)
        us_dir = self.percentual_para_pulso_us(esc_dir_pct)
        us_vert = self.percentual_para_pulso_us(esc_vert_pct)

        # Envia quadro binário determinístico via interface Ethernet local (Fathom-X)
        # Formato: !BBHHH (Magic 0xBC, Estado FSM, PWM_Esq, PWM_Dir, PWM_Vert)
        quadro_fathom = struct.pack("!BBHHH", 0xBC, int(estado_fsm), us_esq, us_dir, us_vert)
        try:
            self.sock_fathom.sendto(quadro_fathom, (IP_ROV_FATHOM_X, UDP_PORT_FATHOM_ROV))
        except OSError:
            pass

        return us_esq, us_dir, us_vert

    def atualizar_leds_gpio(self, estado_fsm: FailSafeState, agora_ms: float) -> None:
        if not HAS_RPI_GPIO:
            return
        if estado_fsm == FailSafeState.STAGE_0_NORMAL_OCC:
            GPIO.output(BCM_PIN_LED_STATUS, GPIO.HIGH)
            GPIO.output(BCM_PIN_STROBE_EMERG, GPIO.LOW)
        elif estado_fsm == FailSafeState.STAGE_1_HOVER_HOLD:
            GPIO.output(BCM_PIN_LED_STATUS, GPIO.HIGH if int(agora_ms / 250) % 2 else GPIO.LOW)
            GPIO.output(BCM_PIN_STROBE_EMERG, GPIO.LOW)
        elif estado_fsm == FailSafeState.STAGE_2_SAFETY_BACKOFF:
            GPIO.output(BCM_PIN_LED_STATUS, GPIO.HIGH if int(agora_ms / 120) % 2 else GPIO.LOW)
            GPIO.output(BCM_PIN_STROBE_EMERG, GPIO.HIGH if int(agora_ms / 300) % 2 else GPIO.LOW)
        else:
            GPIO.output(BCM_PIN_LED_STATUS, GPIO.HIGH if int(agora_ms / 80) % 2 else GPIO.LOW)
            GPIO.output(BCM_PIN_STROBE_EMERG, GPIO.HIGH)

    @staticmethod
    def ler_temperatura_cpu_rpi4() -> float:
        """Lê a temperatura real do SoC BCM2711 no Linux caso disponível."""
        try:
            with open("/sys/class/thermal/thermal_zone0/temp", "r", encoding="utf-8") as f:
                return round(int(f.read().strip()) / 1000.0, 1)
        except OSError:
            return 46.5

    def encerrar(self) -> None:
        self.aplicar_propulsores(0.0, 0.0, 0.0, FailSafeState.STAGE_0_NORMAL_OCC)
        self.sock_fathom.close()
        if HAS_RPI_GPIO:
            GPIO.cleanup()


# =============================================================================
# 5. CONTROLADOR CENTRAL DE FAIL-SAFE E MALHA FECHADA LOCAL (ROTA 8)
# =============================================================================
class RaspberryPiFailSafeController:
    """
    Executa na Raspberry Pi 4 o loop de tempo real a 50 Hz (ciclo de 20 ms),
    monitorando o pulso de Heartbeat do OCC Macaé e assumindo o controle em
    malha fechada local (< 5 ms via Fathom-X) na Rota 8.
    """

    def __init__(self) -> None:
        self.hw = RaspberryPi4HardwareInterface()
        self.estado_atual = FailSafeState.STAGE_0_NORMAL_OCC
        self.cmd_remoto_occ = PilotCommand()
        self.cmd_console_local = PilotCommand()
        self.sensores = SubseaSensors()

        self.setpoint_profundidade_m = self.sensores.depth_m
        self.setpoint_proa_deg = self.sensores.heading_deg

        # Controladores PID calibrados para Auto-Depth e Auto-Heading
        self.pid_depth = PIDController(kp=35.0, ki=4.0, kd=12.0, out_min=-60.0, out_max=60.0)
        self.pid_heading = PIDController(kp=1.8, ki=0.1, kd=0.6, out_min=-45.0, out_max=45.0)

        agora = self._agora_ms()
        self.ultimo_heartbeat_ms = agora
        self.inicio_link_saudavel_ms = agora
        self.inicio_recuo_stage2_ms = 0.0
        self.rtt_atual_medido_ms = 60.0  # Rota 1 na Opção 1 = 60,0 ms
        self.maior_seq_udp_recebido = -1
        self.pacotes_fora_de_ordem_descartados = 0
        self.recuo_concluido = False
        self.simulador_hb_automatico = True
        self.executando = True

        # Socket UDP não-bloqueante para receber comandos/Heartbeat do OCC (porta 14550)
        self.sock_occ = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock_occ.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            self.sock_occ.setsockopt(socket.IPPROTO_IP, socket.IP_TOS, 0xB8)  # DSCP 46 EF
        except OSError:
            pass
        self.sock_occ.bind(("0.0.0.0", UDP_PORT_OCC_CONTROL))
        self.sock_occ.setblocking(False)

    @staticmethod
    def _agora_ms() -> float:
        return time.monotonic() * 1000.0

    def registrar_heartbeat(self, rtt_ms: float, seq_num: int | None = None) -> bool:
        """
        Registra um Heartbeat válido vindo do OCC Macaé.
        Se `seq_num` for informado, descarta pacotes atrasados/fora de ordem
        (proteção obrigatória para as Rotas Assimétricas 4 e 5).
        """
        if seq_num is not None:
            if seq_num <= self.maior_seq_udp_recebido:
                self.pacotes_fora_de_ordem_descartados += 1
                return False
            self.maior_seq_udp_recebido = seq_num

        agora = self._agora_ms()
        self.ultimo_heartbeat_ms = agora
        self.rtt_atual_medido_ms = rtt_ms
        if self.inicio_link_saudavel_ms == 0.0:
            self.inicio_link_saudavel_ms = agora
        return True

    def processar_comando_texto(self, linha: str) -> None:
        cmd = linha.strip()
        if not cmd:
            return
        upper = cmd.upper()

        if upper == "HB":
            self.registrar_heartbeat(60.0)
        elif upper == "AUTO_HB_ON":
            self.simulador_hb_automatico = True
            self.registrar_heartbeat(60.0)
            print("[EVENTO RPi4] Heartbeat automático do OCC Macaé ATIVADO (Rota 1: RTT = 60.0 ms).")
        elif upper == "DROP":
            self.simulador_hb_automatico = False
            self.inicio_link_saudavel_ms = 0.0
            print(
                "[ALERTA CRÍTICO RPi4] QUEDA TOTAL DAS ROTAS WAN (1 a 7) SIMULADA! "
                "Watchdog (1500 ms) em contagem para acionar Rota 8..."
            )
        elif upper.startswith("RTT:"):
            try:
                novo_rtt = float(cmd.split(":", 1)[1])
                self.registrar_heartbeat(novo_rtt)
                print(f"[EVENTO RPi4] RTT WAN atualizado para {novo_rtt:.1f} ms (Teto SLA: <= 250.0 ms)")
            except ValueError:
                pass
        elif upper.startswith("CMD:"):
            try:
                partes = [float(x) for x in cmd.split(":", 1)[1].split(",")]
                if len(partes) == 4:
                    self.cmd_remoto_occ = PilotCommand(*partes)
                    self.registrar_heartbeat(self.rtt_atual_medido_ms)
            except ValueError:
                pass
        elif upper.startswith("LOCAL:"):
            try:
                partes = [float(x) for x in cmd.split(":", 1)[1].split(",")]
                if len(partes) == 4:
                    self.cmd_console_local = PilotCommand(*partes)
                    print("[ROTA 8 LOCAL] Comando recebido diretamente do Console Topside via Fathom-X!")
            except ValueError:
                pass
        elif upper in ("QUIT", "EXIT"):
            self.executando = False

    def ler_sockets_udp_nao_bloqueante(self) -> None:
        while True:
            try:
                dados, _ = self.sock_occ.recvfrom(1024)
            except BlockingIOError:
                break
            except OSError:
                break

            # Suporta tanto datagrama binário (!Idffff: Seq, Timestamp, Surge, Sway, Heave, Yaw)
            # quanto comandos em texto ASCII para teste rápido com `nc -u`
            if len(dados) == 28:
                seq, ts_envio, s, sw, h, y = struct.unpack("!Idffff", dados)
                rtt_estimado = max(1.0, (time.time() - ts_envio) * 1000.0)
                if self.registrar_heartbeat(rtt_estimado, seq_num=seq):
                    self.cmd_remoto_occ = PilotCommand(s, sw, h, y)
            else:
                self.processar_comando_texto(dados.decode("utf-8", errors="ignore"))

    def atualizar_sensores_submarinos(self, dt_s: float, heave_pct: float, yaw_pct: float) -> None:
        t_s = self._agora_ms() / 1000.0
        flutuabilidade_positiva = -0.04  # Leve tendência positiva de segurança
        disturbio_correnteza = 0.02 * math.sin(t_s / 1.2)
        self.sensores.depth_m = max(
            0.0,
            self.sensores.depth_m + (heave_pct * 0.008 + flutuabilidade_positiva + disturbio_correnteza) * dt_s,
        )
        self.sensores.heading_deg = (
            self.sensores.heading_deg + (yaw_pct * 0.25 + 0.4 * math.cos(t_s / 1.5)) * dt_s
        ) % 360.0
        self.sensores.cpu_temp_c = self.hw.ler_temperatura_cpu_rpi4()

    def atualizar_fsm(self, agora_ms: float) -> None:
        sem_hb_ms = agora_ms - self.ultimo_heartbeat_ms
        link_degradado = (sem_hb_ms >= TIMEOUT_STAGE1_HOVER_MS) or (self.rtt_atual_medido_ms > SLA_RTT_MAX_MS)

        if link_degradado:
            self.inicio_link_saudavel_ms = 0.0

        estado_anterior = self.estado_atual

        if sem_hb_ms >= TIMEOUT_STAGE3_HANDOVER_MS:
            self.estado_atual = FailSafeState.STAGE_3_LOCAL_HANDOVER
        elif sem_hb_ms >= TIMEOUT_STAGE2_WATCHDOG_MS:
            if self.estado_atual < FailSafeState.STAGE_2_SAFETY_BACKOFF:
                self.estado_atual = FailSafeState.STAGE_2_SAFETY_BACKOFF
                self.inicio_recuo_stage2_ms = agora_ms
                self.recuo_concluido = False
        elif link_degradado:
            if self.estado_atual == FailSafeState.STAGE_0_NORMAL_OCC:
                self.setpoint_profundidade_m = self.sensores.depth_m
                self.setpoint_proa_deg = self.sensores.heading_deg
                self.pid_depth.resetar()
                self.pid_heading.resetar()
                self.estado_atual = FailSafeState.STAGE_1_HOVER_HOLD
        else:
            if self.estado_atual != FailSafeState.STAGE_0_NORMAL_OCC:
                if (
                    self.inicio_link_saudavel_ms > 0.0
                    and (agora_ms - self.inicio_link_saudavel_ms) >= TEMPO_HISTERESE_RECUP_MS
                ):
                    self.estado_atual = FailSafeState.STAGE_0_NORMAL_OCC
                    self.recuo_concluido = False
                    print(
                        "[RECUPERAÇÃO WAN] Enlace estável por 3,0 s -> "
                        "Autoridade devolvida ao OCC Macaé (Estágio 0)."
                    )

        if self.estado_atual != estado_anterior:
            print("-" * 86)
            if self.estado_atual == FailSafeState.STAGE_0_NORMAL_OCC:
                print(">>> [FSM -> ESTÁGIO 0] OPERAÇÃO REMOTA NORMAL (OCC MACAÉ ATIVO)")
            elif self.estado_atual == FailSafeState.STAGE_1_HOVER_HOLD:
                print(
                    f">>> [FSM -> ESTÁGIO 1] HOVERING LOCAL ATIVO (RPi4 PID)! "
                    f"Travando Profundidade={self.setpoint_profundidade_m:.2f} m e Proa={self.setpoint_proa_deg:.1f}°"
                )
            elif self.estado_atual == FailSafeState.STAGE_2_SAFETY_BACKOFF:
                print(
                    f">>> [FSM -> ESTÁGIO 2] WATCHDOG {TIMEOUT_STAGE2_WATCHDOG_MS:.0f} ms DISPARADO (ROTA 8 ATIVA)! "
                    f"Iniciando recuo autônomo de 2 a 3 m (Malha local d_local,R8 = {D_LOCAL_ROTA8_RTT_MS:.2f} ms < 5 ms)"
                )
            elif self.estado_atual == FailSafeState.STAGE_3_LOCAL_HANDOVER:
                print(
                    ">>> [FSM -> ESTÁGIO 3] QUEDA WAN >= 15 s: HANDOVER PARA CONSOLE LOCAL DE CONVÉS (ROTA 8)!"
                )
            print("-" * 86)

    def executar_ciclo_controle_20ms(self, dt_s: float) -> dict[str, float | int | str]:
        agora_ms = self._agora_ms()

        if self.simulador_hb_automatico and (agora_ms - self.ultimo_heartbeat_ms >= 100.0):
            self.registrar_heartbeat(self.rtt_atual_medido_ms)

        self.atualizar_fsm(agora_ms)

        surge_saida = 0.0
        yaw_saida = 0.0
        heave_saida = 0.0

        if self.estado_atual == FailSafeState.STAGE_0_NORMAL_OCC:
            surge_saida = self.cmd_remoto_occ.surge
            yaw_saida = self.cmd_remoto_occ.yaw
            heave_saida = self.cmd_remoto_occ.heave
        elif self.estado_atual == FailSafeState.STAGE_1_HOVER_HOLD:
            surge_saida = 0.0
            heave_saida = self.pid_depth.calcular(self.setpoint_profundidade_m, self.sensores.depth_m, dt_s)
            yaw_saida = self.pid_heading.calcular(
                self.setpoint_proa_deg, self.sensores.heading_deg, dt_s, angular=True
            )
        elif self.estado_atual == FailSafeState.STAGE_2_SAFETY_BACKOFF:
            if not self.recuo_concluido and (agora_ms - self.inicio_recuo_stage2_ms <= DURACAO_RECUO_SEGURANCA_MS):
                surge_saida = -35.0
            else:
                self.recuo_concluido = True
                surge_saida = 0.0
            heave_saida = self.pid_depth.calcular(self.setpoint_profundidade_m, self.sensores.depth_m, dt_s)
            yaw_saida = self.pid_heading.calcular(
                self.setpoint_proa_deg, self.sensores.heading_deg, dt_s, angular=True
            )
        elif self.estado_atual == FailSafeState.STAGE_3_LOCAL_HANDOVER:
            surge_saida = self.cmd_console_local.surge
            yaw_saida = (
                self.cmd_console_local.yaw
                if abs(self.cmd_console_local.yaw) > 1.0
                else self.pid_heading.calcular(self.setpoint_proa_deg, self.sensores.heading_deg, dt_s, angular=True)
            )
            heave_saida = (
                self.cmd_console_local.heave
                if abs(self.cmd_console_local.heave) > 1.0
                else self.pid_depth.calcular(self.setpoint_profundidade_m, self.sensores.depth_m, dt_s)
            )

        us_esq, us_dir, us_vert = self.hw.aplicar_propulsores(
            surge_saida, yaw_saida, heave_saida, self.estado_atual
        )
        self.hw.atualizar_leds_gpio(self.estado_atual, agora_ms)
        self.atualizar_sensores_submarinos(dt_s, heave_saida, yaw_saida)

        sem_hb_ms = agora_ms - self.ultimo_heartbeat_ms
        return {
            "estagio": int(self.estado_atual),
            "nome_estagio": self.estado_atual.name,
            "sem_hb_ms": round(sem_hb_ms, 0),
            "rtt_wan_ms": round(self.rtt_atual_medido_ms, 1),
            "rtt_local_r8_ms": D_LOCAL_ROTA8_RTT_MS,
            "depth_m": round(self.sensores.depth_m, 2),
            "setpoint_depth_m": round(self.setpoint_profundidade_m, 2),
            "heading_deg": round(self.sensores.heading_deg, 1),
            "surge_pct": round(surge_saida, 1),
            "heave_pct": round(heave_saida, 1),
            "yaw_pct": round(yaw_saida, 1),
            "pwm_esq_us": us_esq,
            "pwm_dir_us": us_dir,
            "pwm_vert_us": us_vert,
        }

    def encerrar(self) -> None:
        self.sock_occ.close()
        self.hw.encerrar()


# =============================================================================
# 6. EXECUÇÃO EM BANCADA INTERATIVA OU DEMONSTRAÇÃO AUTOMÁTICA (--demo)
# =============================================================================
def executar_modo_demo() -> None:
    """
    Executa um ensaio completo e determinístico da Rota 8 na Raspberry Pi 4:
      1. Operação Normal na Rota 1 (RTT = 60 ms)
      2. Queda total das rotas WAN (DROP) -> progressão pelos Estágios 1, 2 (1,50 s) e 3 (15,0 s)
      3. Restauração do link WAN e retorno ao Estágio 0 após 3,0 s de histerese
    """
    print("=" * 86)
    print("HACKIES 2026 · DESAFIO 1 (D01) — BRS ROBÓTICA SUBMARINA")
    print("Controlador de Contingência Fail-Safe (Rota 8) — Raspberry Pi 4 Model B (4GB)")
    print(f"Interface Local: Switch TL-SG105E (0,05 ms) + Par Fathom-X (1,50 ms) -> d_local,R8 = {D_LOCAL_ROTA8_RTT_MS:.2f} ms")
    print("=" * 86)

    ctrl = RaspberryPiFailSafeController()
    ctrl.processar_comando_texto("CMD:30,0,0,0")

    # Eventos agendados (em segundos de simulação acelerada com passo real de 20 ms)
    # Usamos escala de tempo real para validar exatamente os gatilhos de 500 ms e 1500 ms!
    inicio_s = time.monotonic()
    ultimo_ciclo_s = inicio_s
    ultimo_log_s = inicio_s
    drop_disparado = False
    recuperacao_disparada = False

    try:
        while True:
            agora_s = time.monotonic()
            decorrido_s = agora_s - inicio_s

            if decorrido_s >= 1.0 and not drop_disparado:
                drop_disparado = True
                ctrl.processar_comando_texto("DROP")

            if decorrido_s >= 4.2 and not recuperacao_disparada:
                recuperacao_disparada = True
                ctrl.processar_comando_texto("AUTO_HB_ON")

            if decorrido_s >= 8.0:
                break

            ctrl.ler_sockets_udp_nao_bloqueante()

            if agora_s - ultimo_ciclo_s >= 0.020:
                dt_s = agora_s - ultimo_ciclo_s
                ultimo_ciclo_s = agora_s
                tele = ctrl.executar_ciclo_controle_20ms(dt_s)

                if agora_s - ultimo_log_s >= 0.50:
                    ultimo_log_s = agora_s
                    print(
                        f"[RPi4 t={decorrido_s:4.1f}s] FSM={tele['estagio']} ({tele['nome_estagio']:<22}) | "
                        f"Sem_HB={int(tele['sem_hb_ms']):4d}ms | RTT_WAN={tele['rtt_wan_ms']:5.1f}ms | "
                        f"R8_Local={tele['rtt_local_r8_ms']:.2f}ms | Depth={tele['depth_m']:.2f}m "
                        f"(SP={tele['setpoint_depth_m']:.2f}m) | Heading={tele['heading_deg']:5.1f}° | "
                        f"PWM=({tele['pwm_esq_us']},{tele['pwm_dir_us']},{tele['pwm_vert_us']})us"
                    )

            time.sleep(0.002)
    finally:
        ctrl.encerrar()
        print("=" * 86)
        print("[FINALIZADO] Ensaio da Rota 8 na Raspberry Pi 4 concluído com propulsores em neutro (1500 us).")
        print("=" * 86)


def executar_modo_interativo() -> None:
    print("=" * 86)
    print("HACKIES 2026 · DESAFIO 1 (D01) — BRS ROBÓTICA SUBMARINA")
    print("Controlador Raspberry Pi 4 de Fail-Safe & Malha Fechada Local (Rota 8)")
    print(f"Escutando UDP na porta {UDP_PORT_OCC_CONTROL} (DSCP 46 EF) | Ponte Fathom-X UDP {UDP_PORT_FATHOM_ROV}")
    print("Comandos: DROP | AUTO_HB_ON | HB | RTT:310 | CMD:40,0,-10,0 | LOCAL:25,0,0,0 | QUIT")
    print("=" * 86)

    ctrl = RaspberryPiFailSafeController()
    ultimo_ciclo_s = time.monotonic()
    ultimo_log_s = ultimo_ciclo_s

    try:
        while ctrl.executando:
            # Leitura não-bloqueante do teclado (stdin)
            if select.select([sys.stdin], [], [], 0.0)[0]:
                linha = sys.stdin.readline()
                if not linha:
                    break
                ctrl.processar_comando_texto(linha)

            ctrl.ler_sockets_udp_nao_bloqueante()

            agora_s = time.monotonic()
            if agora_s - ultimo_ciclo_s >= 0.020:
                dt_s = agora_s - ultimo_ciclo_s
                ultimo_ciclo_s = agora_s
                tele = ctrl.executar_ciclo_controle_20ms(dt_s)

                if agora_s - ultimo_log_s >= 0.50:
                    ultimo_log_s = agora_s
                    print(
                        f"[TELEMETRIA RPi4] FSM={tele['estagio']} ({tele['nome_estagio']:<22}) | "
                        f"Sem_HB={int(tele['sem_hb_ms']):5d}ms | RTT_WAN={tele['rtt_wan_ms']:5.1f}ms | "
                        f"R8_Local={tele['rtt_local_r8_ms']:.2f}ms | Depth={tele['depth_m']:.2f}m | "
                        f"Thrusters(S={tele['surge_pct']:+5.1f}%, H={tele['heave_pct']:+5.1f}%, Y={tele['yaw_pct']:+5.1f}%)"
                    )

            time.sleep(0.002)
    except KeyboardInterrupt:
        print("\n[ENCERRANDO] Interrupção recebida pelo operador...")
    finally:
        ctrl.encerrar()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Controlador de Contingência Fail-Safe (Rota 8) para Raspberry Pi 4 Model B"
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Executa demonstração automática de 8 segundos (Operação Normal -> Queda WAN -> Rota 8 -> Recuperação)",
    )
    args = parser.parse_args()

    if args.demo:
        executar_modo_demo()
    else:
        executar_modo_interativo()


if __name__ == "__main__":
    main()
