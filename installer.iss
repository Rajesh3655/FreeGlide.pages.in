[Setup]
AppId=FreeglideDesktop
AppName=Freeglide
AppVersion=1.1.7
DefaultDirName={localappdata}\Programs\Freeglide
DefaultGroupName=Freeglide
PrivilegesRequired=lowest
Uninstallable=not Portable
CreateUninstallRegKey=not Portable
CloseApplications=force
RestartApplications=no
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
DisableProgramGroupPage=yes
DisableDirPage=yes
WizardStyle=modern
SetupIconFile=glide\assets\Freeglide.ico
UninstallDisplayIcon={app}\Freeglide.exe
OutputDir=dist
OutputBaseFilename=Freeglide-Setup-1.1.7
Compression=lzma2/max
SolidCompression=yes

[Files]
Source: "dist\latest\Freeglide\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "README.md"; DestDir: "{app}"
Source: "CHECKLIST.md"; DestDir: "{app}"
Source: "installer\stop-freeglide.ps1"; Flags: dontcopy

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional icons:"; Flags: unchecked; Check: not Portable

[Icons]
Name: "{group}\Freeglide"; Filename: "{app}\Freeglide.exe"; Check: not Portable
Name: "{userdesktop}\Freeglide"; Filename: "{app}\Freeglide.exe"; Tasks: desktopicon; Check: not Portable

[Run]
Filename: "{app}\Freeglide.exe"; Description: "Open Freeglide"; Flags: nowait postinstall skipifsilent

[Code]
function Portable: Boolean;
begin
  Result := ExpandConstant('{param:PORTABLE|0}') = '1';
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  ScriptPath: String;
  TargetPath: String;
  Parameters: String;
  ResultCode: Integer;
begin
  Result := '';
  ScriptPath := ExpandConstant('{tmp}\stop-freeglide.ps1');
  TargetPath := ExpandConstant('{app}\Freeglide.exe');

  ExtractTemporaryFile('stop-freeglide.ps1');
  Parameters := '-NoLogo -NoProfile -NonInteractive -ExecutionPolicy Bypass -File "' +
    ScriptPath + '" -ExecutablePath "' + TargetPath + '"';

  if not Exec(ExpandConstant('{sys}\WindowsPowerShell\v1.0\powershell.exe'),
    Parameters, '', SW_HIDE, ewWaitUntilTerminated, ResultCode) then
  begin
    Result := 'Freeglide could not be closed before updating. Close Freeglide and run the installer again.';
    Exit;
  end;

  if ResultCode <> 0 then
    Result := 'Freeglide is still running and could not be closed. Close Freeglide and run the installer again.';
end;
