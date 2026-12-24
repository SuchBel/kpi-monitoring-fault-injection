# Creates the project's own .venv, installs pinned packages and checks that dbt-duckdb and
# Elementary work together on this machine. Output is also written to logs\setup.log.
param([switch]$Fresh)

$ErrorActionPreference = "Continue"
Set-Location -LiteralPath $PSScriptRoot
New-Item -ItemType Directory -Force "logs", "data\raw" | Out-Null
$log = Join-Path $PSScriptRoot "logs\setup.log"
Set-Content -Path $log -Value "setup started $(Get-Date -Format s)" -Encoding utf8
$env:PYTHONUTF8 = "1"

function Say([string]$text) {
    Write-Host $text
    Add-Content -Path $log -Value $text -Encoding utf8
}
function Run([string]$exe, [string[]]$arguments) {
    Say "> $exe $($arguments -join ' ')"
    & $exe @arguments 2>&1 | ForEach-Object { Say "$_" }
    if ($LASTEXITCODE -ne 0) {
        Say "FAILED (exit code $LASTEXITCODE). See logs\setup.log"
        exit 1
    }
}

$venv = Join-Path $PSScriptRoot ".venv"
$venvPython = Join-Path $venv "Scripts\python.exe"
if ($Fresh -and (Test-Path $venv)) { Say "Removing old .venv"; Remove-Item -Recurse -Force $venv }

if (-not (Test-Path $venvPython)) {
    # Elementary supports Python 3.10 to 3.13.
    $exe = $null; $pre = @()
    if (Get-Command py -ErrorAction SilentlyContinue) {
        foreach ($v in "3.12", "3.11", "3.10", "3.13") {
            & py "-$v" -c "import sys" 2>$null
            if ($LASTEXITCODE -eq 0) { $exe = "py"; $pre = @("-$v"); break }
        }
    }
    if (-not $exe) { $exe = "python" }
    Run $exe ($pre + @("-c", "import sys; print(sys.version); sys.exit(0 if (3,10) <= sys.version_info < (3,14) else 1)"))
    Run $exe ($pre + @("-m", "venv", $venv))
}

Run $venvPython @("-m", "pip", "install", "--upgrade", "pip", "--quiet")
Run $venvPython @("-m", "pip", "install", "-r", "requirements.txt", "--quiet")
Run $venvPython @("-m", "pip", "check")
Run (Join-Path $venv "Scripts\dbt.exe") @("deps", "--project-dir", "dbt", "--profiles-dir", "dbt")
Run $venvPython @("scripts\smoke_test.py")
Say "Setup finished: all checks passed."
