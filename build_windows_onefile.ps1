param(
  [string]$ScriptPath = ".\modrinth_server_filter_gui.py",
  [string]$OutDir = ".\build-artifacts\windows"
)
$ErrorActionPreference = 'Stop'
python -m pip install --upgrade pyinstaller
python -m PyInstaller --noconfirm --onefile --windowed --name modrinth-server-filter-gui --distpath "$OutDir" "$ScriptPath"
Write-Host "Built: $OutDir\modrinth-server-filter-gui.exe"
