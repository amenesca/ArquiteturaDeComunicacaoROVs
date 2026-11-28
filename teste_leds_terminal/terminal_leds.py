#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Terminal interativo simples para enviar letras (W, A, S, D, Q, E, V, R, T, 0, B)
diretamente para o ESP32 pela USB e ver as respostas do chip em tempo real.
"""

from __future__ import annotations

import sys
import threading
import time

import serial
import serial.tools.list_ports


def encontrar_porta() -> str | None:
    for p in serial.tools.list_ports.comports():
        dev = p.device or ""
        if any(k in dev for k in ("ttyUSB", "ttyACM")):
            return dev
    return None


def main() -> None:
    porta = sys.argv[1] if len(sys.argv) > 1 else encontrar_porta()
    if not porta:
        print("[ERRO] Nenhum ESP32 detectado em /dev/ttyUSB* ou /dev/ttyACM*.")
        sys.exit(1)

    print(f"[USB] Conectando em {porta} (115200 bps)...")
    ser = serial.Serial(porta, 115200, timeout=0.1)
    rodando = True

    def leitor() -> None:
        while rodando:
            try:
                linha = ser.readline().decode("utf-8", errors="ignore").rstrip()
                if linha:
                    print(f"\r{linha}\n> ", end="", flush=True)
            except Exception:
                break

    t = threading.Thread(target=leitor, daemon=True)
    t.start()
    time.sleep(0.3)

    print("\nDigite uma letra e aperte ENTER (ex.: w, a, s, d, q, e, v, r, t, 0, b). Digite 'sair' para fechar.")
    try:
        while True:
            cmd = input("> ").strip()
            if cmd.lower() in ("sair", "exit", "quit"):
                break
            if cmd:
                ser.write((cmd + "\n").encode("utf-8"))
                ser.flush()
    except (KeyboardInterrupt, EOFError):
        pass
    finally:
        rodando = False
        ser.close()
        print("\n[ENCERRADO] Conexão serial fechada.")


if __name__ == "__main__":
    main()
