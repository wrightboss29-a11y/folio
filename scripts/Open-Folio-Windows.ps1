param([switch]$NoBrowser, [switch]$SkipAutoStartSetup, [switch]$ModelOnly, [string]$DataDirectory = '')
$ErrorActionPreference = 'Stop'
$ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$DataRoot = if ($DataDirectory) { [System.IO.Path]::GetFullPath($DataDirectory) } else { Join-Path $ProjectRoot 'data' }
$PythonExe = Join-Path $ProjectRoot '.venv\Scripts\python.exe'
$env:PYTHONDONTWRITEBYTECODE = '1'
if (-not (Test-Path -LiteralPath $PythonExe)) {
    $PythonExe = Join-Path $ProjectRoot 'python\python.exe'  # shipped inside the installed app
}
if (-not (Test-Path -LiteralPath $PythonExe)) {
    $PythonCommand = Get-Command python.exe -ErrorAction SilentlyContinue
    if (-not $PythonCommand) { throw 'Python 3.11 or newer is required. See START-WINDOWS.md.' }
    $PythonExe = $PythonCommand.Source
}
$ReaderModule = Join-Path $ProjectRoot 'backend\publisher_reader.py'
$ReaderVersionMatch = [regex]::Match((Get-Content -LiteralPath $ReaderModule -Raw), '(?m)^\s*ARTICLE_TEXT_VERSION\s*=\s*(\d+)')
if (-not $ReaderVersionMatch.Success) { throw 'Folio could not determine the current article reader version.' }
$RequiredReaderVersion = [int]$ReaderVersionMatch.Groups[1].Value
New-Item -ItemType Directory -Force -Path $DataRoot | Out-Null

function Get-FolioApiHealth([int]$Port = 8766) {
    try {
        $Health = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/api/health" -TimeoutSec 2
        if ([bool]$Health.ok -and $Health.version -eq '0.3.0') { return $Health }
    }
    catch {}
    return $null
}

function Test-FolioApi([int]$Port = 8766) {
    return $null -ne (Get-FolioApiHealth -Port $Port)
}

function Test-FolioPortAvailable([int]$Port) {
    $Listener = $null
    try {
        $Listener = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, $Port)
        $Listener.Server.ExclusiveAddressUse = $true
        $Listener.Start()
        return $true
    } catch {
        return $false
    } finally {
        if ($Listener) { $Listener.Stop() }
    }
}

function Set-FolioStartupShortcut {
    $StartupFolder = Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs\Startup'
    New-Item -ItemType Directory -Force -Path $StartupFolder | Out-Null
    $ShortcutPath = Join-Path $StartupFolder 'Folio Personal Market Monitor.lnk'
    $LauncherScript = Join-Path $PSScriptRoot 'Open-Folio-Windows.ps1'
    $PowerShell = Join-Path $env:WINDIR 'System32\WindowsPowerShell\v1.0\powershell.exe'
    $Shell = New-Object -ComObject WScript.Shell
    $Shortcut = $Shell.CreateShortcut($ShortcutPath)
    $Shortcut.TargetPath = $PowerShell
    $Shortcut.Arguments = "-NoLogo -NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$LauncherScript`" -NoBrowser -SkipAutoStartSetup"
    $Shortcut.WorkingDirectory = $ProjectRoot
    $Shortcut.Description = 'Start Folio source monitoring at Windows sign-in.'
    $Shortcut.Save()
}

$env:FOLIO_LOCAL_ENGINE = 'llamacpp'
$env:FOLIO_LOCAL_URL = 'http://127.0.0.1:1235'

