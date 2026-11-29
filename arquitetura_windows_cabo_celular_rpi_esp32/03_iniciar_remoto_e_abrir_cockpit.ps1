<#
.SYNOPSIS
  Sincroniza e inicia o servidor SD-WAN no Raspberry Pi 3 via SSH a partir do
  Laptop Windows e abre automaticamente o Cockpit no navegador padrao!
.EXAMPLE
  .\03_iniciar_remoto_e_abrir_cockpit.ps1 -RpiIp 192.168.50.2
#>
param(
    [string]$RpiUser = "artur",
    [string]$RpiIp = "",
    [int]$Porta = 8095
)

$ErrorActionPreference = "Stop"
$PastaLocal = Split-Path -Parent $MyInvocation.MyCommand.Path

if (-not $RpiIp) {
    foreach ($cand in @("192.168.50.2", "raspberrypi.local", "192.168.18.165")) {
        if (Test-Connection -ComputerName $cand -Count 1 -Quiet) {
            $RpiIp = $cand
            break
        }
    }
    if (-not $RpiIp) {
        $RpiIp = Read-Host "Digite o IP atual do Raspberry Pi 3 (ex.: 192.168.50.2 no Cabo ou IP no Hotspot Satelite)"
    }
}

$HostAbrir = if (Test-Connection -ComputerName "10.88.0.2" -Count 1 -Quiet) { "10.88.0.2" } else { $RpiIp }
$UrlCockpit = "http://${HostAbrir}:${Porta}"
Write-Host "=========================================================================" -ForegroundColor Cyan
Write-Host " Iniciando Gateway Cabo + WireGuard + Celular no RPi ($RpiUser@$RpiIp`:$Porta)" -ForegroundColor Cyan
Write-Host " Assim que o servidor subir, abrira: $UrlCockpit" -ForegroundColor Cyan
Write-Host "=========================================================================" -ForegroundColor Cyan

Write-Host "Sincronizando arquivos atualizados (servidor + painel + WireGuard) via Cabo/SSH..." -ForegroundColor DarkGray
$ArquivosSync = @(
    (Join-Path $PastaLocal "rpi_servidor_borda.py"),
    (Join-Path $PastaLocal "cockpit_occ_windows.html"),
    (Join-Path $PastaLocal "configurar_wireguard_rpi.sh"),
    (Join-Path $PastaLocal "wg_kernel_ctl.py")
)
scp @ArquivosSync "$RpiUser@${RpiIp}:~/rov_bancada/"

# Job em background espera o RPi responder HTTP na porta 8095 para abrir o navegador
$JobBrowser = Start-Job -ScriptBlock {
    param($Url)
    for ($i = 0; $i -lt 60; $i++) {
        try {
            $resp = Invoke-WebRequest -Uri "$Url/api/state" -TimeoutSec 1 -UseBasicParsing
            if ($resp.StatusCode -eq 200) {
                Start-Process $Url
                break
            }
        } catch {}
        Start-Sleep -Milliseconds 500
    }
} -ArgumentList $UrlCockpit

try {
    ssh -t "$RpiUser@$RpiIp" "sed -i 's/\r$//' ~/rov_bancada/rpi_servidor_borda.py && pkill -f '^python3.*rpi_servidor_borda' >/dev/null 2>&1 || true; python3 -u ~/rov_bancada/rpi_servidor_borda.py --port $Porta"
}
finally {
    Stop-Job $JobBrowser -ErrorAction SilentlyContinue
    Remove-Job $JobBrowser -Force -ErrorAction SilentlyContinue
}
