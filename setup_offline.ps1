# Préparation locale uniquement. Ce script n'importe pas hid et n'ouvre aucun clavier.
$ErrorActionPreference = 'Stop'
$projectRoot = $PSScriptRoot
$venvDirectory = Join-Path $projectRoot '.venv-read-only'
$venvPython = Join-Path $venvDirectory 'Scripts\python.exe'

$version = & python -c 'import sys; print(str(sys.version_info.major) + "." + str(sys.version_info.minor)); print(sys.maxsize > 2**32)'
if ($LASTEXITCODE -ne 0 -or $version[0] -ne '3.14' -or $version[1] -ne 'True') {
    throw 'La wheel fournie requiert Python 3.14 x64 (présent sur ce poste lors de la préparation).'
}
if (-not (Test-Path -LiteralPath $venvPython)) {
    & python -m venv $venvDirectory
    if ($LASTEXITCODE -ne 0) { throw "Création de l'environnement local impossible." }
}
& $venvPython -m pip --disable-pip-version-check --no-cache-dir install --no-index --no-deps --require-hashes --find-links (Join-Path $projectRoot 'wheels') -r (Join-Path $projectRoot 'requirements-read-only.txt')
if ($LASTEXITCODE -ne 0) { throw 'Installation locale impossible ; aucun téléchargement tenté.' }
Write-Output 'Installation hors ligne terminée. Aucun accès HID effectué.'
Write-Output ('Pour lancer : & "' + $venvPython + '" "' + (Join-Path $projectRoot 'read_only.py') + '"')