function Start-FolioModel {
# Only the explicit model configuration may choose weights. No bundled C: fallback.
$ContextSize = 8192
$MinimumFreeDisk = 1GB
$MinimumFreeMemory = 5GB
$LocalConfig = Join-Path $DataRoot 'local-ai.json'
if (-not (Test-Path -LiteralPath $LocalConfig)) {
    $Message = 'No local model file is configured. Restore the saved external-drive model configuration; Folio will keep monitoring sources.'
    Set-Content -LiteralPath (Join-Path $DataRoot 'ai-paused-disk-space.txt') -Value $Message -Encoding UTF8
    Write-Warning $Message
    return
}
if (Test-Path -LiteralPath $LocalConfig) {
    $Config = Get-Content -LiteralPath $LocalConfig -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($Config.alias -notmatch '^[A-Za-z0-9._:-]{1,100}$' -or -not [System.IO.Path]::IsPathRooted($Config.model_path) -or $Config.model_path.Contains('"')) { throw 'Invalid local AI configuration.' }
    $ModelPath = [string]$Config.model_path
    $ModelAlias = [string]$Config.alias
    $ExpectedBytes = [long]$Config.expected_bytes
    $ContextSize = [int]$Config.context_size
    if ($null -ne $Config.minimum_free_disk_gb) {
        if ([double]$Config.minimum_free_disk_gb -lt 1 -or [double]$Config.minimum_free_disk_gb -gt 20) { throw 'Invalid free-space reserve in local AI configuration.' }
        $MinimumFreeDisk = [long]([double]$Config.minimum_free_disk_gb * 1GB)
    }
    if ($ExpectedBytes -lt 1MB -or $ContextSize -lt 4096 -or $ContextSize -gt 16384) { throw 'Invalid model size or context limit in local AI configuration.' }
}
$LlamaServer = Get-ChildItem -LiteralPath (Join-Path $ProjectRoot 'runtime\llamacpp') -Filter 'llama-server.exe' -Recurse -File -ErrorAction SilentlyContinue | Select-Object -First 1
$ModelPresent = $false
try {
    $ModelPresent = Test-Path -LiteralPath $ModelPath
    if ($ModelPresent -and (Get-Item -LiteralPath $ModelPath).Length -ne $ExpectedBytes) {
        Write-Warning 'The local AI model is incomplete. Folio will open with AI paused; repair the model before using analysis.'
        $ModelPresent = $false
    }
    if ($ModelPresent) {
        $ModelStream = [System.IO.File]::OpenRead($ModelPath)
        try { $Header = New-Object byte[] 4; [void]$ModelStream.Read($Header, 0, 4); $ModelPresent = [System.Text.Encoding]::ASCII.GetString($Header) -eq 'GGUF' }
        finally { $ModelStream.Dispose() }
    }
} catch {
    $ModelPresent = $false
    Write-Warning 'The configured local model could not be read. Folio will open with AI paused; reconnect the model drive and reopen Folio.'
}
$DriveRoot = [System.IO.Path]::GetPathRoot($ModelPath)
$FreeBytes = 0L
try {
    $ModelDrive = [System.IO.DriveInfo]::new($DriveRoot)
    if ($ModelDrive.IsReady) { $FreeBytes = $ModelDrive.AvailableFreeSpace }
} catch {
    # An external model drive can be disconnected. Keep Folio's dashboard and
    # source monitor available, while the missing model follows the pause path below.
}
$AiDiskReady = $FreeBytes -ge $MinimumFreeDisk
$AiReady = $false
try { $AiReady = @((Invoke-RestMethod -Uri 'http://127.0.0.1:1235/v1/models' -TimeoutSec 2).data.id) -contains $ModelAlias } catch {}
if (-not $AiReady -and -not (Test-FolioPortAvailable -Port 1235)) {
    $Message = 'The local AI port is occupied or could not be checked safely. Folio will keep analysis paused and will not start a duplicate server.'
    Set-Content -LiteralPath (Join-Path $DataRoot 'ai-paused-disk-space.txt') -Value $Message -Encoding UTF8
    Write-Warning $Message
    return
}
$AvailableMemory = 0
try { $AvailableMemory = [long](Get-CimInstance Win32_OperatingSystem -ErrorAction Stop).FreePhysicalMemory * 1KB }
catch {
    try {
        Add-Type -AssemblyName Microsoft.VisualBasic
        $AvailableMemory = [long][Microsoft.VisualBasic.Devices.ComputerInfo]::new().AvailablePhysicalMemory
    } catch {
        try {
            if (-not ('FolioNativeMemoryStatus' -as [type])) {
                Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public static class FolioNativeMemoryStatus {
    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Auto)]
    public class MEMORYSTATUSEX {
        public uint dwLength;
        public uint dwMemoryLoad;
        public ulong ullTotalPhys;
        public ulong ullAvailPhys;
        public ulong ullTotalPageFile;
        public ulong ullAvailPageFile;
        public ulong ullTotalVirtual;
        public ulong ullAvailVirtual;
        public ulong ullAvailExtendedVirtual;
        public MEMORYSTATUSEX() { dwLength = (uint)Marshal.SizeOf(typeof(MEMORYSTATUSEX)); }
    }
    [DllImport("kernel32.dll", SetLastError = true)]
    public static extern bool GlobalMemoryStatusEx([In, Out] MEMORYSTATUSEX status);
}
'@ -ErrorAction Stop
            }
            $MemoryStatus = [FolioNativeMemoryStatus+MEMORYSTATUSEX]::new()
            if ([FolioNativeMemoryStatus]::GlobalMemoryStatusEx($MemoryStatus)) {
                $AvailableMemory = [long]$MemoryStatus.ullAvailPhys
            }
        } catch {}
    }
}
$AiMemoryReady = $AiReady -or $AvailableMemory -ge $MinimumFreeMemory
if ($ModelPresent -and $LlamaServer -and $AiReady) {
    Remove-Item -LiteralPath (Join-Path $DataRoot 'ai-paused-disk-space.txt') -Force -ErrorAction SilentlyContinue
}
if ($ModelPresent -and $LlamaServer -and -not $AiDiskReady -and -not $AiReady) {
    $DriveName = $DriveRoot.TrimEnd('\')
    $ReserveGB = [math]::Round($MinimumFreeDisk/1GB,1)
    $Message = "Local AI is paused until at least $ReserveGB GB is free on $DriveName. Folio's dashboard and source monitor remain available. Folio checks resources automatically and resumes when ready."
    Set-Content -LiteralPath (Join-Path $DataRoot 'ai-paused-disk-space.txt') -Value $Message -Encoding UTF8
    Write-Warning $Message
}
if ($ModelPresent -and $LlamaServer -and $AiDiskReady -and -not $AiMemoryReady) {
    if ($AvailableMemory -gt 0) {
        $AvailableMemoryGB = [math]::Round($AvailableMemory / 1GB, 1)
        $Message = "Local AI is paused because only $AvailableMemoryGB GB of physical memory is available; Folio requires at least 5 GB before loading the model. Close unused applications; Folio checks again automatically. The dashboard and source monitor remain available."
    } else {
        $Message = 'Local AI is paused because Folio could not confirm 5 GB of available memory before loading the model. Folio checks again automatically. The dashboard and source monitor remain available.'
    }
    Set-Content -LiteralPath (Join-Path $DataRoot 'ai-paused-disk-space.txt') -Value $Message -Encoding UTF8
    Write-Warning $Message
}
if ($ModelPresent -and $LlamaServer -and $AiDiskReady -and $AiMemoryReady) {
    Remove-Item -LiteralPath (Join-Path $DataRoot 'ai-paused-disk-space.txt') -Force -ErrorAction SilentlyContinue
    try { $AiReady = @((Invoke-RestMethod -Uri 'http://127.0.0.1:1235/v1/models' -TimeoutSec 2).data.id) -contains $ModelAlias }
    catch { $AiReady = $false }
    if (-not $AiReady) {
        $Threads = [Math]::Max(2, [Math]::Min(8, [Environment]::ProcessorCount - 2))
        $LlamaArgs = "--model `"$ModelPath`" --alias $ModelAlias --host 127.0.0.1 --port 1235 --ctx-size $ContextSize --parallel 1 --threads $Threads"
        $AiProcess = Start-Process -FilePath $LlamaServer.FullName -ArgumentList $LlamaArgs -WorkingDirectory (Split-Path -Parent $LlamaServer.FullName) -WindowStyle Hidden -RedirectStandardOutput (Join-Path $DataRoot 'ai-out.log') -RedirectStandardError (Join-Path $DataRoot 'ai-error.log') -PassThru
        $AiDeadline = (Get-Date).AddSeconds(120)
        while ((Get-Date) -lt $AiDeadline -and -not $AiReady) {
            Start-Sleep -Seconds 2
            try { $AiReady = @((Invoke-RestMethod -Uri 'http://127.0.0.1:1235/v1/models' -TimeoutSec 2).data.id) -contains $ModelAlias }
            catch { $AiReady = $false }
            if ($AiProcess.HasExited) { break }
        }
    }
    if (-not $AiReady) {
        $Message = 'The configured local model did not become ready. Folio will check again automatically; startup details are in data\ai-error.log. The dashboard and source monitor remain available.'
        Set-Content -LiteralPath (Join-Path $DataRoot 'ai-paused-disk-space.txt') -Value $Message -Encoding UTF8
        Write-Warning $Message
    }
} elseif (-not $ModelPresent -or -not $LlamaServer) {
    $Message = 'The configured local AI model or runtime is unavailable. Connect the configured model drive; Folio checks every 30 seconds and resumes automatically when ready. The dashboard and source monitor remain available.'
    Set-Content -LiteralPath (Join-Path $DataRoot 'ai-paused-disk-space.txt') -Value $Message -Encoding UTF8
    Write-Warning $Message
}
}

# Coordinate desktop launches and automatic reconnect checks across processes.
if ($ModelOnly) {
$ModelMutex = [System.Threading.Mutex]::new($false, 'Local\FolioModelServer1235')
$ModelMutexAcquired = $false
try {
    try { $ModelMutexAcquired = $ModelMutex.WaitOne(0) }
    catch [System.Threading.AbandonedMutexException] { $ModelMutexAcquired = $true }
    if ($ModelMutexAcquired) {
        try { Start-FolioModel }
        catch {
            $Message = 'The local model could not start with its saved configuration. Folio will check again automatically; the dashboard and source monitor remain available.'
            Set-Content -LiteralPath (Join-Path $DataRoot 'ai-paused-disk-space.txt') -Value $Message -Encoding UTF8
            Write-Warning $Message
        }
    }
} finally {
    if ($ModelMutexAcquired) { $ModelMutex.ReleaseMutex() }
    $ModelMutex.Dispose()
}
return
}

# Set the AI engine mode in the monitor process before it starts. Its workers
# inherit this setting; setting it only in the launcher would leave analysis offline.
$FolioCandidates = @(8766, 8765, 8767, 8768, 18766)
$FolioStartCandidates = @(8766, 8767, 8768, 18766)
$FolioPort = 0
$FolioHealth = $null
foreach ($CandidatePort in $FolioCandidates) {
    $CandidateHealth = Get-FolioApiHealth -Port $CandidatePort
    if ($null -ne $CandidateHealth) {
        $FolioPort = $CandidatePort
        $FolioHealth = $CandidateHealth
        break
    }
}
if (-not $FolioPort) {
    $FolioPort = 0
    foreach ($CandidatePort in $FolioStartCandidates) {
        if (Test-FolioPortAvailable -Port $CandidatePort) {
            $FolioPort = $CandidatePort
            break
        }
    }
    if (-not $FolioPort) {
        throw "No Folio local port is available ($($FolioStartCandidates -join ', ')). No second monitor was started. Keep existing services running and free one of those ports before retrying."
    }
    if ($FolioPort -ne 8766) { Write-Warning "Default port 8766 is unavailable. Folio will use alternate local port $FolioPort." }
    $ServiceArgs = "-m backend.server --host 127.0.0.1 --port $FolioPort --data-dir `"$DataRoot`""
    $ServiceProcess = Start-Process -FilePath $PythonExe -ArgumentList $ServiceArgs -WorkingDirectory $ProjectRoot -WindowStyle Hidden -RedirectStandardOutput (Join-Path $DataRoot 'service-out.log') -RedirectStandardError (Join-Path $DataRoot 'service-error.log') -PassThru
    $Deadline = (Get-Date).AddSeconds(40)
    while ((Get-Date) -lt $Deadline -and -not (Test-FolioApi -Port $FolioPort)) {
        if ($ServiceProcess.HasExited) { break }
        Start-Sleep -Milliseconds 500
    }
    if (-not (Test-FolioApi -Port $FolioPort)) {
        throw "Folio did not pass its health check on port $FolioPort. No alternate monitor was started. Check data\service-error.log."
    }
    $FolioHealth = Get-FolioApiHealth -Port $FolioPort
}

$LoadedReaderVersion = 0
if ($null -ne $FolioHealth -and $null -ne $FolioHealth.article_reader_version) {
    try { $LoadedReaderVersion = [int]$FolioHealth.article_reader_version } catch {}
}
$UpdateNoticePath = Join-Path $DataRoot 'backend-update-required.txt'
if ($LoadedReaderVersion -lt $RequiredReaderVersion) {
    $Message = "The running Folio monitor has not loaded the current News reader (running version $LoadedReaderVersion; installed version $RequiredReaderVersion). Folio kept the existing monitor and database safe. Its News article text may remain cached until the existing service is safely reloaded."
    Set-Content -LiteralPath $UpdateNoticePath -Value $Message -Encoding UTF8
    Write-Warning $Message
} else {
    Remove-Item -LiteralPath $UpdateNoticePath -Force -ErrorAction SilentlyContinue
}

if (-not $SkipAutoStartSetup) {
    $TaskName = 'Folio Personal Market Monitor'
    $ExistingTask = $null
    $TaskQuerySucceeded = $true
    try { $ExistingTask = Get-ScheduledTask -TaskName $TaskName -ErrorAction Stop }
    catch { $TaskQuerySucceeded = $false }
    if ($TaskQuerySucceeded -and $ExistingTask) {
        Remove-Item -LiteralPath (Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs\Startup\Folio Personal Market Monitor.lnk') -Force -ErrorAction SilentlyContinue
    } elseif ($TaskQuerySucceeded) {
        try {
            $LauncherScript = Join-Path $PSScriptRoot 'Open-Folio-Windows.ps1'
            $TaskArguments = "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$LauncherScript`" -NoBrowser -SkipAutoStartSetup"
            $Action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument $TaskArguments -WorkingDirectory $ProjectRoot
            $Trigger = New-ScheduledTaskTrigger -AtLogOn -User ([System.Security.Principal.WindowsIdentity]::GetCurrent().Name)
            $Settings = New-ScheduledTaskSettingsSet -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 2) -ExecutionTimeLimit ([TimeSpan]::Zero) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
            Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger -Settings $Settings -Description 'Starts the private Folio stock monitor when this Windows account signs in.' | Out-Null
            Start-ScheduledTask -TaskName $TaskName
            Remove-Item -LiteralPath (Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs\Startup\Folio Personal Market Monitor.lnk') -Force -ErrorAction SilentlyContinue
        } catch {
            try { Set-FolioStartupShortcut; Write-Warning 'Folio is running now; using the per-user Startup shortcut because Task Scheduler setup was unavailable.' }
            catch { Write-Warning 'Folio is running now; Windows prevented automatic startup from being configured.' }
        }
    } else {
        try { Set-FolioStartupShortcut; Write-Warning 'Folio is running now; using the per-user Startup shortcut because Task Scheduler could not be queried.' }
        catch { Write-Warning 'Folio is running now; Windows prevented automatic startup from being configured.' }
    }
}

if (-not $NoBrowser) {
    $FolioUrl = "http://127.0.0.1:$FolioPort/?view=analysis"
}

# Prefer the verified production frontend while retaining the existing local API.
# The preview launcher has its own health and port checks; a preview problem must
# not prevent the source monitor from running or create a second monitor.
if ($FolioPort -eq 8766) {
    $UpdatedFrontendScript = Join-Path $PSScriptRoot 'Open-Folio-Updated-Frontend.ps1'
    if (Test-Path -LiteralPath $UpdatedFrontendScript) {
        try {
            & $UpdatedFrontendScript -NoBrowser | Out-Null
            $FolioUrl = 'http://127.0.0.1:4173/'
        } catch {
            Write-Warning "The Folio monitor is healthy, but the updated frontend could not be activated: $($_.Exception.Message)"
        }
    }
}

if (-not $NoBrowser) {
    $Browser = @(
        (Join-Path $env:ProgramFiles 'Microsoft\Edge\Application\msedge.exe'),
        (Join-Path ${env:ProgramFiles(x86)} 'Microsoft\Edge\Application\msedge.exe')
    ) | Where-Object { $_ -and (Test-Path -LiteralPath $_) } | Select-Object -First 1
    if ($Browser) { Start-Process -FilePath $Browser -ArgumentList "--app=$FolioUrl" }
    else { Start-Process $FolioUrl }
}

if ($NoBrowser) {
    Write-Output "FOLIO_MONITOR_ADDRESS=http://127.0.0.1:$FolioPort"
}
