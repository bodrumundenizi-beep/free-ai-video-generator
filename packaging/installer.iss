; Inno Setup script for AI Video Studio.
;
; Build:  "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" /DMyAppVersion=3.0.0 packaging\installer.iss
; Output: dist\installer\AIVideoStudio-<version>-setup.exe
;
; Requires dist\AIVideoStudio\ to exist: the app (cargo, in shell\), then PyInstaller.
;
; Test builds, never published, that install beside the real app and touch nothing of it:
;   /DTestBuild   the same app under another name, for trying installs, updates and uninstalls
;   /DIgpuOnly    only uses the graphics built into the processor (src\vidgen\igpu.py), with
;                 its own settings and videos folder. /DPlacesDir=... adds the photo places in
;                 that folder, which are not on GitHub yet.

#ifndef MyAppVersion
  #define MyAppVersion "0.0.0"
#endif
#include "model.iss"
; Where the built app is. A test build can point somewhere else.
#ifndef SourceDir
  #define SourceDir "..\dist\AIVideoStudio"
#endif
#ifdef IgpuOnly
  #define TestBuild
  #define MyAppName    "AI Video Studio iGPU Test"
  #define MyAppId      "{{3E1D6C52-8A0F-4C5B-B7D4-2F9A61C08E37}"
  #define Taskbar      "AIVideoStudio.Test.iGPU"
#elif defined(TestBuild)
  #ifndef MyAppName
    #define MyAppName  "AI Video Studio Test"
    #define MyAppId    "{{7C0B6E0A-3D0B-4B0E-9C1B-5E7B0C2D9A11}"
  #endif
  #define Taskbar      "AIVideoStudio.Test"
#else
  #define Taskbar      "AIVideoStudio.Desktop.3"
  #define MyAppName    "AI Video Studio"
  #define MyAppId      "{{B109BA40-FBF4-4475-852D-8CE0284DC108}"
#endif
#ifdef IgpuOnly
  #define Vault        "AIVideoStudioIGPU"
#else
  #define Vault        "AIVideoStudio"
#endif
#define MyAppExeName   "AIVideoStudio.exe"
#define MyAppPublisher "AI Video Studio"
#define MyAppURL       "https://github.com/bodrumundenizi-beep/free-ai-video-generator"

