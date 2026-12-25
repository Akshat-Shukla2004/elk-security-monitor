# Kibana panels and alerting

Open Kibana at `http://localhost:5601`. Create a data view named `auth-logs`
with index pattern `auth-logs` and `@timestamp` as its time field. Select the
last 24 hours in the global time picker unless a panel says otherwise.

`login_status` is mapped as a `keyword` field and the template also defines a
`login_status.keyword` compatibility subfield for saved Lens visualizations
that reference it. Prefer the canonical `login_status` field for new charts.
After applying a changed mapping and re-ingesting, refresh the **Authentication
Logs** data view field list in **Stack Management > Data Views**.

## Lens panels

1. **Failed login attempts over time**
   - Visualization: Lens, **Bar vertical** (or line).
   - Horizontal axis: `@timestamp`, Date histogram, interval **Auto**.
   - Vertical axis: **Count**.
   - Filter (KQL): `login_status : "failed"`.
   - Save as `Failed login attempts over time`.

2. **Total failed login attempts in the last 24 hours**
   - Visualization: Lens, **Metric**; metric is **Count**.
   - Filter (KQL): `login_status : "failed"`.
   - Set the panel's time range to **Last 24 hours**.
   - Save as `Failed logins - 24h`.

3. **Top source IP addresses generating failed login attempts**
   - Visualization: Lens, **Bar horizontal**.
   - Vertical axis: `source_ip`, **Top values**, size **10**.
   - Horizontal axis: **Count**.
   - Filter (KQL): `login_status : "failed"`.
   - Save as `Top failed-login source IPs`.

4. **Spikes / unusual patterns in failed login activity**
   - Visualization: Lens, **Bar vertical**.
   - Horizontal axis: `@timestamp`, Date histogram, interval **1 minute**.
   - Vertical axis: **Count**; filter (KQL): `login_status : "failed"`.
   - Optional breakdown: `source_ip`, **Top values**, size **5**.
   - Narrow to a burst window or keep the last 24 hours to show both generated
     bursts. Save as `Failed-login spikes`.

## Equivalent ES|QL

Use **Discover > ES|QL** (Kibana 8.17) and select a matching time range:

```esql
FROM auth-logs
| WHERE login_status == "failed" AND @timestamp >= NOW() - 24 hours
| STATS failed_attempts = COUNT(*) BY bucket = BUCKET(@timestamp, 1 minute)
| SORT bucket ASC
```

```esql
FROM auth-logs
| WHERE login_status == "failed" AND @timestamp >= NOW() - 24 hours
| STATS failed_attempts = COUNT(*)
```

```esql
FROM auth-logs
| WHERE login_status == "failed" AND @timestamp >= NOW() - 24 hours
| STATS failed_attempts = COUNT(*) BY source_ip
| SORT failed_attempts DESC
| LIMIT 10
```

For spikes, use the first query grouped into one-minute buckets, then inspect
minutes substantially above the surrounding baseline; use the source IP
breakdown in Lens to identify the contributor. ES|QL support for direct
threshold alerting depends on the Kibana alert rule types available in the
deployment.

## Kibana alerting and fallback

Kibana rule availability and actions depend on the license and configured
connectors. If available, create a rule over `auth-logs` for failed events
grouped by `source_ip`, evaluated every minute over the last 15 minutes, and
alert when a group has **5 or more** events. Kibana may offer different
grouping/aggregation capabilities depending on the rule type and license.

The included `scripts/check_brute_force.py` provides an independent fallback:
it queries Elasticsearch directly, alerts at 5 failed attempts per IP in a
configurable 15-minute window, and flags a spike when that count is also at
least 3x the IP's average rate over the preceding 24 hours. It can append
JSON-lines to a log file and/or POST JSON to `BRUTE_FORCE_WEBHOOK_URL`. No
Kibana paid alerting feature is required.
