$ErrorActionPreference="Stop"
Set-Location "$PSScriptRoot\.."
New-Item -ItemType Directory -Force desktop/binaries/agent | Out-Null
if (Test-Path desktop/binaries/agent/mcp-agent-v12.17.zip) { Remove-Item -LiteralPath desktop/binaries/agent/mcp-agent-v12.17.zip }
Copy-Item mcp-agent-v12.18.zip desktop/binaries/agent/
python desktop/icon.py
# Pillow imports numpy.typing for optional type hints. Studio uses native Pillow images only.
python -m PyInstaller --clean --noconfirm --paths . --add-data "$PSScriptRoot/connector;connector" --add-data "$PSScriptRoot/sounds;sounds" --distpath desktop/binaries --workpath desktop/target/py --specpath desktop/target --log-level WARN --exclude-module tkinter --exclude-module workflow --exclude-module numpy desktop/engine.py
if ($LASTEXITCODE) {throw "Python build failed"}
