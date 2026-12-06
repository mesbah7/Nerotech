; Inno Setup 6 script - compile with build_windows.bat after PyInstaller finishes.
#define MyAppName "Nerotech"
#define MyAppVersion "1.0.0"
#define MyAppExe "nerotech.exe"
#define MyPort "8000"

[Setup]
AppId={{B4D1A6C2-3E5F-4A7B-9C10-5E2D7A8F6B31}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
DefaultDirName={autopf}\{#MyAppName}
DisableProgramGroupPage=yes
OutputDir=..\installer_output
OutputBaseFilename=Nerotech-Setup-{#MyAppVersion}
Compression=lzma2
SolidCompression=yes
PrivilegesRequired=admin
ArchitecturesInstallIn64BitMode=x64compatible
WizardStyle=modern
SetupIconFile=..\assets\nerotech.ico
UninstallDisplayIcon={app}\{#MyAppExe}
UninstallDisplayName={#MyAppName}

[Files]
Source: "..\dist\nerotech\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "install-task.ps1"; DestDir: "{app}"; Flags: ignoreversion

[INI]
Filename: "{app}\Nerotech.url"; Section: "InternetShortcut"; Key: "URL"; String: "http://localhost:{#MyPort}"
Filename: "{app}\Nerotech.url"; Section: "InternetShortcut"; Key: "IconFile"; String: "{app}\{#MyAppExe}"
Filename: "{app}\Nerotech.url"; Section: "InternetShortcut"; Key: "IconIndex"; String: "0"

[Icons]
Name: "{autodesktop}\Nerotech"; Filename: "{app}\Nerotech.url"
Name: "{autoprograms}\Nerotech"; Filename: "{app}\Nerotech.url"

[Run]
; open the port on the local network, then start the server at every boot (as SYSTEM) and right now
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""Nerotech"""; Flags: runhidden
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall add rule name=""Nerotech"" dir=in action=allow protocol=TCP localport={#MyPort}"; Flags: runhidden
Filename: "{sys}\WindowsPowerShell\v1.0\powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\install-task.ps1"" -Exe ""{app}\{#MyAppExe}"""; Flags: runhidden; StatusMsg: "Starting the Nerotech server..."
Filename: "{app}\{#MyAppExe}"; Parameters: "--wait-open"; Description: "Open Nerotech now"; Flags: postinstall nowait skipifsilent

[Code]
procedure StopServer();
var
  rc: Integer;
begin
  Exec(ExpandConstant('{sys}\schtasks.exe'), '/End /TN "Nerotech Server"', '', SW_HIDE, ewWaitUntilTerminated, rc);
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /IM {#MyAppExe}', '', SW_HIDE, ewWaitUntilTerminated, rc);
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  StopServer();
  Result := '';
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  rc: Integer;
begin
  if CurUninstallStep = usUninstall then
  begin
    StopServer();
    Exec(ExpandConstant('{sys}\schtasks.exe'), '/Delete /TN "Nerotech Server" /F', '', SW_HIDE, ewWaitUntilTerminated, rc);
    Exec(ExpandConstant('{sys}\netsh.exe'), 'advfirewall firewall delete rule name="Nerotech"', '', SW_HIDE, ewWaitUntilTerminated, rc);
  end;
end;
