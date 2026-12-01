# 릴리즈 스크립트: 확인 → 빌드 → 태그 → 푸시 → GitHub Release 생성 (설치파일 + 해시 첨부)
# 사용법 (프로젝트 루트에서):  powershell -ExecutionPolicy Bypass -File installer\release.ps1
#
# 준비:
#   1. src\poe2macro\__init__.py 의 __version__ 올리기 (예: 1.1.0 → 1.1.1)
#   2. CHANGELOG.md 맨 위에 "## v1.1.1" 섹션으로 변경 내역 작성 (이 내용이 앱 업데이트 알림에 표시됨)
#   3. 변경사항 커밋 (작업 트리가 깨끗해야 진행)
#   4. gh 로그인 (최초 1회):  gh auth login
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$Repo = "parad32/POE2-CraftingOptionDetecterByOCR"

# 릴리즈 본문 = 다운로드 안내(모든 릴리즈 공통) + 마커 + CHANGELOG 내용
# 앱의 업데이트 알림은 마커(<!-- changelog -->) 아래만 표시합니다.
function Get-ReleaseBody([string]$Version, [string]$Notes) {
    $Setup = "POE2CraftMacro-Setup-$Version.exe"
    return @"
### 다운로드
아래 **Assets**에서 **``$Setup``** 파일 **하나만** 받아 실행하세요.
- ``.sha256`` 파일과 ``Source code`` 는 받을 필요가 없습니다. (자동 업데이트 검증용 / 개발자용)
- 이미 설치되어 있다면 프로그램이 새 버전을 알려주고 자동으로 업데이트합니다.
- 게임 창에 입력이 안 되면 프로그램을 **관리자 권한으로 실행**하세요.

사용 설명서: [README](https://github.com/$Repo/blob/v$Version/README.md)

---
<!-- changelog -->
$Notes
"@
}

$Gh = @("gh", "$env:ProgramFiles\GitHub CLI\gh.exe") | Where-Object { Get-Command $_ -ErrorAction SilentlyContinue } | Select-Object -First 1
if (-not $Gh) { throw "GitHub CLI(gh)가 필요합니다: winget install GitHub.cli" }
& $Gh auth status *> $null
if ($LASTEXITCODE -ne 0) { throw "gh 로그인이 필요합니다: gh auth login" }

$Version = (Select-String -Path "src\poe2macro\__init__.py" -Pattern '__version__\s*=\s*"([^"]+)"').Matches[0].Groups[1].Value
$Tag = "v$Version"
Write-Host "== 릴리즈 $Tag =="

# 1. 작업 트리 / 태그 / 변경 내역 확인
if (git status --porcelain) { throw "커밋하지 않은 변경사항이 있습니다. 먼저 커밋하세요." }
git fetch --tags --quiet
if (git tag --list $Tag) { throw "태그 $Tag 가 이미 있습니다. __version__ 을 올리세요." }

$Changelog = Get-Content CHANGELOG.md -Raw -Encoding UTF8
$Pattern = "(?ms)^## $([regex]::Escape($Tag))\b[^\n]*\n(.*?)(?=^## v|\z)"
$Match = [regex]::Match($Changelog, $Pattern)
if (-not $Match.Success -or -not $Match.Groups[1].Value.Trim()) { throw "CHANGELOG.md 에 '## $Tag' 섹션이 없습니다." }
$Notes = $Match.Groups[1].Value.Trim()
$NotesFile = Join-Path $env:TEMP "poe2macro-release-notes.md"
[IO.File]::WriteAllText($NotesFile, (Get-ReleaseBody $Version $Notes), (New-Object Text.UTF8Encoding $false))

# 2. 빌드 (테스트 포함)
powershell -ExecutionPolicy Bypass -File installer\build.ps1
if ($LASTEXITCODE -ne 0) { throw "빌드 실패" }
$Setup = "installer\Output\POE2CraftMacro-Setup-$Version.exe"
$Sha = "$Setup.sha256"

# 3. 태그 + 푸시
git tag -a $Tag -m "POE2 Craft Macro $Tag"
git push origin HEAD
git push origin $Tag

# 4. GitHub Release
& $Gh release create $Tag $Setup $Sha --title "POE2 Craft Macro $Tag" --notes-file $NotesFile --latest
if ($LASTEXITCODE -ne 0) { throw "gh release create 실패 (태그는 이미 푸시됨: 원인 해결 후 gh release create 만 다시 실행)" }
Write-Host "릴리즈 완료: https://github.com/parad32/POE2-CraftingOptionDetecterByOCR/releases/tag/$Tag"
