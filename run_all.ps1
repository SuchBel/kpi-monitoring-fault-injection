# Tests, benchmark, report and secrets scan. Output is also written to logs\run_all.log.
# The benchmark resumes after an interruption; -Fresh recomputes everything.
param(
    [int]$Seeds = 30,
    [int]$Workers = 0,
    [switch]$Fresh
)

$ErrorActionPreference = "Continue"
Set-Location -LiteralPath $PSScriptRoot
New-Item -ItemType Directory -Force "logs" | Out-Null
$log = Join-Path $PSScriptRoot "logs\run_all.log"
Set-Content -Path $log -Value "run_all started $(Get-Date -Format s), seeds $Seeds" -Encoding utf8
$env:PYTHONUTF8 = "1"
$env:PYTHONPATH = Join-Path $PSScriptRoot "src"

$python = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
$dbt = Join-Path $PSScriptRoot ".venv\Scripts\dbt.exe"
if (-not (Test-Path $python)) { Write-Host "No .venv yet: run .\setup.ps1 first."; exit 1 }

function Say([string]$text) {
    Write-Host $text
    Add-Content -Path $log -Value $text -Encoding utf8
}
function Run([string]$exe, [string[]]$arguments, [switch]$Optional) {
    Say "> $(Split-Path $exe -Leaf) $($arguments -join ' ')"
    & $exe @arguments 2>&1 | ForEach-Object { Say "$_" }
    if ($LASTEXITCODE -ne 0) {
        if ($Optional) { Say "(step reported a problem, exit code $LASTEXITCODE; continuing)" }
        else { Say "FAILED (exit code $LASTEXITCODE). See logs\run_all.log"; exit 1 }
    }
}

Run $dbt @("deps", "--project-dir", "dbt", "--profiles-dir", "dbt")
Run $python @("-m", "pytest", "-q", "-p", "no:cacheprovider", "--junitxml=logs\pytest.xml")
$bench = @("-m", "kpibench.run", "--seeds", "$Seeds")
if ($Workers -gt 0) { $bench += @("--workers", "$Workers") }
if ($Fresh) { $bench += "--fresh" }
Run $python $bench
Run $python @("-m", "kpibench.report")
Run $python @("scripts\edr_report.py") -Optional
Run $python @("scripts\secrets_scan.py") -Optional
Say "run_all finished $(Get-Date -Format s). Report: results\report.html"
