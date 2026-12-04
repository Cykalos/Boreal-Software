param([switch]$Executable)
$ErrorActionPreference = 'Stop'
$visualProject = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $visualProject
$visualKind = if ($Executable) { 'exe' } else { 'source' }
$visualFolder = Join-Path $visualProject ("tests\visual-0.8.1\dpi\" + $visualKind)
New-Item -ItemType Directory -Path $visualFolder -Force | Out-Null
$visualPreviousScale = $env:QT_SCALE_FACTOR
$visualResults = @()
try {
    foreach ($visualScale in @(@{ factor='1'; percent=100 }, @{ factor='1.25'; percent=125 }, @{ factor='1.5'; percent=150 })) {
        $env:QT_SCALE_FACTOR = $visualScale.factor
        foreach ($visualTheme in @('light','dark','sakura')) {
            $visualStem = $visualTheme + '-' + $visualScale.percent
            $visualJson = Join-Path $visualFolder ($visualStem + '.json')
            $visualPng = Join-Path $visualFolder ($visualStem + '.png')
            $visualArgs = @('--demo','--self-test','--window-size','1280x720','--theme',$visualTheme,'--language','fr','--output-json',$visualJson,'--screenshot',$visualPng)
            if ($Executable) {
                # Start-Process demande une ligne correctement citée pour ces chemins avec espaces.
                $visualQuotedArgs = $visualArgs | ForEach-Object { '"' + $_ + '"' }
                $visualProcess = Start-Process -FilePath (Join-Path $visualProject 'dist\Clavier-Boreal.exe') -ArgumentList $visualQuotedArgs -WorkingDirectory $visualProject -WindowStyle Hidden -PassThru
                if (-not $visualProcess.WaitForExit(45000)) { throw ('Capture bloquée : ' + $visualStem) }
                if ($visualProcess.ExitCode -ne 0) { throw ('Autotest EXE en échec : ' + $visualStem) }
            } else {
                & (Join-Path $visualProject '.venv-read-only\Scripts\python.exe') (Join-Path $visualProject 'app.py') @visualArgs
                if ($LASTEXITCODE -ne 0) { throw ('Autotest source en échec : ' + $visualStem) }
            }
            $visualReport = Get-Content -LiteralPath $visualJson -Raw | ConvertFrom-Json
            if ($visualReport.status -ne 'ok' -or $visualReport.hid_loaded -ne $false -or $visualReport.visual.failures.Count -ne 0) {
                throw ('Contrôle visuel en échec : ' + $visualStem)
            }
            $visualExpectedScale = [double]::Parse($visualScale.factor,[Globalization.CultureInfo]::InvariantCulture)
            if ([Math]::Abs($visualReport.visual.device_pixel_ratio - $visualExpectedScale) -gt 0.01) { throw 'Échelle effective différente de celle demandée.' }
            if (($visualReport.visual.logical_size -join 'x') -ne '1280x720') { throw 'Taille logique inattendue.' }
            $visualResults += [pscustomobject]@{ theme=$visualTheme; scale_percent=$visualScale.percent; logical_size=$visualReport.visual.logical_size; image_pixels=$visualReport.visual.image_pixels; legend_count=$visualReport.visual.legend_count; failures=$visualReport.visual.failures; png=$visualPng }
            Write-Output ($visualKind + ' ' + $visualStem + ' : OK, DPR=' + $visualReport.visual.device_pixel_ratio)
        }
    }
    [pscustomobject]@{ status='ok'; method='QT_SCALE_FACTOR; aucun réglage DPI Windows modifié'; mode='--demo --self-test, aucun HID'; captures=$visualResults } | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath (Join-Path $visualFolder 'matrix.json') -Encoding utf8
} finally {
    $env:QT_SCALE_FACTOR = $visualPreviousScale
}
