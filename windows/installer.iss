; Instalador de Productividad (Inno Setup 6)
#define AppName "Productividad"
#define AppVersion "1.0.0"
#define AppExe "Productividad.exe"

[Setup]
AppId={{8C1D6E0A-5B3F-4E2A-9C7D-1F2E3A4B5C6D}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppName}
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=Output
OutputBaseFilename={#AppName}-Setup-{#AppVersion}
SetupIconFile=icono.ico
UninstallDisplayIcon={app}\{#AppExe}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=force

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"
Name: "autostart"; Description: "Abrir {#AppName} al iniciar Windows"; GroupDescription: "Opciones:"
Name: "startactive"; Description: "Activar el simulador automáticamente al abrir la app"; GroupDescription: "Opciones:"; Flags: unchecked

[Files]
Source: "dist\Productividad\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "{#AppName}"; ValueData: """{app}\{#AppExe}"""; Flags: uninsdeletevalue; Tasks: autostart

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "taskkill"; Parameters: "/F /IM {#AppExe}"; Flags: runhidden; RunOnceId: "CerrarApp"

[Code]
var
  PaginaCfg: TInputQueryWizardPage;

procedure InitializeWizard;
begin
  PaginaCfg := CreateInputQueryPage(wpSelectTasks,
    'Configuración inicial',
    'Puedes cambiar todo esto después desde el icono junto al reloj → Configuración.',
    'Formato del atajo: <ctrl>, <alt>, <shift> o <cmd> (tecla Windows) más una letra, unidos con +.');
  PaginaCfg.Add('Atajo para encender/apagar:', False);
  PaginaCfg.Add('Pausa máxima entre acciones (segundos):', False);
  PaginaCfg.Add('Cambio de pestaña (Ctrl+Tab) cada N minutos (mínimo-máximo, 0 = nunca):', False);
  PaginaCfg.Values[0] := '<ctrl>+<alt>+p';
  PaginaCfg.Values[1] := '15';
  PaginaCfg.Values[2] := '6-16';
end;

function NextButtonClick(CurPageID: Integer): Boolean;
begin
  Result := True;
  if CurPageID = PaginaCfg.ID then
  begin
    if (Pos('+', PaginaCfg.Values[0]) = 0) or (Pos('"', PaginaCfg.Values[0]) > 0) then
    begin
      MsgBox('El atajo debe tener la forma <ctrl>+<alt>+p', mbError, MB_OK);
      Result := False;
    end
    else if StrToIntDef(PaginaCfg.Values[1], 0) < 1 then
    begin
      MsgBox('La pausa máxima debe ser un número mayor que 0.', mbError, MB_OK);
      Result := False;
    end;
  end;
end;

function Booleano(Valor: Boolean): String;
begin
  if Valor then Result := 'true' else Result := 'false';
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  Ruta, Rango, Json: String;
  P, TabMin, TabMax: Integer;
  CambiarTab: Boolean;
begin
  if CurStep = ssPostInstall then
  begin
    Rango := Trim(PaginaCfg.Values[2]);
    P := Pos('-', Rango);
    if P > 0 then
    begin
      TabMin := StrToIntDef(Trim(Copy(Rango, 1, P - 1)), 6);
      TabMax := StrToIntDef(Trim(Copy(Rango, P + 1, Length(Rango))), 16);
    end
    else
    begin
      TabMin := StrToIntDef(Rango, 6);
      TabMax := TabMin;
    end;
    CambiarTab := TabMin > 0;
    if TabMin < 1 then TabMin := 6;
    if TabMax < TabMin then TabMax := TabMin;

    Ruta := ExpandConstant('{userappdata}\Productividad');
    ForceDirectories(Ruta);
    Json := '{' + #13#10 +
      '  "atajo": "' + Lowercase(Trim(PaginaCfg.Values[0])) + '",' + #13#10 +
      '  "pausa_maxima": ' + IntToStr(StrToIntDef(PaginaCfg.Values[1], 15)) + ',' + #13#10 +
      '  "cambiar_pestana": ' + Booleano(CambiarTab) + ',' + #13#10 +
      '  "pestana_min": ' + IntToStr(TabMin) + ',' + #13#10 +
      '  "pestana_max": ' + IntToStr(TabMax) + ',' + #13#10 +
      '  "iniciar_activo": ' + Booleano(WizardIsTaskSelected('startactive')) + #13#10 +
      '}';
    SaveStringToFile(Ruta + '\config.json', Json, False);
  end;
end;
