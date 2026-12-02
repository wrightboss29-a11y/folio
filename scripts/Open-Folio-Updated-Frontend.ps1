param([switch]$NoBrowser)
$ErrorActionPreference = 'Stop'
$ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$PreviewPort = 4173
$PreviewUrl = "http://127.0.0.1:$PreviewPort/"
$BuiltIndexPath = Join-Path $ProjectRoot 'dist\index.html'
if (-not (Test-Path -LiteralPath $BuiltIndexPath)) { throw 'The production frontend is missing. Build Folio before opening the updated frontend.' }
$BuiltBundleMatch = [regex]::Match((Get-Content -LiteralPath $BuiltIndexPath -Raw), '/assets/index-[^" ]+\.js')
if (-not $BuiltBundleMatch.Success) { throw 'The production frontend entry could not be identified. Build Folio before opening the updated frontend.' }
$BuiltBundlePath = $BuiltBundleMatch.Value

function Test-FolioHealth([int]$Port) {
    try {
        $Health = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/api/health" -TimeoutSec 2
        return [bool]$Health.ok -and $Health.version -eq '0.3.0'
    } catch { return $false }
}

function Test-LocalPortAvailable([int]$Port) {
    $Listener = $null
    try {
        $Listener = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, $Port)
        $Listener.Server.ExclusiveAddressUse = $true
        $Listener.Start()
        return $true
    } catch { return $false }
    finally { if ($Listener) { $Listener.Stop() } }
}

function Test-UpdatedPreview {
    try {
        $Page = Invoke-WebRequest -Uri $PreviewUrl -TimeoutSec 2 -UseBasicParsing
        return $Page.StatusCode -eq 200 -and $Page.Content.Contains($BuiltBundlePath)
    } catch { return $false }
}

if (-not (Test-FolioHealth 8766)) {
    throw 'Folio API on 127.0.0.1:8766 is not healthy. No frontend or monitor was started.'
}

$StartedPreview = $null
if (-not (Test-UpdatedPreview)) {
    if (-not (Test-LocalPortAvailable $PreviewPort)) {
        throw "Port $PreviewPort is occupied by an unrecognized service. No process was stopped or replaced."
    }
    $ViteCli = Join-Path $ProjectRoot 'node_modules\.bin\vite.cmd'
    if (-not (Test-Path -LiteralPath $ViteCli)) {
        throw 'The existing Vite executable is missing. Restore the project dependencies before opening this frontend.'
    }
    $PreviewArgs = '/d /c ""' + $ViteCli + '" preview --host 127.0.0.1 --port 4173 --strictPort"'
    $StartedPreview = Start-Process -FilePath $env:ComSpec -ArgumentList $PreviewArgs -WorkingDirectory $ProjectRoot -WindowStyle Hidden -PassThru
    $Ready = $false
    for ($Attempt = 0; $Attempt -lt 20; $Attempt++) {
        Start-Sleep -Milliseconds 500
        if (Test-UpdatedPreview) { $Ready = $true; break }
        if ($StartedPreview.HasExited) { break }
    }
    if (-not $Ready) {
        if ($StartedPreview -and -not $StartedPreview.HasExited) {
            & taskkill.exe /PID $StartedPreview.Id /T /F | Out-Null
        }
        throw 'The updated frontend did not become healthy. The existing Folio monitor and data were left untouched.'
    }
}

if (-not $NoBrowser) {
    try {
        Start-Process -FilePath $PreviewUrl -ErrorAction Stop
    } catch {
        Write-Warning "The updated frontend is ready at $PreviewUrl, but Windows could not open the browser automatically. Open that local address manually."
    }
}
Write-Output "Updated Folio frontend ($BuiltBundlePath) is available at $PreviewUrl and uses the existing 8766 API."
