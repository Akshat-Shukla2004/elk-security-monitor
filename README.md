# ELK Security Monitor

A local Elastic Stack 8.17.0 demo for authentication-log ingestion, Kibana
visualization, and brute-force detection. Docker Compose remains a single-node
setup; [the architecture diagram](docs/architecture.mmd) shows a multicluster
target design.

## Architecture

Authentication, firewall, and application/syslog sources send events through
Logstash parsing and normalization into Elasticsearch data clusters. Kibana
spaces and RBAC separate team access; dashboards, Kibana alert rules, and the
standalone detection script provide monitoring and notifications. The
multicluster diagram includes coordinating and hot/warm/cold data roles plus
cross-cluster search. See [docs/architecture.mmd](docs/architecture.mmd).

Locally, Logstash reads `logs/auth.log`, parses timestamps, actions, usernames,
and source IPs, and writes to the existing `auth-logs` index. The index template
sets `@timestamp` to `date`, `source_ip` to `ip`, and status/action/user fields
to `keyword`. Log lines are synthetic; the generator creates normal activity
and two failed-login bursts.

## Quick start (Windows 11 / PowerShell)

Requirements: Docker Desktop with Compose and Python 3. Run from the repository
root.

1. Create the ignored local `.env` file and generate a private key if needed:

   ```powershell
   if (-not (Test-Path .\.env)) { Copy-Item .\.env.example .\.env }
   if ((Get-Content .\.env -Raw) -match 'replace-with-') {
       $bytes = New-Object byte[] 32
       $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
       $rng.GetBytes($bytes)
       $key = ([BitConverter]::ToString($bytes)).Replace('-', '').ToLowerInvariant()
       $rng.Dispose()
       Set-Content -Path .\.env -Value "XPACK_ENCRYPTEDSAVEDOBJECTS_ENCRYPTIONKEY=$key" -Encoding ascii
   }
   ```

   `.env` is ignored by Git. Do not commit or share it.

2. Generate sample data, start Elasticsearch and Kibana, install the mapping,
   then start Logstash so the template exists before events are indexed:

   ```powershell
   python .\scripts\generate_auth_logs.py --hours 36
   docker compose up -d elasticsearch kibana
   do {
       Start-Sleep -Seconds 3
       try { $null = Invoke-RestMethod 'http://localhost:9200'; $ready = $true }
       catch { $ready = $false }
   } until ($ready)
   .\scripts\setup_index_template.ps1
   docker compose up -d logstash
   docker compose ps
   ```

3. Confirm events are indexed:

   ```powershell
   docker compose logs --tail 40 logstash
   Invoke-RestMethod 'http://localhost:9200/auth-logs/_count'
   ```

   Open Kibana at `http://localhost:5601`. Create a data view named
   **Authentication Logs**, with pattern `auth-logs` and time field
   `@timestamp`.

## Dashboards and alerting

Follow [docs/kibana-setup.md](docs/kibana-setup.md) to build these Lens panels:

- Failed login attempts over time.
- Total failed attempts in the last 24 hours.
- Top source IPs generating failed attempts.
- One-minute failed-login spikes, optionally split by source IP.

For Kibana alerting, create a rule over failed authentication events grouped by
`source_ip`, evaluated every minute over the last 15 minutes, and alert at **5
or more failures**. Configure a connector/action if the deployment supports it.
The standalone script is the fallback when Kibana rule types or actions are
unavailable.

```powershell
# Default: last 15 minutes, alert at 5 failures/IP; 3x baseline spike check.
.\scripts\check_brute_force.ps1

# Inspect the generated 36-hour sample and optionally write JSON-lines.
.\scripts\check_brute_force.ps1 -WindowMinutes 2160 -Threshold 5 -BaselineHours 12 -LogFile .\logs\alerts.jsonl

# Optional webhook. Supply your own URL at runtime; do not commit it.
$env:BRUTE_FORCE_WEBHOOK_URL = 'https://your-webhook-endpoint'
.\scripts\check_brute_force.ps1
Remove-Item Env:BRUTE_FORCE_WEBHOOK_URL
```

The script prints JSON, returns exit code `1` when it finds alerts, `0` when
there are none, and `2` on errors. It defaults to five failed attempts per IP
in 15 minutes and marks a spike at three times that IP's preceding 24-hour
average rate.

## Reset and cleanup

To delete and rebuild only the log index, stop Logstash first, then run the
template setup and restart it:

```powershell
docker compose stop logstash
Invoke-RestMethod -Method Delete -Uri 'http://localhost:9200/auth-logs'
.\scripts\setup_index_template.ps1
docker compose start logstash
```

To stop and remove the containers and Compose network:

```powershell
docker compose down
```

This keeps the named `es_data` volume. Use `docker compose down -v` only when
you intentionally want to permanently remove Elasticsearch data.

## Screenshot placeholders

Save submission evidence in `screenshots/` using these names:

- [ ] `docker-compose-status.png` — running services.
- [ ] `parsed-auth-logs.png` — Discover fields and indexed events.
- [ ] `failed-logins-over-time.png` — time-series Lens panel.
- [ ] `failed-logins-24h.png` — 24-hour total and top source IPs.
- [ ] `failed-login-spikes.png` — spike panel with source breakdown.
- [ ] `brute-force-alert.png` — detector JSON alert output.

## Project files

```text
architecture/   Existing full multicluster diagram (Mermaid and SVG)
docs/            Architecture source and Kibana panel setup
logs/            Synthetic auth.log and optional alert output
logstash/        Active Logstash pipeline
screenshots/     Submission evidence
scripts/         Generator, index template, and detector utilities
docker-compose.yml
```
