; FaceGate Windows installer (Inno Setup 6)
; Build: iscc /DAppVersion=1.6.0 /DEdition=Standalone /DSourceDir=<packaged app dir> bundle\facegate-setup.iss
#ifndef AppVersion
  #define AppVersion "1.6.0"
#endif
#ifndef Edition
  #define Edition "AllInOne"
#endif
#ifndef SourceDir
  #define SourceDir "..\dist\FaceGate-win32-x64"
#endif

[Setup]
AppId={{6E7C2B1A-5F0D-4C7E-9A35-FACE6A7E0001}
AppName=FaceGate {#Edition}
AppVersion={#AppVersion}
AppPublisher=ConnextED
AppPublisherURL=https://connextedscan.lovable.app
AppSupportURL=https://connextedscan.lovable.app/guide
DefaultDirName={localappdata}\FaceGate
DefaultGroupName=FaceGate
PrivilegesRequired=lowest
DisableProgramGroupPage=yes
LicenseFile=license-th.txt
OutputDir=dist
OutputBaseFilename=FaceGate-{#Edition}-Setup-{#AppVersion}
SetupIconFile=
UninstallDisplayIcon={app}\FaceGate.exe
UninstallDisplayName=FaceGate {#Edition}
Compression=lzma2/fast
SolidCompression=no
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "สร้างไอคอนบนเดสก์ท็อป"; Flags: checkedonce
Name: "autostart"; Description: "เปิด FaceGate อัตโนมัติเมื่อเปิดเครื่อง"; Flags: checkedonce

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs; Excludes: "install.ps1,*FaceGate.bat"

[Icons]
Name: "{group}\FaceGate"; Filename: "{app}\FaceGate.exe"; WorkingDir: "{app}"
Name: "{group}\ถอนการติดตั้ง FaceGate"; Filename: "{uninstallexe}"
Name: "{userdesktop}\FaceGate"; Filename: "{app}\FaceGate.exe"; WorkingDir: "{app}"; Tasks: desktopicon
Name: "{userstartup}\FaceGate"; Filename: "{app}\FaceGate.exe"; WorkingDir: "{app}"; Tasks: autostart

[Run]
Filename: "{app}\FaceGate.exe"; Description: "เปิด FaceGate ตอนนี้"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: filesandordirs; Name: "{app}\resources\runtime\site\__pycache__"
