[Setup]
AppId={{E3C21A11-8A3E-4C67-9C8B-4B68F1B0D201}
AppName=中文原生编译器
#ifndef AppVersion
  #define AppVersion "0.1.0"
#endif
AppVersion={#AppVersion}
AppPublisher=Chinese Native Compiler Project
DefaultDirName={autopf}\中文原生编译器
DefaultGroupName=中文原生编译器
OutputDir=..\..\dist
OutputBaseFilename=zhong-windows-setup
ArchitecturesInstallIn64BitMode=x64
PrivilegesRequired=admin
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
UninstallDisplayName=中文原生编译器

[Files]
Source: "..\..\dist\zhong.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\..\LICENSE"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\中文编译器终端"; Filename: "{cmd}"; Parameters: "/K ""{app}\zhong.exe 环境"""
Name: "{group}\卸载中文原生编译器"; Filename: "{uninstallexe}"

[Run]
Filename: "{app}\zhong.exe"; Parameters: "环境"; Flags: postinstall skipifsilent
