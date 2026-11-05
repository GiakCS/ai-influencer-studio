# Avvia AI Influencer Studio Web sul PC (Windows PowerShell).
# Uso, dalla cartella web:   .\start.ps1
$ErrorActionPreference = "Stop"
$root = $PSScriptRoot
$backend = Join-Path $root "backend"
$frontend = Join-Path $root "frontend"

# 1. File di configurazione
$envFile = Join-Path $backend ".env"
if (-not (Test-Path $envFile)) {
    Copy-Item (Join-Path $backend ".env.example") $envFile
    $bytes = New-Object byte[] 48
    [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
    $secret = [Convert]::ToBase64String($bytes)
    (Get-Content $envFile) -replace '^JWT_SECRET=$', "JWT_SECRET=$secret" | Set-Content $envFile
    Write-Host "Creato backend\.env: inserisci le tue chiavi e rilancia .\start.ps1" -ForegroundColor Yellow
    notepad $envFile
    exit 0
}

# 2. Ambiente Python
$venv = Join-Path $backend ".venv"
$python = Join-Path $venv "Scripts\python.exe"
if (-not (Test-Path $python)) {
    Write-Host "Creo l'ambiente Python..."
    # 3.12: le librerie (Pillow) non hanno ancora versioni pronte per Python 3.15
    py -3.12 -m venv $venv
}
& $python -m pip install --quiet --disable-pip-version-check -r (Join-Path $backend "requirements.txt")
if ($LASTEXITCODE -ne 0) {
    Write-Host "Installazione delle librerie fallita (vedi errore sopra)." -ForegroundColor Red
    exit 1
}

# 3. Sito (compilato una volta; ricompila se cambiano i file in src)
$dist = Join-Path $frontend "dist\index.html"
$newest = Get-ChildItem (Join-Path $frontend "src") -Recurse -File | Sort-Object LastWriteTime -Descending | Select-Object -First 1
if (-not (Test-Path $dist) -or $newest.LastWriteTime -gt (Get-Item $dist).LastWriteTime) {
    Write-Host "Compilo il sito..."
    Push-Location $frontend
    npm install --silent
    npm run build
    Pop-Location
}

# 4. Avvio
Write-Host ""
Write-Host "Studio pronto: apri http://localhost:8000  (Ctrl+C per fermare)" -ForegroundColor Green
Push-Location $backend
& $python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
Pop-Location
