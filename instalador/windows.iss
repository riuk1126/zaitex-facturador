; Instalador de Windows (Inno Setup)
#ifndef MyVersion
  #define MyVersion "1.0.0"
#endif

[Setup]
ChangesAssociations=yes
CloseApplications=force
RestartApplications=no
AppId={{8E4B2C7A-5D1F-4A9B-9C3E-7A1B3C5D9E2F}
AppName=Zaitex Facturador
AppVersion={#MyVersion}
AppPublisher=Zaitex
DefaultDirName={autopf}\Zaitex Facturador
DefaultGroupName=Zaitex Facturador
DisableProgramGroupPage=yes
OutputDir=..\salida
OutputBaseFilename=Instalar-Zaitex-Facturador
SetupIconFile=icono.ico
UninstallDisplayIcon={app}\Zaitex Facturador.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
WizardImageFile=asistente_lateral.bmp
WizardSmallImageFile=asistente_pequena.bmp
PrivilegesRequiredOverridesAllowed=dialog

[Languages]
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "escritorio"; Description: "Crear un acceso directo en el escritorio"; GroupDescription: "Accesos directos:"

[Files]
Source: "..\dist\Zaitex Facturador\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "icono.ico"; DestDir: "{app}"; DestName: "zaitex-icono.ico"; Flags: ignoreversion

[Icons]
Name: "{group}\Zaitex Facturador"; Filename: "{app}\Zaitex Facturador.exe"; IconFilename: "{app}\zaitex-icono.ico"
Name: "{group}\Desinstalar Zaitex Facturador"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Zaitex Facturador"; Filename: "{app}\Zaitex Facturador.exe"; IconFilename: "{app}\zaitex-icono.ico"; Tasks: escritorio

[Run]
Filename: "{sys}\ie4uinit.exe"; Parameters: "-show"; Flags: runhidden skipifdoesntexist
Filename: "{app}\Zaitex Facturador.exe"; Description: "Abrir Zaitex Facturador"; Flags: nowait postinstall skipifsilent
Filename: "{app}\Zaitex Facturador.exe"; Flags: nowait runasoriginaluser; Check: WizardSilent
