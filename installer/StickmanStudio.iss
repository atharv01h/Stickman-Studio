; ==============================================================================
; Stickman Studio — Inno Setup 6 Professional Windows Installer Script
; Created by Atharv Hatwar | MIT License
; ==============================================================================

#define MyAppName "Stickman Studio"
#define MyAppVersion "3.0.1"
#define MyAppPublisher "Atharv Hatwar"
#define MyAppURL "https://github.com/atharv01h/Stickman-Studio"
#define MyAppExeName "StickmanStudio.exe"
#define MyAppInternalData "OfflineStickmanStudio"

[Setup]
AppId={{8F3B9C1A-4D2E-4A7B-9C15-7E2B8D4A6F10}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} v{#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}/issues
AppUpdatesURL={#MyAppURL}/releases
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableDirPage=no
DisableProgramGroupPage=yes
AllowNoIcons=yes
LicenseFile=..\LICENSE
OutputDir=..\release
OutputBaseFilename=StickmanStudio-Setup-v{#MyAppVersion}-x64
SetupIconFile=..\assets\icons\stickman_studio.ico
WizardImageFile=..\packaging\wizard_large.bmp
WizardSmallImageFile=..\packaging\wizard_small.bmp
WizardStyle=modern
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
Compression=lzma2/normal
SolidCompression=yes
UninstallDisplayIcon={app}\{#MyAppExeName}
UninstallDisplayName={#MyAppName}
CloseApplications=yes
RestartApplications=no
ChangesEnvironment=no
VersionInfoVersion={#MyAppVersion}.0
VersionInfoCompany={#MyAppPublisher}
VersionInfoDescription={#MyAppName} Windows Setup Installer
VersionInfoCopyright=Copyright (c) 2026 {#MyAppPublisher}

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"
Name: "quicklaunch"; Description: "Create Start Menu Diagnostic & Repair shortcuts"; GroupDescription: "{cm:AdditionalIcons}"

[Dirs]
Name: "{app}\config"
Name: "{app}\licenses"

[Files]
Source: "..\dist\StickmanStudio\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\THIRD_PARTY_NOTICES.md"; DestDir: "{app}\licenses"; Flags: ignoreversion
Source: "..\LICENSE"; DestDir: "{app}\licenses"; Flags: ignoreversion

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\assets\icons\stickman_studio.ico"
Name: "{group}\{#MyAppName} (Diagnostic Mode)"; Filename: "{app}\{#MyAppExeName}"; Parameters: "--diagnostic"; Tasks: quicklaunch; IconFilename: "{app}\assets\icons\stickman_studio.ico"
Name: "{group}\Repair & Verify Dependencies"; Filename: "{app}\{#MyAppExeName}"; Parameters: "--repair"; Tasks: quicklaunch; IconFilename: "{app}\assets\icons\stickman_studio.ico"
Name: "{group}\{cm:UninstallProgram,{#MyAppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon; IconFilename: "{app}\assets\icons\stickman_studio.ico"

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: filesandordirs; Name: "{app}\_internal"
Type: filesandordirs; Name: "{app}\ffmpeg"
Type: filesandordirs; Name: "{app}\licenses"
Type: filesandordirs; Name: "{app}\config"

[Code]
type
  TMemoryStatusEx = record
    dwLength: DWORD;
    dwMemoryLoad: DWORD;
    ullTotalPhys: Int64;
    ullAvailPhys: Int64;
    ullTotalPageFile: Int64;
    ullAvailPageFile: Int64;
    ullTotalVirtual: Int64;
    ullAvailVirtual: Int64;
    ullAvailExtendedVirtual: Int64;
  end;

function GlobalMemoryStatusEx(var lpBuffer: TMemoryStatusEx): BOOL;
  external 'GlobalMemoryStatusEx@kernel32.dll stdcall';

var
  HardwarePage: TOutputMsgMemoWizardPage;
  ProfilePage: TInputOptionWizardPage;
  ModelDirPage: TInputDirWizardPage;
  DetectedRamMB: Int64;
  VCRedistInstalled: Boolean;
  FFmpegReusable: Boolean;
  KokoroReusable: Boolean;
  SemanticReusable: Boolean;
  GGUFReusable: Boolean;

function HasVCRedistX64(): Boolean;
var
  InstalledVal: Cardinal;
begin
  Result := False;
  if RegQueryDWordValue(HKLM, 'SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\x64', 'Installed', InstalledVal) then
    Result := (InstalledVal = 1);
  if (not Result) and RegQueryDWordValue(HKLM, 'SOFTWARE\WOW6432Node\Microsoft\VisualStudio\14.0\VC\Runtimes\x64', 'Installed', InstalledVal) then
    Result := (InstalledVal = 1);
  if (not Result) and FileExists(ExpandConstant('{sys}\vcruntime140_1.dll')) then
    Result := True;
end;

function HasSystemFFmpeg(): Boolean;
begin
  Result := FileExists('C:\ffmpeg\bin\ffmpeg.exe') or
            FileExists('C:\Program Files\ffmpeg\bin\ffmpeg.exe') or
            FileExists(ExpandConstant('{localappdata}\{#MyAppInternalData}\ffmpeg\ffmpeg.exe'));
end;

function HasExistingKokoro(): Boolean;
var
  Base1, Base2: String;
begin
  Base1 := ExpandConstant('{localappdata}\{#MyAppInternalData}\models\kokoro');
  Base2 := ExpandConstant('{localappdata}\{#MyAppInternalData}\voices\kokoro');
  Result := (FileExists(Base1 + '\kokoro-v1.0.int8.onnx') and FileExists(Base1 + '\voices-v1.0.bin')) or
            (FileExists(Base2 + '\kokoro-v1.0.int8.onnx') and FileExists(Base2 + '\voices-v1.0.bin')) or
            (FileExists(Base1 + '\kokoro-v1.0.fp16.onnx') and FileExists(Base1 + '\voices-v1.0.bin')) or
            (FileExists(Base2 + '\kokoro-v1.0.fp16.onnx') and FileExists(Base2 + '\voices-v1.0.bin'));
end;

function HasExistingSemantic(): Boolean;
var
  Base: String;
begin
  Base := ExpandConstant('{localappdata}\{#MyAppInternalData}\models\semantic');
  Result := FileExists(Base + '\model_quantized.onnx') and FileExists(Base + '\tokenizer.json');
end;

function HasExistingGGUF(): Boolean;
var
  Dir1: String;
  FindRec: TFindRec;
begin
  Result := False;
  Dir1 := ExpandConstant('{localappdata}\{#MyAppInternalData}\models\llm');
  if FindFirst(Dir1 + '\*.gguf', FindRec) then
  begin
    Result := True;
    FindClose(FindRec);
  end;
end;

function GetTotalRamMB(): Int64;
var
  MS: TMemoryStatusEx;
begin
  MS.dwLength := SizeOf(MS);
  if GlobalMemoryStatusEx(MS) then
    Result := MS.ullTotalPhys div (1024 * 1024)
  else
    Result := 8192;
end;

function GetSelectedProfileId(): String;
var
  ParamProf: String;
begin
  ParamProf := ExpandConstant('{param:PROFILE|}');
  if ParamProf <> '' then
  begin
    Result := ParamProf;
    Exit;
  end;
  case ProfilePage.SelectedValueIndex of
    0: Result := 'recommended';
    1: Result := 'lightweight';
    2: Result := 'advanced';
    3: Result := 'core_only';
  else
    Result := 'recommended';
  end;
end;

function EstimateDownloadMB(ProfileId: String): Integer;
var
  Est: Integer;
begin
  Est := 0;
  if ProfileId = 'core_only' then
  begin
    Result := 0;
    Exit;
  end;
  if not VCRedistInstalled then Est := Est + 25;
  if not FFmpegReusable then Est := Est + 114;
  if (ProfileId = 'recommended') or (ProfileId = 'advanced') then
  begin
    if not KokoroReusable then
    begin
      if ProfileId = 'advanced' then Est := Est + 196 else Est := Est + 115;
    end;
    if not SemanticReusable then Est := Est + 23;
    if ProfileId = 'advanced' then Est := Est + 60;
  end;
  Result := Est;
end;

function BoolToStr(Value: Boolean; const TrueStr, FalseStr: String): String;
begin
  if Value then Result := TrueStr else Result := FalseStr;
end;

procedure InitializeWizard();
var
  Report, RecText: String;
  DefaultModelsDir: String;
begin
  DetectedRamMB := GetTotalRamMB();
  VCRedistInstalled := HasVCRedistX64();
  FFmpegReusable := HasSystemFFmpeg();
  KokoroReusable := HasExistingKokoro();
  SemanticReusable := HasExistingSemantic();
  GGUFReusable := HasExistingGGUF();

  HardwarePage := CreateOutputMsgMemoPage(
    wpLicense,
    'System Requirements & Hardware Check',
    'Stickman Studio inspected your computer to recommend compatible settings.',
    'Review the detected environment and existing reusable components below:',
    ''
  );

  if DetectedRamMB < 4096 then
    RecText := 'Lightweight (System RAM < 4 GB)'
  else if DetectedRamMB >= 12288 then
    RecText := 'Recommended or Advanced (High Memory System)'
  else
    RecText := 'Recommended (Balanced Quality & Speed)';

  Report :=
    'System Hardware:' + #13#10 +
    '  - Architecture: 64-bit Windows (x64)' + #13#10 +
    '  - System RAM: ' + IntToStr(DetectedRamMB) + ' MB' + #13#10 +
    '  - Recommended Profile: ' + RecText + #13#10 + #13#10 +
    'Prerequisite Detection (Reuses existing compatible components):' + #13#10 +
    '  - Microsoft Visual C++ x64 Runtime: ' + BoolToStr(VCRedistInstalled, 'Installed (Will reuse)', 'Missing (Auto-install ~25 MB)') + #13#10 +
    '  - FFmpeg & FFprobe: ' + BoolToStr(FFmpegReusable, 'Detected on system', 'Will download FFmpeg 9.1 (~114 MB)') + #13#10 +
    '  - Kokoro-82M Neural Voices: ' + BoolToStr(KokoroReusable, 'Detected in LocalAppData', 'Optional download (~115 MB)') + #13#10 +
    '  - Neural Semantic Brain (MiniLM-L6): ' + BoolToStr(SemanticReusable, 'Detected in LocalAppData', 'Optional download (~23 MB)') + #13#10 +
    '  - Embedded LLM (Qwen3 GGUF): ' + BoolToStr(GGUFReusable, 'Detected locally / bundled', 'Optional download via Model Manager') + #13#10 + #13#10 +
    'Note: Hardware GPU acceleration (NVIDIA NVENC / CPU fallback) is configured automatically on launch.';
  HardwarePage.RichEditViewer.Text := Report;

  ProfilePage := CreateInputOptionPage(
    wpSelectDir,
    'Installation Profile',
    'Choose which AI voice and visual models to install.',
    'All models run 100% locally offline after setup. Existing verified files are reused automatically.',
    True,
    False
  );
  ProfilePage.Add('Recommended — Kokoro-82M INT8 (54 Voices) + Neural Brain + FFmpeg (~252 MB max download)');
  ProfilePage.Add('Lightweight — FFmpeg + Built-in Windows SAPI Voices (~114 MB max download)');
  ProfilePage.Add('Advanced — Kokoro-82M FP16 + Neural Brain + Piper Voice + FFmpeg (~333 MB max download)');
  ProfilePage.Add('App Only (Skip external downloads — configure inside Settings later)');

  if DetectedRamMB < 4096 then
    ProfilePage.SelectedValueIndex := 1
  else
    ProfilePage.SelectedValueIndex := 0;

  ModelDirPage := CreateInputDirPage(
    ProfilePage.ID,
    'AI Model Storage Location',
    'Select where downloaded AI models and voice packs should be stored.',
    'You can place AI models on any drive (such as D: or E:) to save C: drive space.',
    False,
    ''
  );
  ModelDirPage.Add('AI Model Storage Folder:');
  DefaultModelsDir := ExpandConstant('{localappdata}\{#MyAppInternalData}\models');
  ModelDirPage.Values[0] := DefaultModelsDir;
end;

function NextButtonClick(CurPageID: Integer): Boolean;
var
  FreeMB, TotalMB: Cardinal;
  NeedMB: Integer;
  ModelDrive: String;
begin
  Result := True;
  if CurPageID = ModelDirPage.ID then
  begin
    ModelDrive := ExtractFileDrive(ModelDirPage.Values[0]);
    if ModelDrive = '' then ModelDrive := ModelDirPage.Values[0] else ModelDrive := ModelDrive + '\';
    NeedMB := EstimateDownloadMB(GetSelectedProfileId()) + 250;
    if GetSpaceOnDisk(ModelDrive, True, FreeMB, TotalMB) then
    begin
      if Integer(FreeMB) < NeedMB then
      begin
        MsgBox(
          'Insufficient disk space on target model drive (' + IntToStr(FreeMB) + ' MB free; ' +
          IntToStr(NeedMB) + ' MB recommended). Please choose another drive or select Lightweight / App Only.',
          mbError, MB_OK
        );
        Result := False;
        Exit;
      end;
    end;
  end;
end;

function UpdateReadyMemo(Space, NewLine, MemoUserInfoInfo, MemoDirInfo, MemoTypeInfo, MemoComponentsInfo, MemoGroupInfo, MemoTasksInfo: String): String;
var
  Prof: String;
  EstMB: Integer;
begin
  Prof := GetSelectedProfileId();
  EstMB := EstimateDownloadMB(Prof);
  Result :=
    MemoDirInfo + NewLine + NewLine +
    'Model Storage Location:' + NewLine +
    '      ' + ModelDirPage.Values[0] + NewLine + NewLine +
    'Selected Profile:' + NewLine +
    '      ' + Prof + NewLine + NewLine +
    'Estimated Additional Download Size:' + NewLine +
    '      ~' + IntToStr(EstMB) + ' MB (existing verified files & cache are reused)' + NewLine + NewLine +
    MemoGroupInfo + NewLine + NewLine +
    MemoTasksInfo;
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  AppDataRoot, ModelsDir, InstallDir, Prof, SyncArgs: String;
  ResultCode: Integer;
begin
  if CurStep = ssPostInstall then
  begin
    AppDataRoot := ExpandConstant('{localappdata}\{#MyAppInternalData}');
    ForceDirectories(AppDataRoot);
    ModelsDir := ModelDirPage.Values[0];
    if ModelsDir = '' then
      ModelsDir := AppDataRoot + '\models';
    InstallDir := ExpandConstant('{app}');

    Prof := GetSelectedProfileId();
    SyncArgs := '--setup-sync --profile "' + Prof + '" --models-dir "' + ModelsDir + '" --install-dir "' + InstallDir + '"';
    if WizardSilent() or (Prof = 'core_only') then
    begin
      SyncArgs := SyncArgs + ' --silent';
      Exec(ExpandConstant('{app}\{#MyAppExeName}'), SyncArgs, InstallDir, SW_HIDE, ewWaitUntilTerminated, ResultCode);
    end
    else
    begin
      WizardForm.Visible := False;
      try
        Exec(ExpandConstant('{app}\{#MyAppExeName}'), SyncArgs, InstallDir, SW_SHOWNORMAL, ewWaitUntilTerminated, ResultCode);
      finally
        WizardForm.Visible := True;
      end;
    end;
  end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  ResultCode: Integer;
  AppDataRoot: String;
  KeepConfig, KeepModels: Boolean;
begin
  if CurUninstallStep = usUninstall then
  begin
    Exec('taskkill.exe', '/IM {#MyAppExeName} /T /F', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
  end
  else if CurUninstallStep = usPostUninstall then
  begin
    AppDataRoot := ExpandConstant('{localappdata}\{#MyAppInternalData}');
    if not DirExists(AppDataRoot) then Exit;

    if UninstallSilent() then Exit;

    KeepConfig := MsgBox(
      'Do you want to keep your Stickman Studio settings, saved projects, and Brand Kit?' + #13#10 +
      '(Click Yes to preserve your preferences for future upgrades, or No to delete them.)',
      mbConfirmation, MB_YESNO
    ) = IDYES;

    KeepModels := MsgBox(
      'Do you want to keep downloaded offline AI models and voices (saves re-downloading later)?',
      mbConfirmation, MB_YESNO
    ) = IDYES;

    if not KeepModels then
    begin
      if DirExists(AppDataRoot + '\models') then DelTree(AppDataRoot + '\models', True, True, True);
      if DirExists(AppDataRoot + '\voices') then DelTree(AppDataRoot + '\voices', True, True, True);
      if DirExists(AppDataRoot + '\installer_cache') then DelTree(AppDataRoot + '\installer_cache', True, True, True);
    end;

    if not KeepConfig then
    begin
      DeleteFile(AppDataRoot + '\settings.json');
      DeleteFile(AppDataRoot + '\brand_kits.json');
      DeleteFile(AppDataRoot + '\batch_queue.json');
      DeleteFile(AppDataRoot + '\installed_manifest.json');
      DeleteFile(AppDataRoot + '\storage_paths.json');
      if DirExists(AppDataRoot + '\projects') then DelTree(AppDataRoot + '\projects', True, True, True);
      if DirExists(AppDataRoot + '\temp') then DelTree(AppDataRoot + '\temp', True, True, True);
      if DirExists(AppDataRoot + '\cache') then DelTree(AppDataRoot + '\cache', True, True, True);
      if DirExists(AppDataRoot + '\logs') then DelTree(AppDataRoot + '\logs', True, True, True);
      if DirExists(AppDataRoot + '\updates') then DelTree(AppDataRoot + '\updates', True, True, True);
      if DirExists(AppDataRoot + '\style_previews_v6') then DelTree(AppDataRoot + '\style_previews_v6', True, True, True);
      if not KeepModels then
        DelTree(AppDataRoot, True, True, True);
    end;
  end;
end;

