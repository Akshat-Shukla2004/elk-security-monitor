param(
    [string]$ElasticsearchUrl = "http://localhost:9200",
    [switch]$RecreateIndex
)

$ErrorActionPreference = "Stop"
$templateName = "auth-logs-template"
$template = @{
    index_patterns = @("auth-logs")
    priority = 500
    template = @{
        settings = @{
            number_of_shards = 1
        }
        mappings = @{
            properties = @{
                "@timestamp" = @{ type = "date" }
                source_ip = @{ type = "ip" }
                login_status = @{
                    type = "keyword"
                    fields = @{
                        keyword = @{ type = "keyword" }
                    }
                }
                auth_action = @{ type = "keyword" }
                username = @{ type = "keyword" }
            }
        }
    }
} | ConvertTo-Json -Depth 10

try {
    $response = Invoke-RestMethod `
        -Method Put `
        -Uri "$($ElasticsearchUrl.TrimEnd('/'))/_index_template/$templateName" `
        -ContentType "application/json" `
        -Body $template

    if (-not $response.acknowledged) {
        throw "Elasticsearch did not acknowledge installation of $templateName."
    }

    Write-Host "Installed index template '$templateName' for auth-logs."

    $indexExists = $false
    try {
        Invoke-RestMethod -Method Get -Uri "$($ElasticsearchUrl.TrimEnd('/'))/auth-logs" | Out-Null
        $indexExists = $true
    }
    catch {
        if ($_.Exception.Response.StatusCode.value__ -ne 404) {
            throw
        }
    }

    if (-not $indexExists) {
        Invoke-RestMethod `
            -Method Put `
            -Uri "$($ElasticsearchUrl.TrimEnd('/'))/auth-logs" `
            -ContentType "application/json" `
            -Body "{}" | Out-Null
        Write-Host "Created auth-logs with the installed template."
    }
    elseif ($RecreateIndex) {
        $timestamp = Get-Date -Format "yyyyMMddHHmmss"
        $tempIndex = "auth-logs-reindex-$timestamp"
        Invoke-RestMethod `
            -Method Post `
            -Uri "$($ElasticsearchUrl.TrimEnd('/'))/_reindex?wait_for_completion=true" `
            -ContentType "application/json" `
            -Body (@{
                source = @{ index = "auth-logs" }
                dest = @{ index = $tempIndex }
            } | ConvertTo-Json -Depth 5) | Out-Null

        Invoke-RestMethod `
            -Method Delete `
            -Uri "$($ElasticsearchUrl.TrimEnd('/'))/auth-logs" | Out-Null
        Invoke-RestMethod `
            -Method Put `
            -Uri "$($ElasticsearchUrl.TrimEnd('/'))/auth-logs" `
            -ContentType "application/json" `
            -Body "{}" | Out-Null

        Invoke-RestMethod `
            -Method Post `
            -Uri "$($ElasticsearchUrl.TrimEnd('/'))/_reindex?wait_for_completion=true" `
            -ContentType "application/json" `
            -Body (@{
                source = @{ index = $tempIndex }
                dest = @{ index = "auth-logs" }
            } | ConvertTo-Json -Depth 5) | Out-Null

        Invoke-RestMethod `
            -Method Delete `
            -Uri "$($ElasticsearchUrl.TrimEnd('/'))/$tempIndex" | Out-Null
        Write-Host "Reindexed existing documents into auth-logs using the exact template mapping."
    }
    else {
        Write-Host "auth-logs already exists; Elasticsearch does not change existing field types."
        Write-Host "The template will apply to newly created auth-logs indices."
    }
}
catch {
    Write-Error "Could not configure the auth-logs index template: $($_.Exception.Message)"
    exit 1
}
