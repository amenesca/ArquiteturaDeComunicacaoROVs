#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
===============================================================================
HACKIES 2026 · DESAFIO 1 (D01) — CÂMERA DO CELULAR (USB TETHERING) + DESKTOP + ESP32
Arquivo: teste_cameracelular_desktop_esp32/servidor_camera_esp32.py
===============================================================================

Integra em um único servidor local no Ubuntu (porta padrão 8095):
  1. Auto-detecção do enlace Tethering USB do celular (`enx*`, `usb*`, `rndis*`),
     descobrindo automaticamente o IP USB do Celular (p/ IP Webcam) e o IP USB
     deste Desktop Ubuntu (p/ Larix Broadcaster SRT / UDP).
  2. Recepção de vídeo ao vivo da câmera do celular em 3 modos:
       • IP Webcam (HTTP MJPEG pull, ex: http://10.192.40.85:8080/video)
       • Larix Broadcaster via SRT Listener (ex: srt://10.192.40.114:9000 via ffmpeg)
       • Qualquer URL RTSP / RTMP / UDP / HTTP via ffmpeg
     Calcula em tempo real FPS, Bitrate (Mbps) e Idade desde o último quadro (ms),
     retransmitindo para o navegador em `/video_feed` (MJPEG multipart).
  3. Watchdog opcional de Vídeo Real: se ativado e a câmera parar de enviar quadros
     por > 600 ms, envia `FAULT_VIDEO_FREEZE` ao ESP32 físico, bloqueando o avanço
     e piscando os LEDs de alerta na protoboard!
  4. Ponte USB Serial (`115200 bps`) com o ESP32 + 8 LEDs (`/dev/ttyUSB0`).
===============================================================================
"""

from __future__ import annotations

import argparse
import collections
import json
import shutil
import subprocess
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Deque, Dict, Optional, Tuple

try:
    import serial  # type: ignore
    import serial.tools.list_ports  # type: ignore
    HAS_PYSERIAL = True
except ImportError:
    HAS_PYSERIAL = False


# =============================================================================
# 1. AUTO-DETECÇÃO DO TETHERING USB DO CELULAR NO UBUNTU
# =============================================================================
_CACHE_REDE_USB: Tuple[float, Dict[str, Any]] = (0.0, {})


def detectar_tethering_usb(forcar: bool = False) -> Dict[str, Any]:
    """
    Inspeciona `ip -4 route` e `ip -4 -br addr` para localizar interfaces de
    Tethering USB Android/iOS (`enx*`, `usb*`, `rndis*`, `eth1`).
    """
    global _CACHE_REDE_USB
    agora = time.monotonic()
    if not forcar and _CACHE_REDE_USB[1] and (agora - _CACHE_REDE_USB[0] < 2.5):
        return _CACHE_REDE_USB[1]

    iface_usb: Optional[str] = None
    ip_desktop_usb: Optional[str] = None
    ip_celular_usb: Optional[str] = None

    try:
        rotas = subprocess.check_output(["ip", "-4", "route"], text=True, timeout=2.0)
        for linha in rotas.splitlines():
            partes = linha.split()
            if "dev" in partes:
                idx_dev = partes.index("dev")
                dev = partes[idx_dev + 1] if idx_dev + 1 < len(partes) else ""
                if dev.startswith(("enx", "usb", "rndis")):
                    iface_usb = dev
                    if "via" in partes:
                        idx_via = partes.index("via")
                        if idx_via + 1 < len(partes):
                            ip_celular_usb = partes[idx_via + 1]
                    if "src" in partes:
                        idx_src = partes.index("src")
                        if idx_src + 1 < len(partes):
                            ip_desktop_usb = partes[idx_src + 1]
                    if ip_celular_usb and ip_desktop_usb:
                        break
    except Exception:
        pass

    if iface_usb and not ip_desktop_usb:
        try:
            addrs = subprocess.check_output(["ip", "-4", "-br", "addr", "show", iface_usb], text=True, timeout=2.0)
            for token in addrs.split():
                if "/" in token and token[0].isdigit():
                    ip_desktop_usb = token.split("/")[0]
                    break
        except Exception:
            pass

    if ip_desktop_usb and not ip_celular_usb:
        octetos = ip_desktop_usb.split(".")
        if len(octetos) == 4:
            ip_celular_usb = f"{octetos[0]}.{octetos[1]}.{octetos[2]}.1"

    res = {
        "interface_usb": iface_usb,
        "ip_desktop_usb": ip_desktop_usb,
        "ip_celular_usb": ip_celular_usb,
        "url_ip_webcam_sugerida": f"http://{ip_celular_usb}:8080/video" if ip_celular_usb else "http://192.168.42.129:8080/video",
        "url_larix_srt_no_celular": f"srt://{ip_desktop_usb}:9000" if ip_desktop_usb else "srt://127.0.0.1:9000",
        "ffmpeg_disponivel": bool(shutil.which("ffmpeg")),
    }
    _CACHE_REDE_USB = (agora, res)
    return res


# =============================================================================
# 2. RECEPTOR E MEDIDOR DE VÍDEO AO VIVO (IP WEBCAM HTTP OU LARIX SRT/FFMPEG)
# =============================================================================
class GerenciadorCameraCelular:
    """
    Recebe o fluxo de vídeo do celular (via HTTP MJPEG ou via subprocesso ffmpeg
    escutando SRT/UDP/RTSP), extrai os quadros JPEG e mede FPS, Bitrate e Idade.
    """

    def __init__(self) -> None:
        self._cond = threading.Condition()
        self.modo = "OFF"               # OFF | IP_WEBCAM | LARIX_SRT | CUSTOM_FFMPEG
        self.url_fonte = ""
        self.porta_srt = 9000
        self.ativo = False
        self.conectado_recebendo = False
        self.mensagem_status = "Vídeo parado — escolha IP Webcam ou Larix SRT e clique em Iniciar."

        self.ultimo_jpeg: Optional[bytes] = None
        self.frame_id = 0
        self.ultimo_quadro_mono = 0.0
        self.fps_atual = 0.0
        self.bitrate_mbps = 0.0

        self._stop_evt = threading.Event()
        self._proc_ffmpeg: Optional[subprocess.Popen[bytes]] = None
        self._thread: Optional[threading.Thread] = None
        self._hist_frames: Deque[Tuple[float, int]] = collections.deque(maxlen=60)

    def parar(self) -> None:
        self._stop_evt.set()
        self.ativo = False
        self.conectado_recebendo = False
        if self._proc_ffmpeg is not None:
            try:
                self._proc_ffmpeg.terminate()
                self._proc_ffmpeg.wait(timeout=1.0)
            except Exception:
                try:
                    self._proc_ffmpeg.kill()
                except Exception:
                    pass
            self._proc_ffmpeg = None
        with self._cond:
            self._cond.notify_all()
        self.mensagem_status = "Recepção de vídeo encerrada."

    def iniciar(self, modo: str, url: str = "", porta_srt: int = 9000) -> Dict[str, Any]:
        self.parar()
        time.sleep(0.10)
        self._stop_evt.clear()
        self.modo = modo.upper()
        self.porta_srt = int(porta_srt)
        self.frame_id = 0
        self.fps_atual = 0.0
        self.bitrate_mbps = 0.0
        self._hist_frames.clear()

        rede = detectar_tethering_usb()
        if self.modo == "IP_WEBCAM":
            self.url_fonte = url.strip() or str(rede["url_ip_webcam_sugerida"])
            self.ativo = True
            self.mensagem_status = f"Conectando ao IP Webcam em {self.url_fonte} ..."
            self._thread = threading.Thread(target=self._loop_http_mjpeg, daemon=True)
            self._thread.start()
        elif self.modo == "LARIX_SRT":
            if not shutil.which("ffmpeg"):
                self.mensagem_status = "Erro: ffmpeg não encontrado no sistema."
                return {"ok": False, "erro": self.mensagem_status}
            self.url_fonte = f"srt://0.0.0.0:{self.porta_srt}?mode=listener&latency=50000"
            self.ativo = True
            ip_desk = rede["ip_desktop_usb"] or "IP_DO_DESKTOP"
            self.mensagem_status = f"Escutando SRT na porta {self.porta_srt}! Inicie a transmissão no Larix para srt://{ip_desk}:{self.porta_srt}"
            self._thread = threading.Thread(target=self._loop_ffmpeg_pipe, daemon=True)
            self._thread.start()
        elif self.modo == "CUSTOM_FFMPEG":
            if not shutil.which("ffmpeg"):
                self.mensagem_status = "Erro: ffmpeg não encontrado."
                return {"ok": False, "erro": self.mensagem_status}
            self.url_fonte = url.strip()
            self.ativo = True
            self.mensagem_status = f"Abrindo fluxo via ffmpeg: {self.url_fonte}"
            self._thread = threading.Thread(target=self._loop_ffmpeg_pipe, daemon=True)
            self._thread.start()
        else:
            self.modo = "OFF"
            self.ativo = False
            self.mensagem_status = "Vídeo desligado."

        return {"ok": True, "modo": self.modo, "url_fonte": self.url_fonte, "status": self.mensagem_status}

    def _registrar_quadro_jpeg(self, jpeg: bytes) -> None:
        agora = time.monotonic()
        self._hist_frames.append((agora, len(jpeg)))
        while len(self._hist_frames) > 2 and (agora - self._hist_frames[0][0]) > 2.0:
            self._hist_frames.popleft()

        if len(self._hist_frames) >= 2:
            dt = agora - self._hist_frames[0][0]
            if dt > 0.05:
                self.fps_atual = round((len(self._hist_frames) - 1) / dt, 1)
                total_bytes = sum(t[1] for t in self._hist_frames)
                self.bitrate_mbps = round((total_bytes * 8.0) / (dt * 1_000_000.0), 2)

        with self._cond:
            self.ultimo_jpeg = jpeg
            self.frame_id += 1
            self.ultimo_quadro_mono = agora
            self.conectado_recebendo = True
            self.mensagem_status = f"Recebendo vídeo ao vivo ({self.fps_atual} FPS · {self.bitrate_mbps} Mbps)"
            self._cond.notify_all()

    def _extrair_jpegs_do_stream(self, ler_bloco_fn: Any) -> None:
        buf = bytearray()
        while not self._stop_evt.is_set():
            chunk = ler_bloco_fn()
            if not chunk:
                break
            buf.extend(chunk)
            while True:
                ini = buf.find(b"\xff\xd8")
                if ini == -1:
                    if len(buf) > 2:
                        del buf[:-2]
                    break
                fim = buf.find(b"\xff\xd9", ini + 2)
                if fim == -1:
                    if ini > 0:
                        del buf[:ini]
                    if len(buf) > 2_500_000:
                        buf.clear()
                    break
                quadro = bytes(buf[ini : fim + 2])
                del buf[: fim + 2]
                self._registrar_quadro_jpeg(quadro)

    def _loop_http_mjpeg(self) -> None:
        while not self._stop_evt.is_set():
            try:
                req = urllib.request.Request(self.url_fonte, headers={"User-Agent": "ROV-Cockpit/1.0"})
                with urllib.request.urlopen(req, timeout=3.5) as resp:
                    self._extrair_jpegs_do_stream(lambda: resp.read(16384))
            except Exception as e:
                self.conectado_recebendo = False
                if not self._stop_evt.is_set():
                    self.mensagem_status = f"Aguardando IP Webcam em {self.url_fonte} ({type(e).__name__})..."
                    time.sleep(1.2)

    def _loop_ffmpeg_pipe(self) -> None:
        while not self._stop_evt.is_set():
            cmd = [
                "ffmpeg", "-loglevel", "error",
                "-fflags", "nobuffer", "-flags", "low_delay",
                "-i", self.url_fonte,
                "-an", "-f", "image2pipe", "-vcodec", "mjpeg", "-q:v", "5", "-r", "25", "-"
            ]
            try:
                proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                self._proc_ffmpeg = proc
                assert proc.stdout is not None
                out = proc.stdout
                self._extrair_jpegs_do_stream(lambda: out.read(16384))
                proc.wait(timeout=1.0)
            except Exception:
                pass
            finally:
                self.conectado_recebendo = False
                if not self._stop_evt.is_set():
                    self.mensagem_status = f"Aguardando transmissão Larix/FFmpeg em {self.url_fonte} ..."
                    time.sleep(1.0)

    def aguardar_proximo_quadro(self, ultimo_id: int, timeout_s: float = 1.0) -> Tuple[Optional[bytes], int]:
        with self._cond:
            if self.frame_id == ultimo_id and self.ativo:
                self._cond.wait(timeout=timeout_s)
            return self.ultimo_jpeg, self.frame_id

    def metricas(self) -> Dict[str, Any]:
        agora = time.monotonic()
        idade_ms = round((agora - self.ultimo_quadro_mono) * 1000.0, 0) if self.ultimo_quadro_mono > 0 else -1
        stream_vivo = self.ativo and self.ultimo_quadro_mono > 0 and idade_ms < 650
        return {
            "video_modo": self.modo,
            "video_ativo": self.ativo,
            "video_recebendo": stream_vivo,
            "video_url": self.url_fonte,
            "video_status": self.mensagem_status,
            "video_fps": self.fps_atual if stream_vivo else 0.0,
            "video_mbps": self.bitrate_mbps if stream_vivo else 0.0,
            "video_frame_id": self.frame_id,
            "video_idade_quadro_ms": idade_ms,
        }


# =============================================================================
# 3. PONTE USB SERIAL COM O ESP32 + 8 LEDS
# =============================================================================
class ESP32Bridge:
    def __init__(self, on_msg_cb: Any = None, baudrate: int = 115200) -> None:
        self.baudrate = baudrate
        self.on_msg_cb = on_msg_cb
        self._write_lock = threading.Lock()
        self._ack_cond = threading.Condition()
        self._acks: Dict[int, Tuple[Dict[str, Any], float]] = {}

        self.conectado = False
        self.porta: Optional[str] = None
        self.raw_logs: Deque[str] = collections.deque(maxlen=18)
        self._ultimo_init_s = 0.0
        self._ser: Any = None
        self._running = False

    def iniciar(self) -> None:
        if not HAS_PYSERIAL or self._running:
            return
        self._running = True
        threading.Thread(target=self._loop_serial, daemon=True).start()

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
                    time.sleep(1.2)
                    t_drain = time.monotonic() + 0.50
                    while time.monotonic() < t_drain:
                        if not ser.read(4096):
                            break
                    ser.reset_input_buffer()
                    self._ser = ser
                    self.porta = porta
                    self.conectado = True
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


# =============================================================================
# 4. COORDENADOR CENTRAL (CÂMERA CELULAR + ESP32 + WATCHDOG DE VÍDEO REAL)
# =============================================================================
class CoordenadorCameraEsp32:
    def __init__(self, habilitar_serial: bool = True) -> None:
        self.lock = threading.Lock()
        self.cam = GerenciadorCameraCelular()
        self.auto_protecao_video = True  # Trava avanço no ESP32 se o vídeo da câmera cair!
        self._video_ja_esteve_vivo = False
        self._bloqueio_auto_video_ativo = False

        agora = time.monotonic() * 1000.0
        self.falha_manual = "NONE"
        self.ultimo_cmd_ms = agora
        self.seq_atual = 1
        self.maior_seq = 0
        self.seq_drop = 0

        self.estado = 0
        self.estado_nome = "OCC_MACAE_NOMINAL"
        self.auth_revoked = False

        self.depth_m = 18.50
        self.sp_depth_m = 18.50
        self.heading_deg = 142.0
        self.pitch_deg = 0.0
        self.temp_agua_c = 16.4
        self.bateria_v = 15.20
        self.corrente_a = 1.8
        self.pwm_us = [1500, 1500, 1500]
        self.leds: Dict[str, int] = {"W": 0, "A": 0, "S": 0, "D": 0, "Q": 0, "E": 0, "verde": 1, "vermelho": 0}
        self.botao = "PRONTO"
        self.output_acao = "PAIRANDO (NEUTRO 1500us)"
        self.esp_proc_us = 0
        self.rtt_usb_ms = 0.0
        self.eventos: Deque[Dict[str, str]] = collections.deque(maxlen=25)

        self.bridge = ESP32Bridge(on_msg_cb=self._on_usb_msg)
        if habilitar_serial:
            self.bridge.iniciar()
            threading.Thread(target=self._loop_supervisao_10hz, daemon=True).start()

        rede = detectar_tethering_usb()
        self._log(
            "REDE_USB",
            f"Tethering: {rede['interface_usb'] or 'não detectado'} | Celular={rede['ip_celular_usb']} | Desktop={rede['ip_desktop_usb']}",
        )

    def _log(self, tipo: str, msg: str) -> None:
        self.eventos.appendleft({"hora": time.strftime("%H:%M:%S"), "tipo": tipo, "msg": msg})

    def _on_usb_msg(self, d: Dict[str, Any], connected: bool = False, disconnected: bool = False) -> None:
        with self.lock:
            if connected:
                self.seq_atual = 1
                self.maior_seq = 0
                self.falha_manual = "NONE"
                self.auth_revoked = False
                self.estado = 0
                self.estado_nome = "OCC_MACAE_NOMINAL"
                self._log("ESP32_OK", f"ESP32 + 8 LEDs conectado em {d.get('porta')}!")
            elif disconnected:
                self._log("ESP32_OFF", "ESP32 desconectado da USB.")
            elif "depth_m" in d:
                self._sync_esp32(d)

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
        if isinstance(seq_esp, int) and d.get("tipo") in ("TELEMETRIA", "CMD_ACK") and seq_esp > self.seq_atual:
            self.seq_atual = seq_esp
            self.maior_seq = seq_esp

    def _video_esta_congelado(self) -> bool:
        if self.falha_manual == "FAULT_VIDEO_FREEZE":
            return True
        if not self.auto_protecao_video or not self.cam.ativo:
            return False
        m = self.cam.metricas()
        if m["video_recebendo"]:
            self._video_ja_esteve_vivo = True
            return False
        return self._video_ja_esteve_vivo and (m["video_idade_quadro_ms"] >= 650)

    def _loop_supervisao_10hz(self) -> None:
        while True:
            time.sleep(0.10)
            if not self.bridge.conectado:
                continue
            with self.lock:
                if self.falha_manual in ("FAULT_CMD_ONLY", "FAULT_UMBILICAL_CUT"):
                    continue
                vid_congelado = self._video_esta_congelado()
                if vid_congelado and not self._bloqueio_auto_video_ativo:
                    self._bloqueio_auto_video_ativo = True
                    self._log("VIDEO_WATCHDOG", "Queda/congelamento real do vídeo do celular detectado! Travando avanço no ESP32.")
                elif not vid_congelado and self._bloqueio_auto_video_ativo:
                    self._bloqueio_auto_video_ativo = False
                    self._log("VIDEO_OK", "Fluxo de vídeo do celular normalizado.")
                self.seq_atual += 1
                seq_hb = self.seq_atual
                self.maior_seq = seq_hb
                vid_ms = 1850 if vid_congelado else 45
            self.bridge.enviar_linha(f"HB:SEQ={seq_hb},RTT=5,VID={vid_ms}")

    def aplicar_acao(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        acao = str(payload.get("action", "")).upper()

        if acao == "DETECT_USB_NET":
            rede = detectar_tethering_usb(forcar=True)
            with self.lock:
                self._log("REDE_USB", f"Detectado Celular={rede['ip_celular_usb']} | Desktop={rede['ip_desktop_usb']}")
            return {"ok": True, **rede}

        if acao == "START_VIDEO":
            modo = str(payload.get("modo", "IP_WEBCAM"))
            url = str(payload.get("url", ""))
            porta_srt = int(payload.get("porta_srt", 9000))
            with self.lock:
                self._video_ja_esteve_vivo = False
                self._bloqueio_auto_video_ativo = False
                self.auto_protecao_video = bool(payload.get("auto_protecao_video", self.auto_protecao_video))
            res = self.cam.iniciar(modo=modo, url=url, porta_srt=porta_srt)
            with self.lock:
                self._log("CAMERA", res.get("status", "Iniciando câmera..."))
            return res

        if acao == "STOP_VIDEO":
            self.cam.parar()
            with self.lock:
                self._video_ja_esteve_vivo = False
                self._bloqueio_auto_video_ativo = False
                if self.falha_manual == "NONE" and self.bridge.conectado:
                    self.bridge.enviar_linha("VIDEO_OK")
                self._log("CAMERA", "Recepção de vídeo parada pelo operador.")
            return {"ok": True}

        if acao == "SET_AUTO_VIDEO_PROT":
            with self.lock:
                self.auto_protecao_video = bool(payload.get("enabled", True))
                if not self.auto_protecao_video and self._bloqueio_auto_video_ativo:
                    self._bloqueio_auto_video_ativo = False
                    if self.bridge.conectado and self.falha_manual == "NONE":
                        self.bridge.enviar_linha("VIDEO_OK")
            return {"ok": True, "auto_protecao_video": self.auto_protecao_video}

        if acao == "SET_FAULT":
            nova = str(payload.get("fault", "NONE")).upper()
            with self.lock:
                self.falha_manual = nova
                self._log("FALHA" if nova != "NONE" else "LINK_OK", f"Modo de falha: {nova}")
                usb = self.bridge.conectado
            if usb:
                self.bridge.enviar_linha("LINK_OK" if nova == "NONE" else nova)
            return {"ok": True}

        if acao == "CONFIRM_RESUME":
            ack, _ = self.bridge.enviar_e_aguardar("CONFIRM_RESUME", -1, timeout_s=0.25)
            with self.lock:
                self.auth_revoked = False
                self.estado = 0
                self.estado_nome = "OCC_MACAE_NOMINAL"
                if ack:
                    self._sync_esp32(ack)
                self._log("RETOMADA", "CONFIRM_RESUME enviado ao ESP32!")
            return {"ok": True}

        if acao == "INJECT_OLD_SEQ":
            with self.lock:
                seq_velho = max(1, self.maior_seq - 5)
            ack, rtt = self.bridge.enviar_e_aguardar(f"INJECT_OLD_SEQ:{seq_velho}", seq_velho)
            with self.lock:
                if ack:
                    self._sync_esp32(ack)
                self._log("SEQ_DROP", f"ESP32 descartou SEQ={seq_velho} ({rtt} ms USB)")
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
                falha = self.falha_manual
                usb = self.bridge.conectado
                vid_cong = self._video_esta_congelado()
                if falha in ("FAULT_CMD_ONLY", "FAULT_UMBILICAL_CUT"):
                    return {
                        "ok": False, "seq": seq, "origem": "BLOQUEADO",
                        "rtt_usb_ms": 0.0, "esp_proc_us": 0, "botao": botao,
                        "estado": self.estado, "auth_revoked": self.auth_revoked,
                        "output_acao": f"BLOQUEADO ({falha})", "leds": self.leds,
                    }
                vid_ms = 1850 if vid_cong else 45

            if usb:
                linha = f"CMD:SEQ={seq},BTN={botao},S={surge:.1f},W={sway:.1f},H={heave:.1f},Y={yaw:.1f},RTT=5,VID={vid_ms}"
                ack, rtt_usb = self.bridge.enviar_e_aguardar(linha, seq, timeout_s=0.35)
                if ack is not None:
                    with self.lock:
                        self._sync_esp32(ack)
                        self.rtt_usb_ms = rtt_usb
                        self._log("ESP32_ACK", f"{botao} -> {rtt_usb} ms USB -> {ack.get('output_acao')}")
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
                        }

            return {
                "ok": False, "seq": seq, "origem": "ESP32_DESCONECTADO",
                "rtt_usb_ms": 0.0, "esp_proc_us": 0, "botao": botao,
                "output_acao": "ESP32 não conectado em /dev/ttyUSB*", "leds": self.leds,
            }

        return {"ok": False}

    def obter_estado(self) -> Dict[str, Any]:
        rede = detectar_tethering_usb()
        cam_info = self.cam.metricas()
        with self.lock:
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
                "falha_ativa": self.falha_manual,
                "auto_protecao_video": self.auto_protecao_video,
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
                "eventos": list(self.eventos)[:12],
                "raw_json": list(self.bridge.raw_logs)[:10],
                **rede,
                **cam_info,
            }


# =============================================================================
# 5. SERVIDOR HTTP MULTITHREAD (API JSON + STREAM MJPEG `/video_feed`)
# =============================================================================
COORD_GLOBAL: Optional[CoordenadorCameraEsp32] = None


class CockpitCameraHTTPHandler(BaseHTTPRequestHandler):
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
        assert COORD_GLOBAL is not None
        if self.path.startswith("/api/state"):
            self._json(COORD_GLOBAL.obter_estado())
            return

        if self.path.startswith("/video_feed"):
            self.send_response(200)
            self.send_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
            self.send_header("Pragma", "no-cache")
            self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
            self.end_headers()
            ultimo_id = -1
            try:
                while COORD_GLOBAL.cam.ativo:
                    jpeg, fid = COORD_GLOBAL.cam.aguardar_proximo_quadro(ultimo_id, timeout_s=1.0)
                    if jpeg is None or fid == ultimo_id:
                        continue
                    ultimo_id = fid
                    cab = (
                        b"--frame\r\n"
                        b"Content-Type: image/jpeg\r\n"
                        + f"Content-Length: {len(jpeg)}\r\n\r\n".encode("ascii")
                    )
                    self.wfile.write(cab)
                    self.wfile.write(jpeg)
                    self.wfile.write(b"\r\n")
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError, OSError):
                pass
            return

        html = Path(__file__).resolve().parent / "cockpit_camera_esp32.html"
        if html.exists():
            raw = html.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
        else:
            self._json({"erro": "cockpit_camera_esp32.html não encontrado"}, 404)

    def do_POST(self) -> None:
        assert COORD_GLOBAL is not None
        if self.path.startswith("/api/action"):
            tam = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(tam) if tam > 0 else b"{}"
            resp = COORD_GLOBAL.aplicar_acao(json.loads(raw.decode("utf-8")))
            self._json(resp)
            return
        self._json({"erro": "Rota inválida"}, 404)


def main() -> None:
    global COORD_GLOBAL
    parser = argparse.ArgumentParser(description="Servidor Câmera Celular (USB Tethering) + ESP32")
    parser.add_argument("--port", type=int, default=8095)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    if args.self_test:
        rede = detectar_tethering_usb()
        print("[SELF-TEST REDE USB]", json.dumps(rede, ensure_ascii=False))
        return

    COORD_GLOBAL = CoordenadorCameraEsp32(habilitar_serial=True)
    srv = ThreadingHTTPServer(("127.0.0.1", args.port), CockpitCameraHTTPHandler)
    rede = detectar_tethering_usb()
    print("=" * 78)
    print(f"COCKPIT CÂMERA CELULAR + ESP32 PRONTO EM: http://localhost:{args.port}")
    print(f"  • Interface Tethering USB : {rede['interface_usb'] or 'Não detectada'}")
    print(f"  • IP Webcam (no celular)  : {rede['url_ip_webcam_sugerida']}")
    print(f"  • Larix SRT (no celular)  : {rede['url_larix_srt_no_celular']}")
    print("=" * 78)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        COORD_GLOBAL.cam.parar()
        print("\n[ENCERRADO]")


if __name__ == "__main__":
    main()
