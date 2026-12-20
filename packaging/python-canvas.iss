; Inno Setup script for the Python Canvas installer on Windows.
;
; Build with:  iscc /DAppVersion=0.2.0 packaging\python-canvas.iss
; after PyInstaller has made "dist\Python Canvas" and the bundled Python has
; been copied into "dist\Python Canvas\runtime".
;
; The app installs for the current user only, so no administrator rights are
; needed. Uninstalling removes the app and its bundled Python, but never the
; learner's projects or settings.

#define AppName "Python Canvas"
#define AppExe "Python Canvas.exe"
#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{87D80D08-88EB-424B-AA10-530959F1DD69}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=Jameel Al-Badrani
AppPublisherURL=https://github.com/Jameel325/python-canvas
AppSupportURL=https://github.com/Jameel325/python-canvas/issues
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist
OutputBaseFilename=PythonCanvas-{#AppVersion}-Windows-Setup
SetupIconFile=..\assets\python-canvas.ico
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName}
LicenseFile=..\LICENSE
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "..\dist\{#AppName}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; Files the bundled Python creates while running (such as __pycache__
; folders) weren't installed by this installer, so remove them explicitly.
; Only the app's own folders are listed here: learners' projects live
; elsewhere and are never touched.
Type: filesandordirs; Name: "{app}\runtime"
Type: filesandordirs; Name: "{app}\_internal"
Type: dirifempty; Name: "{app}"
