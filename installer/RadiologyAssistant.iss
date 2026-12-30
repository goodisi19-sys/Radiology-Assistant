; Stable per-user Inno Setup installer for version-in-place upgrades.
; AppId must NEVER change between versions.
; Personal database, learning history and glossary are stored in the user's
; Qt AppDataLocation, not in {app}; installer/uninstaller never touch them.
#ifndef AppVersion
  #define AppVersion "1.0.0"
#endif
[Setup]
AppId=goodisi19-sys.RadiologyAssistant
AppName=Radiology Assistant
AppVersion={#AppVersion}
AppPublisher=Radiology Assistant
SourceDir=..
DefaultDirName={localappdata}\Programs\RadiologyAssistant
DefaultGroupName=Radiology Assistant
UsePreviousAppDir=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64
Compression=lzma2
SolidCompression=yes
OutputDir=installer-out
OutputBaseFilename=RadiologyAssistant-Setup
UninstallDisplayIcon={app}\RadiologyAssistant.exe
CloseApplications=yes
RestartApplications=no
WizardStyle=modern
DisableProgramGroupPage=yes

[Files]
Source: "package\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{userprograms}\Radiology Assistant"; Filename: "{app}\RadiologyAssistant.exe"; WorkingDir: "{app}"
Name: "{userdesktop}\Radiology Assistant"; Filename: "{app}\RadiologyAssistant.exe"; Tasks: desktopicon; WorkingDir: "{app}"

[Tasks]
Name: "desktopicon"; Description: "Значок на рабочем столе"; GroupDescription: "Дополнительно:"; Flags: unchecked

[Run]
Filename: "{app}\RadiologyAssistant.exe"; Description: "Запустить Radiology Assistant"; Flags: nowait postinstall skipifsilent
