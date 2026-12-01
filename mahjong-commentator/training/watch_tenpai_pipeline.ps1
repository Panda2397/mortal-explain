param([int]$IntervalMinutes = 30)

$ErrorActionPreference = "Continue"
$Training = $PSScriptRoot
$PipelineScript = Join-Path $Training "run_tenpai_overnight.ps1"
$PidFile = Join-Path $Training "tenpai_pipeline.pid"
$WatchPidFile = Join-Path $Training "tenpai_watchdog.pid"
$Log = Join-Path $Training "tenpai_watchdog.log"
$Project = Split-Path -Parent $Training
$Datasets = Join-Path (Split-Path -Parent $Project) "datasets\processed"
Set-Content -LiteralPath $WatchPidFile -Value $PID

function Status-Line {
    $t2 = Test-Path (Join-Path $Training "artifacts\tenpai_t2_1000_seed17\results.json")
    $t3 = Test-Path (Join-Path $Training "artifacts\tenpai_t3_1000_seed17\results.json")
    $t1Data = Test-Path (Join-Path $Datasets "tenpai_t1_20000\extraction_summary.json")
    $t2Data = Test-Path (Join-Path $Datasets "tenpai_t2_20000\extraction_summary.json")
    $t1Model = Test-Path (Join-Path $Training "artifacts\tenpai_t1_20000_seed17\results.json")
    $t2Model = Test-Path (Join-Path $Training "artifacts\tenpai_t2_20000_seed17\results.json")
    return "T2-1K=$t2 T3-1K=$t3 T1-20K-data=$t1Data T1-20K-model=$t1Model T2-20K-data=$t2Data T2-20K-model=$t2Model"
}

while ($true) {
    $pipelineId = 0
    if (Test-Path $PidFile) {
        [void][int]::TryParse((Get-Content $PidFile -Raw).Trim(), [ref]$pipelineId)
    }
    $alive = $pipelineId -gt 0 -and $null -ne (Get-Process -Id $pipelineId -ErrorAction SilentlyContinue)
    $complete = Test-Path (Join-Path $Training "artifacts\tenpai_t2_20000_seed17\results.json")
    Add-Content -LiteralPath $Log -Encoding UTF8 -Value (
        "$(Get-Date -Format o) alive=$alive pid=$pipelineId $(Status-Line)")
    if ($complete) { break }
    if (-not $alive) {
        $process = Start-Process powershell.exe -ArgumentList @(
            '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $PipelineScript
        ) -WindowStyle Hidden -PassThru
        Set-Content -LiteralPath $PidFile -Value $process.Id
        Add-Content -LiteralPath $Log -Encoding UTF8 -Value (
            "$(Get-Date -Format o) restarted pipeline pid=$($process.Id)")
    }
    Start-Sleep -Seconds ($IntervalMinutes * 60)
}

Add-Content -LiteralPath $Log -Encoding UTF8 -Value "$(Get-Date -Format o) pipeline complete"
