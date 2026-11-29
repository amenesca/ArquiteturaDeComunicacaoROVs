<#
.SYNOPSIS
  Envia todos os arquivos atualizados do Laptop Windows para o Raspberry Pi 3
  e ja deixa o IP do Cabo Direto (192.168.50.2) configurado no Raspberry Pi!
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File .\02_enviar_para_raspberry.ps1
#>
param(
    [string]$RpiUser = "artur",
    [string]$RpiIp = ""
)

$ErrorActionPreference = "Stop"
$PastaLocal = Split-Path -Parent $MyInvocation.MyCommand.Path

if (-not $RpiIp) {
    foreach ($cand in @("192.168.50.2", "raspberrypi.local", "192.168.18.165")) {
        Write-Host "Procurando Raspberry Pi 3 em $cand ..." -ForegroundColor DarkGray
        if (Test-Connection -ComputerName $cand -Count 1 -Quiet) {
            $RpiIp = $cand
            break
        }
    }
    if (-not $RpiIp) {
        $RpiIp = Read-Host "Digite o IP atual do Raspberry Pi 3 (ex.: IP no Hotspot do Celular Satelite ou 192.168.50.2)"
    }
}

Write-Host "=========================================================================" -ForegroundColor Cyan
Write-Host " Enviando Projeto Cabo + Satelite + Camera para $RpiUser@$RpiIp`:~/rov_bancada" -ForegroundColor Cyan
Write-Host "=========================================================================" -ForegroundColor Cyan

ssh "$RpiUser@$RpiIp" "mkdir -p ~/rov_bancada"

$NomesArquivos = @(
    "rpi_servidor_borda.py",
    "cockpit_occ_windows.html",
    "configurar_cabo_direto_rpi.sh",
    "configurar_wireguard_rpi.sh",
    "wg_kernel_ctl.py",
    "configurar_tc_netem_rpi.sh",
    "ARQUITETURA_CABO_CELULAR_WINDOWS.md",
    "GLOSSARIO_DIDATICO_SIGLAS_E_TERMOS.md"
)

$Arquivos = @()
foreach ($nome in $NomesArquivos) {
    $caminho = Join-Path $PastaLocal $nome
    if (Test-Path $caminho) { $Arquivos += $caminho }
}

scp @Arquivos "$RpiUser@${RpiIp}:~/rov_bancada/"

ssh -t "$RpiUser@$RpiIp" "sed -i 's/\r$//' ~/rov_bancada/*.sh ~/rov_bancada/rpi_servidor_borda.py && chmod +x ~/rov_bancada/rpi_servidor_borda.py ~/rov_bancada/*.sh && sudo bash ~/rov_bancada/configurar_cabo_direto_rpi.sh"

Write-Host ""
Write-Host "[OK] Tudo instalado e Cabo Direto (192.168.50.2) configurado no Raspberry Pi 3!" -ForegroundColor Green
Write-Host "Agora basta dar dois cliques em INICIAR_PAINEL_WINDOWS.bat ou rodar:" -ForegroundColor Yellow
Write-Host "  powershell -ExecutionPolicy Bypass -File .\03_iniciar_remoto_e_abrir_cockpit.ps1" -ForegroundColor Yellow
