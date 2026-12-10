[Setup]
AppId=ImageBatchStudio
AppName=Image Batch Studio
AppVersion=8.0
DefaultDirName={localappdata}\Programs\ImageBatchStudio
DefaultGroupName=Image Batch Studio
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=installer
OutputBaseFilename=ImageBatchStudio_Setup
SetupIconFile=assets\ImageBatchStudio.ico
UninstallDisplayIcon={app}\ImageBatchStudio.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
[Files]
Source: "dist\ImageBatchStudio\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: unchecked
[Icons]
Name: "{group}\Image Batch Studio"; Filename: "{app}\ImageBatchStudio.exe"; WorkingDir: "{app}"
Name: "{autodesktop}\Image Batch Studio"; Filename: "{app}\ImageBatchStudio.exe"; WorkingDir: "{app}"; Tasks: desktopicon
[Run]
Filename: "{app}\ImageBatchStudio.exe"; Description: "Launch Image Batch Studio"; Flags: nowait postinstall skipifsilent
