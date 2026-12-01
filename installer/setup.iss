; Inno Setup 6 스크립트 — installer\build.ps1 에서 ISCC로 컴파일
#define AppName "POE2 Craft Macro"
#define AppVersion "1.0.0"
#define AppExe "POE2CraftMacro.exe"

[Setup]
AppId={{6E1B2C4A-9F3D-4B8E-A1C7-2D5F8E9B0A31}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=para32
DefaultDirName={localappdata}\Programs\POE2CraftMacro
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=Output
OutputBaseFilename=POE2CraftMacro-Setup-{#AppVersion}
SetupIconFile=..\src\poe2macro\assets\icon.ico
UninstallDisplayIcon={app}\{#AppExe}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "korean"; MessagesFile: "compiler:Languages\Korean.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "..\dist\POE2CraftMacro\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{group}\{cm:UninstallProgram,{#AppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent
