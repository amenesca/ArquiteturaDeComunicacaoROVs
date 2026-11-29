<#
.SYNOPSIS
  Configura IP fixo (192.168.50.1/24) no Adaptador USB-RJ45 do Laptop Windows
  para ligacao direta por cabo no Raspberry Pi 3 (192.168.50.2/24).
  NAO define Gateway Padrao no cabo, mantendo o Wi-Fi do Celular Satelite 100% intacto!

  OBS.: Se voce ja rodou `configurar_cabo_direto_rpi.sh` com dnsmasq no Raspberry Pi 3,
  o adaptador USB-RJ45 ja recebe IP 192.168.50.x automaticamente sem precisar deste script!
  Use este script se preferir IP fixo permanente (192.168.50.1) no Windows.
#>
param(
    [string]$IpWindows = "192.168.50.1",
    [int]$Prefixo = 24
)

$ErrorActionPreference = "Stop"

$isAdmin = ([Security.Principal.WindowsPrincipal] [Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $isAdmin) {
    Write-Host "[AVISO] Abra o PowerShell como Administrador para fixar IP manual, OU use o DHCP automatico do Raspberry Pi 3 (zero Admin)!" -ForegroundColor Yellow
    exit 1
}

$candidatas = Get-NetAdapter | Where-Object {
    $_.InterfaceDescription -notmatch "Wi-Fi|Wireless|802\.11|Bluetooth|Virtual|TAP|Hyper-V|Loopback|Remote NDIS|RNDIS|Tethering" -and
    $_.Name -notmatch "Wi-Fi|Bluetooth"
}

$eth = $candidatas | Where-Object { $_.Status -eq "Up" } | Select-Object -First 1
if (-not $eth) {
    $eth = $candidatas | Select-Object -First 1
}

if (-not $eth) {
    Write-Host "[ERRO] Adaptador USB-RJ45 nao encontrado! Plugue o adaptador na porta USB do Windows e tente novamente." -ForegroundColor Red
    Get-NetAdapter | Format-Table Name, InterfaceDescription, Status, LinkSpeed -AutoSize
    exit 1
}

Write-Host "=== Configurando Adaptador USB-RJ45 '$($eth.Name)' ($($eth.InterfaceDescription)) ===" -ForegroundColor Cyan

Set-NetIPInterface -InterfaceIndex $eth.ifIndex -Dhcp Disabled -ErrorAction SilentlyContinue
Get-NetIPAddress -InterfaceIndex $eth.ifIndex -AddressFamily IPv4 -ErrorAction SilentlyContinue | Remove-NetIPAddress -Confirm:$false -ErrorAction SilentlyContinue
New-NetIPAddress -InterfaceIndex $eth.ifIndex -IPAddress $IpWindows -PrefixLength $Prefixo | Out-Null

Write-Host "[OK] Adaptador USB-RJ45 configurado com IP fixo $IpWindows/$Prefixo (sem Gateway -> Wi-Fi do Celular Satelite intacto!)." -ForegroundColor Green
Write-Host "No Raspberry Pi 3, certifique-se de ter rodado 1 vez: sudo bash ~/rov_bancada/configurar_cabo_direto_rpi.sh" -ForegroundColor Yellow
