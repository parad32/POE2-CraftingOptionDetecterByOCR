# GitHub Actions 전용: build.ps1 이 만든 설치파일로 GitHub Release 생성 (본문 형식은 release.ps1 과 같음)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$Repo = "parad32/POE2-CraftingOptionDetecterByOCR"

$Version = (Select-String -Path "src\poe2macro\__init__.py" -Pattern '__version__\s*=\s*"([^"]+)"').Matches[0].Groups[1].Value
$Tag = "v$Version"
if ($env:RELEASE_TAG -and $env:RELEASE_TAG -ne $Tag) { throw "태그($env:RELEASE_TAG)와 __version__($Tag)이 다릅니다" }

$Changelog = Get-Content CHANGELOG.md -Raw -Encoding UTF8
$Pattern = "(?ms)^## $([regex]::Escape($Tag))\b[^\n]*\n(.*?)(?=^## v|\z)"
$Match = [regex]::Match($Changelog, $Pattern)
if (-not $Match.Success -or -not $Match.Groups[1].Value.Trim()) { throw "CHANGELOG.md 에 '## $Tag' 섹션이 없습니다." }
$Notes = $Match.Groups[1].Value.Trim()
$Setup = "POE2CraftMacro-Setup-$Version.exe"

$Body = @"
### 다운로드
아래 **Assets**에서 **``$Setup``** 파일 **하나만** 받아 실행하세요.
- ``.sha256`` 파일과 ``Source code`` 는 받을 필요가 없습니다. (자동 업데이트 검증용 / 개발자용)
- 이미 설치되어 있다면 프로그램이 새 버전을 알려주고 자동으로 업데이트합니다.
- 게임 창에 입력이 안 되면 프로그램을 **관리자 권한으로 실행**하세요.

사용 설명서: [README](https://github.com/$Repo/blob/$Tag/README.md)

---
<!-- changelog -->
$Notes
"@
$NotesFile = Join-Path $env:RUNNER_TEMP "release-notes.md"
[IO.File]::WriteAllText($NotesFile, $Body, (New-Object Text.UTF8Encoding $false))

$Path = "installer\Output\$Setup"
gh release view $Tag --repo $Repo *> $null
if ($LASTEXITCODE -eq 0) {
    # GitHub 웹에서 릴리즈를 먼저 만든 경우: 설치파일을 올리고 본문·제목을 맞춘다
    gh release upload $Tag $Path "$Path.sha256" --repo $Repo --clobber
    if ($LASTEXITCODE -ne 0) { throw "gh release upload 실패" }
    gh release edit $Tag --repo $Repo --title "POE2 Craft Macro $Tag" --notes-file $NotesFile --draft=false --latest
    if ($LASTEXITCODE -ne 0) { throw "gh release edit 실패" }
} else {
    gh release create $Tag $Path "$Path.sha256" --repo $Repo --title "POE2 Craft Macro $Tag" --notes-file $NotesFile --latest
    if ($LASTEXITCODE -ne 0) { throw "gh release create 실패" }
}
Write-Host "릴리즈 완료: https://github.com/$Repo/releases/tag/$Tag"
