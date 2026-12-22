; Gerado por gerar.ps1, que informa Versao, Origem e Saida.
[Setup]
AppId={{6B0E7C52-3C1B-4E0B-9B43-5D0C7A0F8E21}
AppName=CS Analyzer
AppVersion={#Versao}
AppVerName=CS Analyzer {#Versao}
DefaultDirName={localappdata}\Programs\CS Analyzer
DisableProgramGroupPage=yes
DisableDirPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir={#Saida}
OutputBaseFilename=CS-Analyzer-Setup-{#Versao}
SetupIconFile=..\cs-analyzer.ico
UninstallDisplayIcon={app}\CS Analyzer.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=no

[Languages]
Name: "ptbr"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"

[InstallDelete]
; Numa atualização, não deixa bibliotecas da versão anterior.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "{#Origem}\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
Source: "..\LICENCAS.txt"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\CS Analyzer"; Filename: "{app}\CS Analyzer.exe"
Name: "{autodesktop}\CS Analyzer"; Filename: "{app}\CS Analyzer.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\CS Analyzer.exe"; Description: "{cm:LaunchProgram,CS Analyzer}"; Flags: nowait postinstall skipifsilent

[Code]
// O programa roda sem janela: precisa ser encerrado antes de trocar ou apagar os arquivos.
procedure CloseApp;
var
  Code: Integer;
begin
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /IM "CS Analyzer.exe"', '', SW_HIDE, ewWaitUntilTerminated, Code);
  Sleep(500);
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  CloseApp;
  Result := '';
end;

function InitializeUninstall: Boolean;
begin
  CloseApp;
  Result := True;
end;

procedure CurUninstallStepChanged(Step: TUninstallStep);
var
  Data: String;
begin
  if Step <> usPostUninstall then
    Exit;
  Data := ExpandConstant('{localappdata}\cs-analyzer');
  if not DirExists(Data) then
    Exit;
  if SuppressibleMsgBox('Apagar também as demos baixadas e o histórico de análises?' #13#10#13#10 +
    'Demos antigas não podem ser baixadas de novo.', mbConfirmation, MB_YESNO or MB_DEFBUTTON2, IDNO) <> IDYES then
    Exit;
  // Só o que o programa cria, nunca a pasta inteira.
  DelTree(Data + '\demos', True, True, True);
  DelTree(Data + '\awpy-data', True, True, True);
  DelTree(Data + '\boiler-writter-*', True, True, True);
  DelTree(Data + '\cs-analyzer.db*', False, True, False);
  DeleteFile(Data + '\cs-analyzer.log');
  DeleteFile(Data + '\cs-analyzer.anterior.log');
  RemoveDir(Data);
end;