[Setup]
; Never change this GUID. Changing it makes an upgrade install alongside the old
; version instead of replacing it.
AppId={#MyAppId}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}/issues
AppUpdatesURL={#MyAppURL}/releases
VersionInfoVersion={#MyAppVersion}

; Per-user install: no UAC prompt, and it lands somewhere writable, which is
; what an unsigned installer wants on both counts. {autopf} resolves to
; {localappdata}\Programs when PrivilegesRequired=lowest.
PrivilegesRequired=lowest
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
; Always ask where to install. On an update the page shows the folder the app is
; already in, so pressing Next keeps it there.
DisableDirPage=no

LicenseFile=..\LICENSE
SetupIconFile=..\assets\icon.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
UninstallDisplayName={#MyAppName} {#MyAppVersion}

OutputDir=..\dist\installer
OutputBaseFilename=AIVideoStudio-{#MyAppVersion}-setup
; /DFastBuild skips compression, for throwaway test installers only.
#ifdef FastBuild
Compression=none
SolidCompression=no
#else
; ultra64 with a 256 MB dictionary: measured on the 5.2.0 build (the AI models barely
; compress, so the gain is small). Installing then needs about 256 MB of free memory.
Compression=lzma2/ultra64
SolidCompression=yes
LZMAUseSeparateProcess=yes
LZMADictionarySize=262144
LZMANumFastBytes=273
#endif
WizardStyle=modern
; An update started from inside the app runs this installer silently while the
; app is closing. Close a copy that is still shutting down so its files can be
; replaced, and leave reopening it to the [Run] entry below.
CloseApplications=yes
RestartApplications=no
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; \
  GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked
; Unticked: the Image editor downloads them itself the first time Erase or
; Remove background is used, as before.
Name: "phototools"; \
  Description: "Download the AI photo tools now (Erase, Remove background, about 190 MB)"; \
  GroupDescription: "AI photo tools:"
; Only on an update from 5.2 (its Smart writer is there): the new one writes and sees.
; Unticked, 5.2's keeps working and the app offers the new one in Settings.
Name: "newwriter"; \
  Description: "Download the new Smart writer (now sees images, about 3 GB)"; \
  GroupDescription: "Smart writer:"; Check: OldWriterPresent

[InstallDelete]
; An update replaces the whole engine: files only the old version had must not stay (5.7's
; window library, for one). Nothing of the user's is ever kept in there.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; \
  Flags: ignoreversion recursesubdirs createallsubdirs
#ifdef TestBuild
; Read by the app: no update checks, not counted as an install (shell\prefs.py).
Source: "test-build.txt"; DestDir: "{app}"; Flags: ignoreversion
#endif
#ifdef IgpuOnly
Source: "igpu-only.txt"; DestDir: "{app}"; Flags: ignoreversion
#ifdef PlacesDir
Source: "{#PlacesDir}\*"; DestDir: "{localappdata}\AIVideoStudio\places"; \
  Flags: onlyifdoesntexist recursesubdirs createallsubdirs uninsneveruninstall
#endif
#endif
Source: "..\THIRD-PARTY-LICENSES.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
; AppUserModelID must match the one in shell\src\pack.rs, or a pinned
; taskbar shortcut will not group with the running window.
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; \
  AppUserModelID: "{#Taskbar}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; \
  Tasks: desktopicon; AppUserModelID: "{#Taskbar}"

[Run]
Filename: "{app}\{#MyAppExeName}"; \
  Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; \
  Flags: nowait postinstall skipifsilent
; "Update now" inside the app passes /RELAUNCH=1: the entry above is skipped in
; a silent install, and an update that ends with nothing on screen looks broken.
Filename: "{app}\{#MyAppExeName}"; Flags: nowait; Check: RelaunchAsked

[UninstallDelete]
; Scratch space only, never user data. (A test build shares it with the real app.)
#ifndef TestBuild
Type: filesandordirs; Name: "{localappdata}\Temp\AIVideoStudio"
#endif
; The AI models: 2.9 GB that only this app uses, and can fetch again.
; (Not for a test build: it shares the real app's model and must not delete it.)
#ifndef TestBuild
Type: filesandordirs; Name: "{localappdata}\AIVideoStudio\models"
; And the rest it downloads there: the picture program, 3D places and textures, the voice pack.
Type: filesandordirs; Name: "{localappdata}\AIVideoStudio\sd"
Type: filesandordirs; Name: "{localappdata}\AIVideoStudio\places"
Type: filesandordirs; Name: "{localappdata}\AIVideoStudio\textures"
Type: filesandordirs; Name: "{localappdata}\AIVideoStudio\voicepack"
Type: dirifempty; Name: "{localappdata}\AIVideoStudio"
#endif

[Code]
function RelaunchAsked(): Boolean;
begin
  Result := ExpandConstant('{param:RELAUNCH|0}') = '1';
end;

// ---- The AI models: the Smart writer and the voice ----------------------------
// Together they are 2.9 GB, so they are not inside this installer: they are
// downloaded here, once, and kept in the user's profile where app updates leave
// them alone. If a download fails or is cancelled the install still finishes,
// and the app fetches what is missing the first time it is needed.
var
  ModelPage: TDownloadWizardPage;
  Fetched: array[0..7] of Boolean;

function ModelDir(): String;
begin
  Result := ExpandConstant('{localappdata}\AIVideoStudio\models');
end;

function ModelName(Index: Integer): String;
begin
  case Index of
    0: Result := '{#ModelFile}';
    1: Result := '{#VoiceFile}';
    2: Result := '{#SpeakersFile}';
    3: Result := '{#CutoutFile}';
    4: Result := '{#EraserFile}';
    5: Result := '{#ProjFile}';
    6: Result := '{#CheckerFile}';
  else
    Result := '{#CheckerWordsFile}';
  end;
end;

function OldWriterPresent(): Boolean;
var
  Size: Int64;
begin
  Result := FileSize64(ModelDir() + '\{#OldModelFile}', Size)
    and (Size = StrToInt64('{#OldModelSize}'));
end;

function ModelPresent(Index: Integer): Boolean;
var
  Size, Wanted: Int64;
begin
  // Same test as the app: the whole file is there. Its contents were checked
  // against the SHA-256 when it was downloaded, by this installer or by the app.
  case Index of
    0: Wanted := StrToInt64('{#ModelSize}');
    1: Wanted := StrToInt64('{#VoiceSize}');
    2: Wanted := StrToInt64('{#SpeakersSize}');
    3: Wanted := StrToInt64('{#CutoutSize}');
    4: Wanted := StrToInt64('{#EraserSize}');
    5: Wanted := StrToInt64('{#ProjSize}');
    6: Wanted := StrToInt64('{#CheckerSize}');
  else
    Wanted := StrToInt64('{#CheckerWordsSize}');
  end;
  Result := FileSize64(ModelDir() + '\' + ModelName(Index), Size) and (Size = Wanted);
end;

procedure InitializeWizard();
begin
  ModelPage := CreateDownloadPage(
    'Downloading the AI models',
    'The open-source AI that writes scripts and looks at pictures (3 GB), the voice that reads them '
    + '(0.4 GB), the fact checker for 3D what-ifs (0.3 GB) and, if you chose them, the AI photo '
    + 'tools (0.2 GB) run on your PC '
    + 'and are downloaded once. '
    + 'You can cancel: the app will download them later.', nil);
end;

function NextButtonClick(CurPageID: Integer): Boolean;
var
  Index: Integer;
  Wanted: array[0..7] of Boolean;
  Any: Boolean;
begin
  Result := True;
  if CurPageID <> wpReady then
    exit;
  ModelPage.Clear;
  for Index := 0 to 7 do
  begin
    Fetched[Index] := False;
    Wanted[Index] := not ModelPresent(Index);
  end;
  // The photo tools only when their box is ticked; someone who already has them
  // (downloaded by 5.2.0's editor) is skipped by ModelPresent above.
  // An update from 5.2: the new Smart writer only when its box is ticked, never silently.
  if OldWriterPresent() and (WizardSilent or not WizardIsTaskSelected('newwriter')) then
  begin
    Wanted[0] := False;
    Wanted[5] := False;
  end;
  // Never in a silent update from inside the app: 190 MB nobody asked for right then.
  if WizardSilent or not WizardIsTaskSelected('phototools') then
  begin
    Wanted[3] := False;
    Wanted[4] := False;
  end;
  // The what-if fact checker (5.7): not in a silent update either; the app fetches it on the
  // first 3D what-if instead.
  if WizardSilent then
  begin
    Wanted[6] := False;
    Wanted[7] := False;
  end;
  // The voice first: it is small, and every video needs it.
  if Wanted[1] then
    ModelPage.Add('{#VoiceUrl}', '{#VoiceFile}', '{#VoiceSha256}');
  if Wanted[2] then
    ModelPage.Add('{#SpeakersUrl}', '{#SpeakersFile}', '{#SpeakersSha256}');
  if Wanted[0] then
    ModelPage.Add('{#ModelUrl}', '{#ModelFile}', '{#ModelSha256}');
  if Wanted[5] then
    ModelPage.Add('{#ProjUrl}', '{#ProjFile}', '{#ProjSha256}');
  if Wanted[3] then
    ModelPage.Add('{#CutoutUrl}', '{#CutoutFile}', '{#CutoutSha256}');
  if Wanted[4] then
    ModelPage.Add('{#EraserUrl}', '{#EraserFile}', '{#EraserSha256}');
  if Wanted[6] then
    ModelPage.Add('{#CheckerUrl}', '{#CheckerFile}', '{#CheckerSha256}');
  if Wanted[7] then
    ModelPage.Add('{#CheckerWordsUrl}', '{#CheckerWordsFile}', '{#CheckerWordsSha256}');
  Any := False;
  for Index := 0 to 7 do
    Any := Any or Wanted[Index];
  if not Any then
    exit;
  ModelPage.Show;
  try
    try
      ModelPage.Download;
    except
      if ModelPage.AbortedByUser then
        Log('Model download cancelled.')
      else
        Log('Model download failed: ' + GetExceptionMessage);
      SuppressibleMsgBox(
        'Not everything was downloaded.' #13#10 #13#10
        + 'Setup will finish anyway. AI Video Studio will download what is missing '
        + 'the first time it is needed.',
        mbInformation, MB_OK, IDOK);
    end;
    // A file that arrived whole is kept even if a later one failed.
    for Index := 0 to 7 do
      Fetched[Index] := Wanted[Index]
        and FileExists(ExpandConstant('{tmp}\') + ModelName(Index));
  finally
    ModelPage.Hide;
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  Index: Integer;
  Source, Target: String;
begin
  if CurStep <> ssPostInstall then
    exit;
  for Index := 0 to 7 do
    if Fetched[Index] then
    begin
      Source := ExpandConstant('{tmp}\') + ModelName(Index);
      Target := ModelDir() + '\' + ModelName(Index);
      ForceDirectories(ModelDir());
      DeleteFile(Target);
      // Same drive in almost every setup, so this is a rename, not a 2.5 GB copy.
      if not RenameFile(Source, Target) then
        if not FileCopy(Source, Target, False) then
          Log('Could not put ' + ModelName(Index) + ' in ' + ModelDir());
    end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  SettingsDir: String;
  ResultCode: Integer;
begin
  // Do not silently delete the settings: they hold the user's Pexels API key
  // and their script. Ask, default to No, and let a silent uninstall keep them.
  if CurUninstallStep = usPostUninstall then
  begin
#ifdef IgpuOnly
    SettingsDir := ExpandConstant('{userappdata}\AI Video Studio iGPU Test');
#elif defined(TestBuild)
    exit;   // it uses the real app's settings: never offered for deletion
#else
    SettingsDir := ExpandConstant('{userappdata}\AIVideoStudio');
#endif
    if DirExists(SettingsDir) then
      if SuppressibleMsgBox(
           'Also remove your AI Video Studio settings?' #13#10 #13#10
           + 'This deletes your saved API keys (Pexels, Pixabay) and your script.',
           mbConfirmation, MB_YESNO, IDNO) = IDYES then
      begin
        DelTree(SettingsDir, True, True, True);
        // The API keys live in Windows Credential Manager (vidgen/keyvault.py), not the folder.
        Exec(ExpandConstant('{sys}\cmdkey.exe'), '/delete:{#Vault}/api_key', '',
             SW_HIDE, ewWaitUntilTerminated, ResultCode);
        Exec(ExpandConstant('{sys}\cmdkey.exe'), '/delete:{#Vault}/pixabay_key', '',
             SW_HIDE, ewWaitUntilTerminated, ResultCode);
      end;
  end;
end;
