param(
    [ValidateSet("smoke", "full")]
    [string]$Mode = "full",
    [int]$Seed = 17
)

& (Join-Path $PSScriptRoot "run_f1.ps1") -Games 1000 -Mode $Mode -Seed $Seed
exit $LASTEXITCODE
