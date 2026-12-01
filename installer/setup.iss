; Inno Setup 6 스크립트 — installer\build.ps1 에서 ISCC로 컴파일
; 버전은 build.ps1이 src/poe2macro/__init__.py 의 __version__ 을 읽어 /DAppVersion=… 으로 넘김
#define AppName "POE2 Craft Macro"
#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#define AppExe "POE2CraftMacro.exe"

[Setup]
AppId={{6E1B2C4A-9F3D-4B8E-A1C7-2D5F8E9B0A31}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=para32
AppPublisherURL=https://github.com/parad32/POE2-CraftingOptionDetecterByOCR
AppUpdatesURL=https://github.com/parad32/POE2-CraftingOptionDetecterByOCR/releases
DefaultDirName={localappdata}\Programs\POE2CraftMacro
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
; 사용자 폴더 설치 → 업데이트 때 관리자 권한(UAC) 창이 뜨지 않음
PrivilegesRequired=lowest
OutputDir=Output
OutputBaseFilename=POE2CraftMacro-Setup-{#AppVersion}
SetupIconFile=..\src\poe2macro\assets\icon.ico
UninstallDisplayIcon={app}\{#AppExe}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
; 실행 중인 프로그램이 있으면 닫고 설치 (자동 업데이트용)
CloseApplications=force
RestartApplications=no

[Languages]
Name: "korean"; MessagesFile: "compiler:Languages\Korean.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[InstallDelete]
; 이전 버전의 라이브러리가 남지 않도록 업데이트 전에 정리 (설정은 %APPDATA%에 있어 영향 없음)
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\POE2CraftMacro\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\THIRD_PARTY_NOTICES.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{group}\{cm:UninstallProgram,{#AppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
; 일반 설치: 마지막 화면의 '실행' 체크박스
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent
; 자동 업데이트(화면 없는 설치): 설치가 끝나면 바로 다시 실행
Filename: "{app}\{#AppExe}"; Flags: nowait; Check: WizardSilent
