# Build standalone OpenPod.exe for Windows using PyInstaller
# Usage: powershell -ExecutionPolicy Bypass -File .\scripts\build_exe.ps1

$ErrorActionPreference = "Continue"

$Python = if (Test-Path ".\.venv\Scripts\python.exe") { ".\.venv\Scripts\python.exe" } else { "python" }

Write-Host "Checking PyInstaller..." -ForegroundColor Cyan
$hasPyInstaller = & $Python -c "import importlib.util; print('1' if importlib.util.find_spec('PyInstaller') else '0')"
if ($hasPyInstaller.Trim() -ne "1") {
    Write-Host "Installing PyInstaller into current Python environment..." -ForegroundColor Yellow
    & $Python -m pip install pyinstaller
    if ($LASTEXITCODE -ne 0) {
        Write-Host "Failed to install PyInstaller." -ForegroundColor Red
        exit $LASTEXITCODE
    }
}

Write-Host "Building dist\OpenPod.exe..." -ForegroundColor Cyan
& $Python -m PyInstaller `
    --noconfirm `
    --clean `
    --onefile `
    --windowed `
    --name OpenPod `
    --paths src `
    --add-data "src\openpod\templates;openpod\templates" `
    src\openpod\gui\__main__.py

if ($LASTEXITCODE -ne 0) {
    Write-Host "Build failed with exit code $LASTEXITCODE." -ForegroundColor Red
    exit $LASTEXITCODE
}

Write-Host "Done! Standalone executable created at: dist\OpenPod.exe" -ForegroundColor Green
