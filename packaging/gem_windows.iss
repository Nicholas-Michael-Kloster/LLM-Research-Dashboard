[Setup]
AppId={{8C92F8E3-4E29-4C4C-9C8B-5D490F0A4425}
AppName=GEM: LLM Research Dashboard
AppVersion=1.4.0
AppPublisher=Nuclide Research
AppPublisherURL=https://www.nuclide-research.com/
AppSupportURL=https://github.com/Nicholas-Michael-Kloster/LLM-Research-Dashboard
DefaultDirName={autopf}\GEM-LLM-Research-Dashboard
DefaultGroupName=GEM LLM Research Dashboard
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ChangesEnvironment=yes
OutputDir=..\dist
OutputBaseFilename=GEM-Setup-Windows-x64
SetupIconFile=..\src\caustic\icons\gem-icon.ico
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "..\dist\GEM\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\GEM LLM Research Dashboard"; Filename: "{app}\GEM.exe"; IconFilename: "{app}\gem-icon.ico"
Name: "{autodesktop}\GEM LLM Research Dashboard"; Filename: "{app}\GEM.exe"; IconFilename: "{app}\gem-icon.ico"; Tasks: desktopicon

[Run]
Filename: "{app}\GEM.exe"; Description: "Launch GEM: LLM Research Dashboard"; Flags: nowait postinstall skipifsilent
