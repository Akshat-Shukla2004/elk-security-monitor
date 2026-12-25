# ELK Security Monitor

A local security-monitoring demo built with Elasticsearch, Logstash and Kibana. It ingests synthetic authentication logs, visualizes login activity, and runs a standalone failed-login detector.

The Docker Compose deployment is a single-node demonstration. The multicluster design below is a separate proposed production architecture, not a topology deployed by this repository.

## 1. Architecture and Implementation

### Local implementation

The project uses the following components:

- **Elasticsearch 8.17.0:** Stores and indexes the processed authentication logs.
- **Logstash 8.17.0:** Reads authentication logs, parses individual events and extracts relevant information.
- **Kibana 8.17.0:** Provides a visual interface for exploring logs, creating dashboards and configuring alerts.
- **Docker Compose:** Runs the three Elastic services in separate containers.

Elasticsearch security is disabled in `docker-compose.yml` only to simplify this
local demo. The published ports and unauthenticated HTTP endpoints are not
suitable for a shared or production network.

The local data flow is:

1. Authentication events are generated and stored in `logs/auth.log`.
2. Logstash reads the log file and processes each entry using Grok patterns.
3. Relevant fields such as timestamp, username, source IP and login action are extracted.
4. Failed and successful login events are identified and assigned a corresponding login status.
5. Processed events are sent to Elasticsearch and stored in the `auth-logs` index.
6. Kibana uses the indexed data to create visualizations and monitor suspicious activity.

### Proposed multicluster architecture

The proposed design shows how the demo could be extended to multiple sources,
Logstash instances, users and Elasticsearch clusters. It is not configured or
deployed by the local Compose setup.

It includes:

- Authentication, firewall, and application/syslog sources feeding multiple Logstash instances.
- Two Elasticsearch clusters with coordinating nodes and hot, warm, and cold storage tiers.
- Index Lifecycle Management (ILM) policies managing data-tier allocation and retention. These tiers are storage classes, not mandatory sequential processing stages.
- Cross-cluster search (CCS), Kibana spaces, and role-based access control (RBAC).
- Kibana alerting where the chosen deployment supports the required rule type and actions.

![Proposed multicluster ELK architecture](architecture/multicluster-architecture.svg)

Diagram source: [architecture/multicluster-diagram.mmd](architecture/multicluster-diagram.mmd) and [docs/architecture.mmd](docs/architecture.mmd).

## 2. Log Ingestion and Processing

Sample authentication logs are generated using `scripts/generate_auth_logs.py`. The generated dataset contains successful logins, failed logins and two deliberately created bursts of failed login activity from different IP addresses.

Each log entry follows this format:

`2026-12-24T10:09:00Z ERROR LOGIN_FAILED user=admin ip=192.168.1.20`

Logstash uses Grok patterns to extract the following fields:

- `timestamp`: Time of the authentication event.
- `level`: Log severity.
- `auth_action`: LOGIN_SUCCESS or LOGIN_FAILED.
- `username`: Account involved in the login attempt.
- `source_ip`: IP address from which the request originated.

The date filter converts the extracted timestamp into Elasticsearch's `@timestamp` field.

A separate `login_status` field is assigned based on the authentication action:

- `failed` for LOGIN_FAILED.
- `success` for LOGIN_SUCCESS.
- Unknown or unparsed actions do not receive a status and are tagged for review.

All events are tagged with `event_type: authentication` and indexed in Elasticsearch under `auth-logs`.

The index template maps `@timestamp` as `date`, `source_ip` as `ip`, and
`login_status`, `auth_action`, and `username` as `keyword`. It also provides
`login_status.keyword` for older Lens visualizations on indices created with
the template. The current `auth-logs` index already maps `login_status` as
`keyword`, but does not have that compatibility subfield; use `login_status`
in Lens and aggregations. Templates do not alter existing index mappings.
To add the subfield to an existing index, the setup script has a guarded
`-RecreateIndex` option that temporarily backs up and reindexes its documents;
refresh the Kibana data view afterward.

## 3. Failed Login Detection and Alerting

Failed login attempts are identified during Logstash processing by checking the authentication action in each event.

When an event contains `LOGIN_FAILED`, its `login_status` is set to `failed`. This makes it possible to filter failed authentication events independently from successful logins in Elasticsearch and Kibana.

The Kibana Lens setup documented in [docs/kibana-setup.md](docs/kibana-setup.md) describes:

1. Failed login attempts over time.
2. Total failed login attempts during the last 24 hours.
3. IP addresses generating the highest number of failed attempts.
4. Unusual spikes in failed login activity.

### Brute-force detection

A standalone Python detector is also included in `scripts/check_brute_force.py`.

It queries Elasticsearch and groups failed login attempts by source IP.

The detection logic uses two checks:

- **Threshold detection:** Flags an IP with 5 or more failed attempts in the rolling 15-minute window by default. Both values can be changed with command-line options.
- **Historical spike detection:** Compares the current count with that IP's average rate over the configured preceding baseline (24 hours by default). For a nonzero baseline, a spike is at least 3 times the expected count for the current window. With no baseline events, the spike condition requires twice the configured threshold (10 attempts at the defaults).

The expected count is `baseline_failed_count * window_minutes / (baseline_hours * 60)`. The baseline range immediately precedes the current detection window.

The script paginates Elasticsearch composite-aggregation results, so it does not
stop at the top 1,000 distinct IPs. It prints JSON, returns exit code `1` when
there are alerts (`0` when none, `2` on errors), and can append JSON-lines or
POST to a webhook. The webhook URL is supplied at runtime.

