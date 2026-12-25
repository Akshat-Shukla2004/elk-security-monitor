# ELK Security Monitor

A security monitoring project built using the Elastic Stack (Elasticsearch, Logstash and Kibana). The project collects authentication logs, identifies failed login attempts and helps detect suspicious login activity that could indicate a brute-force attack.

The local implementation runs through Docker Compose, with a proposed multicluster architecture included to demonstrate how the system could scale in a production environment.

## 1. Architecture and Implementation

### Local implementation

The project uses the following components:

- **Elasticsearch 8.17.0:** Stores and indexes the processed authentication logs.
- **Logstash 8.17.0:** Reads authentication logs, parses individual events and extracts relevant information.
- **Kibana 8.17.0:** Provides a visual interface for exploring logs, creating dashboards and configuring alerts.
- **Docker Compose:** Runs all three services in separate containers.

The local data flow is:

1. Authentication events are generated and stored in `logs/auth.log`.
2. Logstash reads the log file and processes each entry using Grok patterns.
3. Relevant fields such as timestamp, username, source IP and login action are extracted.
4. Failed and successful login events are identified and assigned a corresponding login status.
5. Processed events are sent to Elasticsearch and stored in the `auth-logs` index.
6. Kibana uses the indexed data to create visualizations and monitor suspicious activity.

### Proposed multicluster architecture

The project also includes a separate architecture diagram showing how the solution could be extended to support multiple log sources, users and Elasticsearch clusters.

The proposed design includes:

- Multiple Logstash instances for collecting logs from different sources.
- Two Elasticsearch clusters with coordinating, hot, warm and cold data nodes.
- Cross-cluster search for querying data across clusters.
- Kibana spaces and role-based access control (RBAC) for different teams.
- Centralized monitoring, alerting and anomaly detection.

The multicluster architecture is a proposed production design. The current Docker implementation is a single-node demonstration of the core ingestion and monitoring workflow.

Architecture diagram: `architecture/multicluster-architecture.svg`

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

All events are tagged with `event_type: authentication` and indexed in Elasticsearch under `auth-logs`.

An Elasticsearch index template is also provided to define appropriate field mappings, including date, IP and keyword fields.

## 3. Failed Login Detection and Alerting

Failed login attempts are identified during Logstash processing by checking the authentication action in each event.

When an event contains `LOGIN_FAILED`, its `login_status` is set to `failed`. This makes it possible to filter failed authentication events independently from successful logins in Elasticsearch and Kibana.

The Kibana dashboard is designed to monitor:

1. Failed login attempts over time.
2. Total failed login attempts during the last 24 hours.
3. IP addresses generating the highest number of failed attempts.
4. Unusual spikes in failed login activity.

### Brute-force detection

A Python-based detection script is also included in `scripts/check_brute_force.py`.

It queries Elasticsearch and groups failed login attempts by source IP.

The detection logic uses two checks:

- **Threshold detection:** Flags an IP address generating 5 or more failed login attempts within a 15-minute window.
- **Spike detection:** Compares the current activity against the IP's average activity during the preceding 24 hours. A spike is identified when the current activity is at least three times the expected rate.

For a new IP without historical activity, at least 10 failed attempts are required for the additional spike condition.

Detected alerts can be printed as JSON, saved to a JSON-lines file or sent to an external webhook if configured.

Kibana alerting can also be configured to monitor failed login activity, grouped by source IP, using the same five-attempt threshold over a 15-minute period.

## 4. Running the Project

### Prerequisites

- Windows 11
- Docker Desktop
- Python 3
- PowerShell

### Setup

Clone the repository and open a terminal in the project directory.

First, create the local environment file:

```powershell
Copy-Item .env.example .env
```

Generate a private 64-character hexadecimal encryption key and replace the placeholder in `.env`. This key is used by Kibana for encrypted saved objects. Do not commit `.env` to GitHub.

Generate the sample authentication logs:

```powershell
python .\scripts\generate_auth_logs.py --hours 36
```

Start Elasticsearch and Kibana:

```powershell
docker compose up -d elasticsearch kibana
```

Once Elasticsearch is healthy, install the index template:

```powershell
.\scripts\setup_index_template.ps1
```

Start Logstash:

```powershell
docker compose up -d logstash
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

The data is now available in Kibana Discover and can be used to create visualizations.

## 5. Running the Brute-Force Detection Script

To check failed login activity during the last 15 minutes:

```powershell
.\scripts\check_brute_force.ps1
```

To inspect the generated 36-hour sample dataset and detect the deliberately generated bursts:

```powershell
.\scripts\check_brute_force.ps1 -WindowMinutes 2160 -Threshold 5 -BaselineHours 24
```

The script returns JSON containing the detected source IPs, failed attempt counts and reasons for generating alerts.

An optional webhook can be configured through the `BRUTE_FORCE_WEBHOOK_URL` environment variable.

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
│
├── .env.example
├── .gitignore
├── docker-compose.yml
└── README.md
```

## 7. Screenshots

Screenshots of the Docker services, indexed authentication logs, Kibana dashboard and configured alert are included in the `screenshots/` directory.

---

**Technology Stack:** Elasticsearch 8.17.0 | Logstash 8.17.0 | Kibana 8.17.0 | Python | PowerShell | Docker Compose