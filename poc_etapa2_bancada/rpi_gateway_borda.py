#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
===============================================================================
HACKIES 2026 · DESAFIO 1 (D01) — BRS ROBÓTICA SUBMARINA
Gateway SD-WAN de Superfície, Ponte USB Serial com ESP32 e Servidor HIL (Etapa 2)
Arquivo: poc_etapa2_bancada/rpi_gateway_borda.py
===============================================================================

PAPEL NA BANCADA DA ETAPA 2 (PC <-> CELULAR <-> RASPBERRY PI 4 <-> ESP32):
  1. Conecta-se AUTOMATICAMENTE ao ESP32 pela USB (`/dev/ttyUSB0` ou `/dev/ttyACM0`)
     em tempo real via thread dedicada (reconciliando desconexões ao vivo).
  2. Quando o operador aperta um botão no computador (`CIMA`, `BAIXO`, `ESQ`,
     `DIR`, `SUBIR`, `DESCER`, `PARAR`), este gateway:
       • Recebe o pacote vindo pela rede (Celular/Wi-Fi -> Raspberry Pi);
       • Envia `CMD:SEQ=...,BTN=...,S=...,W=...,H=...,Y=...` para o ESP32 via USB;
       • Aguarda a resposta JSON do ESP32 (`CMD_ACK` com `seq_echo`), mede o tempo
         real do trecho USB (`rtt_usb_esp32_ms`) e devolve ao Cockpit HTML para que
         a interface calcule o Tempo Real de Ida e Volta completo!
  3. Recebe e expõe as leituras fictícias simuladas pelo ESP32 (`depth_m`,
     `heading_deg`, `pitch_deg`, `temp_agua_c`, `bateria_v`, `corrente_a`,
     `pwm`, `output_acao`) quando sem sensores/motores físicos, com fallback
     transparente para emulador interno caso o ESP32 não esteja plugado.
  4. Separa e mede em tempo real **Idade do Comando (↓)** vs **Idade da Imagem (↑)**,
     Mediana (P50), Percentil 95 (P95), carga real de CPU Linux (`/proc/stat`)
     e os 4 modos de falha da Tabela 5 (p. 23 do Relatório Final).

COMO EXECUTAR:
  • Iniciar servidor web + ponte serial com ESP32 (porta 8080):
      python3 poc_etapa2_bancada/rpi_gateway_borda.py --port 8080
  • Executar auto-teste autônomo no terminal:
      python3 poc_etapa2_bancada/rpi_gateway_borda.py --self-test
