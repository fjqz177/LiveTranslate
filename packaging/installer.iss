; LiveTranslate Windows installer (plan §4.9: Inno Setup 6, per-user).
;
; Build (CI, Windows):  iscc packaging/installer.iss
; The /VERYSILENT switch is the update bridge: a newer setup.exe silently
; reinstalls over the onedir (Inno terminates the running process first,
; avoiding onedir file locks).
;
; SelfServe P0-A4 layout: the onedir bundle lives in {app}\app, ALL runtime
; data (settings/engines/models/transcripts/logs) lives in {app}\data and is
; never touched by installs/updates — data never leaves the install dir.
; Uninstall keeps data\ unless the opt-in task is checked.
;
; Honest annotation: compiled in CI — not built on this dev machine.

#define MyAppName "LiveTranslate"
#ifndef MyAppVersion
  #define MyAppVersion GetEnv("VERSION")
#endif
#define MyAppExeName "LiveTranslate.exe"

[Setup]
AppId={{BB487958-4D0B-4B63-920D-26C4B192DDCC}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher=LiveTranslate
DefaultDirName={localappdata}\Programs\{#MyAppName}
DefaultGroupName={#MyAppName}
PrivilegesRequired=lowest
OutputBaseFilename=LiveTranslate-{#MyAppVersion}-setup
OutputDir=..\dist
Compression=lzma2
SolidCompression=yes
ArchitecturesAllowed=x64compatible
UninstallDisplayIcon={app}\app\{#MyAppExeName}
CloseApplications=yes
RestartApplications=no
SetupLogging=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "chinesesimplified"; MessagesFile: "compiler:Languages\ChineseSimplified.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"
Name: "deletedata"; Description: "同时删除全部用户数据（设置、模型、转录）"; GroupDescription: "卸载选项"; Flags: unchecked

; SelfServe P2-C1: optional pre-built engine variants (dist/preload/<v>).
; The wizard pre-checks them by hardware (nvcuda.dll probe below); engines
; land in {app}\data\engines\<v> and the shared meta.json activates the
; first selected variant. Compression=none: wheels are already compressed.
[Components]
Name: "preload/cpu"; Description: "预装 CPU 语音引擎（约 1.5 GB，所有电脑可用）"
Name: "preload/cuda"; Description: "预装 CUDA 语音引擎（约 4.5 GB，需 NVIDIA 显卡）"

[Files]
Source: "..\dist\LiveTranslate\*"; DestDir: "{app}\app"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\dist\preload\cpu\*"; DestDir: "{app}\data\engines\cpu"; Flags: ignoreversion recursesubdirs createallsubdirs; Components: preload/cpu; Compression: none
Source: "..\dist\preload\cu126\*"; DestDir: "{app}\data\engines\cu126"; Flags: ignoreversion recursesubdirs createallsubdirs; Components: preload/cuda; Compression: none
Source: "..\dist\preload\meta.json"; DestDir: "{app}\data\engines"; Flags: ignoreversion; Components: preload/cpu preload/cuda

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\app\{#MyAppExeName}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\app\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\app\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent

[Code]
; Default-check the preload components by hardware: CUDA when nvcuda.dll
; exists, CPU otherwise (SelfServe P2-C1). Users can still change the ticks.
procedure InitializeWizard();
begin
  if FileExists(ExpandConstant('{sys}\nvcuda.dll')) then begin
    WizardForm.ComponentsList.Checked[1] := True;   { preload/cuda }
    WizardForm.ComponentsList.Checked[0] := False;  { preload/cpu }
  end else begin
    WizardForm.ComponentsList.Checked[0] := True;   { preload/cpu }
    WizardForm.ComponentsList.Checked[1] := False;  { preload/cuda }
  end;
end;

; Runtime data lives in {app}\data (install-tree data root, SelfServe P0-A4);
; the uninstaller keeps it unless the opt-in task is checked.
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usUninstall then begin
    if WizardIsTaskSelected('deletedata') then begin
      DelTree(ExpandConstant('{app}\data'), True, True, True);
    end;
  end;
end;
