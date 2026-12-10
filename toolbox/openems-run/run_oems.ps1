$SKILL_VERSION = "3.0.0"
<#
 run_oems.ps1 - openEMS betigini octave-cli ile pencere acmadan calistirir.
 Kullanim: run_oems.ps1 <betik.m> [-Set "ad=deger;ad2=deger2"] [-TimeoutMin N] [-NoProgress] [-OemsRoot <klasor>]
 -OemsRoot: openEMS kok klasoru (varsayilan C:\openEMS = tek kurulum, v0.37.0). hyp2mat yok (T-008).
 Ilerleme (varsayilan acik, -NoProgress ile kapanir): kosu surerken openEMS enerji raporlari "[  12 s]  adim  2146   E = -20.30 dB"
   bicimiyle ekrana basilir; uyarim sonrasi son 5000 adimda <1 dB dusus varsa bir kez [UYARI] basilir.
 Cikis kodlari: 0 basari | 1 Octave hatasi | 2 betik yok / hatali -Set / ortam eksik | 124 zaman asimi
#>
param(
  [Parameter(Mandatory=$true, Position=0)][string]$Script,
  [string]$Set = "",
  [int]$TimeoutMin = 60,
  [switch]$NoProgress,
  [string]$OemsRoot = 'C:\openEMS'
)
$ErrorActionPreference = 'Stop'
$Progress = -not $NoProgress
[Threading.Thread]::CurrentThread.CurrentCulture = [Globalization.CultureInfo]::InvariantCulture   # nokta ondalik
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch {}
$Octave  = 'C:\Program Files\GNU Octave\Octave-10.3.0\mingw64\bin\octave-cli.exe'
$OemsRoot = $OemsRoot.TrimEnd('\')

if (-not (Test-Path $Octave))  { Write-Host "HATA: octave-cli yok: $Octave"; exit 2 }
if (-not (Test-Path (Join-Path $OemsRoot 'openEMS.exe'))) { Write-Host "HATA: openEMS yok: $OemsRoot\openEMS.exe"; exit 2 }
if (-not (Test-Path (Join-Path $OemsRoot 'matlab'))) { Write-Host "HATA: matlab arayuzu yok: $OemsRoot\matlab"; exit 2 }
# openEMS.exe banner'indan surum satiri (arguman yokken banner basip cikar)
$OemsVer = '?'
try {
  $vp = Start-Process -FilePath (Join-Path $OemsRoot 'openEMS.exe') -NoNewWindow -PassThru `
    -RedirectStandardOutput "$env:TEMP\oems_ver_$PID.txt" -RedirectStandardError "$env:TEMP\oems_ver_$PID.err"
  if (-not $vp.WaitForExit(15000)) { $vp.Kill() }
  $vl = Get-Content "$env:TEMP\oems_ver_$PID.txt","$env:TEMP\oems_ver_$PID.err" -ErrorAction SilentlyContinue | Select-String 'version' | Select-Object -First 1
  if ($vl) { $OemsVer = ($vl.Line -replace '^[\s|]+','').Trim() }
  Remove-Item "$env:TEMP\oems_ver_$PID.txt","$env:TEMP\oems_ver_$PID.err" -Force -ErrorAction SilentlyContinue
} catch {}
if (-not (Test-Path -LiteralPath $Script -PathType Leaf)) { Write-Host "HATA: betik yok: $Script"; exit 2 }
$ScriptFull = (Resolve-Path -LiteralPath $Script).Path
$ScriptDir  = Split-Path $ScriptFull -Parent
$ScriptName = [IO.Path]::GetFileNameWithoutExtension($ScriptFull)

# -Set ayristir: ad=deger;ad2=deger2  (ad gecerli degisken adi olmali)
$assign = @()
if ($Set.Trim() -ne "") {
  foreach ($p in ($Set -split ';')) {
    if ($p.Trim() -eq "") { continue }
    if ($p -notmatch '^\s*([A-Za-z_]\w*)\s*=\s*(.+?)\s*$') { Write-Host "HATA: gecersiz -Set parcasi: '$p' (beklenen ad=deger)"; exit 2 }
    $assign += "$($Matches[1]) = $($Matches[2]);"
  }
}

$LogDir = Join-Path $ScriptDir 'logs'
New-Item -ItemType Directory -Force $LogDir | Out-Null
$stamp = Get-Date -Format 'yyyyMMdd_HHmmss'
$Log   = Join-Path $LogDir "${ScriptName}_$stamp.log"
$Err   = Join-Path $LogDir "${ScriptName}_$stamp.err.tmp"
$Driver = Join-Path $LogDir "_driver_$stamp.m"

$q = { param($s) $s.Replace("'", "''") }
$drv = @"
fprintf('openEMS koku: %s\nopenEMS surumu: %s\n\n', '$(& $q $OemsRoot)', '$(& $q $OemsVer)');
addpath('$(& $q "$OemsRoot\matlab")');
headless = true;   % betikler grafik arac kitini buna gore secer
set(0,'defaultfigurevisible','off');
confirm_recursive_rmdir(false);
more off;
cd('$(& $q $ScriptDir)');
try
  $($assign -join "`n  ")
  run('$(& $q $ScriptFull)');
catch err
  fprintf('\nOCTAVE HATASI: %s\n', err.message);
  for k=1:numel(err.stack), fprintf('  at %s (%s:%d)\n', err.stack(k).name, err.stack(k).file, err.stack(k).line); end
  exit(1);
end
exit(0);
"@
Set-Content -Path $Driver -Value $drv -Encoding ASCII

$proc = Start-Process -FilePath $Octave -ArgumentList @('--no-gui','--norc','--quiet',"`"$Driver`"") `
  -WorkingDirectory $ScriptDir -NoNewWindow -PassThru -RedirectStandardOutput $Log -RedirectStandardError $Err
$null = $proc.Handle   # ExitCode icin handle onbellegi

# --- bekle; -Progress ile log'daki openEMS enerji satirlarini sade bicimde ekrana aktar ---
$deadline = (Get-Date).AddMinutes($TimeoutMin)
$pos = 0L; $buf = ''; $exc = $null; $hist = New-Object System.Collections.ArrayList; $warned = $false
function Show-Progress([string]$chunk) {
  foreach ($ln in ($chunk -split "`r?`n")) {
    if ($null -eq $script:exc -and $ln -match 'Excitation signal length is:\s*(\d+)\s*timesteps') {
      $script:exc = [int]$Matches[1]
      Write-Host ("[uyarim]  sinyal uzunlugu {0} adim (bu adimdan sonra enerji dusmeli)" -f $script:exc)
    }
    elseif ($ln -match '\[@\s*([^\]]+)\]\s*Timestep:\s*(\d+).*Energy:\s*~?\S+\s*\(\s*-\s*([\d.]+)\s*dB\)') {
      $t = $Matches[1].Trim(); $s = [int]$Matches[2]; $db = -[double]$Matches[3]
      $sec = 0; if ($t -match '(\d+)m') { $sec += 60*[int]$Matches[1] }; if ($t -match '(\d+)s') { $sec += [int]$Matches[1] }
      Write-Host ("[{0,6} s]  adim {1,8}   E = {2,7:F2} dB" -f $sec, $s, $db)
      [void]$script:hist.Add(@($s, $db))
      if ($script:exc -and -not $script:warned -and $s -gt $script:exc + 5000) {
        $old = $null; foreach ($p in $script:hist) { if ($p[0] -le $s - 5000 -and $p[0] -ge $script:exc) { $old = $p } }
        if ($old -and ($old[1] - $db) -lt 1.0) {
          Write-Host ("[UYARI] enerji kuyrugu yavas: son {0} adimda yalniz {1:F2} dB dustu (karar kullanicinin)" -f ($s - $old[0]), ($old[1] - $db))
          $script:warned = $true
        }
      }
    }
  }
}
function Read-NewLog {
  try {
    $fs = [IO.File]::Open($Log, 'Open', 'Read', 'ReadWrite')
    try {
      if ($fs.Length -gt $script:pos) {
        $fs.Seek($script:pos, 'Begin') | Out-Null
        $b = New-Object byte[] ($fs.Length - $script:pos); $n = $fs.Read($b, 0, $b.Length); $script:pos += $n
        $script:buf += [Text.Encoding]::UTF8.GetString($b, 0, $n)
        $cut = $script:buf.LastIndexOf("`n")
        if ($cut -ge 0) { $c = $script:buf.Substring(0, $cut); $script:buf = $script:buf.Substring($cut + 1); if ($Progress) { Show-Progress $c } }
      }
    } finally { $fs.Close() }
  } catch {}
}
$done = $false
while ($true) {
  if ($proc.WaitForExit(2000)) { $done = $true; break }
  Read-NewLog
  if ((Get-Date) -gt $deadline) { break }
}
Read-NewLog; if ($Progress -and $buf) { Show-Progress $buf }
if (-not $done) {
  Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue
  Get-Process openEMS -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
  $code = 124
  Add-Content $Log "`nZAMAN ASIMI: $TimeoutMin dk"
} else { $proc.WaitForExit(); $code = $proc.ExitCode }
if (Test-Path $Err) { $e = Get-Content $Err -Raw -Encoding UTF8; if ($e) { Add-Content $Log "`n--- stderr ---`n$e" -Encoding UTF8 }; Remove-Item $Err -Force }
Remove-Item $Driver -Force -ErrorAction SilentlyContinue

Write-Host "Log: $Log"
$lines = @(Get-Content $Log -Encoding UTF8)
$i = ($lines | Select-String -SimpleMatch '===== SONU' | Select-Object -First 1)
if ($i) {
  # SONUC blogu: baslik satirindan ilk bos satira kadar
  for ($k = $i.LineNumber - 1; $k -lt $lines.Count -and $lines[$k].Trim() -ne ''; $k++) { Write-Host $lines[$k] }
}
if ($code -ne 0) {
  $h = $lines | Select-String -SimpleMatch 'OCTAVE HATASI' | Select-Object -First 1
  if ($h) { $lines[($h.LineNumber-1)..([Math]::Min($h.LineNumber+3, $lines.Count-1))] | ForEach-Object { Write-Host $_ } }
  else { $lines | Select-Object -Last 15 | ForEach-Object { Write-Host $_ } }
}
Write-Host "Cikis kodu: $code"
exit $code