===============================================================================
"""

from __future__ import annotations

import argparse
import collections
import json
import math
import random
import statistics
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Deque, Dict, List, Optional, Tuple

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
# 3. PONTE USB SERIAL REAL ENTRE A RASPBERRY PI 4 E O ESP32
# =============================================================================
class ESP32SerialBridge:
    """
    Gerencia a comunicação bidirecional real pela porta USB Serial (`115200 bps`)
    com o ESP32 executando `esp32_rov_bancada_hil.ino`.
    """

    def __init__(self, on_telemetry_cb: Any = None, baudrate: int = 115200) -> None:
        self.baudrate = baudrate
        self.on_telemetry_cb = on_telemetry_cb
        self._write_lock = threading.Lock()
        self._ack_cond = threading.Condition()
        self._acks: Dict[int, Tuple[Dict[str, Any], float]] = {}

        self.conectado = False
        self.porta: Optional[str] = None
        self.ultimo_json: Optional[Dict[str, Any]] = None
        self.ultima_leitura_ms = 0.0
        self._ser: Any = None
        self._running = False
        self._thread: Optional[threading.Thread] = None

    def iniciar(self) -> None:
        if not HAS_PYSERIAL or self._running:
            return
        self._running = True
        self._thread = threading.Thread(target=self._loop_serial, daemon=True)
        self._thread.start()

    @staticmethod
    def detectar_porta() -> Optional[str]:
        if not HAS_PYSERIAL:
            return None
        for p in serial.tools.list_ports.comports():
            dev = p.device or ""
            if any(k in dev for k in ("ttyUSB", "ttyACM")):
                return dev
        return None

    def _fechar_serial(self) -> None:
        if self._ser is not None:
            try:
                self._ser.close()
            except Exception:
                pass
            self._ser = None
        if self.conectado:
            self.conectado = False
            self.porta = None
            if self.on_telemetry_cb:
                self.on_telemetry_cb({"event": "USB_DISCONNECTED"}, disconnected=True)

    def _loop_serial(self) -> None:
        while self._running:
            if self._ser is None:
                porta = self.detectar_porta()
                if porta is None:
                    time.sleep(1.5)
                    continue
                try:
                    ser = serial.Serial(porta, self.baudrate, timeout=0.05)
                    # Aguarda eventual auto-reset do chip ESP32 ao abrir a Serial
                    time.sleep(1.6)
                    ser.reset_input_buffer()
                    self._ser = ser
                    self.porta = porta
                    self.conectado = True
                    # Coloca o ESP32 sob controle real de heartbeat da Raspberry Pi
                    self.enviar_linha("AUTO_HB:0")
                    if self.on_telemetry_cb:
                        self.on_telemetry_cb({"event": "USB_CONNECTED", "porta": porta}, connected=True)
                except Exception:
                    self._fechar_serial()
                    time.sleep(2.0)
                    continue

            try:
                raw = self._ser.readline()
                if not raw:
                    continue
                linha = raw.decode("utf-8", errors="ignore").strip()
                if not linha.startswith("{"):
                    continue
                dados = json.loads(linha)
                agora_perf = time.perf_counter()
                self.ultimo_json = dados
                self.ultima_leitura_ms = time.monotonic() * 1000.0

                # Se o ESP32 reiniciou e voltou ao modo AUTO_INTERNO, retorna ao modo REAL_EXTERNO
                if dados.get("hb_mode") == "AUTO_INTERNO":
                    self.enviar_linha("AUTO_HB:0")

                seq_echo = dados.get("seq_echo")
                tipo = dados.get("tipo", "")
                if tipo in ("RETOMADA_OK", "RETOMADA_NEGADA"):
                    with self._ack_cond:
                        self._acks[-1] = (dados, agora_perf)
                        self._ack_cond.notify_all()
                elif isinstance(seq_echo, int) and tipo in ("CMD_ACK", "SEQ_DROP"):
                    with self._ack_cond:
                        self._acks[seq_echo] = (dados, agora_perf)
                        if len(self._acks) > 64:
                            antiga = min(k for k in self._acks.keys() if k >= 0)
                            del self._acks[antiga]
                        self._ack_cond.notify_all()

                if self.on_telemetry_cb:
                    self.on_telemetry_cb(dados)
            except (OSError, serial.SerialException):
                self._fechar_serial()
                time.sleep(1.0)
            except json.JSONDecodeError:
                continue

    def enviar_linha(self, linha: str) -> bool:
        if not self.conectado or self._ser is None:
            return False
        payload = (linha.strip() + "\n").encode("utf-8")
        try:
            with self._write_lock:
                self._ser.write(payload)
                self._ser.flush()
            return True
        except Exception:
            self._fechar_serial()
            return False

    def enviar_e_aguardar_ack(
        self, linha: str, seq_esperado: int, timeout_s: float = 0.35
    ) -> Tuple[Optional[Dict[str, Any]], float]:
        """Envia comando pela USB e mede o RTT exato até o ESP32 devolver o eco."""
        if not self.conectado:
            return None, 0.0

        with self._ack_cond:
            self._acks.pop(seq_esperado, None)

        t0 = time.perf_counter()
        if not self.enviar_linha(linha):
            return None, 0.0

        limite = t0 + timeout_s
        with self._ack_cond:
            while seq_esperado not in self._acks:
                restante = limite - time.perf_counter()
                if restante <= 0:
                    return None, round((time.perf_counter() - t0) * 1000.0, 2)
                self._ack_cond.wait(timeout=restante)
            dados_ack, t_chegada = self._acks.pop(seq_esperado)

        rtt_usb_ms = round((t_chegada - t0) * 1000.0, 2)
        return dados_ack, rtt_usb_ms


# =============================================================================
# 4. NÚCLEO DO GATEWAY DE SUPERFÍCIE + CONTROLADOR HIL (ETAPA 2)
# =============================================================================
class BancadaEtapa2Gateway:
    """
    Coordena o estado em tempo real entre o OCC (Notebook), os 2 enlaces WAN
    (Celulares), a Raspberry Pi 4 (Superfície) e o ESP32 (ROV com sensores virtuais).
    """

    def __init__(self, habilitar_serial: bool = True) -> None:
        self.lock = threading.Lock()
        self.sys_mon = LinuxSystemMonitor()
        self.rng = random.Random(2026)

        # Seletores operacionais
        self.opcao_hw = "1"          # "1", "2" ou "2B"
        self.rota_selecionada = "4"  # "1".."7"
        self.cenario_video = "elev"  # "red", "int", "elev"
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

        # Estado da Sequência de Proteção (Tabela 5, p. 23)
        self.estado_protecao = 0
        self.autoridade_ativa = "OCC_MACAE"
        self.autoridade_remota_revogada = False
        self.recuo_concluido = False

        # Sensores fictícios e saídas virtuais (atualizados pelo ESP32 real quando conectado)
        self.depth_m = 18.50
        self.sp_depth_m = 18.50
        self.heading_deg = 142.0
        self.sp_heading_deg = 142.0
        self.pitch_deg = 0.0
        self.temp_agua_c = 16.4
        self.bateria_v = 15.2
        self.corrente_a = 1.8
        self.ultimo_botao = "PARAR"
        self.output_acao_esp32 = "PAIRANDO (NEUTRO 1500us)"
        self.esp_proc_us = 0
        self.ultimo_rtt_usb_ms = 0.0
        self.cmd_occ = {"surge": 0.0, "sway": 0.0, "heave": 0.0, "yaw": 0.0}
        self.pwm_us = [1500, 1500, 1500]

        # Janelas móveis para cálculo de Mediana (P50) e Percentil 95 (P95)
        self.janela_rtt: Deque[float] = collections.deque(maxlen=120)
        self.janela_idade_cmd: Deque[float] = collections.deque(maxlen=120)
        self.janela_idade_img: Deque[float] = collections.deque(maxlen=120)
        self.eventos_log: Deque[Dict[str, Any]] = collections.deque(maxlen=35)

        self.esp32_bridge = ESP32SerialBridge(on_telemetry_cb=self._ao_receber_esp32)
        if habilitar_serial:
            self.esp32_bridge.iniciar()
            self._hb_thread = threading.Thread(target=self._loop_heartbeat_esp32, daemon=True)
            self._hb_thread.start()

        self._registrar_evento(
            "INIT",
            f"Gateway Etapa 2 ativo ({'pyserial OK' if HAS_PYSERIAL else 'sem pyserial'}; aguardando ESP32 ou usando emulador HIL)",
        )

    def _ao_receber_esp32(
        self, dados: Dict[str, Any], connected: bool = False, disconnected: bool = False
    ) -> None:
        with self.lock:
            if connected:
                self._registrar_evento("ESP32_USB", f"Placa ESP32 conectada em {dados.get('porta')}!")
                return
            if disconnected:
                self._registrar_evento("ESP32_OFF", "Cabo USB do ESP32 desconectado (voltando ao emulador HIL).")
                return
            if "depth_m" in dados:
                self._sincronizar_dados_esp32(dados)

    def _sincronizar_dados_esp32(self, dados: Dict[str, Any]) -> None:
        """Atualiza o espelho local com os valores reais cuspidos pelo ESP32."""
        self.depth_m = float(dados.get("depth_m", self.depth_m))
        self.sp_depth_m = float(dados.get("sp_depth_m", self.sp_depth_m))
        self.heading_deg = float(dados.get("heading_deg", self.heading_deg))
        self.pitch_deg = float(dados.get("pitch_deg", self.pitch_deg))
        self.temp_agua_c = float(dados.get("temp_agua_c", self.temp_agua_c))
        self.bateria_v = float(dados.get("bateria_v", self.bateria_v))
        self.corrente_a = float(dados.get("corrente_a", self.corrente_a))
        self.pwm_us = list(dados.get("pwm", self.pwm_us))
        self.ultimo_botao = str(dados.get("botao", self.ultimo_botao))
        self.output_acao_esp32 = str(dados.get("output_acao", self.output_acao_esp32))
        self.esp_proc_us = int(dados.get("esp_proc_us", self.esp_proc_us))
        self.pacotes_descartados_seq = int(dados.get("seq_drop", self.pacotes_descartados_seq))
        self.estado_protecao = int(dados.get("estado", self.estado_protecao))
        self.autoridade_ativa = str(dados.get("estado_nome", self.autoridade_ativa))
        self.autoridade_remota_revogada = bool(dados.get("auth_revoked", self.autoridade_remota_revogada))
        seq_esp = dados.get("seq_echo")
        if isinstance(seq_esp, int) and dados.get("tipo") in ("TELEMETRIA", "HB_ACK", "CMD_ACK") and seq_esp > self.seq_atual:
            self.seq_atual = seq_esp
            self.maior_seq_aceito = seq_esp

    def _loop_heartbeat_esp32(self) -> None:
        """Mantém heartbeat a 10 Hz para o ESP32 quando os links de comando estão íntegros."""
        while True:
            time.sleep(0.10)
            if not self.esp32_bridge.conectado:
                continue
            with self.lock:
                if self.falha_ativa in ("FAULT_CMD_ONLY", "FAULT_DUAL_WAN", "FAULT_UMBILICAL_CUT"):
                    continue
                self.seq_atual += 1
                seq_hb = self.seq_atual
                self.maior_seq_aceito = seq_hb
                self.ultimo_cmd_valido_ms = time.monotonic() * 1000.0
                rtt_ref = int(self.janela_rtt[-1]) if self.janela_rtt else 60
                vid_ref = 1850 if self.falha_ativa == "FAULT_VIDEO_FREEZE" else 70
            self.esp32_bridge.enviar_linha(f"HB:SEQ={seq_hb},RTT={rtt_ref},VID={vid_ref}")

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

    @staticmethod
    def _descrever_acao_emulador(surge: float, yaw: float, heave: float) -> str:
        if abs(surge) < 1.0 and abs(yaw) < 1.0 and abs(heave) < 1.0:
            return "PAIRANDO (NEUTRO 1500us)"
        if surge > 5.0:
            return f"AVANCANDO PARA FRENTE (+{surge:.0f}%)"
        if surge < -5.0:
            return f"RECUANDO PARA TRAS ({surge:.0f}%)"
        if yaw > 5.0:
            return f"GIRANDO PARA DIREITA (+{yaw:.0f}%)"
        if yaw < -5.0:
            return f"GIRANDO PARA ESQUERDA ({yaw:.0f}%)"
        if heave < -5.0:
            return f"SUBINDO A SUPERFICIE ({heave:.0f}%)"
        if heave > 5.0:
            return f"MERGULHANDO (+{heave:.0f}%)"
        return "MANOBRA COMBINADA ATIVA"

    def _atualizar_atuadores_e_sensores_virtuais(self, dt_s: float, agora: float) -> None:
        """Atualiza PWM e sensores virtuais do emulador interno de forma consistente."""
        if self.estado_protecao == 0 and self.falha_ativa != "FAULT_VIDEO_FREEZE":
            s_out = self.cmd_occ["surge"]
            h_out = self.cmd_occ["heave"]
            y_out = self.cmd_occ["yaw"]
            self.output_acao_esp32 = self._descrever_acao_emulador(s_out, y_out, h_out)
        elif self.estado_protecao == 2:
            if not self.recuo_concluido and (agora - self.inicio_recuo_ms <= 4500.0):
                s_out = -35.0
                self.output_acao_esp32 = "FAILSAFE ROTA 8: RECUO SEGURO (-35%)"
            else:
                self.recuo_concluido = True
                s_out = 0.0
                self.output_acao_esp32 = "FAILSAFE ROTA 8: HOVER TRAVADO"
            h_out = max(-50.0, min(50.0, (self.sp_depth_m - self.depth_m) * 20.0))
            y_out = 0.0
        else:
            s_out = 0.0
            h_out = max(-50.0, min(50.0, (self.sp_depth_m - self.depth_m) * 20.0))
            y_out = 0.0
            self.output_acao_esp32 = (
                "LINK OK - TRAVADO ATE CONFIRMACAO HUMANA"
                if self.estado_protecao == 4
                else "DEGRADADO / CONTINGENCIA LOCAL"
            )

        flut = 0.0 if self.estado_protecao == 0 else (self.sp_depth_m - self.depth_m) * 0.45
        self.depth_m = round(
            max(0.0, self.depth_m + (h_out * 0.025 + flut + 0.015 * math.sin(agora / 1300.0)) * dt_s),
            2,
        )
        if self.estado_protecao == 0:
            self.sp_depth_m = self.depth_m
        self.heading_deg = round(
            (self.heading_deg + (y_out * 0.85 + 0.25 * math.cos(agora / 1700.0)) * dt_s) % 360.0,
            1,
        )
        self.pitch_deg = round(-s_out * 0.08 + 0.3 * math.sin(agora / 1100.0), 1)
        self.temp_agua_c = round(max(4.0, 18.0 - self.depth_m * 0.04), 1)
        carga = (
            abs(max(-100.0, min(100.0, s_out + y_out)))
            + abs(max(-100.0, min(100.0, s_out - y_out)))
            + abs(h_out)
        ) / 3.0
        self.corrente_a = round(1.8 + carga * 0.18, 1)
        self.bateria_v = round(15.3 - self.corrente_a * 0.03, 2)
        self.pwm_us = [
            int(round(1500 + max(-100.0, min(100.0, s_out + y_out)) * 4.0)),
            int(round(1500 + max(-100.0, min(100.0, s_out - y_out)) * 4.0)),
            int(round(1500 + max(-100.0, min(100.0, h_out)) * 4.0)),
        ]

    def aplicar_acao_operador(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        acao = str(payload.get("action", "")).upper()
        agora = time.monotonic() * 1000.0

        if acao == "SET_CONFIG":
            with self.lock:
                self.opcao_hw = str(payload.get("opcao_hw", self.opcao_hw))
                self.rota_selecionada = str(payload.get("rota", self.rota_selecionada))
                self.cenario_video = str(payload.get("cenario_video", self.cenario_video))
                self._registrar_evento(
                    "CONFIG",
                    f"Configuração: Opção {self.opcao_hw} | {ROTAS_BANCADA[self.rota_selecionada]['codigo']}",
                )
            return {"ok": True, "estado_protecao": self.estado_protecao}

        if acao == "SET_FAULT":
            nova_falha = str(payload.get("fault", "NONE")).upper()
            with self.lock:
                self.falha_ativa = nova_falha
                if nova_falha == "NONE":
                    self.ultimo_cmd_valido_ms = agora
                    self.ultimo_quadro_video_ms = agora
                    self.inicio_link_estavel_ms = agora
                    self._registrar_evento("LINK_RESTORED", "Enlaces restaurados; verificando estabilidade (3,0 s)...")
                else:
                    self.inicio_link_estavel_ms = 0.0
                    self._registrar_evento("FAULT_INJECTED", f"Modo de falha ativado: {nova_falha}")
                usb_ativo = self.esp32_bridge.conectado

            if usb_ativo:
                if nova_falha == "NONE":
                    self.esp32_bridge.enviar_linha("LINK_OK")
                else:
                    self.esp32_bridge.enviar_linha(nova_falha)
            return {"ok": True, "falha_ativa": nova_falha}

        if acao == "INJECT_STALE_PACKET":
            with self.lock:
                seq_velho = max(1, self.maior_seq_aceito - 5)
                usb_ativo = self.esp32_bridge.conectado
                if not usb_ativo:
                    self.pacotes_descartados_seq += 1
                    self._registrar_evento(
                        "SEQ_DROP",
                        f"Pacote obsoleto (SEQ={seq_velho}) descartado pelo filtro anti-replay!",
                    )
            if usb_ativo:
                ack, rtt_usb = self.esp32_bridge.enviar_e_aguardar_ack(
                    f"INJECT_OLD_SEQ:{seq_velho}", seq_velho
                )
                with self.lock:
                    self._registrar_evento(
                        "SEQ_DROP_ESP32",
                        f"ESP32 descartou SEQ={seq_velho} ({rtt_usb} ms USB) -> seq_drop={ack.get('seq_drop') if ack else '?'}",
                    )
            return {"ok": True}

        if acao == "CONFIRM_RESUME":
            with self.lock:
                usb_ativo = self.esp32_bridge.conectado
                pode_retomar = self.falha_ativa == "NONE" and (agora - self.ultimo_cmd_valido_ms) < 600.0
                if not usb_ativo:
                    if pode_retomar:
                        self.autoridade_remota_revogada = False
                        self.recuo_concluido = False
                        self.estado_protecao = 0
                        self.autoridade_ativa = "OCC_MACAE"
                        self.cmd_occ = {"surge": 0.0, "sway": 0.0, "heave": 0.0, "yaw": 0.0}
                        self.output_acao_esp32 = "RETOMADA CONFIRMADA (NEUTRO)"
                        self._registrar_evento("CONFIRM_RESUME", "Autoridade devolvida ao OCC Macaé!")
                    else:
                        self._registrar_evento("RESUME_DENIED", "Retomada negada: falha ainda ativa!")
                    return {"ok": pode_retomar, "estado_protecao": self.estado_protecao}

            ack, _ = self.esp32_bridge.enviar_e_aguardar_ack("CONFIRM_RESUME", -1, timeout_s=0.25)
            self.esp32_bridge.enviar_linha("LINK_OK")
            with self.lock:
                self.autoridade_remota_revogada = False
                self.recuo_concluido = False
                self.estado_protecao = 0
                self.autoridade_ativa = "OCC_MACAE"
                self._registrar_evento("CONFIRM_RESUME", "CONFIRM_RESUME enviado ao ESP32 físico!")
                if ack:
                    self._sincronizar_dados_esp32(ack)
            return {"ok": True, "estado_protecao": self.estado_protecao}

        if acao == "SEND_CMD":
            pc_req_id = payload.get("pc_req_id")
            botao = str(payload.get("botao", "CMD")).upper()
            surge = float(payload.get("surge", 0.0))
            sway = float(payload.get("sway", 0.0))
            heave = float(payload.get("heave", 0.0))
            yaw = float(payload.get("yaw", 0.0))

            with self.lock:
                self.seq_atual += 1
                seq_envio = self.seq_atual
                self.maior_seq_aceito = seq_envio
                falha = self.falha_ativa
                usb_ativo = self.esp32_bridge.conectado
                rtt_ref = int(self.janela_rtt[-1]) if self.janela_rtt else 60
                vid_ref = 1850 if falha == "FAULT_VIDEO_FREEZE" else 70

                # Se a falha bloqueia o canal de comando, NÃO chega ao ESP32
                if falha in ("FAULT_CMD_ONLY", "FAULT_DUAL_WAN", "FAULT_UMBILICAL_CUT"):
                    self._registrar_evento(
                        "CMD_BLOQUEADO_WAN",
                        f"Botão '{botao}' bloqueado na rota ({falha}) antes de chegar ao ESP32!",
                    )
                    return {
                        "ok": False,
                        "pc_req_id": pc_req_id,
                        "seq": seq_envio,
                        "origem_resposta": "CANAL_BLOQUEADO",
                        "esp32_conectado": usb_ativo,
                        "rtt_usb_esp32_ms": 0.0,
                        "esp_proc_us": 0,
                        "botao": botao,
                        "output_acao": f"FALHA ATIVA ({falha}) - COMANDO NAO ENTREGUE",
                        "estado_protecao": self.estado_protecao,
                        "pwm_us": self.pwm_us,
                    }

                self.ultimo_cmd_valido_ms = agora
                self.ultimo_botao = botao

            # Caminho REAL: Raspberry Pi envia via Serial USB ao ESP32 e aguarda o output!
            if usb_ativo:
                linha_cmd = (
                    f"CMD:SEQ={seq_envio},BTN={botao},"
                    f"S={surge:.1f},W={sway:.1f},H={heave:.1f},Y={yaw:.1f},"
                    f"RTT={rtt_ref},VID={vid_ref}"
                )
                ack, rtt_usb_ms = self.esp32_bridge.enviar_e_aguardar_ack(linha_cmd, seq_envio, timeout_s=0.35)
                if ack is not None:
                    with self.lock:
                        self._sincronizar_dados_esp32(ack)
                        self.ultimo_rtt_usb_ms = rtt_usb_ms
                        self._registrar_evento(
                            "ESP32_ACK",
                            f"PC['{botao}'] -> ESP32 ({rtt_usb_ms} ms USB | {ack.get('esp_proc_us', 0)} us) => {ack.get('output_acao')}",
                        )
                        resp = {
                            "ok": True,
                            "pc_req_id": pc_req_id,
                            "seq": seq_envio,
                            "origem_resposta": "ESP32_FISICO_USB",
                            "esp32_conectado": True,
                            "esp32_porta": self.esp32_bridge.porta,
                            "rtt_usb_esp32_ms": rtt_usb_ms,
                            "esp_proc_us": ack.get("esp_proc_us", 0),
                            "botao": ack.get("botao", botao),
                            "output_acao": ack.get("output_acao", ""),
                            "estado_protecao": ack.get("estado", self.estado_protecao),
                            "pwm_us": ack.get("pwm", self.pwm_us),
                            "depth_m": ack.get("depth_m", self.depth_m),
                            "heading_deg": ack.get("heading_deg", self.heading_deg),
                            "temp_agua_c": ack.get("temp_agua_c", self.temp_agua_c),
                            "bateria_v": ack.get("bateria_v", self.bateria_v),
                            "corrente_a": ack.get("corrente_a", self.corrente_a),
                        }
                    return resp

            # Caminho EMULADOR INTERNO (quando o ESP32 não está plugado na USB)
            with self.lock:
                if not self.autoridade_remota_revogada and self.falha_ativa != "FAULT_VIDEO_FREEZE":
                    self.cmd_occ = {"surge": surge, "sway": sway, "heave": heave, "yaw": yaw}
                else:
                    self._registrar_evento("CMD_BLOCKED", f"Botão '{botao}' bloqueado: ROV em proteção local.")
                self._atualizar_atuadores_e_sensores_virtuais(0.020, agora)
                self.esp_proc_us = 185
                self.ultimo_rtt_usb_ms = 0.0
                return {
                    "ok": True,
                    "pc_req_id": pc_req_id,
                    "seq": seq_envio,
                    "origem_resposta": "EMULADOR_HIL_INTERNO",
                    "esp32_conectado": False,
                    "esp32_porta": None,
                    "rtt_usb_esp32_ms": 0.0,
                    "esp_proc_us": self.esp_proc_us,
                    "botao": botao,
                    "output_acao": self.output_acao_esp32,
                    "estado_protecao": self.estado_protecao,
                    "pwm_us": self.pwm_us,
                    "depth_m": self.depth_m,
                    "heading_deg": self.heading_deg,
                    "temp_agua_c": self.temp_agua_c,
                    "bateria_v": self.bateria_v,
                    "corrente_a": self.corrente_a,
                }

        return {"ok": False, "erro": f"Ação desconhecida: {acao}"}

    def passo_simulacao_50hz(self, dt_s: float = 0.020) -> Dict[str, Any]:
        with self.lock:
            agora = time.monotonic() * 1000.0
            rota = ROTAS_BANCADA.get(self.rota_selecionada, ROTAS_BANCADA["4"])
            eh_op2 = self.opcao_hw == "2"

            d_down_base = rota["d_down_op2_ms"] if eh_op2 else rota["d_down_op1_ms"]
            d_up_base = rota["d_up_op2_ms"] if eh_op2 else rota["d_up_op1_ms"]
            jitter_base = rota["jitter_op2_ms"] if eh_op2 else rota["jitter_op1_ms"]
            d_codec = 15.0 if self.opcao_hw in ("2", "2B") else 17.0
            d_umb = 1.52 if self.opcao_hw in ("2", "2B") else 1.55
            d_local_r8 = 3.24 if self.opcao_hw in ("2", "2B") else 3.55

            ruido_down = max(-jitter_base * 0.6, min(jitter_base * 0.8, self.rng.gauss(0.0, jitter_base * 0.32)))
            ruido_up = max(-jitter_base * 0.6, min(jitter_base * 0.8, self.rng.gauss(0.0, jitter_base * 0.32)))

            if self.falha_ativa == "NONE":
                if not self.esp32_bridge.conectado and agora - self.ultimo_cmd_valido_ms >= 80.0:
                    self.ultimo_cmd_valido_ms = agora
                    self.seq_atual += 1
                    self.maior_seq_aceito = self.seq_atual
                self.ultimo_quadro_video_ms = agora
                if self.inicio_link_estavel_ms == 0.0:
                    self.inicio_link_estavel_ms = agora
            elif self.falha_ativa == "FAULT_CMD_ONLY":
                self.ultimo_quadro_video_ms = agora
                self.inicio_link_estavel_ms = 0.0
            elif self.falha_ativa == "FAULT_VIDEO_FREEZE":
                if not self.esp32_bridge.conectado and agora - self.ultimo_cmd_valido_ms >= 80.0:
                    self.ultimo_cmd_valido_ms = agora
                self.inicio_link_estavel_ms = 0.0
            elif self.falha_ativa in ("FAULT_DUAL_WAN", "FAULT_UMBILICAL_CUT"):
                self.inicio_link_estavel_ms = 0.0

            tempo_sem_cmd_ms = max(0.0, agora - self.ultimo_cmd_valido_ms)
            tempo_sem_video_ms = max(0.0, agora - self.ultimo_quadro_video_ms)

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

            # Se o ESP32 NÃO estiver conectado na USB, o gateway roda a FSM + sensores virtuais aqui
            if not self.esp32_bridge.conectado:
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
                            "Temporizador 1,50 s vencido! Comandos invalidados; Rota 8 assumiu.",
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
                                    "Link estável por 3,0 s. Aguardando confirmação explícita do operador!",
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

                self._atualizar_atuadores_e_sensores_virtuais(dt_s, agora)

            cpu_pct, temp_c = self.sys_mon.ler_cpu_e_temperatura()
            lista_rtts = list(self.janela_rtt) or [rtt_wan_ms]

            return {
                "timestamp_ms": round(time.time() * 1000.0, 1),
                "esp32_conectado": self.esp32_bridge.conectado,
                "esp32_porta": self.esp32_bridge.porta,
                "rtt_usb_esp32_ms": self.ultimo_rtt_usb_ms,
                "esp_proc_us": self.esp_proc_us,
                "ultimo_botao": self.ultimo_botao,
                "output_acao_esp32": self.output_acao_esp32,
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
                "pitch_deg": self.pitch_deg,
                "temp_agua_c": self.temp_agua_c,
                "bateria_v": self.bateria_v,
                "corrente_a": self.corrente_a,
                "pwm_us": self.pwm_us,
                "rpi_cpu_pct": cpu_pct,
                "rpi_temp_c": temp_c,
                "eventos": list(self.eventos_log)[:12],
            }


# =============================================================================
# 5. SERVIDOR HTTP/JSON + COCKPIT AO VIVO (PORTA 8080)
# =============================================================================
GATEWAY_GLOBAL: Optional[BancadaEtapa2Gateway] = None


class CockpitHTTPHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        return

    def _enviar_json(self, dados: Dict[str, Any], status: int = 200) -> None:
        corpo = json.dumps(dados, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self) -> None:
        assert GATEWAY_GLOBAL is not None
        if self.path.startswith("/api/state"):
            estado = GATEWAY_GLOBAL.passo_simulacao_50hz(0.050)
            self._enviar_json(estado)
            return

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
        assert GATEWAY_GLOBAL is not None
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
    gw = BancadaEtapa2Gateway(habilitar_serial=False)
    gw.aplicar_acao_operador({"action": "SET_CONFIG", "opcao_hw": "1", "rota": "4", "cenario_video": "elev"})
    ack_cmd = gw.aplicar_acao_operador(
        {"action": "SEND_CMD", "pc_req_id": 1, "botao": "CIMA", "surge": 45.0, "sway": 0.0, "heave": 0.0, "yaw": 0.0}
    )
    st0 = gw.passo_simulacao_50hz()
    print(
        f"[1] Botão CIMA -> Output='{ack_cmd['output_acao']}' | "
        f"Corrente={st0['corrente_a']} A | Temp_Agua={st0['temp_agua_c']} C | Bat={st0['bateria_v']} V"
    )

    gw.aplicar_acao_operador({"action": "SET_FAULT", "fault": "FAULT_DUAL_WAN"})
    time.sleep(1.60)
    st_fault = gw.passo_simulacao_50hz()
    print(
        f"[2] Após 1,60 s de Blackout Dual-WAN -> Estado={st_fault['estado_protecao']} "
        f"({st_fault['autoridade_ativa']}) | Output='{st_fault['output_acao_esp32']}'"
    )

    gw.aplicar_acao_operador({"action": "SET_FAULT", "fault": "NONE"})
    gw.inicio_link_estavel_ms = time.monotonic() * 1000.0 - 3100.0
    st_wait = gw.passo_simulacao_50hz()
    print(
        f"[3] Link restaurado por >3,0 s -> Estado={st_wait['estado_protecao']} "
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
    global GATEWAY_GLOBAL
    parser = argparse.ArgumentParser(description="Gateway SD-WAN e Servidor de Bancada da Etapa 2")
    parser.add_argument("--port", type=int, default=8080, help="Porta HTTP do Cockpit Ao Vivo (padrão: 8080)")
    parser.add_argument("--self-test", action="store_true", help="Executa auto-teste rápido de validação e encerra")
    args = parser.parse_args()

    if args.self_test:
        executar_self_test()
        return

    GATEWAY_GLOBAL = BancadaEtapa2Gateway(habilitar_serial=True)
    servidor = ThreadingHTTPServer(("0.0.0.0", args.port), CockpitHTTPHandler)
    print("=" * 84)
    print("HACKIES 2026 · DESAFIO 1 (D01) — SERVIDOR DE BANCADA ETAPA 2 ATIVO")
    print(f"Acesse o Cockpit Ao Vivo em: http://localhost:{args.port}")
    print(
        f"ESP32 USB: {GATEWAY_GLOBAL.esp32_bridge.porta or 'Aguardando plugar cabo USB (/dev/ttyUSB* ou /dev/ttyACM*)'}"
    )
    print("=" * 84)
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        print("\n[ENCERRADO] Servidor de bancada finalizado.")


if __name__ == "__main__":
    main()
