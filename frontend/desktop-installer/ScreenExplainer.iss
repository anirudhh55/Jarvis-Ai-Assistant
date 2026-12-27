[Setup]
AppId={{9C8E09C1-2ADA-4C4E-AD42-1CDA1311F03D}
AppName=Jarvis Screen Explainer
AppVersion={#AppVersion}
AppPublisher=Jarvis AI Assistant
AppPublisherURL=https://jarvis-ai-assistant-eta-three.vercel.app
DefaultDirName={localappdata}\Programs\Jarvis Screen Explainer
DefaultGroupName=Jarvis Screen Explainer
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
MinVersion=10.0.15063
WizardStyle=modern
UninstallDisplayIcon={app}\JarvisScreenExplainer.exe
SetupIconFile={#AppIcon}
OutputDir={#OutputDir}
OutputBaseFilename=JarvisScreenExplainerSetup
Compression=lzma2
SolidCompression=yes
CloseApplications=yes
RestartApplications=no

[Files]
Source: "{#BundleDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Jarvis Screen Explainer"; Filename: "{app}\JarvisScreenExplainer.exe"

[Registry]
Root: HKCU; Subkey: "Software\Classes\jarvis-screen-explainer"; ValueType: string; ValueData: "URL:Jarvis Screen Explainer"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\jarvis-screen-explainer"; ValueType: string; ValueName: "URL Protocol"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\jarvis-screen-explainer\DefaultIcon"; ValueType: string; ValueData: "{app}\JarvisScreenExplainer.exe,0"
Root: HKCU; Subkey: "Software\Classes\jarvis-screen-explainer\shell\open\command"; ValueType: string; ValueData: """{app}\JarvisScreenExplainer.exe"" ""%1"""
Root: HKCU; Subkey: "Software\Jarvis\ScreenExplainer"; Flags: uninsdeletekey

[Run]
Filename: "{app}\JarvisScreenExplainer.exe"; Description: "Open Jarvis Screen Explainer"; Flags: nowait postinstall skipifsilent
