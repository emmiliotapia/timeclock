# Hace que este servidor (Windows) tome su hora del NTP del cliente. Con Docker Desktop, los contenedores
# toman la hora de Windows: aquí es donde la hora se corrige; la pantalla "Relojes y hora" solo la revisa.
# Uso (PowerShell como administrador): .\instalacion\configurar_ntp.ps1 192.168.1.10 [otro ...]
param([Parameter(Mandatory = $true, ValueFromRemainingArguments = $true)][string[]]$Servidor)
$ErrorActionPreference = 'Stop'

$admin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
  [Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $admin) { Write-Error 'Abre PowerShell como administrador y vuelve a correr el script.' }
foreach ($s in $Servidor) {
  if ($s -notmatch '^[A-Za-z0-9.:-]{1,253}$') { Write-Error "Servidor invalido: $s" }
}

# 0x8 = modo cliente; sin él, algunos servidores NTP no responden a Windows
$lista = ($Servidor | ForEach-Object { "$_,0x8" }) -join ' '
Set-Service w32time -StartupType Automatic
Start-Service w32time -ErrorAction SilentlyContinue
w32tm /config /manualpeerlist:"$lista" /syncfromflags:manual /reliable:no /update | Out-Null
Restart-Service w32time
Start-Sleep -Seconds 2
w32tm /resync /force
w32tm /query /status
Write-Host "Listo: Windows usa $($Servidor -join ', ')"
Write-Host 'Con Docker Desktop, reinicia Docker si la hora de los contenedores no se corrige en unos minutos.'
Write-Host 'Después, en el checador: Relojes y hora -> Servidor de hora -> Probar y Guardar con el mismo servidor.'
