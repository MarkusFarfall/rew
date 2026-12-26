$ErrorActionPreference="Stop"
Set-Location "$PSScriptRoot\.."
function Invoke-BuildStep([string]$Tool, [string[]]$Arguments){
    & $Tool @Arguments
    if ($LASTEXITCODE) {throw "$Tool returned $LASTEXITCODE"}
}
& ./desktop/engine.ps1
Invoke-BuildStep python @("-B","desktop/test_engine.py")
Invoke-BuildStep node_modules/.bin/tsc.cmd @("-p","desktop","--noEmit")
Invoke-BuildStep node_modules/.bin/vite.cmd @("build","--config","desktop/vite.config.ts")
Set-Location desktop
Invoke-BuildStep ./node_modules/.bin/tauri.cmd @("build","--bundles","nsis","--ci")
New-Item -ItemType Directory -Force release | Out-Null
Copy-Item "target/release/bundle/nsis/Bridge Studio_5.1.0_x64-setup.exe" release/Bridge-Studio-5.1.0-Setup.exe
Invoke-BuildStep python @("-B","package_portable.py")
Get-FileHash release/* | Format-List
