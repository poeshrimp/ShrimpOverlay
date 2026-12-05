; Inno Setup script for Shrimp Overlay.  Build:  ISCC.exe /DAppVersion=1.0.0 installer\ShrimpOverlay.iss
; (the GitHub release workflow does this for you, see RELEASING.md).
#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#define AppName "Shrimp Overlay"
#define AppExe "ShrimpOverlay.exe"
#define Repo "https://github.com/poeshrimp/ShrimpOverlay"

[Setup]
AppId={{9F2C6B1E-5C3A-4B7E-9D1A-6E0B7A4C2F31}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=poeshrimp
AppPublisherURL={#Repo}
AppSupportURL={#Repo}/issues
AppUpdatesURL={#Repo}/releases
DefaultDirName={localappdata}\Programs\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
DisableDirPage=auto
; per-user install: no administrator prompt, and the in-app updater can replace the files by itself
PrivilegesRequired=lowest
OutputDir=..\dist-installer
OutputBaseFilename=ShrimpOverlay-Setup-{#AppVersion}
SetupIconFile=..\assets\shrimp.ico
UninstallDisplayIcon={app}\{#AppExe}
; tells Explorer to refresh its icon cache after install / update, so shortcuts show a changed app icon
ChangesAssociations=yes
UninstallDisplayName={#AppName}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
; the app creates this mutex while it runs; Setup asks to close it (or, when silent, closes it) before replacing files
AppMutex=ShrimpOverlayPOE1
CloseApplications=yes
RestartApplications=no
; an update keeps the tasks chosen the first time
UsePreviousTasks=yes
VersionInfoVersion={#AppVersion}
VersionInfoProductName={#AppName}

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; Flags: unchecked
Name: "autostart"; Description: "Start {#AppName} when Windows starts"; Flags: unchecked
Name: "runasadmin"; Description: "Always run as administrator (only needed if the game itself runs as administrator)"; Flags: unchecked

[Files]
Source: "..\dist\ShrimpOverlay\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "ShrimpOverlay"; ValueData: """{app}\{#AppExe}"""; Flags: uninsdeletevalue; Tasks: autostart
Root: HKCU; Subkey: "Software\Microsoft\Windows NT\CurrentVersion\AppCompatFlags\Layers"; ValueType: string; ValueName: "{app}\{#AppExe}"; ValueData: "~ RUNASADMIN"; Flags: uninsdeletevalue; Tasks: runasadmin

[Run]
; normal install: offer to start it; silent install (= an automatic update): start it again without asking.
; shellexec so the "always run as administrator" choice is honoured (a plain start fails with "elevation required")
; Windows keeps the old exe icon cached for the same path: refresh the shell's icons (also on silent updates)
Filename: "{sys}\ie4uinit.exe"; Parameters: "-show"; Flags: runhidden waituntilterminated skipifdoesntexist
Filename: "{app}\{#AppExe}"; Description: "Start {#AppName}"; Flags: nowait postinstall skipifsilent shellexec
Filename: "{app}\{#AppExe}"; Flags: nowait skipifnotsilent shellexec

[UninstallDelete]
; settings, history and caches in %LOCALAPPDATA%\ShrimpOverlay-POE1 are deliberately kept (reinstalling picks them up)
Type: filesandordirs; Name: "{localappdata}\ShrimpOverlay-POE1\updates"
