; StaTable_setup.iss - Inno Setup 6 Windows Installer Script for StaTable
; Supports English, Simplified Chinese, Traditional Chinese, and Korean (global / Asia ready).
;
; Invoked automatically by code/tools/build_release_package.py --installer:
;   ISCC.exe /DAppVersion=3.7.0 /DSourceDir=... /DOutputDir=... /DLicenseFile=... StaTable_setup.iss

#ifndef AppVersion
  #define AppVersion "3.7.0"
#endif
#ifndef SourceDir
  #define SourceDir "..\..\dist_package\StaTable-CookingHeater-Package-v3.7.0"
#endif
#ifndef OutputDir
  #define OutputDir "..\..\dist_package"
#endif
#ifndef LicenseFile
  #define LicenseFile "..\..\LICENSE"
#endif

[Setup]
AppId={{8F9D4A62-4C17-4A9E-9F2B-6C5E2A318B4D}
AppName=StaTable
AppVersion={#AppVersion}
AppVerName=StaTable {#AppVersion}
AppPublisher=Hideki Akashi
AppPublisherURL=https://github.com/akashi-hideki/StaTable
AppSupportURL=https://github.com/akashi-hideki/StaTable/issues
AppUpdatesURL=https://github.com/akashi-hideki/StaTable/releases
DefaultDirName={autopf}\StaTable
DefaultGroupName=StaTable
DisableProgramGroupPage=yes
LicenseFile={#LicenseFile}
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir={#OutputDir}
OutputBaseFilename=StaTable-Setup-v{#AppVersion}-x64
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ShowLanguageDialog=auto
LanguageDetectionMethod=uilanguage
ChangesAssociations=yes
UninstallDisplayIcon={app}\StaTable\StaTable.exe
UninstallDisplayName=StaTable {#AppVersion}

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "chinesesimplified"; MessagesFile: "compiler:Default.isl,inno_languages\ChineseSimplified.isl"
Name: "chinesetraditional"; MessagesFile: "compiler:Default.isl,inno_languages\ChineseTraditional.isl"
Name: "korean"; MessagesFile: "compiler:Languages\Korean.isl"

[CustomMessages]
english.TaskDesktop=Create a &desktop shortcut
chinesesimplified.TaskDesktop=创建桌面快捷方式(&D)
chinesetraditional.TaskDesktop=建立桌面捷徑(&D)
korean.TaskDesktop=바탕 화면에 바로 가기 만들기(&D)

english.TaskAssoc=Associate .statable project files with StaTable
chinesesimplified.TaskAssoc=关联 .statable 项目文件到 StaTable
chinesetraditional.TaskAssoc=將 .statable 專案檔案關聯至 StaTable
korean.TaskAssoc=.statable 프로젝트 파일을 StaTable에 연결

english.GroupAdditional=Additional shortcuts & integration:
chinesesimplified.GroupAdditional=附加快捷方式与集成：
chinesetraditional.GroupAdditional=其他捷徑與整合：
korean.GroupAdditional=추가 바로 가기 및 통합:

english.LaunchApp=Launch StaTable
chinesesimplified.LaunchApp=立即启动 StaTable
chinesetraditional.LaunchApp=立即啟動 StaTable
korean.LaunchApp=StaTable 실행

english.MenuManualEn=User's Manual (English)
chinesesimplified.MenuManualEn=用户手册 (English)
chinesetraditional.MenuManualEn=使用手冊 (English)
korean.MenuManualEn=사용자 매뉴얼 (English)

english.MenuManualZh=User's Manual (Chinese)
chinesesimplified.MenuManualZh=用户手册 (简体中文)
chinesetraditional.MenuManualZh=使用手冊 (简体中文)
korean.MenuManualZh=사용자 매뉴얼 (简体中文)

english.MenuTutorialEn=Tutorial (English)
chinesesimplified.MenuTutorialEn=动手教程 (English)
chinesetraditional.MenuTutorialEn=教學指南 (English)
korean.MenuTutorialEn=튜토리얼 (English)

english.MenuTutorialZh=Tutorial (Chinese)
chinesesimplified.MenuTutorialZh=动手教程 (简体中文)
chinesetraditional.MenuTutorialZh=教學指南 (简体中文)
korean.MenuTutorialZh=튜토리얼 (简体中文)

english.MenuSamples=Sample Projects Folder
chinesesimplified.MenuSamples=示例项目文件夹
chinesetraditional.MenuSamples=範例專案資料夾
korean.MenuSamples=샘플 프로젝트 폴더

english.MenuDocs=Documentation Folder
chinesesimplified.MenuDocs=文档文件夹
chinesetraditional.MenuDocs=文件資料夾
korean.MenuDocs=문서 폴더

[Tasks]
Name: "desktopicon"; Description: "{cm:TaskDesktop}"; GroupDescription: "{cm:GroupAdditional}"
Name: "assocstatable"; Description: "{cm:TaskAssoc}"; GroupDescription: "{cm:GroupAdditional}"

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\StaTable\StaTable"; Filename: "{app}\StaTable\StaTable.exe"; WorkingDir: "{app}"
Name: "{autoprograms}\StaTable\{cm:MenuManualEn}"; Filename: "{app}\docs\USERS_MANUAL_en.md"
Name: "{autoprograms}\StaTable\{cm:MenuManualZh}"; Filename: "{app}\docs\USERS_MANUAL_zh.md"
Name: "{autoprograms}\StaTable\{cm:MenuTutorialEn}"; Filename: "{app}\docs\TUTORIAL_en.md"
Name: "{autoprograms}\StaTable\{cm:MenuTutorialZh}"; Filename: "{app}\docs\TUTORIAL_zh.md"
Name: "{autoprograms}\StaTable\{cm:MenuSamples}"; Filename: "{app}\samples"
Name: "{autoprograms}\StaTable\{cm:MenuDocs}"; Filename: "{app}\docs"
Name: "{autoprograms}\StaTable\{cm:UninstallProgram,StaTable}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\StaTable"; Filename: "{app}\StaTable\StaTable.exe"; WorkingDir: "{app}"; Tasks: desktopicon

[Registry]
; Per-user (HKCU) or All-users (HKLM) automatically via HKA -- works with or without admin rights
Root: HKA; Subkey: "Software\Classes\.statable"; ValueType: string; ValueName: ""; ValueData: "StaTable.Project"; Flags: uninsdeletevalue; Tasks: assocstatable
Root: HKA; Subkey: "Software\Classes\StaTable.Project"; ValueType: string; ValueName: ""; ValueData: "StaTable State Machine Project"; Flags: uninsdeletekey; Tasks: assocstatable
Root: HKA; Subkey: "Software\Classes\StaTable.Project\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: "{app}\StaTable\StaTable.exe,0"; Tasks: assocstatable
Root: HKA; Subkey: "Software\Classes\StaTable.Project\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\StaTable\StaTable.exe"" ""%1"""; Tasks: assocstatable

[Run]
Filename: "{app}\StaTable\StaTable.exe"; Description: "{cm:LaunchApp}"; WorkingDir: "{app}"; Flags: nowait postinstall skipifsilent
