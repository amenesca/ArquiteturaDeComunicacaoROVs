@echo off
chcp 65001 >nul
title Painel OCC Macae - Iniciando Gateway ROV no Raspberry Pi 3
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp003_iniciar_remoto_e_abrir_cockpit.ps1" %*
pause
