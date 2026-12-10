$SKILL_VERSION = "3.0.0"
<#
.SYNOPSIS
Windows PowerShell'den WSL2 (Ubuntu-22.04) uzerindeki AWS Palace cozucusunu bassiz calistirir.

.DESCRIPTION
Verilen Palace .json yapilandirma dosyasinin yolunu wslpath ile WSL yoluna cevirir,
hedef klasore gecer ve /home/kaan/palace/install/bin/palace ikilisini -np ile calistirir.
Ciktiyi hem ekrana hem de <config_klasoru>\logs\ altina kaydeder.

.EXAMPLE
powershell -NoProfile -ExecutionPolicy Bypass -File toolbox\palace\run_palace.ps1 path\to\model.json -Np 6
#>
param(
    [Parameter(Mandatory = $true, Position = 0)]
    [string]$Config,
    [int]$Np = 6,
    [string]$Distro = "Ubuntu-22.04",
    [string]$PalaceBin = "/home/kaan/palace/install/bin/palace",
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"

if (-not (Test-Path -LiteralPath $Config)) {
    Write-Error "Yapilandirma dosyasi bulunamadi: $Config"
    exit 2
}

$busy = Get-Process -ErrorAction SilentlyContinue | Where-Object {
    $_.ProcessName -match '^(openEMS|FastHenry2|ElmerSolver|pvbatch)$'
}
if ($busy) {
    $names = ($busy | ForEach-Object { "$($_.ProcessName)($($_.Id))" }) -join ", "
    Write-Error "Baska bir agir cozucu calisiyor ($names). Paralel kosu yasak (GEMINI.md)."
    exit 3
}

$resolved = (Resolve-Path -LiteralPath $Config).Path
$cfgDir = Split-Path -Parent $resolved
$cfgName = Split-Path -Leaf $resolved
$cfgBase = [System.IO.Path]::GetFileNameWithoutExtension($cfgName)

$logDir = Join-Path $cfgDir "logs"
if (-not (Test-Path -LiteralPath $logDir)) {
    New-Item -ItemType Directory -Path $logDir | Out-Null
}
$stamp = Get-Date -Format "yyyyMMdd_HHmmss"
$logFile = Join-Path $logDir "${cfgBase}_palace_${stamp}.log"

# Windows yolunu WSL yoluna cevir (tek tirnak kacisi olmadan slash normalizasyonu)
$fwdDir = $cfgDir -replace '\\', '/'
$wslDir = (& wsl -d $Distro -- wslpath -u "$fwdDir").Trim()
if ($LASTEXITCODE -ne 0 -or -not $wslDir) {
    Write-Error "wslpath donusumu basarisiz: $cfgDir"
    exit 2
}

$extraFlag = if ($DryRun) { "-dry-run " } else { "" }
$bashCmd = "cd '$wslDir' && '$PalaceBin' -np $Np ${extraFlag}'$cfgName'"

Write-Host "[palace] distro=$Distro np=$Np config=$resolved"
Write-Host "[palace] log=$logFile"

& wsl -d $Distro -- bash -lc $bashCmd 2>&1 | Tee-Object -FilePath $logFile
$rc = $LASTEXITCODE
exit $rc
