param(
    [Parameter(Mandatory = $true)]
    [ValidateRange(1, 1000000)]
    [int]$Games,
    [int]$Seed = 17,
    [int]$BatchSize = 2048,
    [int]$MaximumWaitHours = 24
)

$ErrorActionPreference = "Stop"
$Project = Split-Path -Parent $PSScriptRoot
$Mortal = Split-Path -Parent $Project
$Python = Join-Path $Project ".venv\Scripts\python.exe"
$Processed = Join-Path $Mortal "datasets\processed\f1v2_$Games"
$SummaryPath = Join-Path $Processed "extraction_summary.json"
$Artifacts = Join-Path $Project "training\artifacts\f1v2_${Games}_seed$Seed"
$Deadline = (Get-Date).AddHours($MaximumWaitHours)

Write-Output "Waiting for extraction summary: $SummaryPath"
while (-not (Test-Path $SummaryPath)) {
    if ((Get-Date) -ge $Deadline) {
        throw "Timed out waiting for extraction after $MaximumWaitHours hours"
    }
    Start-Sleep -Seconds 30
}

$Summary = Get-Content $SummaryPath -Raw | ConvertFrom-Json
if ($Summary.unique_games -ne $Games) {
    throw "Expected $Games games but extraction contains $($Summary.unique_games)"
}
if ($Summary.invalid_games -ne 0) {
    throw "Extraction contains $($Summary.invalid_games) invalid games"
}

Write-Output "Extraction complete; starting full training at $(Get-Date -Format o)"
& $Python -u (Join-Path $Project "training\train_f1.py") `
    --data $Processed --output $Artifacts --mode full --seed $Seed `
    --batch-size $BatchSize --lr-solver saga
if ($LASTEXITCODE -ne 0) { throw "training failed with exit code $LASTEXITCODE" }
Write-Output "Training complete at $(Get-Date -Format o): $Artifacts"
