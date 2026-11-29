#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
===============================================================================
HACKIES 2026 · DESAFIO 1 (D01) — SERVIDOR SD-WAN DE BORDA (CABO + CELULAR + RPi 3)
Arquivo: arquitetura_windows_cabo_celular_rpi_esp32/rpi_servidor_borda.py
===============================================================================

Roda no Raspberry Pi 3 (`artur@<IP>`, controle na porta `:8095` e vídeo em `:8096`)
com **TRÊS interfaces físicas independentes e simultâneas**:
  1. ROTA 1 — VIA CABO (`eth0`): Cabo Ethernet RJ45 direto ou via roteador até
     a embarcação (representa Cabo/Fibra Submarina, meta ideal RTT <= 100 ms).
  2. ROTA 2 — VIA CELULAR (`wlan0`): Hotspot Wi-Fi do Celular 1 (representa enlace
     sem fio 4G ou Satélite LEO, teto operacional SLA <= 150 ms).
  3. CÂMERA EXCLUSIVA (`usb0`/`enx*`): Cabo USB Tethering do Celular 2 rodando
     apenas IP Webcam ou Larix SRT (watchdogs > 650 ms no ESP32).

Inclui:
  - HTTP/1.1 Keep-Alive + `TCP_NODELAY` + QoS `IPTOS_LOWDELAY` na porta `:8095`;
  - Servidor dedicado de vídeo na porta `:8096` (~22 FPS + Latest-Frame-Only);
  - Ponte USB Serial (`115200 bps`) anti-reset `DTR/RTS` com `HardReset` em `EN`
    e sequenciamento atômico `SEQ` (`_tx_seq_lock`);
  - Cabeçalhos CORS + `Access-Control-Allow-Private-Network: true` permitindo ao
    Cockpit no Laptop Windows alternar ao vivo entre o IP do Cabo (`eth0`) e o
    IP do Celular (`wlan0`) para Hot Failover físico real (< 0,5 s)!
