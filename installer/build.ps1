# 빌드 스크립트: 테스트 → PyInstaller → Inno Setup → SHA256 해시 파일
# 사용법 (프로젝트 루트에서):  powershell -ExecutionPolicy Bypass -File installer\build.ps1
# 버전은 src\poe2macro\__init__.py 의 __version__ 한 곳에서만 관리합니다.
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

$Version = (Select-String -Path "src\poe2macro\__init__.py" -Pattern '__version__\s*=\s*"([^"]+)"').Matches[0].Groups[1].Value
if (-not $Version) { throw "__version__ 을 찾지 못했습니다" }
Write-Host "== 버전 $Version =="

Write-Host "== 테스트 실행 =="
& $Py -m pytest -q
if ($LASTEXITCODE -ne 0) { throw "테스트 실패" }

Write-Host "== PyInstaller 빌드 =="
Remove-Item -Recurse -Force dist, build -ErrorAction SilentlyContinue
& $Py -m PyInstaller --noconfirm --clean --distpath dist --workpath build installer\poe2macro.spec
if ($LASTEXITCODE -ne 0) { throw "PyInstaller 실패" }

$Iscc = @(
    "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe",
    "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
    "$env:ProgramFiles\Inno Setup 6\ISCC.exe"
) | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $Iscc) { throw "Inno Setup 6 이 필요합니다: winget install JRSoftware.InnoSetup" }

Write-Host "== Inno Setup 컴파일 =="
Remove-Item -Recurse -Force installer\Output -ErrorAction SilentlyContinue
& $Iscc "/DAppVersion=$Version" installer\setup.iss
if ($LASTEXITCODE -ne 0) { throw "Inno Setup 실패" }

# 업데이트 기능이 받은 파일을 검증할 때 쓰는 해시 파일 (형식: <sha256>  <파일명>)
$Setup = Get-Item "installer\Output\POE2CraftMacro-Setup-$Version.exe"
$Hash = (Get-FileHash $Setup.FullName -Algorithm SHA256).Hash.ToLower()
[IO.File]::WriteAllText("$($Setup.FullName).sha256", "$Hash  $($Setup.Name)`n", (New-Object Text.UTF8Encoding $false))

Write-Host "완료: $($Setup.FullName)  ($([math]::Round($Setup.Length/1MB,1)) MB)"
Write-Host "SHA256: $Hash"
