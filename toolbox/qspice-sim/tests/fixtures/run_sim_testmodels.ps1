# Test helper: loads only the Test-Models function from run_sim.ps1 (the script itself would start a run) and prints its problems.
#   powershell -NoProfile -File run_sim_testmodels.ps1 -Script <run_sim.ps1> -Cir <netlist>
param([string]$Script, [string]$Cir)
$ErrorActionPreference = 'Stop'
$ast = [Management.Automation.Language.Parser]::ParseFile($Script, [ref]$null, [ref]$null)
$fn = $ast.FindAll({ param($n) $n -is [Management.Automation.Language.FunctionDefinitionAst] -and $n.Name -eq 'Test-Models' }, $true) | Select-Object -First 1
Invoke-Expression $fn.Extent.Text
$p = @(Test-Models $Cir)
Write-Output "PROBLEMS=$($p.Count)"
$p | ForEach-Object { Write-Output "  $_" }
