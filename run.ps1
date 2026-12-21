# run.ps1 – quick launcher for SmartDoc in PowerShell
# Usage:   .\run.ps1 [command] [args]
# Examples:
#   .\run.ps1                              # activate venv, show help
#   .\run.ps1 doctor                       # check environment
#   .\run.ps1 benchmark -Count 5 -Seed 7   # run benchmark

param(
    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$Args
)

$ErrorActionPreference = "Stop"

# 1. Activate venv if not already active
if (-not $env:VIRTUAL_ENV) {
    $venvPath = Join-Path $PSScriptRoot ".venv\Scripts\Activate.ps1"
    if (-not (Test-Path $venvPath)) {
        Write-Host "✗ .venv not found. Create it with:" -ForegroundColor Red
        Write-Host "  python -m venv .venv" -ForegroundColor Yellow
        Write-Host "  .\.venv\Scripts\Activate.ps1" -ForegroundColor Yellow
        Write-Host "  pip install -e `".[dev]`"" -ForegroundColor Yellow
        exit 1
    }
    & $venvPath
}

# 2. Verify invoicebot is available
$invoicebot = Get-Command invoicebot -ErrorAction SilentlyContinue
if (-not $invoicebot) {
    Write-Host "✗ 'invoicebot' command not found in PATH." -ForegroundColor Red
    Write-Host "  Run: pip install -e `".[dev]`"" -ForegroundColor Yellow
    exit 1
}

# 3. Run command (or show help if no arguments)
if ($Args.Count -eq 0) {
    & invoicebot --help
} else {
    & invoicebot @Args
}