$ErrorActionPreference = "Continue"
Set-Location -LiteralPath $PSScriptRoot
$python = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) { Write-Host "No .venv yet: run .\setup.ps1 first."; exit 1 }
New-Item -ItemType Directory -Force "logs" | Out-Null
$env:PYTHONUTF8 = "1"
& $python -m pytest tests -q --junitxml=logs\pytest.xml
exit $LASTEXITCODE
