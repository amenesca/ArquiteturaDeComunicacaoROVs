#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
===============================================================================
HACKIES 2026 · DESAFIO 1 (D01) — PONTE USB LOCAL PARA TESTE DIRETO NO DESKTOP
Arquivo: teste_desktop_esp32/ponte_usb_desktop.py
===============================================================================
Conecta o navegador deste Desktop Ubuntu diretamente ao ESP32 plugado via USB
(em `/dev/ttyUSB*` ou `/dev/ttyACM*`), sem precisar de notebook externo ou
Raspberry Pi intermediário:
  Navegador (interface_teste_esp32.html) <-> Ponte Python USB <-> ESP32

Inclui fallback interno caso você abra o painel antes de plugar o ESP32.
===============================================================================
"""

from __future__ import annotations

import argparse
import collections
import json
import math
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Deque, Dict, Optional, Tuple

try:
    import serial  # type: ignore
    import serial.tools.list_ports  # type: ignore
    HAS_PYSERIAL = True
except ImportError:
    HAS_PYSERIAL = False


class ESP32DesktopBridge:
    """Gerencia leitura e escrita em tempo real na porta USB do ESP32."""

    def __init__(self, on_msg_cb: Any = None, baudrate: int = 115200) -> None:
        self.baudrate = baudrate
        self.on_msg_cb = on_msg_cb
        self._write_lock = threading.Lock()
        self._ack_cond = threading.Condition()
        self._acks: Dict[int, Tuple[Dict[str, Any], float]] = {}

        self.conectado = False
        self.porta: Optional[str] = None
        self.raw_logs: Deque[str] = collections.deque(maxlen=20)
        self._ultimo_init_s = 0.0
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

    def _fechar(self) -> None:
        if self._ser is not None:
            try:
                self._ser.close()
            except Exception:
                pass
            self._ser = None
        if self.conectado:
            self.conectado = False
            self.porta = None
            if self.on_msg_cb:
                self.on_msg_cb({"event": "USB_OFF"}, disconnected=True)

    def _loop_serial(self) -> None:
        while self._running:
            if self._ser is None:
                porta = self.detectar_porta()
                if porta is None:
                    time.sleep(1.2)
                    continue
                try:
                    ser = serial.Serial(porta, self.baudrate, timeout=0.04)
                    time.sleep(1.2)  # Aguarda eventual reset da placa ao abrir a USB
                    # Drena completamente qualquer lixo acumulado no FIFO do conversor USB
                    t_drain = time.monotonic() + 0.50
                    while time.monotonic() < t_drain:
                        chunk = ser.read(4096)
                        if not chunk:
                            break
                    ser.reset_input_buffer()
                    self._ser = ser
                    self.porta = porta
                    self.conectado = True
                    # Inicia sessão limpa no Estado 0 (destrava eventual Failsafe anterior)
                    self._ultimo_init_s = time.monotonic()
                    self.enviar_linha("SESSION_INIT")
                    if self.on_msg_cb:
                        self.on_msg_cb({"event": "USB_ON", "porta": porta}, connected=True)
                except Exception:
                    self._fechar()
                    time.sleep(2.0)
                    continue

            try:
                raw = self._ser.readline()
                if not raw:
                    continue
                linha = raw.decode("utf-8", errors="ignore").strip()
                if not linha.startswith("{"):
                    continue
                self.raw_logs.appendleft(f"[{time.strftime('%H:%M:%S')}] {linha}")
                dados = json.loads(linha)
                t_chegada = time.perf_counter()

                if dados.get("hb_mode") == "AUTO_INTERNO" and (time.monotonic() - self._ultimo_init_s > 1.0):
                    self._ultimo_init_s = time.monotonic()
                    self.enviar_linha("SESSION_INIT")

                tipo = dados.get("tipo", "")
                seq_echo = dados.get("seq_echo")
                if tipo in ("RETOMADA_OK", "RETOMADA_NEGADA"):
                    with self._ack_cond:
                        self._acks[-1] = (dados, t_chegada)
                        self._ack_cond.notify_all()
                elif isinstance(seq_echo, int) and tipo in ("CMD_ACK", "SEQ_DROP"):
                    with self._ack_cond:
                        self._acks[seq_echo] = (dados, t_chegada)
                        if len(self._acks) > 64:
                            antigo = min(k for k in self._acks.keys() if k >= 0)
                            del self._acks[antigo]
                        self._ack_cond.notify_all()

                if self.on_msg_cb:
                    self.on_msg_cb(dados)
            except (OSError, AttributeError, serial.SerialException):
                self._fechar()
                time.sleep(1.0)
            except json.JSONDecodeError:
                continue

    def enviar_linha(self, linha: str) -> bool:
        if not self.conectado or self._ser is None:
            return False
        try:
            with self._write_lock:
                self._ser.write((linha.strip() + "\n").encode("utf-8"))
                self._ser.flush()
            return True
        except Exception:
            self._fechar()
            return False

    def enviar_e_aguardar(
        self, linha: str, seq_esperado: int, timeout_s: float = 0.35
    ) -> Tuple[Optional[Dict[str, Any]], float]:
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
                rest = limite - time.perf_counter()
                if rest <= 0:
                    return None, round((time.perf_counter() - t0) * 1000.0, 2)
                self._ack_cond.wait(timeout=rest)
            dados, t_fim = self._acks.pop(seq_esperado)
        return dados, round((t_fim - t0) * 1000.0, 2)


class DesktopControleEstado:
    def __init__(self, habilitar_serial: bool = True) -> None:
        self.lock = threading.Lock()
        agora = time.monotonic() * 1000.0
        self.falha_ativa = "NONE"
        self.ultimo_cmd_ms = agora
        self.inicio_estavel_ms = agora
        self.inicio_recuo_ms = 0.0
        self.seq_atual = 1
        self.maior_seq = 0
        self.seq_drop = 0

        self.estado = 0
        self.estado_nome = "OCC_MACAE_NOMINAL"
        self.auth_revoked = False
        self.recuo_concluido = False

        self.depth_m = 18.50
        self.sp_depth_m = 18.50
        self.heading_deg = 142.0
        self.pitch_deg = 0.0
        self.temp_agua_c = 16.4
        self.bateria_v = 15.20
        self.corrente_a = 1.8
        self.pwm_us = [1500, 1500, 1500]
        self.leds: Dict[str, int] = {"W": 0, "A": 0, "S": 0, "D": 0, "Q": 0, "E": 0, "verde": 1, "vermelho": 0}
        self.botao = "PARAR"
        self.output_acao = "PAIRANDO (NEUTRO 1500us)"
        self.esp_proc_us = 0
        self.rtt_usb_ms = 0.0
        self.cmd_occ = {"surge": 0.0, "sway": 0.0, "heave": 0.0, "yaw": 0.0}
        self.eventos: Deque[Dict[str, str]] = collections.deque(maxlen=25)

        self.bridge = ESP32DesktopBridge(on_msg_cb=self._on_usb_msg)
        if habilitar_serial:
            self.bridge.iniciar()
            threading.Thread(target=self._loop_hb, daemon=True).start()

        self._log("INIT", "Ponte Desktop pronta. Plugue o ESP32 na USB para comunicação real.")

    def _log(self, tipo: str, msg: str) -> None:
        self.eventos.appendleft({"hora": time.strftime("%H:%M:%S"), "tipo": tipo, "msg": msg})

    def _on_usb_msg(self, dados: Dict[str, Any], connected: bool = False, disconnected: bool = False) -> None:
        with self.lock:
            if connected:
                self.seq_atual = 1
                self.maior_seq = 0
                self.falha_ativa = "NONE"
                self.auth_revoked = False
                self.estado = 0
                self.estado_nome = "OCC_MACAE_NOMINAL"
                self._log("ESP32_OK", f"ESP32 detectado e conectado em {dados.get('porta')} (Estado 0 pronto)!")
            elif disconnected:
                self._log("ESP32_OFF", "ESP32 desconectado da USB.")
            elif "depth_m" in dados:
                self._sync_esp32(dados)

    def _sync_esp32(self, d: Dict[str, Any]) -> None:
        self.depth_m = float(d.get("depth_m", self.depth_m))
        self.sp_depth_m = float(d.get("sp_depth_m", self.sp_depth_m))
        self.heading_deg = float(d.get("heading_deg", self.heading_deg))
        self.pitch_deg = float(d.get("pitch_deg", self.pitch_deg))
        self.temp_agua_c = float(d.get("temp_agua_c", self.temp_agua_c))
        self.bateria_v = float(d.get("bateria_v", self.bateria_v))
        self.corrente_a = float(d.get("corrente_a", self.corrente_a))
        self.pwm_us = list(d.get("pwm", self.pwm_us))
        if isinstance(d.get("leds"), dict):
            self.leds = {str(k): int(v) for k, v in d["leds"].items()}
        self.botao = str(d.get("botao", self.botao))
        self.output_acao = str(d.get("output_acao", self.output_acao))
        self.esp_proc_us = int(d.get("esp_proc_us", self.esp_proc_us))
        self.seq_drop = int(d.get("seq_drop", self.seq_drop))
        self.estado = int(d.get("estado", self.estado))
        self.estado_nome = str(d.get("estado_nome", self.estado_nome))
        self.auth_revoked = bool(d.get("auth_revoked", self.auth_revoked))
        seq_esp = d.get("seq_echo")
        if isinstance(seq_esp, int) and d.get("tipo") in ("TELEMETRIA", "HB_ACK", "CMD_ACK") and seq_esp > self.seq_atual:
            self.seq_atual = seq_esp
            self.maior_seq = seq_esp

    def _loop_hb(self) -> None:
        while True:
            time.sleep(0.10)
            if not self.bridge.conectado:
                continue
            with self.lock:
                if self.falha_ativa in ("FAULT_CMD_ONLY", "FAULT_UMBILICAL_CUT"):
                    continue
                self.seq_atual += 1
                seq_hb = self.seq_atual
                self.maior_seq = seq_hb
                self.ultimo_cmd_ms = time.monotonic() * 1000.0
                vid = 1850 if self.falha_ativa == "FAULT_VIDEO_FREEZE" else 40
            self.bridge.enviar_linha(f"HB:SEQ={seq_hb},RTT=5,VID={vid}")

    def _atualizar_emulador_sem_placa(self, dt_s: float, agora: float) -> None:
        if self.estado == 0 and self.falha_ativa != "FAULT_VIDEO_FREEZE":
            s, h, y = self.cmd_occ["surge"], self.cmd_occ["heave"], self.cmd_occ["yaw"]
            if abs(s) < 1 and abs(h) < 1 and abs(y) < 1:
                self.output_acao = "PAIRANDO (NEUTRO 1500us)"
            elif s > 5:
                self.output_acao = f"AVANCANDO PARA FRENTE (+{s:.0f}%)"
            elif s < -5:
                self.output_acao = f"RECUANDO PARA TRAS ({s:.0f}%)"
            elif y > 5:
                self.output_acao = f"GIRANDO PARA DIREITA (+{y:.0f}%)"
            elif y < -5:
                self.output_acao = f"GIRANDO PARA ESQUERDA ({y:.0f}%)"
            elif h < -5:
                self.output_acao = f"SUBINDO A SUPERFICIE ({h:.0f}%)"
            else:
                self.output_acao = f"MERGULHANDO (+{h:.0f}%)"
        elif self.estado == 2:
            s = -35.0 if (not self.recuo_concluido and agora - self.inicio_recuo_ms <= 4500.0) else 0.0
            if s == 0.0:
                self.recuo_concluido = True
            y = 0.0
            h = max(-50.0, min(50.0, (self.sp_depth_m - self.depth_m) * 20.0))
            self.output_acao = "FAILSAFE ROTA 8: RECUO SEGURO (-35%)" if s < 0 else "FAILSAFE ROTA 8: HOVER TRAVADO"
        else:
            s = y = 0.0
            h = max(-50.0, min(50.0, (self.sp_depth_m - self.depth_m) * 20.0))
            self.output_acao = "LINK OK - TRAVADO ATE CONFIRMACAO HUMANA" if self.estado == 4 else "DEGRADADO / CONTINGENCIA"

        self.depth_m = round(max(0.0, self.depth_m + h * 0.025 * dt_s), 2)
        self.heading_deg = round((self.heading_deg + y * 0.85 * dt_s) % 360.0, 1)
        self.pitch_deg = round(-s * 0.08, 1)
        self.temp_agua_c = round(max(4.0, 18.0 - self.depth_m * 0.04), 1)
        carga = (abs(s + y) + abs(s - y) + abs(h)) / 3.0
        self.corrente_a = round(1.8 + carga * 0.18, 1)
        self.bateria_v = round(15.3 - self.corrente_a * 0.03, 2)
        self.pwm_us = [
            int(round(1500 + max(-100.0, min(100.0, s + y)) * 4.0)),
            int(round(1500 + max(-100.0, min(100.0, s - y)) * 4.0)),
            int(round(1500 + max(-100.0, min(100.0, h)) * 4.0)),
        ]
        pulso_lento = int((agora // 300) % 2 == 0)
        pulso_rapido = int((agora // 120) % 2 == 0)
        pulso_aguarda = int((agora // 400) % 2 == 0)
        if self.estado == 0 and self.falha_ativa != "FAULT_VIDEO_FREEZE":
            self.leds = {
                "W": int(s > 1.0), "A": int(y < -1.0), "S": int(s < -1.0),
                "D": int(y > 1.0), "Q": int(h < -1.0), "E": int(h > 1.0),
                "verde": 1, "vermelho": 0,
            }
        elif self.estado == 1 or (self.estado == 0 and self.falha_ativa == "FAULT_VIDEO_FREEZE"):
            self.leds = {"W": 0, "A": 0, "S": 0, "D": 0, "Q": 0, "E": 0, "verde": pulso_lento, "vermelho": pulso_lento}
        elif self.estado == 2:
            self.leds = {"W": 0, "A": 0, "S": int(not self.recuo_concluido), "D": 0, "Q": 0, "E": 0, "verde": 0, "vermelho": pulso_rapido}
        elif self.estado == 3:
            self.leds = {"W": 0, "A": 0, "S": 0, "D": 0, "Q": 0, "E": 0, "verde": 0, "vermelho": 1}
        else:
            self.leds = {"W": 0, "A": 0, "S": 0, "D": 0, "Q": 0, "E": 0, "verde": pulso_aguarda, "vermelho": 1}

    def aplicar_acao(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        acao = str(payload.get("action", "")).upper()
        agora = time.monotonic() * 1000.0

        if acao == "SET_FAULT":
            nova = str(payload.get("fault", "NONE")).upper()
            with self.lock:
                self.falha_ativa = nova
                if nova == "NONE":
                    self.ultimo_cmd_ms = agora
                    self.inicio_estavel_ms = agora
                    self._log("LINK_OK", "Sinal restaurado.")
                else:
                    self.inicio_estavel_ms = 0.0
                    self._log("FALHA", f"Falha injetada: {nova}")
                usb = self.bridge.conectado
            if usb:
                self.bridge.enviar_linha("LINK_OK" if nova == "NONE" else nova)
            return {"ok": True}

        if acao == "CONFIRM_RESUME":
            with self.lock:
                usb = self.bridge.conectado
                if not usb:
                    if self.falha_ativa == "NONE":
                        self.auth_revoked = False
                        self.estado = 0
                        self.estado_nome = "OCC_MACAE_NOMINAL"
                        self.cmd_occ = {"surge": 0.0, "sway": 0.0, "heave": 0.0, "yaw": 0.0}
                        self._log("RETOMADA", "Autoridade devolvida (Emulador).")
                    return {"ok": True}
            ack, _ = self.bridge.enviar_e_aguardar("CONFIRM_RESUME", -1, timeout_s=0.25)
            with self.lock:
                self.auth_revoked = False
                self.estado = 0
                self.estado_nome = "OCC_MACAE_NOMINAL"
                if ack:
                    self._sync_esp32(ack)
                self._log("RETOMADA", "CONFIRM_RESUME enviado ao ESP32 físico!")
            return {"ok": True}

        if acao == "INJECT_OLD_SEQ":
            with self.lock:
                seq_velho = max(1, self.maior_seq - 5)
                usb = self.bridge.conectado
                if not usb:
                    self.seq_drop += 1
                    self._log("SEQ_DROP", f"Emulador descartou SEQ antigo={seq_velho}")
                    return {"ok": True}
            ack, rtt = self.bridge.enviar_e_aguardar(f"INJECT_OLD_SEQ:{seq_velho}", seq_velho)
            with self.lock:
                if ack:
                    self._sync_esp32(ack)
                self._log("SEQ_DROP", f"ESP32 físico descartou SEQ={seq_velho} ({rtt} ms USB)")
            return {"ok": True}

        if acao == "SEND_CMD":
            botao = str(payload.get("botao", "CMD")).upper()
            surge = float(payload.get("surge", 0.0))
            sway = float(payload.get("sway", 0.0))
            heave = float(payload.get("heave", 0.0))
            yaw = float(payload.get("yaw", 0.0))

            with self.lock:
                self.seq_atual += 1
                seq = self.seq_atual
                self.maior_seq = seq
                falha = self.falha_ativa
                usb = self.bridge.conectado
                if falha in ("FAULT_CMD_ONLY", "FAULT_UMBILICAL_CUT"):
                    return {
                        "ok": False,
                        "seq": seq,
                        "origem": "BLOQUEADO",
                        "rtt_usb_ms": 0.0,
                        "esp_proc_us": 0,
                        "botao": botao,
                        "output_acao": f"BLOQUEADO ({falha})",
                        "pwm_us": self.pwm_us,
                    }
                self.ultimo_cmd_ms = agora
                self.botao = botao
                vid = 1850 if falha == "FAULT_VIDEO_FREEZE" else 40

            if usb:
                linha = f"CMD:SEQ={seq},BTN={botao},S={surge:.1f},W={sway:.1f},H={heave:.1f},Y={yaw:.1f},RTT=5,VID={vid}"
                ack, rtt_usb = self.bridge.enviar_e_aguardar(linha, seq, timeout_s=0.35)
                if ack is not None:
                    with self.lock:
                        self._sync_esp32(ack)
                        self.rtt_usb_ms = rtt_usb
                        self._log("ESP32_ACK", f"Botão {botao} -> {rtt_usb} ms USB -> {ack.get('output_acao')}")
                        return {
                            "ok": True,
                            "seq": seq,
                            "origem": "ESP32_USB_REAL",
                            "rtt_usb_ms": rtt_usb,
                            "esp_proc_us": ack.get("esp_proc_us", 0),
                            "botao": ack.get("botao", botao),
                            "estado": ack.get("estado", self.estado),
                            "auth_revoked": ack.get("auth_revoked", self.auth_revoked),
                            "output_acao": ack.get("output_acao", ""),
                            "pwm_us": ack.get("pwm", self.pwm_us),
                            "leds": ack.get("leds", self.leds),
                            "corrente_a": ack.get("corrente_a", self.corrente_a),
                        }

            with self.lock:
                if not self.auth_revoked and self.falha_ativa != "FAULT_VIDEO_FREEZE":
                    self.cmd_occ = {"surge": surge, "sway": sway, "heave": heave, "yaw": yaw}
                self._atualizar_emulador_sem_placa(0.020, agora)
                self._log("EMULADOR", f"Sem ESP32 na USB -> Botão {botao}: {self.output_acao}")
                return {
                    "ok": True,
                    "seq": seq,
                    "origem": "EMULADOR_SEM_ESP32",
                    "rtt_usb_ms": 0.0,
                    "esp_proc_us": 0,
                    "botao": botao,
                    "output_acao": self.output_acao,
                    "pwm_us": self.pwm_us,
                    "leds": self.leds,
                    "corrente_a": self.corrente_a,
                }

        return {"ok": False}

    def obter_estado(self) -> Dict[str, Any]:
        with self.lock:
            agora = time.monotonic() * 1000.0
            if not self.bridge.conectado:
                if self.falha_ativa == "NONE":
                    self.ultimo_cmd_ms = agora
                    if self.inicio_estavel_ms == 0:
                        self.inicio_estavel_ms = agora
                sem = max(0.0, agora - self.ultimo_cmd_ms)
                if self.falha_ativa == "FAULT_UMBILICAL_CUT" or sem >= 15000.0:
                    self.auth_revoked = True
                    self.estado = 3
                    self.estado_nome = "ESP32_AUTONOMO_LOCAL"
                elif sem >= 1500.0:
                    if not self.auth_revoked:
                        self.auth_revoked = True
                        self.inicio_recuo_ms = agora
                        self.recuo_concluido = False
                    self.estado = 2
                    self.estado_nome = "FAILSAFE_ROTA8_RECUO"
                elif self.falha_ativa == "FAULT_VIDEO_FREEZE" or sem >= 500.0:
                    self.estado = 1
                    self.estado_nome = "DEGRADACAO_HOVER"
                else:
                    if self.auth_revoked and self.inicio_estavel_ms > 0 and (agora - self.inicio_estavel_ms >= 3000.0):
                        self.estado = 4
                        self.estado_nome = "AGUARDANDO_CONFIRMACAO"
                    elif not self.auth_revoked:
                        self.estado = 0
                        self.estado_nome = "OCC_MACAE_NOMINAL"
                self._atualizar_emulador_sem_placa(0.050, agora)

            return {
                "esp32_conectado": self.bridge.conectado,
                "esp32_porta": self.bridge.porta,
                "rtt_usb_ms": self.rtt_usb_ms,
                "esp_proc_us": self.esp_proc_us,
                "botao": self.botao,
                "output_acao": self.output_acao,
                "estado": self.estado,
                "estado_nome": self.estado_nome,
                "auth_revoked": self.auth_revoked,
                "falha_ativa": self.falha_ativa,
                "seq_atual": self.maior_seq,
                "seq_drop": self.seq_drop,
                "depth_m": self.depth_m,
                "sp_depth_m": self.sp_depth_m,
                "heading_deg": self.heading_deg,
                "pitch_deg": self.pitch_deg,
                "temp_agua_c": self.temp_agua_c,
                "bateria_v": self.bateria_v,
                "corrente_a": self.corrente_a,
                "pwm_us": self.pwm_us,
                "leds": self.leds,
                "eventos": list(self.eventos)[:10],
                "raw_json": list(self.bridge.raw_logs)[:10],
            }


STATE_GLOBAL: Optional[DesktopControleEstado] = None


class DesktopHTTPHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        return

    def _json(self, dados: Dict[str, Any], code: int = 200) -> None:
        b = json.dumps(dados, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self) -> None:
        assert STATE_GLOBAL is not None
        if self.path.startswith("/api/state"):
            self._json(STATE_GLOBAL.obter_estado())
            return
        html = Path(__file__).resolve().parent / "interface_teste_esp32.html"
        if html.exists():
            raw = html.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
        else:
            self._json({"erro": "interface_teste_esp32.html não encontrada"}, 404)

    def do_POST(self) -> None:
        assert STATE_GLOBAL is not None
        if self.path.startswith("/api/action"):
            tam = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(tam) if tam > 0 else b"{}"
            resp = STATE_GLOBAL.aplicar_acao(json.loads(raw.decode("utf-8")))
            self._json(resp)
            return
        self._json({"erro": "Rota inválida"}, 404)


def main() -> None:
    global STATE_GLOBAL
    parser = argparse.ArgumentParser(description="Ponte USB/HTTP Desktop <-> ESP32")
    parser.add_argument("--port", type=int, default=8090)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    if args.self_test:
        st = DesktopControleEstado(habilitar_serial=False)
        r = st.aplicar_acao({"action": "SEND_CMD", "botao": "CIMA", "surge": 45, "sway": 0, "heave": 0, "yaw": 0})
        print(f"[SELF-TEST OK] output='{r['output_acao']}' | pwm={r['pwm_us']} | corrente={r['corrente_a']}A")
        return

    STATE_GLOBAL = DesktopControleEstado(habilitar_serial=True)
    srv = ThreadingHTTPServer(("127.0.0.1", args.port), DesktopHTTPHandler)
    print(f"Interface pronta em: http://localhost:{args.port}")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\n[ENCERRADO]")


if __name__ == "__main__":
    main()
