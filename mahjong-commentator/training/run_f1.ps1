param(
    [ValidateRange(1, 1000000)]
    [int]$Games,
    [ValidateSet("smoke", "full")]
    [string]$Mode = "full",
    [int]$Seed = 17,
    [int]$BatchSize = 2048
)

$ErrorActionPreference = "Stop"
$Project = Split-Path -Parent $PSScriptRoot
$Mortal = Split-Path -Parent $Project
$Python = Join-Path $Project ".venv\Scripts\python.exe"
$Raw = Join-Path $Mortal "datasets\raw_$Games"
$Processed = Join-Path $Mortal "datasets\processed\f1v2_$Games"
$Artifacts = Join-Path $Project "training\artifacts\f1v2_${Games}_seed$Seed"

if (-not (Test-Path (Join-Path $Raw "download_metadata.json"))) {
    & $Python (Join-Path $Mortal "datasets\main.py") `
        --output-dir $Raw --max-games $Games
    if ($LASTEXITCODE -ne 0) { throw "download failed" }
}

if (-not (Test-Path (Join-Path $Processed "extraction_summary.json"))) {
    & $Python -u (Join-Path $Project "training\extract_defense_features.py") `
        --input $Raw --output $Processed --seed $Seed `
        --feature-set F1v2 --progress-every-games 100 --workers 12
    if ($LASTEXITCODE -ne 0) { throw "feature extraction failed" }
}

if (Test-Path (Join-Path $Artifacts "results.json")) {
    Write-Host "Training already complete: $Artifacts"
    exit 0
}

& $Python -u (Join-Path $Project "training\train_f1.py") `
    --data $Processed --output $Artifacts --mode $Mode --seed $Seed `
    --batch-size $BatchSize --lr-solver saga
if ($LASTEXITCODE -ne 0) { throw "training failed" }

Write-Host "Training complete: $Artifacts"
