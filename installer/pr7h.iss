; Paragon PR7-H installer (Inno Setup 6).
;   iscc /DAppVersion=0.1.0 installer\pr7h.iss      (after pyinstaller pr7h.spec has made dist\PR7-H)
;
; Per-user (no admin rights) into %LOCALAPPDATA%\Programs\PR7-H, with a Start menu entry; ticked by default,
; "Rename with PR7-H" on Explorer's right-click menu for files and folders, "Tag with PR7-H" for folders and music
; files (PR7-H --register: shell.py).
; --unregister on uninstall. Presets, the undo history and settings stay.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
; AppId is permanent: it's how a new version finds and upgrades the installed one. Never change it.
AppId={{3FA27636-2A77-4815-B2CF-00BABAAF7502}
AppName=Paragon PR7-H
AppVersion={#AppVersion}
AppVerName=Paragon PR7-H {#AppVersion}
AppPublisher=Paragon
VersionInfoVersion={#AppVersion}
PrivilegesRequired=lowest
DefaultDirName={autopf}\PR7-H
DefaultGroupName=Paragon PR7-H
DisableProgramGroupPage=yes
UsePreviousAppDir=yes
UsePreviousTasks=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir=..\dist
OutputBaseFilename=PR7-H-Setup-{#AppVersion}
SetupIconFile=..\pr7h\icons\app.ico
UninstallDisplayIcon={app}\PR7-H.exe
UninstallDisplayName=Paragon PR7-H
WizardStyle=modern
WizardImageFile=wizard-large-1x.bmp,wizard-large-2x.bmp
WizardSmallImageFile=wizard-small-1x.bmp,wizard-small-2x.bmp
Compression=lzma2/max
SolidCompression=yes
CloseApplications=yes
RestartApplications=no

[Tasks]
Name: "explorer"; Description: "Add ""Rename with PR7-H"" and ""Tag with PR7-H"" to Explorer's right-click menu"; GroupDescription: "Windows:"
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "..\dist\PR7-H\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"

[Icons]
Name: "{autoprograms}\Paragon PR7-H"; Filename: "{app}\PR7-H.exe"; Comment: "Batch renamer and media manager"
Name: "{autodesktop}\Paragon PR7-H"; Filename: "{app}\PR7-H.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\PR7-H.exe"; Parameters: "--register"; Flags: runhidden waituntilterminated; Tasks: explorer
Filename: "{app}\PR7-H.exe"; Parameters: "--unregister"; Flags: runhidden waituntilterminated; Tasks: not explorer
Filename: "{app}\PR7-H.exe"; Description: "{cm:LaunchProgram,Paragon PR7-H}"; Flags: nowait postinstall skipifsilent
; Updates (Check for Updates runs this installer with /SILENT /relaunch=1): start PR7-H again when done.
Filename: "{app}\PR7-H.exe"; Flags: nowait runasoriginaluser; Check: Relaunch

[UninstallRun]
Filename: "{app}\PR7-H.exe"; Parameters: "--unregister"; Flags: runhidden waituntilterminated; RunOnceId: "Unregister"

[Code]
// True only when the updater asked for it (/relaunch=1): normal and CI installs behave as before.
function Relaunch: Boolean;
begin
  Result := ExpandConstant('{param:relaunch|0}') = '1';
end;
