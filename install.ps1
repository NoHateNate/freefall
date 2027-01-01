# Freefall Windows setup. Run from the repo folder:
#   powershell -ExecutionPolicy Bypass -File .\install.ps1
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

Write-Host "Freefall setup"

$python = $null
if (Get-Command py -ErrorAction SilentlyContinue) { $python = "py -3" }
elseif (Get-Command python -ErrorAction SilentlyContinue) { $python = "python" }
else {
    Write-Host "Python 3.10+ is required. Install from https://www.python.org/downloads/"
    Write-Host "Check 'Add python.exe to PATH', then run this script again."
    exit 1
}

if (-not (Test-Path ".\.venv\Scripts\python.exe")) {
    Write-Host "Creating virtual environment..."
    Invoke-Expression "$python -m venv .venv"
}

& .\.venv\Scripts\python.exe -m pip install --upgrade pip
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt

if (Get-Command ollama -ErrorAction SilentlyContinue) {
    Write-Host "Pulling default vision model qwen3-vl:8b ..."
    ollama pull qwen3-vl:8b
} else {
    Write-Host "Ollama was not found. Install it from https://ollama.com/download"
    Write-Host "Then run: ollama pull qwen3-vl:8b"
}

Write-Host "Setup finished. Double-click start.bat to launch Freefall."
