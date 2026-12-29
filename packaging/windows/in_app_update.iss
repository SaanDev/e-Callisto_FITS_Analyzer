; Updates started inside the app ("Update and Restart"), for the full app's
; installer and for Lite's. Include it after AppName and AppExeName are defined.
;
; The app runs the new installer with
;   /SILENT /NORESTART /NOCANCEL /UPDATEPID=<its process> /DIR="<its folder>"
; (update_installer.py, and update_install.rs in Lite) and stays open until
; Setup runs with permission, so a "No" to Windows' question changes nothing:
;
;   1. InitializeSetup makes the mutex e-CALLISTO-update-<process>. The app sees
;      it and closes.
;   2. PrepareToInstall waits for that, before Setup looks for files in use.
;   3. The [Run] entry opens the app again, as the user and not as administrator.
;
; If Setup stops after the app closed, DeinitializeSetup opens the installed
; version again. Without /UPDATEPID, Setup works as it always has.

[Run]
Filename: "{app}\{#AppExeName}"; Flags: nowait runasoriginaluser skipifnotsilent; Check: IsInAppUpdate

[Code]
const
  UPDATE_SYNCHRONIZE = $00100000;
  UPDATE_WAIT_TIMEOUT = 258;
  UPDATE_WAIT_SECONDS = 300;

var
  UpdateProcess: THandle;
  UpdateAppClosed: Boolean;
  UpdateInstalled: Boolean;

function UpdateOpenProcess(Access: DWORD; Inherit: BOOL; ProcessId: DWORD): THandle;
  external 'OpenProcess@kernel32.dll stdcall';
function UpdateWaitForSingleObject(Handle: THandle; Milliseconds: DWORD): DWORD;
  external 'WaitForSingleObject@kernel32.dll stdcall';
function UpdateCloseHandle(Handle: THandle): BOOL;
  external 'CloseHandle@kernel32.dll stdcall';

function UpdateProcessId: Integer;
begin
  Result := StrToIntDef(ExpandConstant('{param:UPDATEPID|0}'), 0);
end;

function IsInAppUpdate: Boolean;
begin
  Result := UpdateProcessId > 0;
end;

function InitializeSetup: Boolean;
begin
  Result := True;
  { Setup starts without administrator rights and then starts itself again with them. }
  if IsInAppUpdate and (IsAdmin or not IsAdminInstallMode) then
  begin
    { Opened while the app still runs, so its number cannot belong to another program later. }
    UpdateProcess := UpdateOpenProcess(UPDATE_SYNCHRONIZE, False, UpdateProcessId);
    CreateMutex('e-CALLISTO-update-' + IntToStr(UpdateProcessId));
  end;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Waited: Integer;
begin
  Result := '';
  if not IsInAppUpdate then
    Exit;
  if UpdateProcess = 0 then
    { Another account's administrator may not watch the app. Setup closes it if it is still open. }
    Sleep(5000)
  else
  begin
    Waited := 0;
    while UpdateWaitForSingleObject(UpdateProcess, 250) = UPDATE_WAIT_TIMEOUT do
    begin
      Waited := Waited + 1;
      if Waited > UPDATE_WAIT_SECONDS * 4 then
      begin
        Result := '{#AppName} is still open, so the update was not installed. Close it and update again.';
        Exit;
      end;
    end;
    UpdateCloseHandle(UpdateProcess);
    UpdateProcess := 0;
  end;
  UpdateAppClosed := True;
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
    UpdateInstalled := True;
end;

procedure DeinitializeSetup;
var
  Code: Integer;
begin
  if UpdateAppClosed and not UpdateInstalled and FileExists(ExpandConstant('{app}\{#AppExeName}')) then
    ExecAsOriginalUser(ExpandConstant('{app}\{#AppExeName}'), '', '', SW_SHOWNORMAL, ewNoWait, Code);
end;
