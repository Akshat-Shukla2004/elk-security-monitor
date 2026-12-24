param(
    [int]$WindowMinutes = 15,
    [int]$Threshold = 5,
    [int]$BaselineHours = 24,
    [double]$SpikeRatio = 3.0,
    [string]$ElasticsearchUrl = "http://localhost:9200",
    [string]$LogFile,
    [string]$WebhookUrl
)

$ErrorActionPreference = "Stop"
$pythonArgs = @(
    (Join-Path $PSScriptRoot "check_brute_force.py"),
    "--url", $ElasticsearchUrl,
    "--window-minutes", "$WindowMinutes",
    "--threshold", "$Threshold",
    "--baseline-hours", "$BaselineHours",
    "--spike-ratio", "$SpikeRatio"
)
if ($LogFile) {
    $pythonArgs += @("--log-file", $LogFile)
}
if ($WebhookUrl) {
    $pythonArgs += @("--webhook-url", $WebhookUrl)
}

& python @pythonArgs
exit $LASTEXITCODE
