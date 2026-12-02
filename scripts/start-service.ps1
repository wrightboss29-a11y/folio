param([string]$DataDir = "$PSScriptRoot\..\data", [int]$Port = 8766)
$ErrorActionPreference = 'Stop'
Set-Location "$PSScriptRoot\.."
python -m backend.server --data-dir $DataDir --port $Port