The Kibana screenshot shows a rule-list entry marked enabled and succeeded; it
does not show the rule's query, grouping, threshold, or action configuration.
Kibana rule types and actions vary by deployment/license. The standalone script
is the implemented fallback; treat a Kibana rule as configured only after
checking its actual rule details.

## 4. Running the Project

### Prerequisites

- Windows 11
- Docker Desktop
- Python 3
- PowerShell

### Setup

Clone the repository and open PowerShell in the project directory:

```powershell
git clone https://github.com/Akshat-Shukla2004/elk-security-monitor.git
Set-Location .\elk-security-monitor
```

Create the ignored local environment file and replace the example placeholder
with a random 32-byte key. The following PowerShell generates 64 hexadecimal
characters; keep the resulting `.env` private:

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

The key is used by Kibana to encrypt saved objects. `.env` is ignored by Git;
never commit it. Elasticsearch authentication remains disabled for this local
demonstration only.

Generate the sample authentication logs:

```powershell
python .\scripts\generate_auth_logs.py --hours 36
```

Start Elasticsearch and wait until its HTTP API responds:

```powershell
docker compose up -d elasticsearch
$deadline = (Get-Date).AddMinutes(3)
do {
    Start-Sleep -Seconds 3
    try { $null = Invoke-RestMethod 'http://localhost:9200'; $ready = $true }
    catch { $ready = $false }
} until ($ready -or (Get-Date) -gt $deadline)
if (-not $ready) { throw 'Elasticsearch did not become ready.' }
```

Install the template before starting Logstash:

```powershell
.\scripts\setup_index_template.ps1
```

Start Logstash and Kibana:

```powershell
docker compose up -d logstash kibana
```

Verify the running containers:

```powershell
docker compose ps
```

Check Logstash logs:

```powershell
docker compose logs logstash --tail 40
```

Verify that events have been indexed:

```powershell
Invoke-RestMethod 'http://localhost:9200/auth-logs/_count'
```

### Accessing Kibana

Open:

`http://localhost:5601`

Create a data view with:

- Name: Authentication Logs
- Index pattern: `auth-logs`
- Time field: `@timestamp`

The data is available in Discover. Use the panel recipe in
[docs/kibana-setup.md](docs/kibana-setup.md) to create the failed-login
visualizations described below.

### Dashboard panels

The documented Lens recipe covers:

1. Failed attempts over time (`login_status: "failed"`).
2. Failed-attempt total over the last 24 hours.
3. Top source IPs for failed attempts.
4. One-minute failed-attempt counts to inspect spikes, optionally split by IP.

The current screenshots are partial evidence rather than a complete capture of
those four panels. The dashboard images include a login-status pie
configuration, a 30-minute event-count trend, and source-IP visualizations;
they are in dashboard edit mode, and the upper capture visibly shows unsaved
changes. Save and manually recapture the finished dashboard using the
`login_status` field before presenting it as final.

## 5. Running the Brute-Force Detection Script

To check failed login activity during the last 15 minutes:

```powershell
.\scripts\check_brute_force.ps1
```

To inspect the generated 36-hour sample and demonstrate the planted bursts:

```powershell
.\scripts\check_brute_force.ps1 -WindowMinutes 2160 -Threshold 5 -BaselineHours 24
```

The historical command uses a 36-hour current window and a separate 24-hour
baseline immediately before it. It returns JSON with source IPs, attempt
counts, baseline estimates, and alert reasons.

An optional webhook can be configured through the `BRUTE_FORCE_WEBHOOK_URL`
environment variable. Do not commit a real webhook URL.

Run the detector unit tests with the standard library:

```powershell
python -m unittest discover -s tests
```

## 6. Project Structure

```text
elk-security-monitor/
│
├── architecture/
│   ├── multicluster-architecture.svg
│   └── multicluster-diagram.mmd
│
├── docs/
│   ├── architecture.mmd
│   └── kibana-setup.md
│
├── logs/
│   └── auth.log
│
├── logstash/
│   └── pipeline/
│       └── logstack.conf
│
├── screenshots/
│
├── scripts/
│   ├── generate_auth_logs.py
│   ├── setup_index_template.ps1
│   ├── check_brute_force.py
│   └── check_brute_force.ps1
├── tests/
│   └── test_check_brute_force.py
│
├── .env.example
├── .gitignore
├── docker-compose.yml
└── README.md
```

## Cleanup

Stop and remove the containers and network:

```powershell
docker compose down
```

This keeps the named `es_data` volume. Use `docker compose down -v` only when
you intentionally want to delete the Elasticsearch data as well.

## Screenshots

- [Docker service status](screenshots/elk_1.jpeg) — a Compose status snapshot taken before the later Kibana environment update.
- [Discover data view](screenshots/elk_02.jpeg) — indexed authentication documents and fields.
- [Dashboard, upper panels](screenshots/elk_03A.jpeg) and [lower panels](screenshots/elk_03B.jpeg) — current edit-mode draft; the upper image shows unsaved changes.
- [Kibana rule list](screenshots/elk_04.jpeg) — an enabled rule with a succeeded run, but not its configuration.

Replace `elk_03A.jpeg` and `elk_03B.jpeg` manually after saving the final
dashboard and ensuring it shows the intended failed-only panels. Replace
`elk_04.jpeg` manually if the submission must prove the rule's conditions;
capture its actual query, grouping, threshold, and actions. Recapture `elk_1.jpeg`
after the final Compose configuration is running if it will be used as final
service-status evidence. Screenshots must be captured from Kibana and are not
generated by the project.

---

**Technology Stack:** Elasticsearch 8.17.0 | Logstash 8.17.0 | Kibana 8.17.0 | Python | PowerShell | Docker Compose