===============================================================================
"""

from __future__ import annotations

import argparse
import collections
import json
import random
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Deque, Dict, List, Optional, Tuple

try:
    import fcntl
    HAS_FCNTL = True
except ImportError:
    HAS_FCNTL = False

try:
    import serial  # type: ignore
    import serial.tools.list_ports  # type: ignore
    HAS_PYSERIAL = True
except ImportError:
    HAS_PYSERIAL = False


# =============================================================================
# 1. PERFIS DE ROTAS WAN E CRITÉRIOS DE SLA (META IDEAL <= 100 ms | TETO <= 150 ms)
# =============================================================================
SLA_RTT_IDEAL_MS = 100
SLA_RTT_MAX_MS = 150

PERFIS_ROTAS: Dict[str, Dict[str, Any]] = {
    "ROTA_1": {
        "nome_curto": "Rota 1 — Só Cabo Direto / Fibra (eth0)",
        "descricao": "Comandos (↓) e Vídeo (↑) trafegam pelo Cabo USB-RJ45 Direto (~44 ms RTT emulado <= 100 ms).",
        "delay_cmd_ms": 22.0,
        "jitter_cmd_ms": 3.0,
        "delay_vid_ms": 25.0,
        "jitter_vid_ms": 4.0,
        "canal_cmd": "eth0 (Cabo Direto ↓)",
        "canal_vid": "eth0 (Cabo Direto ↑)",
    },
    "ROTA_2": {
        "nome_curto": "Rota 2 — Só Satélite LEO / Celular Wi-Fi (wlan0)",
        "descricao": "Comandos (↓) e Vídeo (↑) passam sem fio pelo Celular Satélite (~110 ms RTT <= 150 ms SLA).",
        "delay_cmd_ms": 55.0,
        "jitter_cmd_ms": 10.0,
        "delay_vid_ms": 62.0,
        "jitter_vid_ms": 12.0,
        "canal_cmd": "wlan0 (Satélite LEO ↓)",
        "canal_vid": "wlan0 (Satélite LEO ↑)",
    },
    "ROTA_4_ASSIMETRICA": {
        "nome_curto": "Rota 4 — Assimétrica (Cmd Cabo eth0 ↓ + Vídeo Satélite wlan0 ↑)",
        "descricao": "Comandos descem rápido pelo Cabo Direto (<= 100 ms) enquanto o vídeo sobe pelo Celular Satélite!",
        "delay_cmd_ms": 22.0,
        "jitter_cmd_ms": 3.0,
        "delay_vid_ms": 62.0,
        "jitter_vid_ms": 10.0,
        "canal_cmd": "eth0 (Cabo Direto ↓)",
        "canal_vid": "wlan0 (Satélite LEO ↑)",
    },
}

VIDS_ESP32_UART = {
    0x10C4,  # Silicon Labs CP2102 / CP2104
    0x1A86,  # QinHeng CH340 / CH341 / CH9102
    0x0403,  # FTDI FT232
    0x303A,  # Espressif USB nativo
}


def calcular_p50_p95(amostras: List[float]) -> Tuple[float, float]:
    if not amostras:
        return 0.0, 0.0
    ordenadas = sorted(amostras)
    n = len(ordenadas)
    meio = n // 2
    p50 = ordenadas[meio] if n % 2 == 1 else 0.5 * (ordenadas[meio - 1] + ordenadas[meio])
    idx_p95 = min(n - 1, int(round(0.95 * (n - 1))))
    return round(p50, 2), round(ordenadas[idx_p95], 2)


def _ler_carrier_linux(iface: str) -> Optional[bool]:
    """Lê /sys/class/net/<iface>/carrier para detectar cabo RJ45 puxado em < 5 ms."""
    try:
        val = Path(f"/sys/class/net/{iface}/carrier").read_text(encoding="utf-8").strip()
        return val == "1"
    except Exception:
        return None


# =============================================================================
# 2. MONITOR TRI-INTERFACE REAL (`eth0` CABO + `wlan0` CELULAR + `usb0` CÂMERA)
# =============================================================================
class MonitorRedeESistemaRPi:
    def __init__(self, port_ctrl: int = 8095, port_vid: int = 8096) -> None:
        self._lock = threading.Lock()
        self.port_ctrl = port_ctrl
        self.port_vid = port_vid
        self._ultimo_ip_scan = 0.0
        self._cache_ips: Dict[str, Any] = {}

        self._ultimo_hw_scan = 0.0
        self._prev_cpu_total = 0
        self._prev_cpu_idle = 0
        self._cpu_pct = 0.0
        self._temp_c = 0.0

        self._prev_net_mono = 0.0
        self._prev_net_bytes: Dict[str, Tuple[int, int]] = {}
        self._taxas_kbps: Dict[str, Tuple[float, float]] = {}
        self.hostname = socket.gethostname()
        threading.Thread(target=self._loop_bg_ips, daemon=True).start()

    def _loop_bg_ips(self) -> None:
        while True:
            time.sleep(1.6)
            try:
                novo = self._coletar_interfaces_ip()
                with self._lock:
                    self._cache_ips = novo
                    self._ultimo_ip_scan = time.monotonic()
            except Exception:
                pass

    def _ler_cpu_e_temp(self) -> Tuple[float, float]:
        agora = time.monotonic()
        if agora - self._ultimo_hw_scan < 0.8 and self._ultimo_hw_scan > 0:
            return self._cpu_pct, self._temp_c
        self._ultimo_hw_scan = agora

        cpu_pct = self._cpu_pct
        try:
            with open("/proc/stat", "r", encoding="utf-8") as f:
                primeira = f.readline().split()
            if primeira and primeira[0] == "cpu":
                vals = [int(x) for x in primeira[1:]]
                idle = vals[3] + (vals[4] if len(vals) > 4 else 0)
                total = sum(vals)
                d_total = total - self._prev_cpu_total
                d_idle = idle - self._prev_cpu_idle
                if self._prev_cpu_total > 0 and d_total > 0:
                    cpu_pct = round(max(0.0, min(100.0, 100.0 * (1.0 - d_idle / d_total))), 1)
                self._prev_cpu_total = total
                self._prev_cpu_idle = idle
                self._cpu_pct = cpu_pct
        except Exception:
            pass

        temp_c = self._temp_c
        for caminho in (
            "/sys/class/thermal/thermal_zone0/temp",
            "/sys/devices/virtual/thermal/thermal_zone0/temp",
        ):
            try:
                raw = Path(caminho).read_text(encoding="utf-8").strip()
                if raw:
                    temp_c = round(int(raw) / 1000.0, 1)
                    self._temp_c = temp_c
                    break
            except Exception:
                continue
        return cpu_pct, temp_c

    def _atualizar_taxas_rede(self) -> None:
        agora = time.monotonic()
        dt = agora - self._prev_net_mono if self._prev_net_mono > 0 else 0.0
        if 0.0 < dt < 0.45:
            return
        atual: Dict[str, Tuple[int, int]] = {}
        try:
            with open("/proc/net/dev", "r", encoding="utf-8") as f:
                for linha in f.readlines()[2:]:
                    if ":" not in linha:
                        continue
                    iface, resto = linha.split(":", 1)
                    iface = iface.strip()
                    cols = resto.split()
                    if len(cols) >= 9:
                        rx_b = int(cols[0])
                        tx_b = int(cols[8])
                        atual[iface] = (rx_b, tx_b)
                        if dt >= 0.45 and iface in self._prev_net_bytes:
                            prx, ptx = self._prev_net_bytes[iface]
                            rx_kbps = round(max(0.0, (rx_b - prx) / 1024.0 / dt), 1)
                            tx_kbps = round(max(0.0, (tx_b - ptx) / 1024.0 / dt), 1)
                            self._taxas_kbps[iface] = (rx_kbps, tx_kbps)
        except Exception:
            return

        self._prev_net_bytes = atual
        self._prev_net_mono = agora

    def _descobrir_interfaces_ip(self, forcar: bool = False) -> Dict[str, Any]:
        agora = time.monotonic()
        # Usa cache atualizado em background p/ nao bloquear requisicoes HTTP de controle
        if not forcar and self._cache_ips and (agora - self._ultimo_ip_scan < 4.0):
            return self._cache_ips

        res = self._coletar_interfaces_ip()
        self._cache_ips = res
        self._ultimo_ip_scan = agora
        return res

    def _coletar_interfaces_ip(self) -> Dict[str, Any]:
        ifaces: Dict[str, Dict[str, Any]] = {}
        try:
            out_addr = subprocess.check_output(["ip", "-4", "-br", "addr"], text=True, timeout=2.0)
            for linha in out_addr.splitlines():
                partes = linha.split()
                if len(partes) >= 2:
                    dev = partes[0]
                    estado = partes[1].upper()
                    ips_dev = [tok.split("/")[0] for tok in partes[2:] if "/" in tok and tok[0].isdigit()]
                    carrier = _ler_carrier_linux(dev)
                    eh_tunel_ou_usb = dev.startswith(("usb", "enx", "rndis", "wg"))
                    estado_ok = estado in ("UP", "UNKNOWN") if eh_tunel_ou_usb else (estado == "UP")
                    link_up = estado_ok and (carrier is not False) and bool(ips_dev)
                    ifaces[dev] = {"estado": estado, "ip": ips_dev[0] if ips_dev else None, "up": link_up}
        except Exception:
            pass

        # 1) ROTA 1: Cabo Ethernet (eth0 ou enp* / eno*, excluindo enx* USB Tethering)
        iface_cabo = "eth0"
        ip_cabo: Optional[str] = None
        up_cabo = False
        for cand in sorted(ifaces.keys()):
            if cand == "eth0" or cand.startswith(("enp", "eno", "ens")):
                iface_cabo = cand
                ip_cabo = ifaces[cand]["ip"]
                up_cabo = ifaces[cand]["up"]
                if up_cabo or ip_cabo:
                    break

        # 2) ROTA 2: Sem Fio Celular (wlan0 ou wlp* / wlx*)
        iface_wifi = "wlan0"
        ip_wifi: Optional[str] = None
        up_wifi = False
        for cand in sorted(ifaces.keys()):
            if cand == "wlan0" or cand.startswith(("wlp", "wlx")):
                iface_wifi = cand
                ip_wifi = ifaces[cand]["ip"]
                up_wifi = ifaces[cand]["up"]
                if up_wifi or ip_wifi:
                    break

        # 3) CÂMERA EXCLUSIVA: Celular 2 no Tethering USB (`usb*`, `enx*`, `rndis*`)
        iface_usb: Optional[str] = None
        ip_rpi_usb: Optional[str] = None
        ip_celular_cam: Optional[str] = None
        try:
            rotas = subprocess.check_output(["ip", "-4", "route"], text=True, timeout=2.0)
            for linha in rotas.splitlines():
                partes = linha.split()
                if "dev" in partes:
                    idx = partes.index("dev")
                    dev = partes[idx + 1] if idx + 1 < len(partes) else ""
                    if dev.startswith(("usb", "enx", "rndis")):
                        iface_usb = dev
                        if "via" in partes:
                            iv = partes.index("via")
                            if iv + 1 < len(partes):
                                ip_celular_cam = partes[iv + 1]
                        if "src" in partes:
                            isrc = partes.index("src")
                            if isrc + 1 < len(partes):
                                ip_rpi_usb = partes[isrc + 1]
                        if ip_celular_cam and ip_rpi_usb:
                            break
        except Exception:
            pass

        if not iface_usb:
            for dev, info in ifaces.items():
                if dev.startswith(("usb", "enx", "rndis")):
                    iface_usb = dev
                    ip_rpi_usb = info.get("ip")
                    break

        if iface_usb and not ip_rpi_usb and iface_usb in ifaces:
            ip_rpi_usb = ifaces[iface_usb].get("ip")

        if ip_rpi_usb and not ip_celular_cam:
            octs = ip_rpi_usb.split(".")
            if len(octs) == 4:
                ip_celular_cam = f"{octs[0]}.{octs[1]}.{octs[2]}.1"

        up_cam_usb = bool(iface_usb and ip_rpi_usb and ifaces.get(iface_usb, {}).get("up", True))

        # 4) TÚNEL VPN WIREGUARD (`wg0` -> ChaCha20-Poly1305, MTU 1420)
        iface_wg = "wg0"
        ip_wg: Optional[str] = None
        up_wg = False
        for cand in sorted(ifaces.keys()):
            if cand == "wg0" or cand.startswith("wg"):
                iface_wg = cand
                ip_wg = ifaces[cand]["ip"]
                up_wg = ifaces[cand]["up"]
                if up_wg or ip_wg:
                    break

        wg_mtu = 1420
        try:
            raw_mtu = Path(f"/sys/class/net/{iface_wg}/mtu").read_text(encoding="utf-8").strip()
            if raw_mtu.isdigit():
                wg_mtu = int(raw_mtu)
        except Exception:
            pass

        wg_peer_endpoint: Optional[str] = None
        wg_handshake_s: int = -1
        if up_wg and Path("/usr/local/bin/wg_kernel_ctl.py").exists():
            try:
                out_ctl = subprocess.check_output(
                    ["sudo", "-n", "/usr/bin/python3", "/usr/local/bin/wg_kernel_ctl.py", "status", iface_wg],
                    text=True,
                    stderr=subprocess.DEVNULL,
                    timeout=0.8,
                )
                d_wg = json.loads(out_ctl.strip())
                if d_wg.get("ok"):
                    if d_wg.get("endpoint"):
                        wg_peer_endpoint = str(d_wg["endpoint"])
                    ts_hs = int(d_wg.get("handshake_ts") or 0)
                    if ts_hs > 0:
                        wg_handshake_s = max(0, int(time.time()) - ts_hs)
            except Exception:
                pass
        elif up_wg and shutil.which("wg"):
            try:
                out_wg = subprocess.check_output(
                    ["sudo", "-n", "wg", "show", iface_wg, "dump"],
                    text=True,
                    stderr=subprocess.DEVNULL,
                    timeout=0.8,
                )
                linhas_wg = [ln for ln in out_wg.splitlines() if ln.strip()]
                if len(linhas_wg) >= 2:
                    cols_wg = linhas_wg[1].split("\t")
                    if len(cols_wg) >= 5:
                        ep_raw = cols_wg[2].strip()
                        if ep_raw and ep_raw != "(none)":
                            wg_peer_endpoint = ep_raw
                        ts_hs = int(cols_wg[4].strip() or "0")
                        if ts_hs > 0:
                            wg_handshake_s = max(0, int(time.time()) - ts_hs)
            except Exception:
                pass

        ip_fallback = ip_cabo or ip_wifi or "192.168.50.2"
        res = {
            "rpi_hostname": self.hostname,
            # Interface Cabo (Rota 1)
            "cabo_iface": iface_cabo,
            "cabo_ip": ip_cabo,
            "cabo_up": up_cabo,
            "cabo_ctrl_url": f"http://{ip_cabo}:{self.port_ctrl}" if ip_cabo else None,
            "cabo_vid_url": f"http://{ip_cabo}:{self.port_vid}/video_feed" if ip_cabo else None,
            # Interface Sem Fio Celular (Rota 2)
            "wifi_iface": iface_wifi,
            "wifi_ip": ip_wifi,
            "wifi_up": up_wifi,
            "wifi_ctrl_url": f"http://{ip_wifi}:{self.port_ctrl}" if ip_wifi else None,
            "wifi_vid_url": f"http://{ip_wifi}:{self.port_vid}/video_feed" if ip_wifi else None,
            # Túnel Criptografado VPN WireGuard (wg0)
            "wg_iface": iface_wg,
            "wg_ip": ip_wg,
            "wg_up": up_wg,
            "wg_mtu": wg_mtu,
            "wg_peer_endpoint": wg_peer_endpoint,
            "wg_handshake_s": wg_handshake_s,
            "wg_ctrl_url": f"http://{ip_wg}:{self.port_ctrl}" if ip_wg else None,
            "wg_vid_url": f"http://{ip_wg}:{self.port_vid}/video_feed" if ip_wg else None,
            # Interface USB Câmera (Celular 2 exclusivo)
            "cam_usb_iface": iface_usb or "usb0",
            "cam_usb_ip_rpi": ip_rpi_usb,
            "cam_usb_ip_celular": ip_celular_cam,
            "cam_usb_up": up_cam_usb,
            "url_ip_webcam_sugerida": (
                f"http://{ip_celular_cam}:8080/video"
                if ip_celular_cam
                else "http://192.168.42.129:8080/video"
            ),
            "url_larix_srt_usb": f"srt://{ip_rpi_usb}:9000" if ip_rpi_usb else f"srt://{ip_fallback}:9000",
            "url_larix_srt_wifi": f"srt://{ip_wifi or ip_fallback}:9000",
            "ffmpeg_disponivel": bool(shutil.which("ffmpeg")),
        }
        return res

    def snapshot(self, forcar_ips: bool = False) -> Dict[str, Any]:
        with self._lock:
            ips = self._descobrir_interfaces_ip(forcar=forcar_ips)
            self._atualizar_taxas_rede()
            cpu_pct, temp_c = self._ler_cpu_e_temp()

            c_rx, c_tx = self._taxas_kbps.get(ips["cabo_iface"], (0.0, 0.0))
            w_rx, w_tx = self._taxas_kbps.get(ips["wifi_iface"], (0.0, 0.0))
            g_rx, g_tx = self._taxas_kbps.get(ips["wg_iface"], (0.0, 0.0))
            u_rx, u_tx = self._taxas_kbps.get(ips["cam_usb_iface"], (0.0, 0.0))

            return {
                **ips,
                "cabo_rx_kbps": c_rx,
                "cabo_tx_kbps": c_tx,
                "wifi_rx_kbps": w_rx,
                "wifi_tx_kbps": w_tx,
                "wg_rx_kbps": g_rx,
                "wg_tx_kbps": g_tx,
                "cam_usb_rx_kbps": u_rx,
                "cam_usb_tx_kbps": u_tx,
                "rpi_cpu_pct": cpu_pct,
                "rpi_temp_c": temp_c,
            }


# =============================================================================
# 3. RECEPTOR DE CÂMERA DO CELULAR 2 (USB EXCLUSIVE -> `:8096/video_feed`)
# =============================================================================
class GerenciadorCameraCelular:
    def __init__(self, monitor_rede: MonitorRedeESistemaRPi) -> None:
        self._monitor_rede = monitor_rede
        self._cond = threading.Condition()
        self.modo = "OFF"
        self.url_fonte = ""
        self.porta_srt = 9000
        self.ativo = False
        self.conectado_recebendo = False
        self.mensagem_status = "Câmera parada — plugue o Celular Câmera na USB do RPi 3 e clique em Iniciar Vídeo."

        self.ultimo_jpeg: Optional[bytes] = None
        self.frame_id = 0
        self.ultimo_quadro_mono = 0.0
        self.fps_atual = 0.0
        self.bitrate_mbps = 0.0

        self._fila_frames: Deque[Tuple[float, int, bytes]] = collections.deque(maxlen=35)
        self._hist_frames: Deque[Tuple[float, int]] = collections.deque(maxlen=45)
        self._stop_evt = threading.Event()
        self._proc_ffmpeg: Optional[subprocess.Popen[bytes]] = None
        self._thread: Optional[threading.Thread] = None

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
            self._fila_frames.clear()
            self._cond.notify_all()
        self.mensagem_status = "Recepção de vídeo encerrada."

    def iniciar(self, modo: str, url: str = "", porta_srt: int = 9000) -> Dict[str, Any]:
        self.parar()
        time.sleep(0.08)
        self._stop_evt.clear()
        self.modo = modo.upper()
        self.porta_srt = int(porta_srt)
        self.frame_id = 0
        self.fps_atual = 0.0
        self.bitrate_mbps = 0.0
        self._hist_frames.clear()
        self._fila_frames.clear()

        rede = self._monitor_rede.snapshot(forcar_ips=True)
        if self.modo == "IP_WEBCAM":
            self.url_fonte = url.strip() or str(rede["url_ip_webcam_sugerida"])
            self.ativo = True
            self.mensagem_status = f"Conectando ao Celular Câmera em {self.url_fonte} ..."
            self._thread = threading.Thread(target=self._loop_http_mjpeg, daemon=True)
            self._thread.start()
        elif self.modo == "LARIX_SRT":
            if not shutil.which("ffmpeg"):
                self.mensagem_status = "Erro: instale ffmpeg no Raspberry Pi (sudo apt install -y ffmpeg)."
                return {"ok": False, "erro": self.mensagem_status}
            self.url_fonte = f"srt://0.0.0.0:{self.porta_srt}?mode=listener&latency=50000"
            self.ativo = True
            alvo = rede["url_larix_srt_usb"]
            self.mensagem_status = f"Escutando SRT :{self.porta_srt} no RPi3! Transmita do Larix para {alvo}"
            self._thread = threading.Thread(target=self._loop_ffmpeg_pipe, daemon=True)
            self._thread.start()
        elif self.modo == "CUSTOM_FFMPEG":
            if not shutil.which("ffmpeg"):
                self.mensagem_status = "Erro: ffmpeg não instalado no Raspberry Pi."
                return {"ok": False, "erro": self.mensagem_status}
            self.url_fonte = url.strip()
            self.ativo = True
            self.mensagem_status = f"Abrindo stream via ffmpeg: {self.url_fonte}"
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
                total_b = sum(x[1] for x in self._hist_frames)
                self.bitrate_mbps = round((total_b * 8.0) / (dt * 1_000_000.0), 2)

        with self._cond:
            self.ultimo_jpeg = jpeg
            self.frame_id += 1
            self.ultimo_quadro_mono = agora
            self.conectado_recebendo = True
            self._fila_frames.append((agora, self.frame_id, jpeg))
            self.mensagem_status = f"Câmera USB ativa no RPi3 ({self.fps_atual} FPS · {self.bitrate_mbps} Mbps)"
            self._cond.notify_all()

    def _extrair_jpegs(self, ler_fn: Any) -> None:
        buf = bytearray()
        while not self._stop_evt.is_set():
            chunk = ler_fn()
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
                req = urllib.request.Request(self.url_fonte, headers={"User-Agent": "RPi3-SDWAN-Gateway/1.0"})
                with urllib.request.urlopen(req, timeout=3.5) as resp:
                    self._extrair_jpegs(lambda: resp.read(32768))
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
                "-an", "-f", "image2pipe", "-vcodec", "mjpeg", "-q:v", "6", "-r", "20", "-"
            ]
            try:
                proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                self._proc_ffmpeg = proc
                assert proc.stdout is not None
                out = proc.stdout
                self._extrair_jpegs(lambda: out.read(32768))
                proc.wait(timeout=1.0)
            except Exception:
                pass
            finally:
                self.conectado_recebendo = False
                if not self._stop_evt.is_set():
                    self.mensagem_status = f"Aguardando stream SRT/FFmpeg em {self.url_fonte} ..."
                    time.sleep(1.0)

    def obter_quadro_para_stream(self, ultimo_id: int, atraso_rota_s: float = 0.0) -> Tuple[Optional[bytes], int]:
        with self._cond:
            if self.frame_id <= ultimo_id and self.ativo:
                self._cond.wait(timeout=0.5)
            if not self.ativo or not self._fila_frames:
                return None, ultimo_id

            if atraso_rota_s <= 0.002:
                ts, fid, jpg = self._fila_frames[-1]
                return jpg, fid

            alvo_ts = time.monotonic() - atraso_rota_s
            escolhido: Optional[Tuple[float, int, bytes]] = None
            for item in reversed(self._fila_frames):
                if item[0] <= alvo_ts and item[1] > ultimo_id:
                    escolhido = item
                    break
            if escolhido is None:
                for item in self._fila_frames:
                    if item[1] > ultimo_id:
                        escolhido = item
                        break
            if escolhido is None:
                return None, ultimo_id
            ts_frame, fid, jpg = escolhido

        restante = (ts_frame + atraso_rota_s) - time.monotonic()
        if 0.001 < restante < 0.35:
            time.sleep(restante)
        return jpg, fid

    def metricas(self) -> Dict[str, Any]:
        agora = time.monotonic()
        idade_ms = round((agora - self.ultimo_quadro_mono) * 1000.0, 0) if self.ultimo_quadro_mono > 0 else -1
        vivo = self.ativo and self.ultimo_quadro_mono > 0 and idade_ms < 650
        return {
            "video_modo": self.modo,
            "video_ativo": self.ativo,
            "video_recebendo": vivo,
            "video_url": self.url_fonte,
            "video_status": self.mensagem_status,
            "video_fps": self.fps_atual if vivo else 0.0,
            "video_mbps": self.bitrate_mbps if vivo else 0.0,
            "video_frame_id": self.frame_id,
            "video_idade_quadro_ms": idade_ms,
        }


# =============================================================================
# 4. PONTE USB SERIAL COM O ESP32 + 8 LEDS (ANTI-RESET DTR/RTS + MULTI-PORTA)
# =============================================================================
class ESP32Bridge:
    def __init__(self, on_msg_cb: Any = None, baudrate: int = 115200) -> None:
        self.baudrate = baudrate
        self.on_msg_cb = on_msg_cb
        self._write_lock = threading.Lock()
        self._ack_cond = threading.Condition()
        self._acks: Dict[int, Tuple[Dict[str, Any], float]] = {}

        self.conectado = False
        self.telemetria_ativa = False
        self.porta: Optional[str] = None
        self.aviso_firmware_antigo = False
        self.modo_leds_simples = False
        self.raw_logs: Deque[str] = collections.deque(maxlen=12)
        self.raw_non_json: Deque[str] = collections.deque(maxlen=8)

        self._cache_portas: List[Dict[str, Any]] = []
        self._ultimo_scan_portas = 0.0
        self._ultimo_json_mono = 0.0
        self._abertura_porta_mono = 0.0
        self._resets_nesta_porta = 0
        self._idx_porta_rr = 0
        self._ultimo_init_s = 0.0
        self._ser: Any = None
        self._running = False

    def iniciar(self) -> None:
        if not HAS_PYSERIAL or self._running:
            return
        self._running = True
        threading.Thread(target=self._loop_serial, daemon=True).start()

    def listar_portas_seriais(self, forcar: bool = False) -> List[Dict[str, Any]]:
        if not HAS_PYSERIAL:
            return []
        agora = time.monotonic()
        if not forcar and self._cache_portas and (agora - self._ultimo_scan_portas < 5.0):
            return self._cache_portas
        if not forcar and not self._cache_portas and (agora - self._ultimo_scan_portas < 2.0):
            return []

        self._ultimo_scan_portas = agora
        candidatas: List[Dict[str, Any]] = []
        for p in serial.tools.list_ports.comports():
            dev = p.device or ""
            if not any(k in dev for k in ("ttyUSB", "ttyACM")):
                continue
            vid = getattr(p, "vid", None)
            pid = getattr(p, "pid", None)
            desc = f"{getattr(p, 'manufacturer', '') or ''} {getattr(p, 'description', '') or ''}".strip()
            eh_esp_uart = vid in VIDS_ESP32_UART
            candidatas.append({
                "device": dev,
                "vid_pid": f"{vid:04x}:{pid:04x}" if isinstance(vid, int) and isinstance(pid, int) else "N/D",
                "descricao": desc or dev,
                "prioridade_esp32": eh_esp_uart,
            })
        candidatas.sort(key=lambda x: (0 if x["prioridade_esp32"] else 1, x["device"]))
        self._cache_portas = candidatas
        return candidatas

    def _escolher_proxima_porta(self) -> Optional[Dict[str, Any]]:
        portas = self.listar_portas_seriais(forcar=True)
        if not portas:
            return None
        return portas[self._idx_porta_rr % len(portas)]

    @staticmethod
    def _abrir_porta_sem_travar_reset(porta: str, baudrate: int) -> Any:
        ser = serial.Serial()
        ser.port = porta
        ser.baudrate = baudrate
        ser.timeout = 0.002
        ser.write_timeout = 0.20
        ser.xonxoff = False
        ser.rtscts = False
        ser.dsrdtr = False
        try:
            ser.dtr = False
            ser.rts = False
        except Exception:
            pass
        ser.open()

        if HAS_FCNTL:
            try:
                fcntl.flock(ser.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError as e:
                ser.close()
                raise RuntimeError(f"Porta {porta} já está em uso ({e})") from e

        try:
            ser.setDTR(False)
            ser.setRTS(False)
        except Exception:
            pass

        # Ativa modo low_latency no driver USB-Serial do Linux quando suportado
        try:
            tty_name = Path(porta).name
            lat_file = Path(f"/sys/bus/usb-serial/devices/{tty_name}/latency_timer")
            if lat_file.exists():
                lat_file.write_text("1\n", encoding="utf-8")
        except Exception:
            pass
        return ser

    def hard_reset_esp32(self) -> bool:
        if self._ser is None:
            return False
        try:
            with self._write_lock:
                self._ser.setDTR(False)
                self._ser.setRTS(True)
                time.sleep(0.10)
                self._ser.setRTS(False)
                self._ser.setDTR(False)
            # Aguarda boot completo do ESP32 + varredura inicial dos 8 LEDs (~600 ms)
            time.sleep(0.75)
            try:
                with self._write_lock:
                    self._ser.reset_input_buffer()
            except Exception:
                pass
            self._ultimo_init_s = time.monotonic()
            self.enviar_linha("\nSESSION_INIT")
            if self.on_msg_cb:
                self.on_msg_cb({"evento_serial": f"HardReset (DTR/RTS) enviado em {self.porta}!"})
            return True
        except Exception:
            return False

    def _fechar(self) -> None:
        if self._ser is not None:
            try:
                if HAS_FCNTL:
                    fcntl.flock(self._ser.fileno(), fcntl.LOCK_UN)
            except Exception:
                pass
            try:
                self._ser.close()
            except Exception:
                pass
            self._ser = None
        estava = self.conectado
        self.conectado = False
        self.telemetria_ativa = False
        self.porta = None
        if estava and self.on_msg_cb:
            self.on_msg_cb({"event": "USB_OFF"}, disconnected=True)

    def _processar_linha_recebida(self, linha: str) -> bool:
        if not linha:
            return False
        linha = linha.replace("\x00", "").strip()
        if not linha:
            return False
        if not linha.startswith("{"):
            idx_json = linha.find('{"')
            if idx_json > 0:
                linha = linha[idx_json:]
        if not linha.startswith("{"):
            self.raw_non_json.appendleft(f"[{time.strftime('%H:%M:%S')}] {linha[:120]}")
            if ("TESTE DIRETO DE LEDS" in linha or linha.startswith("[LED] Tecla") or linha.startswith("[OK] TODOS")):
                self.modo_leds_simples = True
                if not self.aviso_firmware_antigo:
                    self.aviso_firmware_antigo = True
                    if self.on_msg_cb:
                        self.on_msg_cb({"aviso_sketch_simples": linha})
            elif "ESP32 PRONTO! TESTE DE COMUNICACAO" in linha or linha.startswith("[HEARTBEAT #"):
                if not self.aviso_firmware_antigo:
                    self.aviso_firmware_antigo = True
                    if self.on_msg_cb:
                        self.on_msg_cb({"aviso_sketch_antigo": linha})
            return False

        try:
            dados = json.loads(linha)
        except json.JSONDecodeError:
            return False

        agora_mono = time.monotonic()
        t_chegada = time.perf_counter()
        self._ultimo_json_mono = agora_mono
        self.telemetria_ativa = True
        self.modo_leds_simples = False
        self.aviso_firmware_antigo = False
        self.raw_logs.appendleft(f"[{time.strftime('%H:%M:%S')}] {linha}")

        if dados.get("hb_mode") == "AUTO_INTERNO" and (agora_mono - self._ultimo_init_s > 0.8):
            self._ultimo_init_s = agora_mono
            self.enviar_linha("\nSESSION_INIT")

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
        return True

    def _loop_serial(self) -> None:
        buf_rx = bytearray()
        while self._running:
            if self._ser is None:
                buf_rx.clear()
                info_p = self._escolher_proxima_porta()
                if info_p is None:
                    time.sleep(1.2)
                    continue
                porta = info_p["device"]
                try:
                    ser = self._abrir_porta_sem_travar_reset(porta, self.baudrate)
                    self._ser = ser
                    self.porta = porta
                    self.conectado = True
                    self.telemetria_ativa = False
                    self.aviso_firmware_antigo = False
                    self.modo_leds_simples = False
                    self._resets_nesta_porta = 0
                    self._abertura_porta_mono = time.monotonic()
                    self._ultimo_json_mono = 0.0

                    t_drain = time.monotonic() + 0.10
                    while time.monotonic() < t_drain:
                        if not ser.read(4096):
                            break

                    self._ultimo_init_s = time.monotonic()
                    self.enviar_linha("\nSESSION_INIT")
                    if self.on_msg_cb:
                        self.on_msg_cb(
                            {"event": "USB_ON", "porta": porta, "descricao": f"{info_p['descricao']} ({info_p['vid_pid']})"},
                            connected=True,
                        )

                    t_inicio_probe = time.monotonic()
                    t_probe = t_inicio_probe + 0.95
                    reenviou_init = False
                    recebeu_json = False
                    while time.monotonic() < t_probe:
                        esperando_p = ser.in_waiting
                        chunk = ser.read(esperando_p if esperando_p > 0 else 1)
                        if chunk:
                            buf_rx.extend(chunk)
                            while b"\n" in buf_rx:
                                raw_l, _, resto = buf_rx.partition(b"\n")
                                buf_rx = bytearray(resto)
                                if self._processar_linha_recebida(raw_l.decode("utf-8", errors="ignore").strip()):
                                    recebeu_json = True
                            if recebeu_json:
                                break
                        if not reenviou_init and (time.monotonic() - t_inicio_probe) >= 0.62:
                            reenviou_init = True
                            self._ultimo_init_s = time.monotonic()
                            self.enviar_linha("\nSESSION_INIT")

                    if not recebeu_json and not self.modo_leds_simples:
                        self._resets_nesta_porta += 1
                        self.hard_reset_esp32()
                except Exception as e:
                    if self.on_msg_cb:
                        self.on_msg_cb({"evento_serial": f"Falha ao abrir {porta}: {e}"})
                    self._fechar()
                    self._idx_porta_rr += 1
                    time.sleep(1.5)
                    continue

            try:
                esperando = self._ser.in_waiting
                chunk = self._ser.read(esperando if esperando > 0 else 1)
                agora_m = time.monotonic()

                if chunk:
                    buf_rx.extend(chunk)
                    if len(buf_rx) > 16384:
                        buf_rx.clear()
                    while b"\n" in buf_rx:
                        raw_l, _, resto = buf_rx.partition(b"\n")
                        buf_rx = bytearray(resto)
                        self._processar_linha_recebida(raw_l.decode("utf-8", errors="ignore").strip())

                if self._ultimo_json_mono > 0 and (agora_m - self._ultimo_json_mono > 3.0):
                    self.telemetria_ativa = False

                sem_json_desde = agora_m - (self._ultimo_json_mono if self._ultimo_json_mono > 0 else self._abertura_porta_mono)
                if sem_json_desde > 4.0 and not self.modo_leds_simples:
                    todas = self.listar_portas_seriais(forcar=True)
                    if len(todas) > 1:
                        self._fechar()
                        self._idx_porta_rr += 1
                        time.sleep(0.2)
                        continue
                    elif self._resets_nesta_porta < 2:
                        self._resets_nesta_porta += 1
                        self._abertura_porta_mono = agora_m
                        self.hard_reset_esp32()
                    else:
                        # Reabre a porta serial limpa para nunca travar permanentemente sem resposta
                        self._fechar()
                        time.sleep(0.8)
                        continue

            except (OSError, AttributeError, serial.SerialException):
                self._fechar()
                time.sleep(1.0)

    def enviar_linha(self, linha: str) -> bool:
        if not self.conectado or self._ser is None:
            return False
        try:
            prefixo = "\n" if linha.startswith("\n") else ""
            with self._write_lock:
                self._ser.write((prefixo + linha.strip() + "\n").encode("utf-8"))
                self._ser.flush()
            return True
        except Exception:
            self._fechar()
            return False

    def preparar_espera_ack(self, seq_esperado: int) -> None:
        with self._ack_cond:
            self._acks.pop(seq_esperado, None)

    def aguardar_ack_preparado(
        self, seq_esperado: int, t0_perf: float, timeout_s: float = 0.35
    ) -> Tuple[Optional[Dict[str, Any]], float]:
        limite = t0_perf + timeout_s
        with self._ack_cond:
            while seq_esperado not in self._acks:
                rest = limite - time.perf_counter()
                if rest <= 0:
                    return None, round((time.perf_counter() - t0_perf) * 1000.0, 2)
                self._ack_cond.wait(timeout=rest)
            dados, t_fim = self._acks.pop(seq_esperado)
        return dados, round((t_fim - t0_perf) * 1000.0, 2)

    def enviar_e_aguardar(
        self, linha: str, seq_esperado: int, timeout_s: float = 0.35
    ) -> Tuple[Optional[Dict[str, Any]], float]:
        if not self.conectado:
            return None, 0.0
        self.preparar_espera_ack(seq_esperado)
        t0 = time.perf_counter()
        if not self.enviar_linha(linha):
            return None, 0.0
        return self.aguardar_ack_preparado(seq_esperado, t0, timeout_s=timeout_s)


# =============================================================================
# 5. COORDENADOR SD-WAN MULTI-INTERFACE REAL (CABO eth0 + CELULAR wlan0)
# =============================================================================
class CoordenadorBordaRPi:
    def __init__(
        self,
        habilitar_serial: bool = True,
        modo_selftest: bool = False,
        port_ctrl: int = 8095,
        port_vid: int = 8096,
    ) -> None:
        self.lock = threading.Lock()
        self._tx_seq_lock = threading.Lock()
        self.modo_selftest = modo_selftest
        self.monitor = MonitorRedeESistemaRPi(port_ctrl=port_ctrl, port_vid=port_vid)
        self.cam = GerenciadorCameraCelular(self.monitor)

        self.modo_rota = "ROTA_4_ASSIMETRICA"
        self.usar_wireguard = True
        self.emular_atraso_offshore = False
        self.degradar_rota1_4g = False
        self._failover_sdwan_ativo = False
        self.failover_fisico_cabo_para_wifi = False

        self.auto_protecao_video = True
        self._video_ja_esteve_vivo = False
        self._bloqueio_auto_video_ativo = False

        self.monitorar_link_occ = True
        self.occ_sessao_iniciada = False
        self.occ_tab_visivel = True
        self.ultimo_hb_occ_mono = time.monotonic()
        self.ip_occ_remoto = "aguardando navegador..."
        self.canal_occ_ativo = "--"
        self._occ_perdido_ativo = False

        self.falha_manual = "NONE"
        self.seq_atual = 1
        self.maior_seq = 0
        self.seq_drop = 0
        self._ultimo_cmd_esp_mono = 0.0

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
        self.ultimo_rtt_rota_ms = 0.0

        self.hist_rtt_cmd_ms: Deque[float] = collections.deque(maxlen=120)
        self.eventos: Deque[Dict[str, str]] = collections.deque(maxlen=25)

        self.bridge = ESP32Bridge(on_msg_cb=self._on_usb_msg)
        if habilitar_serial:
            self.bridge.iniciar()
            threading.Thread(target=self._loop_supervisao_hb, daemon=True).start()

        snap = self.monitor.snapshot(forcar_ips=True)
        self._log(
            "SDWAN_BOOT",
            f"Cabo({snap['cabo_iface']})={snap['cabo_ip'] or 'N/D'} | "
            f"Celular({snap['wifi_iface']})={snap['wifi_ip'] or 'N/D'} | "
            f"Câmera({snap['cam_usb_iface']})={snap['cam_usb_ip_celular'] or 'N/D'}",
        )

    def _log(self, tipo: str, msg: str) -> None:
        self.eventos.appendleft({"hora": time.strftime("%H:%M:%S"), "tipo": tipo, "msg": msg})

    def _resolver_rota_efetiva(self) -> Tuple[str, Dict[str, Any]]:
        if self.modo_rota == "AUTO_SDWAN":
            if self.degradar_rota1_4g or self.failover_fisico_cabo_para_wifi:
                return "ROTA_2", PERFIS_ROTAS["ROTA_2"]
            return "ROTA_4_ASSIMETRICA", PERFIS_ROTAS["ROTA_4_ASSIMETRICA"]
        chave = self.modo_rota if self.modo_rota in PERFIS_ROTAS else "ROTA_4_ASSIMETRICA"
        return chave, PERFIS_ROTAS[chave]

    def calcular_atraso_comando_s(self) -> Tuple[float, float, str]:
        chave_ef, perfil = self._resolver_rota_efetiva()
        if self.degradar_rota1_4g and chave_ef in ("ROTA_1", "ROTA_4_ASSIMETRICA"):
            if not self.emular_atraso_offshore:
                return 0.050, 185.0, chave_ef
            atraso_ms = 185.0 + random.uniform(-12.0, 18.0)
            return atraso_ms / 1000.0, round(atraso_ms, 1), chave_ef

        if not self.emular_atraso_offshore:
            return 0.0, 8.0, chave_ef

        ida = max(2.0, perfil["delay_cmd_ms"] + random.uniform(-perfil["jitter_cmd_ms"], perfil["jitter_cmd_ms"]))
        volta = max(2.0, perfil["delay_cmd_ms"] + random.uniform(-perfil["jitter_cmd_ms"], perfil["jitter_cmd_ms"]))
        total_ms = round(ida + volta, 2)
        return total_ms / 1000.0, total_ms, chave_ef

    def calcular_atraso_video_s(self) -> float:
        if not self.emular_atraso_offshore:
            return 0.0
        _, perfil = self._resolver_rota_efetiva()
        ms = max(0.0, perfil["delay_vid_ms"] + random.uniform(-0.5 * perfil["jitter_vid_ms"], 0.5 * perfil["jitter_vid_ms"]))
        return ms / 1000.0

    def registrar_heartbeat_occ(self, ip_cliente: str, visivel: Optional[bool] = None, via: str = "") -> None:
        with self.lock:
            agora = time.monotonic()
            primeira_vez = not self.occ_sessao_iniciada
            estava_perdido = self._occ_perdido_ativo
            estava_failover_fisico = self.failover_fisico_cabo_para_wifi
            self.occ_sessao_iniciada = True
            if visivel is not None:
                self.occ_tab_visivel = visivel
            self.ultimo_hb_occ_mono = agora
            self.ip_occ_remoto = ip_cliente
            if via:
                self.canal_occ_ativo = via
                if via == "WIFI_FAILOVER":
                    self.failover_fisico_cabo_para_wifi = True
                    if not estava_failover_fisico:
                        self._log("FAILOVER_FISICO", "Cabo RJ45 desconectado! Comandos migraram p/ Celular Satélite (wlan0)!")
                elif via in ("CABO", "WIREGUARD") and estava_failover_fisico:
                    self.failover_fisico_cabo_para_wifi = False
                    self._log("CABO_RESTAURADO", "Cabo Direto / WireGuard reconectado! Comandos voltaram p/ enlace primário.")
            self._occ_perdido_ativo = False
            if primeira_vez:
                self._log("OCC_ONLINE", f"Laptop Windows conectado ({ip_cliente}).")
            elif estava_perdido:
                self._log("OCC_RECONECTADO", f"Sinal do Laptop Windows ({ip_cliente}) restabelecido!")

    def _on_usb_msg(self, d: Dict[str, Any], connected: bool = False, disconnected: bool = False) -> None:
        with self.lock:
            if connected:
                self.seq_atual = 1
                self.maior_seq = 0
                self.falha_manual = "NONE"
                self.auth_revoked = False
                self.estado = 0
                self.estado_nome = "OCC_MACAE_NOMINAL"
                self._log("ESP32_PORTA", f"Porta {d.get('porta')} aberta ({d.get('descricao', '')})!")
            elif disconnected:
                self._log("ESP32_OFF", "Porta USB do ESP32 desconectada/fechada.")
            elif "evento_serial" in d:
                self._log("SERIAL_USB", str(d["evento_serial"]))
            elif "aviso_sketch_simples" in d:
                self._log("MODO_COMPAT", "ESP32 em modo simples W/A/S/D/Q/E.")
            elif "aviso_sketch_antigo" in d:
                self._log("AVISO_FIRMWARE", "ESP32 com sketch antigo de 1 LED! Grave esp32_rov_final.ino.")
            elif "depth_m" in d:
                if d.get("tipo") in ("BOOT_OK", "SESSION_OK"):
                    self._log("ESP32_JSON_OK", f"ESP32 sincronizado (`{d.get('tipo')}`)!")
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

    def _occ_esta_sem_comunicacao(self) -> Tuple[bool, float]:
        if not self.monitorar_link_occ or not self.occ_sessao_iniciada:
            return False, 0.0
        silencio_ms = round((time.monotonic() - self.ultimo_hb_occ_mono) * 1000.0, 0)
        limite_ms = 2600.0 if self.occ_tab_visivel else 8500.0
        return silencio_ms >= limite_ms, silencio_ms

    def _loop_supervisao_hb(self) -> None:
        while True:
            time.sleep(0.20)
            enviar_drop_imediato = False
            pular_hb_recente = False
            with self.lock:
                occ_caiu, silencio_occ_ms = self._occ_esta_sem_comunicacao()
                if occ_caiu and not self._occ_perdido_ativo:
                    self._occ_perdido_ativo = True
                    enviar_drop_imediato = True
                    self._log(
                        "ROTA8_ALERTA",
                        f"Todos os enlaces com Laptop Windows caíram ({int(silencio_occ_ms)} ms)! Acionando Rota 8!",
                    )

                if not self.bridge.conectado or self.bridge.modo_leds_simples:
                    continue

                if not enviar_drop_imediato and (
                    self.falha_manual in ("FAULT_CMD_ONLY", "FAULT_UMBILICAL_CUT") or occ_caiu
                ):
                    continue

                if not enviar_drop_imediato and (time.monotonic() - self._ultimo_cmd_esp_mono < 0.18):
                    pular_hb_recente = True

                vid_congelado = self._video_esta_congelado()
                if vid_congelado and not self._bloqueio_auto_video_ativo:
                    self._bloqueio_auto_video_ativo = True
                    self._log("VIDEO_WATCHDOG", "Câmera USB travou (> 650 ms)! Bloqueando avanço W no ESP32.")
                elif not vid_congelado and self._bloqueio_auto_video_ativo:
                    self._bloqueio_auto_video_ativo = False
                    self._log("VIDEO_OK", "Fluxo de câmera USB normalizado.")

                chave_ef, perfil = self._resolver_rota_efetiva()
                if self.degradar_rota1_4g and chave_ef in ("ROTA_1", "ROTA_4_ASSIMETRICA"):
                    rtt_hb = 260
                elif self.emular_atraso_offshore:
                    rtt_hb = int(round(perfil["delay_cmd_ms"] * 2.0))
                else:
                    rtt_hb = 8
                vid_ms = 1850 if vid_congelado else 45

            if enviar_drop_imediato:
                self.bridge.enviar_linha("FAULT_CMD_ONLY")
            elif not pular_hb_recente:
                with self._tx_seq_lock:
                    with self.lock:
                        self.seq_atual += 1
                        seq_hb = self.seq_atual
                        self.maior_seq = seq_hb
                    self.bridge.enviar_linha(f"HB:SEQ={seq_hb},RTT={rtt_hb},VID={vid_ms}")

    def aplicar_acao(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        acao = str(payload.get("action", "")).upper()

        if acao == "DETECT_USB_NET":
            snap = self.monitor.snapshot(forcar_ips=True)
            self.bridge.listar_portas_seriais(forcar=True)
            with self.lock:
                self._log(
                    "REDE_RPI",
                    f"Cabo({snap['cabo_iface']})={snap['cabo_ip'] or 'N/D'} | "
                    f"Celular({snap['wifi_iface']})={snap['wifi_ip'] or 'N/D'} | "
                    f"Câmera({snap['cam_usb_iface']})={snap['cam_usb_ip_celular'] or 'N/D'}",
                )
            return {"ok": True, **snap}

        if acao == "HARD_RESET_ESP32":
            ok = self.bridge.hard_reset_esp32()
            with self.lock:
                self.falha_manual = "NONE"
                self.auth_revoked = False
                self.estado = 0
                self.estado_nome = "OCC_MACAE_NOMINAL"
            return {"ok": ok, "porta": self.bridge.porta}

        if acao == "SET_ROUTE":
            with self.lock:
                novo_modo = str(payload.get("modo_rota", self.modo_rota)).upper()
                if novo_modo in ("ROTA_1", "ROTA_2", "ROTA_4_ASSIMETRICA", "AUTO_SDWAN"):
                    self.modo_rota = novo_modo
                if "usar_wireguard" in payload:
                    self.usar_wireguard = bool(payload["usar_wireguard"])
                if "emular_atraso_offshore" in payload:
                    self.emular_atraso_offshore = bool(payload["emular_atraso_offshore"])
                if "degradar_rota1_4g" in payload:
                    self.degradar_rota1_4g = bool(payload["degradar_rota1_4g"])
                if self.modo_rota != "AUTO_SDWAN":
                    self.failover_fisico_cabo_para_wifi = False
                chave_ef, perfil = self._resolver_rota_efetiva()
                self._failover_sdwan_ativo = (
                    self.modo_rota == "AUTO_SDWAN" and (self.degradar_rota1_4g or self.failover_fisico_cabo_para_wifi)
                )
                msg_modo = "Emulação Offshore" if self.emular_atraso_offshore else "Velocidade Física Real (0 ms)"
                if self._failover_sdwan_ativo:
                    self._log("SDWAN_FAILOVER", "Failover SD-WAN ativo na ROTA 2 (Celular Sem Fio)!")
                else:
                    self._log("SDWAN_ROTA", f"{perfil['nome_curto']} [{msg_modo}]")
            return {"ok": True, "modo_rota": self.modo_rota, "rota_efetiva": chave_ef}

        if acao == "RESET_STATS":
            with self.lock:
                self.hist_rtt_cmd_ms.clear()
                self._log("METRICAS", "Histórico de latência P50/P95 zerado pelo operador.")
            return {"ok": True}

        if acao == "SET_OCC_WATCHDOG":
            with self.lock:
                self.monitorar_link_occ = bool(payload.get("enabled", True))
                self.ultimo_hb_occ_mono = time.monotonic()
                self._occ_perdido_ativo = False
            return {"ok": True, "monitorar_link_occ": self.monitorar_link_occ}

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
                if nova == "NONE":
                    self.degradar_rota1_4g = False
                    self.failover_fisico_cabo_para_wifi = False
                    self._failover_sdwan_ativo = False
                elif nova == "FAULT_CMD_ONLY" and self.modo_selftest:
                    self.estado = 2
                    self.estado_nome = "FAILSAFE_ROTA8_RECUO"
                    self.auth_revoked = True
                    self.leds = {"W": 0, "A": 0, "S": 1, "D": 0, "Q": 0, "E": 0, "verde": 0, "vermelho": 1}
                self._log("FALHA" if nova != "NONE" else "LINK_OK", f"Modo de falha: {nova}")
                usb = self.bridge.conectado
            if usb:
                self.bridge.enviar_linha("LINK_OK" if nova == "NONE" else nova)
            return {"ok": True}

        if acao == "CONFIRM_RESUME":
            ack, _ = self.bridge.enviar_e_aguardar("CONFIRM_RESUME", -1, timeout_s=0.35)
            with self.lock:
                self.auth_revoked = False
                self.estado = 0
                self.estado_nome = "OCC_MACAE_NOMINAL"
                if self.modo_selftest:
                    self.leds = {"W": 0, "A": 0, "S": 0, "D": 0, "Q": 0, "E": 0, "verde": 1, "vermelho": 0}
                if ack:
                    self._sync_esp32(ack)
                self._log("RETOMADA", "CONFIRM_RESUME confirmado — autoridade devolvida ao OCC!")
            return {"ok": True}

        if acao == "INJECT_OLD_SEQ":
            with self.lock:
                seq_velho = max(1, self.maior_seq - 5)
                if self.modo_selftest and not self.bridge.conectado:
                    self.seq_drop += 1
                    self._log("SEQ_DROP", f"[SelfTest] Descartado SEQ obsoleto={seq_velho}")
                    return {"ok": True, "seq_drop": self.seq_drop}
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
            prev_client_rtt = payload.get("prev_client_rtt_ms")
            via_cmd = str(payload.get("via", ""))

            with self.lock:
                if via_cmd:
                    self.canal_occ_ativo = via_cmd
                if isinstance(prev_client_rtt, (int, float)) and 0.5 < float(prev_client_rtt) < 5000.0:
                    self.hist_rtt_cmd_ms.append(round(float(prev_client_rtt), 2))
                falha = self.falha_manual
                usb = self.bridge.conectado
                modo_simples = self.bridge.modo_leds_simples
                vid_cong = self._video_esta_congelado()
                if falha in ("FAULT_CMD_ONLY", "FAULT_UMBILICAL_CUT"):
                    return {
                        "ok": False, "seq": self.maior_seq, "origem": "BLOQUEADO",
                        "rtt_usb_ms": 0.0, "rtt_rota_ms": 0.0, "esp_proc_us": 0, "botao": botao,
                        "estado": self.estado, "auth_revoked": self.auth_revoked,
                        "output_acao": f"BLOQUEADO ({falha})", "leds": self.leds,
                    }
                atraso_s, rtt_wan_esp, chave_ef = self.calcular_atraso_comando_s()
                vid_ms = 1850 if vid_cong else 45

            sleep_antes = (atraso_s * 0.30) if (atraso_s > 0.001 and not self.modo_selftest) else 0.0
            if sleep_antes > 0.0:
                time.sleep(sleep_antes)

            rtt_rota_ms = round(atraso_s * 1000.0, 2)

            if usb and modo_simples:
                mapa_tecla = {
                    "CIMA": "W", "BAIXO": "S", "ESQUERDA": "A",
                    "DIREITA": "D", "SUBIR": "Q", "DESCER": "E", "PARAR": "0"
                }
                tecla_s = mapa_tecla.get(botao, "0")
                t0_s = time.perf_counter()
                if tecla_s != "0":
                    self.bridge.enviar_linha("0")
                self.bridge.enviar_linha(tecla_s)
                rtt_s = round((time.perf_counter() - t0_s) * 1000.0, 2)
                if atraso_s > 0.001 and not self.modo_selftest:
                    rest_s = atraso_s - sleep_antes - (rtt_s / 1000.0)
                    if rest_s > 0.001:
                        time.sleep(rest_s)
                with self.lock:
                    self._ultimo_cmd_esp_mono = time.monotonic()
                    self.seq_atual += 1
                    seq = self.seq_atual
                    self.maior_seq = seq
                    for k in ("W", "A", "S", "D", "Q", "E"):
                        self.leds[k] = 1 if k == tecla_s else 0
                    self.botao = botao
                    self.output_acao = f"LED {tecla_s} ACIONADO (MODO SIMPLES)"
                    return {
                        "ok": True, "seq": seq, "rota_efetiva": chave_ef,
                        "origem": "ESP32_MODO_SIMPLES", "rtt_usb_ms": rtt_s,
                        "rtt_rota_ms": rtt_rota_ms, "esp_proc_us": 100,
                        "botao": botao, "estado": 0, "auth_revoked": False,
                        "output_acao": self.output_acao, "leds": self.leds,
                    }

            if usb:
                rtt_serial_esp = max(int(round(rtt_wan_esp)), 260) if rtt_wan_esp > SLA_RTT_MAX_MS else int(round(rtt_wan_esp))
                with self._tx_seq_lock:
                    with self.lock:
                        self._ultimo_cmd_esp_mono = time.monotonic()
                        self.seq_atual += 1
                        seq = self.seq_atual
                        self.maior_seq = seq
                    self.bridge.preparar_espera_ack(seq)
                    t0_usb = time.perf_counter()
                    linha = (
                        f"CMD:SEQ={seq},BTN={botao},S={surge:.1f},W={sway:.1f},"
                        f"H={heave:.1f},Y={yaw:.1f},RTT={rtt_serial_esp},VID={vid_ms}"
                    )
                    enviou = self.bridge.enviar_linha(linha)

                ack, rtt_usb = (
                    self.bridge.aguardar_ack_preparado(seq, t0_usb, timeout_s=0.16)
                    if enviou else (None, 0.0)
                )

                # Se houve perda pontual ou dessincronizacao de SEQ, ressincroniza e reenvia 1x imediatamente
                if enviou and (ack is None or ack.get("tipo") == "SEQ_DROP"):
                    self.bridge.enviar_linha("\nSESSION_INIT")
                    time.sleep(0.025)
                    with self._tx_seq_lock:
                        with self.lock:
                            self._ultimo_cmd_esp_mono = time.monotonic()
                            self.seq_atual += 1
                            seq = self.seq_atual
                            self.maior_seq = seq
                        self.bridge.preparar_espera_ack(seq)
                        t0_usb = time.perf_counter()
                        linha_retry = (
                            f"CMD:SEQ={seq},BTN={botao},S={surge:.1f},W={sway:.1f},"
                            f"H={heave:.1f},Y={yaw:.1f},RTT={rtt_serial_esp},VID={vid_ms}"
                        )
                        enviou = self.bridge.enviar_linha(linha_retry)
                    ack, rtt_usb = (
                        self.bridge.aguardar_ack_preparado(seq, t0_usb, timeout_s=0.16)
                        if enviou else (None, 0.0)
                    )

                if atraso_s > 0.001 and not self.modo_selftest:
                    restante_s = atraso_s - sleep_antes - (rtt_usb / 1000.0)
                    if restante_s > 0.001:
                        time.sleep(restante_s)

                if ack is not None:
                    with self.lock:
                        self._sync_esp32(ack)
                        self.rtt_usb_ms = rtt_usb
                        self.ultimo_rtt_rota_ms = rtt_rota_ms
                        if prev_client_rtt is None:
                            self.hist_rtt_cmd_ms.append(round(rtt_usb + rtt_rota_ms, 2))
                        self._log(
                            "CMD_ACK",
                            f"[{chave_ef}] {botao} -> USB:{rtt_usb:.1f}ms"
                            + (f" + Rota:{rtt_rota_ms:.0f}ms" if rtt_rota_ms > 0 else "")
                            + f" -> {ack.get('output_acao')}",
                        )
                        return {
                            "ok": True, "seq": seq, "rota_efetiva": chave_ef,
                            "origem": "ESP32_USB_REAL", "rtt_usb_ms": rtt_usb,
                            "rtt_rota_ms": rtt_rota_ms, "esp_proc_us": ack.get("esp_proc_us", 0),
                            "botao": ack.get("botao", botao), "estado": ack.get("estado", self.estado),
                            "auth_revoked": ack.get("auth_revoked", self.auth_revoked),
                            "output_acao": ack.get("output_acao", ""), "pwm_us": ack.get("pwm", self.pwm_us),
                            "leds": ack.get("leds", self.leds),
                        }

                self.bridge.enviar_linha("\nSESSION_INIT")
                with self.lock:
                    ult_txt = self.bridge.raw_non_json[0] if self.bridge.raw_non_json else "sem bytes"
                    msg_diag = f"Porta {self.bridge.porta} sem ACK ({ult_txt}) — clique em Resetar ESP32."
                    self._log("SERIAL_TIMEOUT", msg_diag)
                    return {
                        "ok": False, "seq": seq, "rota_efetiva": chave_ef,
                        "origem": "SERIAL_SEM_RESPOSTA", "rtt_usb_ms": rtt_usb,
                        "rtt_rota_ms": rtt_rota_ms, "esp_proc_us": 0,
                        "botao": botao, "output_acao": msg_diag, "leds": self.leds,
                    }

            if self.modo_selftest:
                with self.lock:
                    self.seq_atual += 1
                    seq = self.seq_atual
                    self.maior_seq = seq
                    self.ultimo_rtt_rota_ms = rtt_rota_ms
                    rtt_sim = round(rtt_rota_ms + 3.8, 2)
                    self.hist_rtt_cmd_ms.append(rtt_sim)
                    if int(round(rtt_wan_esp)) > SLA_RTT_MAX_MS:
                        self.estado = 1
                        self.estado_nome = "DEGRADACAO_HOVER"
                    else:
                        self.leds["W"] = 1 if surge > 1 else 0
                    return {
                        "ok": True, "seq": seq, "rota_efetiva": chave_ef,
                        "origem": "SELFTEST_SIM", "rtt_usb_ms": 3.8,
                        "rtt_rota_ms": rtt_rota_ms, "esp_proc_us": 180,
                        "botao": botao, "estado": self.estado,
                        "auth_revoked": self.auth_revoked,
                        "output_acao": f"SIMULADO {botao}", "leds": self.leds,
                    }

            return {
                "ok": False, "seq": self.maior_seq, "rota_efetiva": chave_ef,
                "origem": "ESP32_DESCONECTADO", "rtt_usb_ms": 0.0,
                "rtt_rota_ms": rtt_rota_ms, "esp_proc_us": 0,
                "botao": botao, "output_acao": "ESP32 não encontrado em /dev/ttyUSB* no Raspberry Pi 3",
                "leds": self.leds,
            }

        return {"ok": False}

    def obter_estado(self) -> Dict[str, Any]:
        snap = self.monitor.snapshot()
        cam_info = self.cam.metricas()
        portas_usb = self.bridge.listar_portas_seriais(forcar=False)
        with self.lock:
            chave_ef, perfil = self._resolver_rota_efetiva()
            p50, p95 = calcular_p50_p95(list(self.hist_rtt_cmd_ms))
            occ_caiu, silencio_occ_ms = self._occ_esta_sem_comunicacao()
            cmd_delay_nom = round(perfil["delay_cmd_ms"] * 2.0, 0) if self.emular_atraso_offshore else 0.0
            vid_delay_nom = round(perfil["delay_vid_ms"], 0) if self.emular_atraso_offshore else 0.0

            return {
                "esp32_conectado": self.bridge.conectado,
                "esp32_telemetria_ativa": self.bridge.telemetria_ativa or self.bridge.modo_leds_simples,
                "esp32_porta": self.bridge.porta,
                "portas_seriais_rpi": portas_usb,
                "aviso_firmware_antigo": self.bridge.aviso_firmware_antigo,
                "modo_leds_simples": self.bridge.modo_leds_simples,
                "rtt_usb_ms": self.rtt_usb_ms,
                "ultimo_rtt_rota_ms": self.ultimo_rtt_rota_ms,
                "rtt_p50_ms": p50,
                "rtt_p95_ms": p95,
                "rtt_amostras": len(self.hist_rtt_cmd_ms),
                "esp_proc_us": self.esp_proc_us,
                "botao": self.botao,
                "output_acao": self.output_acao,
                "estado": self.estado,
                "estado_nome": self.estado_nome,
                "auth_revoked": self.auth_revoked,
                "falha_ativa": self.falha_manual,
                "modo_rota": self.modo_rota,
                "usar_wireguard": self.usar_wireguard,
                "rota_efetiva": chave_ef,
                "rota_nome": perfil["nome_curto"],
                "rota_descricao": perfil["descricao"],
                "rota_canal_cmd": perfil["canal_cmd"],
                "rota_canal_vid": perfil["canal_vid"],
                "rota_cmd_rtt_alvo_ms": cmd_delay_nom,
                "rota_vid_delay_alvo_ms": vid_delay_nom,
                "sla_rtt_ideal_ms": SLA_RTT_IDEAL_MS,
                "sla_rtt_max_ms": SLA_RTT_MAX_MS,
                "emular_atraso_offshore": self.emular_atraso_offshore,
                "degradar_rota1_4g": self.degradar_rota1_4g,
                "failover_fisico_ativo": self.failover_fisico_cabo_para_wifi,
                "failover_sdwan_ativo": (
                    self.modo_rota == "AUTO_SDWAN" and (self.degradar_rota1_4g or self.failover_fisico_cabo_para_wifi)
                ),
                "auto_protecao_video": self.auto_protecao_video,
                "monitorar_link_occ": self.monitorar_link_occ,
                "ip_occ_remoto": self.ip_occ_remoto,
                "canal_occ_ativo": self.canal_occ_ativo,
                "occ_tab_visivel": self.occ_tab_visivel,
                "silencio_occ_ms": silencio_occ_ms,
                "occ_link_perdido": occ_caiu,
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
                "raw_json": list(self.bridge.raw_logs)[:4],
                "raw_non_json": list(self.bridge.raw_non_json)[:4],
                **snap,
                **cam_info,
            }


# =============================================================================
# 6. SERVIDORES HTTP/1.1 KEEP-ALIVE + TCP_NODELAY + CORS MULTI-ROTA
# =============================================================================
COORD_GLOBAL: Optional[CoordenadorBordaRPi] = None
HTML_CACHE_BYTES: Optional[bytes] = None


class ThreadingRPiServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, server_address: Tuple[str, int], RequestHandlerClass: Any, qos_lowdelay: bool = False) -> None:
        self.qos_lowdelay = qos_lowdelay
        super().__init__(server_address, RequestHandlerClass)

    def server_bind(self) -> None:
        if self.qos_lowdelay:
            try:
                self.socket.setsockopt(socket.IPPROTO_IP, socket.IP_TOS, 0x10)
            except OSError:
                pass
        super().server_bind()


class ServidorBordaHTTPHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    disable_nagle_algorithm = True

    def log_message(self, format: str, *args: Any) -> None:
        return

    def _cors_headers(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Private-Network", "true")

    def _json(self, dados: Dict[str, Any], code: int = 200) -> None:
        b = json.dumps(dados, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self._cors_headers()
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self._cors_headers()
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self) -> None:
        assert COORD_GLOBAL is not None
        parsed = urllib.parse.urlparse(self.path)

        if parsed.path == "/api/state":
            qs = urllib.parse.parse_qs(parsed.query)
            if "occ_hb" in qs:
                vis_param = qs.get("vis", ["1"])[0]
                via_param = qs.get("via", [""])[0]
                COORD_GLOBAL.registrar_heartbeat_occ(self.client_address[0], visivel=(vis_param != "0"), via=via_param)
            self._json(COORD_GLOBAL.obter_estado())
            return

        if parsed.path == "/video_feed":
            self.close_connection = True
            self.send_response(200)
            self.send_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
            self.send_header("Pragma", "no-cache")
            self._cors_headers()
            self.send_header("Connection", "close")
            self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
            self.end_headers()
            ultimo_id = -1
            t_ult_envio = 0.0
            try:
                while COORD_GLOBAL.cam.ativo:
                    dt_env = time.monotonic() - t_ult_envio
                    if dt_env < 0.045:
                        time.sleep(0.045 - dt_env)
                    atraso_vid_s = COORD_GLOBAL.calcular_atraso_video_s()
                    jpeg, fid = COORD_GLOBAL.cam.obter_quadro_para_stream(ultimo_id, atraso_rota_s=atraso_vid_s)
                    if jpeg is None or fid == ultimo_id:
                        continue
                    ultimo_id = fid
                    t_ult_envio = time.monotonic()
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

        global HTML_CACHE_BYTES
        if HTML_CACHE_BYTES is None:
            html = Path(__file__).resolve().parent / "cockpit_occ_windows.html"
            if html.exists():
                HTML_CACHE_BYTES = html.read_bytes()
        if HTML_CACHE_BYTES is not None:
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Content-Length", str(len(HTML_CACHE_BYTES)))
            self.end_headers()
            self.wfile.write(HTML_CACHE_BYTES)
            return

        self._json({"ok": False, "erro": "cockpit_occ_windows.html não encontrado"}, code=404)

    def do_POST(self) -> None:
        assert COORD_GLOBAL is not None
        if not self.path.startswith("/api/action"):
            self._json({"ok": False, "erro": "rota inválida"}, code=404)
            return
        try:
            tam = int(self.headers.get("Content-Length", "0"))
            corpo = self.rfile.read(tam).decode("utf-8") if tam > 0 else "{}"
            payload = json.loads(corpo)
        except Exception as e:
            self._json({"ok": False, "erro": str(e)}, code=400)
            return
        via_cmd = str(payload.get("via", ""))
        COORD_GLOBAL.registrar_heartbeat_occ(self.client_address[0], visivel=True, via=via_cmd)
        self._json(COORD_GLOBAL.aplicar_acao(payload))


# =============================================================================
# 7. AUTOTESTE RÁPIDO (`--self-test`) E INICIALIZAÇÃO DO GATEWAY RPi 3
# =============================================================================
def executar_selftest() -> int:
    coord = CoordenadorBordaRPi(habilitar_serial=False, modo_selftest=True)
    snap = coord.obter_estado()
    for campo in ("cabo_iface", "wifi_iface", "wg_iface", "usar_wireguard", "cam_usb_iface", "sla_rtt_ideal_ms", "sla_rtt_max_ms"):
        assert campo in snap, f"Campo ausente: {campo}"
    assert snap["sla_rtt_ideal_ms"] == 100 and snap["sla_rtt_max_ms"] == 150

    for rota in ("ROTA_1", "ROTA_2", "ROTA_4_ASSIMETRICA"):
        r = coord.aplicar_acao({"action": "SET_ROUTE", "modo_rota": rota, "emular_atraso_offshore": True})
        assert r["ok"] and r["rota_efetiva"] == rota
        ack = coord.aplicar_acao({"action": "SEND_CMD", "botao": "CIMA", "surge": 45.0, "via": "CABO"})
        assert ack["ok"] and ack["rota_efetiva"] == rota
        alvo = coord.obter_estado()["rota_cmd_rtt_alvo_ms"]
        if rota in ("ROTA_1", "ROTA_4_ASSIMETRICA"):
            assert alvo <= 100
        else:
            assert alvo <= 150

    # Testa Failover físico Cabo -> Wi-Fi (Celular) em Auto SD-WAN
    coord.aplicar_acao({"action": "SET_ROUTE", "modo_rota": "AUTO_SDWAN"})
    coord.registrar_heartbeat_occ("192.168.43.5", visivel=True, via="WIFI_FAILOVER")
    st_fail = coord.obter_estado()
    assert st_fail["failover_fisico_ativo"] is True and st_fail["rota_efetiva"] == "ROTA_2"

    # Testa Rota 8 e Retomada explícita
    coord.aplicar_acao({"action": "SET_FAULT", "fault": "FAULT_CMD_ONLY"})
    assert coord.obter_estado()["estado"] == 2 and coord.obter_estado()["leds"]["S"] == 1
    coord.aplicar_acao({"action": "SET_FAULT", "fault": "NONE"})
    coord.aplicar_acao({"action": "CONFIRM_RESUME"})
    assert coord.obter_estado()["estado"] == 0 and coord.obter_estado()["auth_revoked"] is False

    print("[SELF-TEST OK] Tri-interface (Cabo eth0 + Celular wlan0 + Câmera usb0), Failover físico e Rota 8 validados!")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Servidor SD-WAN Tri-Interface (Cabo + Celular + Câmera)")
    parser.add_argument("--host", default="0.0.0.0", help="Endereço de escuta (padrão: 0.0.0.0)")
    parser.add_argument("--port", type=int, default=8095, help="Porta HTTP de Controle (padrão: 8095; Vídeo em port+1)")
    parser.add_argument("--self-test", action="store_true", help="Executa bateria rápida de autoteste e encerra")
    args = parser.parse_args()

    if args.self_test:
        return executar_selftest()

    global COORD_GLOBAL
    porta_ctrl_req = args.port
    porta_vid_req = args.port + 1
    COORD_GLOBAL = CoordenadorBordaRPi(habilitar_serial=True, port_ctrl=porta_ctrl_req, port_vid=porta_vid_req)
    time.sleep(0.30)

    srv_ctrl = ThreadingRPiServer((args.host, porta_ctrl_req), ServidorBordaHTTPHandler, qos_lowdelay=True)
    porta_ctrl = srv_ctrl.server_address[1]
    porta_video = porta_ctrl + 1
    srv_video: Optional[ThreadingRPiServer] = None
    try:
        srv_video = ThreadingRPiServer((args.host, porta_video), ServidorBordaHTTPHandler, qos_lowdelay=False)
        threading.Thread(target=srv_video.serve_forever, daemon=True).start()
    except OSError:
        porta_video = porta_ctrl

    COORD_GLOBAL.monitor.port_ctrl = porta_ctrl
    COORD_GLOBAL.monitor.port_vid = porta_video
    snap = COORD_GLOBAL.obter_estado()

    print("=" * 80, flush=True)
    print(" 🚢 GATEWAY SD-WAN MULTI-ROTA INICIADO NO RASPBERRY PI 3 (CABO + CELULAR + CÂMERA)", flush=True)
    print("=" * 80, flush=True)
    print(f" • CPU / Temp RPi3        : {snap['rpi_hostname']} | CPU {snap['rpi_cpu_pct']}% | {snap['rpi_temp_c']} °C", flush=True)
    print(f" • ROTA 1 CABO ({snap['cabo_iface']})    : {snap['cabo_ctrl_url'] or 'sem cabo conectado'}", flush=True)
    print(f" • TÚNEL WIREGUARD ({snap['wg_iface']}) : {snap['wg_ctrl_url'] or 'inativo (rode 04_configurar_wireguard.ps1)'} (MTU {snap['wg_mtu']})", flush=True)
    print(f" • ROTA 2 CELULAR ({snap['wifi_iface']}) : {snap['wifi_ctrl_url'] or 'sem Wi-Fi conectado'}", flush=True)
    print(f" • CÂMERA USB ({snap['cam_usb_iface']})     : Celular={snap['cam_usb_ip_celular'] or 'N/D'} | IP Webcam={snap['url_ip_webcam_sugerida']}", flush=True)
    print(f" • Porta Serial ESP32     : {snap['esp32_porta'] or 'aguardando /dev/ttyUSB*...'}", flush=True)
    print("=" * 80, flush=True)
    print(" Abra no navegador do Laptop Windows qualquer uma das URLs de Rota acima!", flush=True)

    try:
        srv_ctrl.serve_forever()
    except KeyboardInterrupt:
        print("\n[ENCERRANDO] Parando stream e fechando servidores...", flush=True)
    finally:
        COORD_GLOBAL.cam.parar()
        if srv_video is not None:
            srv_video.server_close()
        srv_ctrl.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
