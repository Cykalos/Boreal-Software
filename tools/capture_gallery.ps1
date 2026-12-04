param([switch]$Executable)
$ErrorActionPreference = 'Stop'
$galleryProject = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $galleryProject
$galleryKind = if ($Executable) { 'exe' } else { 'source' }
$gallerySavedScale = $env:QT_SCALE_FACTOR
try {
    $env:QT_SCALE_FACTOR = '1'
    foreach ($galleryTheme in @('light', 'dark', 'sakura')) {
        $galleryFolder = Join-Path $galleryProject ("tests\visual-0.8.1\" + $galleryKind + '\' + $galleryTheme)
        $galleryReport = $galleryFolder + '.json'
        $galleryArgs = @('--demo','--self-test','--window-size','1440x940','--theme',$galleryTheme,'--language','fr','--gallery',$galleryFolder,'--output-json',$galleryReport)
        if ($Executable) {
            $galleryQuotedArgs = $galleryArgs | ForEach-Object { '"' + $_ + '"' }
            $galleryProcess = Start-Process -FilePath (Join-Path $galleryProject 'dist\Clavier-Boreal.exe') -ArgumentList $galleryQuotedArgs -WorkingDirectory $galleryProject -WindowStyle Hidden -PassThru
            if (-not $galleryProcess.WaitForExit(45000)) { throw 'Gallery process timeout.' }
            if ($galleryProcess.ExitCode -ne 0) { throw 'Gallery executable failed.' }
        } else {
            & (Join-Path $galleryProject '.venv-read-only\Scripts\python.exe') (Join-Path $galleryProject 'app.py') @galleryArgs
            if ($LASTEXITCODE -ne 0) { throw 'Source gallery failed.' }
        }
        $galleryResult = Get-Content -LiteralPath $galleryReport -Raw | ConvertFrom-Json
        if ($galleryResult.status -ne 'ok' -or $galleryResult.hid_loaded -ne $false -or $galleryResult.gallery_captures -ne 20) { throw 'Incomplete gallery.' }
        Write-Output ($galleryKind + ' ' + $galleryTheme + ': 20 captures OK; no HID')
    }
} finally {
    $env:QT_SCALE_FACTOR = $gallerySavedScale
}
