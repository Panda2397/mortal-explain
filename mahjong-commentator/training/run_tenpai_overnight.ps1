param(
    [int]$Seed = 17,
    [int]$Workers = 12
)

$ErrorActionPreference = "Stop"
$Project = Split-Path -Parent $PSScriptRoot
$Python = Join-Path $Project ".venv\Scripts\python.exe"
$Datasets = Join-Path (Split-Path -Parent $Project) "datasets"
$Log = Join-Path $PSScriptRoot "tenpai_overnight.log"
$PidFile = Join-Path $PSScriptRoot "tenpai_pipeline.pid"
Set-Content -LiteralPath $PidFile -Value $PID

function Write-Stage([string]$Message) {
    $line = "$(Get-Date -Format o) $Message"
    Add-Content -LiteralPath $Log -Value $line
}

function Has-Neural([string]$ResultFile) {
    if (-not (Test-Path -LiteralPath $ResultFile)) { return $false }
    try { return $null -ne ((Get-Content -Raw -LiteralPath $ResultFile | ConvertFrom-Json).neural_network) }
    catch { return $false }
}

function Run-Python([string[]]$Arguments) {
    Write-Stage ("RUN " + ($Arguments -join " "))
    & $Python @Arguments 2>&1 | ForEach-Object {
        Add-Content -LiteralPath $Log -Encoding UTF8 -Value $_
    }
    if ($LASTEXITCODE -ne 0) { throw "Python stage failed with exit code $LASTEXITCODE" }
}

Set-Location $Project
Write-Stage "Overnight tenpai pipeline started"

$T2Artifact = Join-Path $Project "training\artifacts\tenpai_t2_1000_seed17"
$T2Result = Join-Path $T2Artifact "results.json"
$lastCheckpointCount = -1
$lastCheckpointChange = Get-Date
while (-not (Has-Neural $T2Result)) {
    $checkpointCount = @(Get-ChildItem -LiteralPath (Join-Path $T2Artifact "nn_checkpoints") `
        -Filter "nn_*.json" -ErrorAction SilentlyContinue).Count
    if ($checkpointCount -ne $lastCheckpointCount) {
        $lastCheckpointCount = $checkpointCount
        $lastCheckpointChange = Get-Date
    }
    if (((Get-Date) - $lastCheckpointChange).TotalMinutes -ge 15) {
        Write-Stage "T2 NN checkpoints stalled; invoking checkpoint resume"
        Run-Python @("-u", "training\train_tenpai_nn.py", "--data",
            (Join-Path $Datasets "processed\tenpai_t2_1000"), "--output", $T2Artifact,
            "--seed", "$Seed", "--feature-set", "T2", "--batch-size", "8192")
        $lastCheckpointChange = Get-Date
    }
    Write-Stage "WAIT active T2 1K neural search ($checkpointCount/18 checkpoints)"
    Start-Sleep -Seconds 60
}

$T3Data = Join-Path $Datasets "processed\tenpai_t3_1000"
if (-not (Test-Path -LiteralPath (Join-Path $T3Data "extraction_summary.json"))) {
    Run-Python @("-u", "training\extract_tenpai_features.py", "--input",
        (Join-Path $Datasets "raw_1000"), "--output", $T3Data, "--seed", "$Seed",
        "--workers", "$Workers", "--feature-set", "T3", "--progress-every-games", "100")
}

$T3Artifact = Join-Path $Project "training\artifacts\tenpai_t3_1000_seed17"
$T3Result = Join-Path $T3Artifact "results.json"
if (-not (Test-Path -LiteralPath $T3Result)) {
    Run-Python @("-u", "training\train_tenpai_low_memory.py", "--data", $T3Data,
        "--output", $T3Artifact, "--seed", "$Seed", "--feature-set", "T3", "--threads", "-1")
}
if (-not (Has-Neural $T3Result)) {
    Run-Python @("-u", "training\train_tenpai_nn_streaming.py", "--data", $T3Data,
        "--output", $T3Artifact, "--seed", "$Seed", "--feature-set", "T3",
        "--batch-size", "1024")
}

foreach ($FeatureSet in @("T1", "T2")) {
    $Lower = $FeatureSet.ToLowerInvariant()
    $Data = Join-Path $Datasets "processed\tenpai_${Lower}_20000"
    if (-not (Test-Path -LiteralPath (Join-Path $Data "extraction_summary.json"))) {
        Run-Python @("-u", "training\extract_tenpai_features.py", "--input",
            (Join-Path $Datasets "raw_20000"), "--output", $Data, "--seed", "$Seed",
            "--workers", "$Workers", "--feature-set", $FeatureSet,
            "--progress-every-games", "250")
    }
    $Artifact = Join-Path $Project "training\artifacts\tenpai_${Lower}_20000_seed17"
    $Result = Join-Path $Artifact "results.json"
    if (-not (Has-Neural $Result)) {
        Run-Python @("-u", "training\train_tenpai_scale.py", "--data", $Data,
            "--output", $Artifact, "--seed", "$Seed", "--feature-set", $FeatureSet,
            "--pilot", (Join-Path $Project "training\artifacts\tenpai_${Lower}_1000_seed17\results.json"),
            "--batch-size", "1024")
    }
}

Write-Stage "Overnight tenpai pipeline completed"
