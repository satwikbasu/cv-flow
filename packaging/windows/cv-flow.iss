; Inno Setup 6 script for the cv-flow Windows installer.
;
; Build (from the repo root, after `python packaging\build.py`):
;   iscc /DAppVersion=0.2.0 packaging\windows\cv-flow.iss
; Output: dist\cv-flow-Setup-<version>-x64.exe
;
; Per-user install, no administrator rights: %LOCALAPPDATA%\Programs\cv-flow.

#ifndef AppVersion
  #error Pass the version: iscc /DAppVersion=X.Y.Z packaging\windows\cv-flow.iss
#endif
#ifndef SourceDir
  #define SourceDir "..\..\dist\cv-flow"
#endif
#ifndef OutputDir
  #define OutputDir "..\..\dist"
#endif

#define AppName "cv-flow"
#define AppExe "cv-flow.exe"
#define AppPublisher "Satwik Basu"
#define RepoURL "https://github.com/satwikbasu/cv-flow"

[Setup]
; Never change AppId: it is how Windows and Setup recognise an existing install
; for upgrades and uninstall.
AppId={{0EDD959D-029E-4D18-9A65-92CCD0E156C6}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher={#AppPublisher}
AppPublisherURL={#RepoURL}
AppSupportURL={#RepoURL}/issues
AppUpdatesURL={#RepoURL}/releases
AppCopyright=Copyright (c) 2026 {#AppPublisher}
VersionInfoVersion={#AppVersion}
VersionInfoProductName={#AppName}
VersionInfoDescription={#AppName} Setup
VersionInfoCompany={#AppPublisher}
PrivilegesRequired=lowest
DefaultDirName={localappdata}\Programs\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
DisableDirPage=yes
UsePreviousAppDir=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
LicenseFile=..\..\LICENSE
SetupIconFile=..\..\assets\brand\cv-flow.ico
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName}
WizardStyle=modern
Compression=lzma2/max
SolidCompression=yes
OutputDir={#OutputDir}
OutputBaseFilename=cv-flow-Setup-{#AppVersion}-x64
; Files in use are closed through the Restart Manager; PrepareToInstall below
; is the fallback for the app and its window client.
CloseApplications=yes
RestartApplications=no
SetupLogging=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[InstallDelete]
; Upgrades: drop the previous bundle so files removed in a newer version do not linger.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"; Comment: "Find jobs that fit you and tailor your resume"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent

[Code]
function PowerShellExe(): String;
begin
  Result := ExpandConstant('{sys}\WindowsPowerShell\v1.0\powershell.exe');
end;

{ PowerShell pipeline listing processes whose executable is inside AppDir. }
function InAppDirFilter(const AppDir: String): String;
var
  Quoted: String;
begin
  Quoted := AppDir + '\';
  StringChangeEx(Quoted, '''', '''''', True);  { PowerShell single-quote escaping }
  Result := 'Get-Process | Where-Object { $_.Path -and $_.Path.StartsWith(''' + Quoted +
            ''', [StringComparison]::OrdinalIgnoreCase) }';
end;

{ True when a process started from the install folder is running. }
function AppIsRunning(const AppDir: String): Boolean;
var
  ResultCode: Integer;
begin
  Result := False;
  if Exec(PowerShellExe(),
      '-NoProfile -NonInteractive -Command "if (' + InAppDirFilter(AppDir) + ') { exit 0 } else { exit 1 }"',
      '', SW_HIDE, ewWaitUntilTerminated, ResultCode) then
    Result := (ResultCode = 0);
end;

{ Stops only processes whose executable is inside the install folder: cv-flow.exe
  and its window client. Other Flet apps are untouched. }
procedure StopApp(const AppDir: String);
var
  ResultCode: Integer;
begin
  Exec(PowerShellExe(),
    '-NoProfile -NonInteractive -Command "' + InAppDirFilter(AppDir) +
    ' | Stop-Process -Force; Start-Sleep -Milliseconds 800"',
    '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
end;

function CloseRunningApp(const AppDir: String; Silent: Boolean): Boolean;
begin
  Result := True;
  if (AppDir = '') or not DirExists(AppDir) or not AppIsRunning(AppDir) then
    exit;
  if not Silent then
    if MsgBox('cv-flow is running and needs to close first.' + #13#10#13#10 +
              'Close cv-flow now?', mbConfirmation, MB_OKCANCEL) <> IDOK then
    begin
      Result := False;
      exit;
    end;
  StopApp(AppDir);
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  Result := '';
  if not CloseRunningApp(ExpandConstant('{app}'), WizardSilent()) then
    Result := 'cv-flow is still running. Close it and run Setup again.';
end;

function InitializeUninstall(): Boolean;
begin
  Result := CloseRunningApp(ExpandConstant('{app}'), UninstallSilent());
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  DataDir: String;
begin
  if CurUninstallStep = usPostUninstall then
  begin
    DataDir := ExpandConstant('{localappdata}\{#AppName}');
    if DirExists(DataDir) and not UninstallSilent() then
      if MsgBox('Also delete your cv-flow data on this computer?' + #13#10#13#10 +
                'This removes your settings, your API key, your jobs and your resumes (' + DataDir + ').' + #13#10#13#10 +
                'Choose No to keep it for a later reinstall.',
                mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
        DelTree(DataDir, True, True, True);
  end;
end;
