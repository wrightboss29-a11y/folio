$ErrorActionPreference = 'Stop'
$TaskName = 'Folio Personal Market Monitor'
$Removed = $false
try {
    if (Get-ScheduledTask -TaskName $TaskName -ErrorAction Stop) {
        Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
        $Removed = $true
    }
} catch { }
$StartupLink = Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs\Startup\Folio Personal Market Monitor.lnk'
if (Test-Path -LiteralPath $StartupLink) {
    Remove-Item -LiteralPath $StartupLink -Force
    $Removed = $true
}
if ($Removed) {
    Write-Output 'Folio will no longer start when you sign in. Your app and saved data are unchanged.'
} else {
    Write-Output 'Folio automatic startup is already off.'
}
