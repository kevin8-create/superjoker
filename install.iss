; Inno Setup 6.7 installer for superjoker. Does not touch user data.
#define MyAppName "superjoker"
#define MyAppVersion "1.0.0"
#define MyAppExeName "superjoker.exe"

[Setup]
AppId={{8F3C2A71-6B14-4E90-9C55-A1B2C3D4E5F6}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
DefaultDirName={localappdata}\Programs\superjoker
DefaultGroupName=superjoker
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=dist
OutputBaseFilename=superjoker-Setup-x64
Compression=lzma
SolidCompression=yes
WizardStyle=modern
SetupIconFile=superjoker.ico
AppPublisher=superjoker contributors
AppPublisherURL=https://github.com/kevin8-create/superjoker
AppSupportURL=https://github.com/kevin8-create/superjoker/issues
DisableWelcomePage=no
UninstallDisplayIcon={app}\{#MyAppExeName}
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes
UsePreviousAppDir=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional shortcuts:"; Flags: checkedonce
Name: "desktopwidget"; Description: "Create a desktop widget shortcut"; GroupDescription: "Additional shortcuts:"; Flags: checkedonce

[Files]
Source: "dist\superjoker\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autodesktop}\superjoker"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon
Name: "{autodesktop}\superjoker widget"; Filename: "{app}\{#MyAppExeName}"; Parameters: "--widget"; Tasks: desktopwidget
Name: "{group}\superjoker"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\superjoker widget"; Filename: "{app}\{#MyAppExeName}"; Parameters: "--widget"
Name: "{group}\Uninstall superjoker"; Filename: "{uninstallexe}"

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Launch superjoker"; Flags: nowait postinstall skipifsilent
