param(
    [Parameter(Mandatory)][string] $Compiler,
    [ValidatePattern('^\d+\.\d+\.\d+$')][string] $AppVersion = '1.0.0',
    [string] $Python = 'python'
)

$ErrorActionPreference = 'Stop'
$frontend = Split-Path -Parent $PSScriptRoot
$installer = Join-Path $frontend 'desktop-installer'
$build = Join-Path $frontend 'build/screen-explainer'
$venv = Join-Path $build 'venv'
$dist = Join-Path $build 'dist'
$output = Join-Path $build 'release'
$icon = Join-Path $build 'jarvis.ico'

New-Item -ItemType Directory -Path $build, $output -Force | Out-Null
& $Python -m venv $venv
if ($LASTEXITCODE -ne 0) { throw 'Could not create the installer build environment.' }

$buildPython = Join-Path $venv 'Scripts/python.exe'
& $buildPython -m pip install -r (Join-Path $installer 'requirements.txt')
if ($LASTEXITCODE -ne 0) { throw 'Could not install the packaging dependencies.' }

@'
import sys
from PIL import Image

with Image.open(sys.argv[1]) as image:
    image.convert('RGBA').save(sys.argv[2], sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
'@ | & $buildPython - (Join-Path $frontend 'public/icon-512.png') $icon
if ($LASTEXITCODE -ne 0) { throw 'Could not create the Windows application icon.' }

& $buildPython -m PyInstaller --noconfirm --clean --onedir --windowed --name JarvisScreenExplainer `
    --icon $icon --distpath $dist --workpath (Join-Path $build 'pyinstaller') --specpath $build `
    (Join-Path $frontend 'public/jarvis-desktop.py')
if ($LASTEXITCODE -ne 0) { throw 'Could not package the Windows companion.' }

$bundle = Join-Path $dist 'JarvisScreenExplainer'
& $Compiler "/DAppVersion=$AppVersion" "/DBundleDir=$bundle" "/DAppIcon=$icon" "/DOutputDir=$output" (Join-Path $installer 'ScreenExplainer.iss')
if ($LASTEXITCODE -ne 0) { throw 'Could not compile the Windows installer.' }

$exe = Join-Path $output 'JarvisScreenExplainerSetup.exe'
$hash = (Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash.ToLowerInvariant()
Set-Content -LiteralPath "$exe.sha256" -Value "$hash  JarvisScreenExplainerSetup.exe" -Encoding ascii
Write-Output $exe
