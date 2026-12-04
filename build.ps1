param([switch]$SkipTests)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$borealPython = Join-Path $PSScriptRoot '.venv-read-only\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $borealPython)) {
    py -3.14 -m venv .venv-read-only
    if ($LASTEXITCODE -ne 0) { throw 'Création environnement impossible.' }
}
& $borealPython -m pip install --no-index --find-links wheels -r requirements-gui.txt
if ($LASTEXITCODE -ne 0) { throw 'Dépendances manquantes dans wheels/ ; voir docs/INTERFACE.md.' }
& $borealPython tools\make_icon.py
if ($LASTEXITCODE -ne 0) { throw 'Icône impossible.' }
# Éviter les DLL homonymes d'autres outils du poste lors de l'analyse native.
$borealPreviousPath = $env:PATH
$env:PATH = @((Split-Path -Parent $borealPython), (Join-Path $env:SystemRoot 'System32'), $env:SystemRoot) -join ';'
if (-not $SkipTests) {
    & $borealPython -m unittest discover -s tests -v
    if ($LASTEXITCODE -ne 0) { throw 'Tests en échec.' }
}
& $borealPython -m PyInstaller --noconfirm --clean Boreal.spec
if ($LASTEXITCODE -ne 0) { throw 'Build en échec.' }
& $borealPython tools\audit_build.py
if ($LASTEXITCODE -ne 0) { throw 'Audit du build en échec.' }
$env:PATH = $borealPreviousPath
foreach ($borealVariant in @('light', 'dark')) {
    $borealSmokeOutput = if ($borealVariant -eq 'light') { 'tests\gui-exe-smoke.json' } else { 'tests\gui-exe-dark-smoke.json' }
    $borealSmokeArgs = @('--self-test','--output-json',$borealSmokeOutput,'--screenshot',("tests\gui-exe-" + $borealVariant + '.png'))
    if ($borealVariant -eq 'dark') { $borealSmokeArgs += @('--language','en','--theme','dark') }
    $borealSelfTest = Start-Process -FilePath (Join-Path $PSScriptRoot 'dist\Clavier-Boreal.exe') -ArgumentList $borealSmokeArgs -WorkingDirectory $PSScriptRoot -WindowStyle Hidden -PassThru
    if (-not $borealSelfTest.WaitForExit(45000)) { throw 'Autotest EXE bloqué : consulter la fenêtre de diagnostic.' }
    if ($borealSelfTest.ExitCode -ne 0) { throw 'Test autonome EXE en échec.' }
    $borealSmokeResult = Get-Content -LiteralPath $borealSmokeOutput -Raw | ConvertFrom-Json
    if ($borealSmokeResult.status -ne 'ok' -or $borealSmokeResult.hid_loaded -ne $false -or $borealSmokeResult.network_guard -ne $true) {
        throw 'Résultat autotest EXE incomplet.'
    }
}
Write-Host 'EXE autonome vérifié : dist\Clavier-Boreal.exe'
