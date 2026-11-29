<#
.SYNOPSIS
  Instala e ativa automaticamente o Tunel VPN WireGuard fim a fim entre o
  Laptop Windows (OCC Macae: 10.88.0.1/24) e o Raspberry Pi 3 (Navio RSV: 10.88.0.2/24),
  com MTU = 1420 bytes (O_WG = 60 B), Split-Tunnel (sem afetar Wi-Fi/Internet) e
  controlador Netlink nativo do Kernel Linux no Raspberry Pi (100% offline!).

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File .\04_configurar_wireguard.ps1 -RpiIp 192.168.50.2
#>
param(
    [string]$RpiUser = "artur",
    [string]$RpiIp = "192.168.50.2",
    [switch]$ApenasWindows,
    [switch]$ApenasAtivarTunelLocal,
    [string]$CaminhoConfLocal = ""
)

$ErrorActionPreference = "Stop"
$PastaLocal = Split-Path -Parent $MyInvocation.MyCommand.Path
$WgExe = "C:\Program Files\WireGuard\wireguard.exe"
$WgCli = "C:\Program Files\WireGuard\wg.exe"

if ($ApenasAtivarTunelLocal) {
    if (-not (Test-Path $WgExe)) {
        Write-Host "[ERRO] WireGuard nao encontrado em $WgExe" -ForegroundColor Red
        exit 1
    }
    if (-not (Test-Path $CaminhoConfLocal)) {
        Write-Host "[ERRO] Arquivo de configuracao nao encontrado: $CaminhoConfLocal" -ForegroundColor Red
        exit 1
    }
    $DirProgData = "C:\ProgramData\WireGuard"
    New-Item -ItemType Directory -Force -Path $DirProgData | Out-Null
    $ConfSistema = Join-Path $DirProgData ([System.IO.Path]::GetFileName($CaminhoConfLocal))
    Copy-Item -Path $CaminhoConfLocal -Destination $ConfSistema -Force

    $NomeTunel = [System.IO.Path]::GetFileNameWithoutExtension($ConfSistema)
    $NomeSvc = "WireGuardTunnel`$$NomeTunel"
    $ErrorActionPreference = "Continue"
    if (Get-Service -Name $NomeSvc -ErrorAction SilentlyContinue) {
        & $WgExe /uninstalltunnelservice $NomeTunel
        Start-Sleep -Milliseconds 900
    }
    & $WgExe /installtunnelservice $ConfSistema
    Start-Sleep -Seconds 2
    exit 0
}

Write-Host "=========================================================================" -ForegroundColor Cyan
Write-Host " Configurando VPN WireGuard: OCC Windows (10.88.0.1) <-> RPi 3 (10.88.0.2)" -ForegroundColor Cyan
Write-Host " Criptografia ChaCha20-Poly1305 | Porta UDP 51820 | MTU Util 1420 bytes" -ForegroundColor Cyan
Write-Host "=========================================================================" -ForegroundColor Cyan

# 1. Garante WireGuard instalado no Windows
if (-not (Test-Path $WgExe)) {
    Write-Host "[1/4] Instalando cliente oficial WireGuard no Windows..." -ForegroundColor Yellow
    if (Get-Command winget -ErrorAction SilentlyContinue) {
        winget install --id WireGuard.WireGuard -e --accept-package-agreements --accept-source-agreements
    }
    if (-not (Test-Path $WgExe)) {
        $InstPath = Join-Path $env:TEMP "wireguard-installer.exe"
        Write-Host "Baixando instalador oficial do WireGuard..." -ForegroundColor Yellow
        Invoke-WebRequest -Uri "https://download.wireguard.com/windows-client/wireguard-installer.exe" -OutFile $InstPath -UseBasicParsing
        Start-Process -FilePath $InstPath -ArgumentList "/install /quiet" -Verb RunAs -Wait
    }
    if (-not (Test-Path $WgExe)) {
        throw "Nao foi possivel localizar $WgExe apos a instalacao."
    }
} else {
    Write-Host "[1/4] Cliente WireGuard ja instalado no Windows." -ForegroundColor Green
}

# 2. Gera ou reutiliza as chaves Curve25519 localmente no Windows
Write-Host "[2/4] Preparando chaves Curve25519 + PSK e arquivo rov_occ_windows.conf..." -ForegroundColor Cyan
$ConfLocal = Join-Path $PastaLocal "rov_occ_windows.conf"
$KeysJsonPath = Join-Path $PastaLocal ".wg_keys_cache.json"

