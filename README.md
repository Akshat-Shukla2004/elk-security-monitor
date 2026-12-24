# ELK Security Monitor

A local Elastic Stack 8.17.0 demonstration that ingests synthetic authentication
logs, visualizes failed logins in Kibana, and detects repeated failures and
unusual source-IP spikes. The existing single-node Docker Compose setup and the
`auth-logs` index name are preserved. The multicluster diagram describes a
production-oriented target architecture; it does not change the local demo into
a multicluster deployment.

## Architecture and implementation

`docker-compose.yml` runs Elasticsearch, Logstash, and Kibana at versions
8.17.0. Logstash reads `logs/auth.log` with the pipeline in
`logstash/pipeline/logstack.conf`, parses the timestamp, level, action, username,
and source IP, and writes events to `auth-logs`. `scripts/setup_index_template.ps1`
defines exact field mappings for new `auth-logs` indices. The Python detector
queries Elasticsearch directly, so alerting works without Kibana's paid or
licensed alerting features.

The multicluster technical view covers multiple authentication, firewall, and
application/syslog sources; a Logstash ingest tier; hot/warm/cold data tiers;
coordinating, ML, and alerting roles; cross-cluster search (CCS); and Kibana
spaces with role-based access control (RBAC). See
[`architecture/multicluster-diagram.mmd`](architecture/multicluster-diagram.mmd)
and [`architecture/multicluster-architecture.svg`](architecture/multicluster-architecture.svg).

## Detection logic and threshold rationale

- The detector defaults to a rolling 15-minute window and alerts on **5 or more
  failed attempts from one source IP**. This is high enough to avoid treating
  isolated typos as brute force, while still exposing the generated bursts.
- It also flags a spike when that IP's current count is at least **3x** its
  expected count, estimated from its average failed-login rate in the preceding
  24 hours. Baseline comparison is per IP and uses the same duration as the
  current window.
- JSON results include alert reasons, the current count, baseline estimate,
  threshold, and check time. An optional JSON-lines log and webhook are
  supported; notification URLs are supplied at runtime, never committed.

## Windows 11 end-to-end verification

Run commands from the repository root in PowerShell. Python 3 and Docker Desktop
with the Docker Compose plugin must be installed.

1. Generate 36 hours of UTC events, including normal activity and two recent
   failed-login bursts:

   ```powershell
   python .\scripts\generate_auth_logs.py --hours 36
   ```

2. Start or inspect the existing stack (do not run `docker compose down` or
   remove the `es_data` volume):

   ```powershell
   docker compose up -d
   docker compose ps
   ```

   **Screenshot checkpoint:** capture the running services as
   `screenshots\docker-compose-status.png`.

3. Install the template before Logstash begins a new index, or to prepare a
   future index. The script never deletes/recreates an existing index:

   ```powershell
   .\scripts\setup_index_template.ps1
   Invoke-RestMethod http://localhost:9200/_index_template/auth-logs-template
   ```

   Without `-RecreateIndex`, an existing index retains its field types; the
   template controls newly created `auth-logs` indices. To preserve the index
   name and documents while applying the exact fields to an existing legacy
   index, stop Logstash briefly and run:

   ```powershell
   docker compose stop logstash
   .\scripts\setup_index_template.ps1 -RecreateIndex
   docker compose start logstash
   ```

4. Confirm Logstash is healthy and Elasticsearch has ingested the events:

   ```powershell
   docker compose logs --tail 50 logstash
   $body = '{"size":0,"query":{"range":{"@timestamp":{"gte":"now-36h"}}},"aggs":{"failed":{"filter":{"term":{"login_status":"failed"}}}}}'
   Invoke-RestMethod -Method Post -Uri http://localhost:9200/auth-logs/_search -ContentType 'application/json' -Body $body
   ```

   Confirm hits are present and the `failed` bucket is nonzero.
   **Screenshot checkpoint:** capture the query and response as
   `screenshots\parsed-log-check.png`.

5. Open `http://localhost:5601`, create the `auth-logs` data view, and follow
   [`docs/kibana-setup.md`](docs/kibana-setup.md) to build the four panels.
   Capture each saved panel:

   - `screenshots\kibana-failed-logins-over-time.png`
   - `screenshots\kibana-failed-logins-24h.png`
   - `screenshots\kibana-top-source-ips.png`
   - `screenshots\kibana-failed-login-spikes.png`

6. Run the detector against the latest 15 minutes. To demonstrate the alert
   reliably, set a 36-hour query window with a lower test threshold (the
   generated bursts are older than 15 minutes by the time the stack starts):

   ```powershell
   .\scripts\check_brute_force.ps1 -WindowMinutes 2160 -Threshold 5 -BaselineHours 12
   ```

   For normal 15-minute monitoring, use:

   ```powershell
   .\scripts\check_brute_force.ps1
   ```

   Optional notification examples (provide your own endpoint at runtime):

   ```powershell
   .\scripts\check_brute_force.ps1 -WindowMinutes 2160 -Threshold 5 -BaselineHours 12 -LogFile .\logs\alerts.jsonl
   $env:BRUTE_FORCE_WEBHOOK_URL = 'https://your-webhook-endpoint'
   .\scripts\check_brute_force.ps1 -WindowMinutes 2160 -Threshold 5 -BaselineHours 12
   Remove-Item Env:BRUTE_FORCE_WEBHOOK_URL
   ```

   **Screenshot checkpoint:** capture the JSON output showing an alert as
   `screenshots\brute-force-alert.png`.

7. Open `architecture\multicluster-architecture.svg` in a browser or SVG viewer.
   **Screenshot checkpoint:** capture the rendered diagram as
   `screenshots\multicluster-architecture.png`.

## Submission screenshot checklist

- [ ] Running Elasticsearch, Logstash, and Kibana: `screenshots\docker-compose-status.png`
- [ ] Parsed events and nonzero failed count: `screenshots\parsed-log-check.png`
- [ ] Failed logins over time: `screenshots\kibana-failed-logins-over-time.png`
- [ ] Failed login total, last 24 hours: `screenshots\kibana-failed-logins-24h.png`
- [ ] Top failed-login source IPs: `screenshots\kibana-top-source-ips.png`
- [ ] Failed-login spikes/unusual patterns: `screenshots\kibana-failed-login-spikes.png`
- [ ] Detector alert JSON: `screenshots\brute-force-alert.png`
- [ ] Rendered multicluster diagram: `screenshots\multicluster-architecture.png`

## Folder structure

```text
architecture/   Multicluster Mermaid and rendered SVG architecture
docs/           Kibana Lens and ES|QL panel setup
logs/           Generated authentication events and optional alert log
logstash/       Active Logstash pipeline
screenshots/    Assignment evidence (capture screenshots using the checklist)
scripts/        Log generator, index-template setup, brute-force detector
docker-compose.yml
README.md
```
