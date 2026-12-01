# 빌드 스크립트: 테스트 → PyInstaller → Inno Setup
# 사용법 (프로젝트 루트에서):  powershell -ExecutionPolicy Bypass -File installer\build.ps1
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$Py = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $Py)) {
    Write-Host "가상환경 생성 중..."
    python -m venv .venv
    & $Py -m pip install --upgrade pip
    & $Py -m pip install -e ".[dev]"
}

Write-Host "== 테스트 실행 =="
& $Py -m pytest -q
if ($LASTEXITCODE -ne 0) { throw "테스트 실패" }

Write-Host "== PyInstaller 빌드 =="
& $Py -m PyInstaller --noconfirm --clean --distpath dist --workpath build installer\poe2macro.spec
if ($LASTEXITCODE -ne 0) { throw "PyInstaller 실패" }

$Iscc = @(
    "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe",
    "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
    "$env:ProgramFiles\Inno Setup 6\ISCC.exe"
) | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $Iscc) { throw "Inno Setup 6 이 필요합니다: winget install JRSoftware.InnoSetup" }

Write-Host "== Inno Setup 컴파일 =="
& $Iscc installer\setup.iss
if ($LASTEXITCODE -ne 0) { throw "Inno Setup 실패" }

Get-ChildItem installer\Output\*.exe | ForEach-Object { Write-Host "완료: $($_.FullName)  ($([math]::Round($_.Length/1MB,1)) MB)" }