if (Test-Path $KeysJsonPath) {
    $Keys = Get-Content $KeysJsonPath -Raw | ConvertFrom-Json
} else {
    $WinPriv = (& $WgCli genkey).Trim()
    $WinPub  = ($WinPriv | & $WgCli pubkey).Trim()
    $RpiPriv = (& $WgCli genkey).Trim()
    $RpiPub  = ($RpiPriv | & $WgCli pubkey).Trim()
    $RovPsk  = (& $WgCli genpsk).Trim()
    $Keys = [PSCustomObject]@{
        WinPriv = $WinPriv
        WinPub  = $WinPub
        RpiPriv = $RpiPriv
        RpiPub  = $RpiPub
        RovPsk  = $RovPsk
    }
    $Keys | ConvertTo-Json | Set-Content -Path $KeysJsonPath -Encoding UTF8
}

$ConteudoWinConf = @"
[Interface]
PrivateKey = $($Keys.WinPriv)
Address = 10.88.0.1/24
MTU = 1420

[Peer]
PublicKey = $($Keys.RpiPub)
PresharedKey = $($Keys.RovPsk)
Endpoint = ${RpiIp}:51820
AllowedIPs = 10.88.0.0/24
PersistentKeepalive = 15
"@
[System.IO.File]::WriteAllText($ConfLocal, ($ConteudoWinConf -replace "`r`n", "`n"))
Write-Host "[OK] Arquivo do cliente pronto localmente: $ConfLocal" -ForegroundColor Green

$KeysEnvTemp = Join-Path $env:TEMP "wg_rpi_keys.env"
$ConteudoKeysEnv = @"
RPI_PRIV='$($Keys.RpiPriv)'
RPI_PUB='$($Keys.RpiPub)'
WIN_PRIV='$($Keys.WinPriv)'
WIN_PUB='$($Keys.WinPub)'
ROV_PSK='$($Keys.RovPsk)'
"@
[System.IO.File]::WriteAllText($KeysEnvTemp, ($ConteudoKeysEnv -replace "`r`n", "`n"))

# 3. Envia controlador Netlink nativo + chaves para o Raspberry Pi 3 e sobe wg0
if (-not $ApenasWindows) {
    Write-Host "[3/4] Enviando controlador WireGuard nativo e ativando wg0 (10.88.0.2) no RPi 3..." -ForegroundColor Cyan
    $ScriptSh = Join-Path $PastaLocal "configurar_wireguard_rpi.sh"
    $CtlPy    = Join-Path $PastaLocal "wg_kernel_ctl.py"

    scp $ScriptSh $CtlPy $KeysEnvTemp "$RpiUser@${RpiIp}:rov_bancada/"
    Remove-Item $KeysEnvTemp -Force -ErrorAction SilentlyContinue

    ssh -t "$RpiUser@$RpiIp" "sed -i 's/\r$//' ~/rov_bancada/configurar_wireguard_rpi.sh ~/rov_bancada/wg_kernel_ctl.py && chmod +x ~/rov_bancada/configurar_wireguard_rpi.sh ~/rov_bancada/wg_kernel_ctl.py && sudo bash ~/rov_bancada/configurar_wireguard_rpi.sh $RpiIp $RpiUser"
    if ($LASTEXITCODE -ne 0) {
        throw "Falha ao ativar wg0 no Raspberry Pi 3 (codigo $LASTEXITCODE). Verifique a mensagem acima."
    }
} else {
    Remove-Item $KeysEnvTemp -Force -ErrorAction SilentlyContinue
    Write-Host "[3/4] Pulando etapa SSH (wg0 ja configurado no Raspberry Pi 3)." -ForegroundColor Green
}

# 4. Ativa o servico de tunel WireGuard no Windows
Write-Host "[4/4] Ativando servico do tunel 'rov_occ_windows' (10.88.0.1/24, MTU 1420) no Windows..." -ForegroundColor Cyan
$isAdmin = ([Security.Principal.WindowsPrincipal] [Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if ($isAdmin) {
    & $PSCommandPath -ApenasAtivarTunelLocal -CaminhoConfLocal $ConfLocal
} else {
    Start-Process powershell -Verb RunAs -Wait -ArgumentList "-NoProfile -ExecutionPolicy Bypass -File `"$PSCommandPath`" -ApenasAtivarTunelLocal -CaminhoConfLocal `"$ConfLocal`""
}

Write-Host ""
Write-Host "Testando conectividade criptografada fim a fim (10.88.0.1 -> 10.88.0.2)..." -ForegroundColor Cyan
Start-Sleep -Seconds 1
if (Test-Connection -ComputerName "10.88.0.2" -Count 3 -Quiet) {
    Write-Host "[SUCESSO] Tunel VPN WireGuard ATIVO e respondendo em 10.88.0.2 (MTU 1420)!" -ForegroundColor Green
    Write-Host "Painel Criptografado disponivel em: http://10.88.0.2:8095" -ForegroundColor Yellow
} else {
    Write-Host "[AVISO] Servico instalado! Caso o ping demore alguns segundos, abra o app WireGuard no Windows e confirme se 'rov_occ_windows' esta Ativo." -ForegroundColor Yellow
}
