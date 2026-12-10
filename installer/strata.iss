; STRATA installer (Inno Setup 6) - per-user install, no administrator rights.
; Built by the GitHub workflow: ISCC /DAppVersion=x.y.z installer\strata.iss
#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{3C1F7A52-9B4E-4D0B-8E2A-6F5D2C8B1A47}
AppName=STRATA
AppVersion={#AppVersion}
AppPublisher=Fabian Fuchs (Cross-Tell)
AppPublisherURL=https://github.com/FuchyBe/STRATA
AppSupportURL=https://discord.gg/DM8kzF3gJE
AppComments=U-2 missions for Mission Hub by Miltech Simulations (MSFS 2024) - BETA
DefaultDirName={localappdata}\Programs\STRATA
DefaultGroupName=STRATA
PrivilegesRequired=lowest
DisableProgramGroupPage=yes
OutputDir=..\dist
OutputBaseFilename=STRATA_setup
SetupIconFile=..\web\icon.ico
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes
UninstallDisplayIcon={app}\STRATA.exe
LicenseFile=..\LICENSE

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
; The PyInstaller folder (--onedir). User data goes to %LOCALAPPDATA%\STRATA and is never touched.
Source: "..\dist\STRATA\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\STRATA"; Filename: "{app}\STRATA.exe"
Name: "{group}\{cm:UninstallProgram,STRATA}"; Filename: "{uninstallexe}"
Name: "{userdesktop}\STRATA"; Filename: "{app}\STRATA.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\STRATA.exe"; Description: "{cm:LaunchProgram,STRATA}"; Flags: nowait postinstall skipifsilent
; Silent update started from STRATA: relaunch
Filename: "{app}\STRATA.exe"; Flags: nowait; Check: WizardSilent and RelaunchWanted

[Code]
function RelaunchWanted: Boolean;
begin
  Result := ExpandConstant('{param:RELAUNCH|0}') = '1';
end;
