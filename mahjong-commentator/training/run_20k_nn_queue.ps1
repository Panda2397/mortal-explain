param(
    [int]$Seed = 17,
    [int]$BatchSize = 8192,
    [int]$MaximumCatWaitHours = 8
)

$ErrorActionPreference = "Stop"
$Project = Split-Path -Parent $PSScriptRoot
$Python = Join-Path $Project ".venv\Scripts\python.exe"
$CatResult = Join-Path $Project "training\artifacts\cat_f3c_20000_seed17\results.json"
$Deadline = (Get-Date).AddHours($MaximumCatWaitHours)

Write-Output "Waiting for CAT-F3C result: $CatResult"
while (-not (Test-Path $CatResult)) {
    if ((Get-Date) -ge $Deadline) {
        throw "CAT-F3C did not finish within $MaximumCatWaitHours hours"
    }
    Start-Sleep -Seconds 60
}

$Runs = @(
    @{ FeatureSet = "F2C"; Data = "f2c_20000"; Output = "nn_f2c_20000_seed17" },
    @{ FeatureSet = "F3C"; Data = "f3c_20000"; Output = "nn_f3c_20000_seed17" }
)

foreach ($Run in $Runs) {
    $Data = Join-Path $Project "..\datasets\processed\$($Run.Data)"
    $Output = Join-Path $Project "training\artifacts\$($Run.Output)"
    Write-Output "Starting 18-trial NN-$($Run.FeatureSet) at $(Get-Date -Format o)"
    & $Python -u (Join-Path $Project "training\train_f1.py") `
        --data $Data --output $Output --mode full --seed $Seed `
        --batch-size $BatchSize --feature-set $Run.FeatureSet --models nn
    if ($LASTEXITCODE -ne 0) {
        throw "NN-$($Run.FeatureSet) failed with exit code $LASTEXITCODE"
    }
    Write-Output "Completed NN-$($Run.FeatureSet) at $(Get-Date -Format o)"
}

Write-Output "All queued 20K NN searches completed at $(Get-Date -Format o)"
