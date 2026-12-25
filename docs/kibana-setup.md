# Kibana panels and alerting

Open Kibana at `http://localhost:5601`. Create a data view named
**Authentication Logs** with index pattern `auth-logs` and `@timestamp` as its
time field. Select the last 24 hours in the global time picker unless a panel
says otherwise.

The Lens steps below are configuration instructions, not a claim that every
panel is already saved. The current dashboard screenshots show a login-status
pie, a 30-minute event-count trend, and source-IP visualizations; they are in
edit mode with unsaved changes and do not document all four failed-only panels.

The current `auth-logs` index maps `login_status` as `keyword`, so use that
field in Lens and ES|QL. It does not currently have a `login_status.keyword`
subfield; a visualization that references that name can return no buckets.
The index template defines this compatibility subfield for newly created
indices. To apply it to the existing index, run
`.\scripts\setup_index_template.ps1 -RecreateIndex` from the repository root.
That option temporarily backs up and reindexes the documents; refresh the
**Authentication Logs** data view field list in **Stack Management > Data
Views** afterward.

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

Kibana rule types and actions depend on the deployment, license, and configured
connectors. The intended condition is failed events (`login_status: "failed"`)
grouped by `source_ip`, checked every minute over 15 minutes, with an alert at
**5 or more** events per group. Configure that only if the available rule type
supports the required grouping and threshold. The screenshot
[`../screenshots/elk_04.jpeg`](../screenshots/elk_04.jpeg) shows an enabled rule
and a succeeded run, but not its query, grouping, threshold, or actions; those
settings must be checked in Kibana before claiming they are configured.

The included [`../scripts/check_brute_force.py`](../scripts/check_brute_force.py)
provides an independent fallback:
it queries Elasticsearch directly, alerts at 5 failed attempts per IP in a
configurable 15-minute window, and flags a spike when that count is also at
least 3x the IP's average rate over the preceding 24 hours. If there is no
baseline data for the IP, the spike condition is twice the configured
threshold. It paginates the source-IP aggregation. It can append JSON-lines to
a log file and/or POST JSON to `BRUTE_FORCE_WEBHOOK_URL`. No Kibana alerting
feature is required for this fallback.
