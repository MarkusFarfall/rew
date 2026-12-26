$ErrorActionPreference="Stop"
Set-Location "$PSScriptRoot\.."
New-Item -ItemType Directory -Force desktop/binaries/agent | Out-Null
if (Test-Path desktop/binaries/agent/mcp-agent-v8.0.zip) { Remove-Item -LiteralPath desktop/binaries/agent/mcp-agent-v8.0.zip }
Copy-Item mcp-agent-v9.0.zip desktop/binaries/agent/
python desktop/icon.py
python -m PyInstaller --clean --noconfirm --paths . --distpath desktop/binaries --workpath desktop/target/py --specpath desktop/target --log-level WARN --exclude-module tkinter desktop/engine.py
if ($LASTEXITCODE) {throw "Python build failed"}
