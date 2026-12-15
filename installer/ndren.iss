; Inno Setup 6 : ISCC installer\ndren.iss   ->   dist\GitNdren-Setup.exe
; Un seul fichier à distribuer : application + Git + moteur IA + modèle. Aucun téléchargement.
; Installation sans droits administrateur (dossier de l'utilisateur).
#define AppName "Git Ndren"
#define AppVersion "1.0.0"
#define AppPublisher "Tantely Orion"

[Setup]
AppId={{6F1C2B7A-5D0E-4C8B-9A31-NDREN0000001}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppPublisher}
AppCopyright=(c) 2026 Tantely Orion
SetupIconFile=..\assets\icon.ico
UninstallDisplayIcon={app}\GitNdren.exe
VersionInfoCompany={#AppPublisher}
VersionInfoDescription=Installateur de Git Ndren
VersionInfoVersion={#AppVersion}
LicenseFile=NOTICES.txt
DefaultDirName={autopf}\GitNdren
DefaultGroupName={#AppName}
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist
OutputBaseFilename=GitNdren-Setup
Compression=lzma2/fast
SolidCompression=no
DiskSpanning=no
WizardStyle=modern
DisableProgramGroupPage=yes
UninstallDisplayName={#AppName}

[Languages]
Name: "french"; MessagesFile: "compiler:Languages\French.isl"

[Tasks]
Name: "desktopicon"; Description: "Créer un raccourci sur le Bureau"; GroupDescription: "Raccourcis :"

[Files]
Source: "..\dist\GitNdren\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
Source: "..\build\assets\bin\*"; DestDir: "{app}\bin"; Flags: recursesubdirs ignoreversion
Source: "..\build\assets\git\*"; DestDir: "{app}\git"; Flags: recursesubdirs ignoreversion
Source: "NOTICES.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\build\assets\models\*.gguf"; DestDir: "{app}\models"; Flags: ignoreversion nocompression

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\GitNdren.exe"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\GitNdren.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\GitNdren.exe"; Description: "Lancer Git Ndren"; Flags: nowait postinstall skipifsilent
