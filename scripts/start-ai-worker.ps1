param([string]$Python = 'python')
$ErrorActionPreference = 'Stop'
if (-not $env:FOLIO_WORKER_TOKEN -or $env:FOLIO_WORKER_TOKEN.Length -lt 32) {
  throw 'Set FOLIO_WORKER_TOKEN to a private random secret of at least 32 characters first. See RESEARCH.md.'
}
Set-Location "$PSScriptRoot\.."
& $Python -m backend.research.worker
