# Getting the per-turn metrics into Google Cloud Managed Service for Prometheus

Short version: send the `voice.turn.*` metrics over OTLP to an OpenTelemetry Collector that
exports with `googlemanagedprometheus`, and the Grafana dashboard in `../dashboards/` works
against GMP with no query changes. Google's newer OTLP ingestion path (Telemetry API) also works,
but it keeps the dotted names, so the dashboard queries would need rewriting.

Written Dec 7, 2026 from Google's docs (links at the bottom) and from livekit-agents 1.9.1
source. Nothing here was run against a real GCP project.

## Three ways in, and what each does to the metric names

| Path | Name GMP stores (e2e histogram) | Dashboard as-is |
|---|---|---|
| A. App pushes OTLP → OTel Collector → `googlemanagedprometheus` exporter | `voice_turn_e2e_latency_seconds_*` (dots → `_`, unit and `_total` suffixes added) | Works |
| B. App exposes `/metrics` → GMP managed collection scrapes it (`PodMonitoring`) | `voice_turn_e2e_latency_seconds_*` (checked locally with `PrometheusMetricReader`) | Works, but see the process caveat |
| C. App or Collector pushes OTLP → Telemetry API (`telemetry.googleapis.com`) | Dots kept, no unit or `_total` suffix | Needs rewritten queries |

Google's own position: the Collector page says the `googlemanagedprometheus` exporter is "no
longer recommended" and points to OTLP ingestion; the migration guide doesn't call it
deprecated. A is the shortest way to a working dashboard today; C is where Google is heading.

### A. OTel Collector with `googlemanagedprometheus` (recommended for this dashboard)

App side, once per job process (LiveKit's `prewarm`/setup function runs in each job process):

```python
from opentelemetry.exporter.otlp.proto.grpc.metric_exporter import OTLPMetricExporter
from otel_latency import setup_meter_provider

def prewarm(proc):
    setup_meter_provider(exporter=OTLPMetricExporter(endpoint="http://otel-collector:4317", insecure=True))
```

- Set `OTEL_SERVICE_NAME` per deployment. GMP builds the `job` label from `service.name`
  (plus `service.namespace`) and `instance` from `service.instance.id`. The Python SDK
  (1.45) already gives every process its own random `service.instance.id`, so concurrent job
  processes don't overwrite each other's series. Every process restart starts new series, which
  the dashboard's `sum by (le)` folds back together.
- Keep the exporter's default cumulative temporality. (LiveKit's own Cloud exporter uses
  delta; I didn't check how the GMP exporter handles delta, so don't copy that.)
- Reminder from the Dec 6 findings: installing your own MeterProvider turns off LiveKit Cloud
  metrics. Traces and logs to LiveKit Cloud are unaffected.

Collector side, adapted from Google's Collector guide:

```yaml
receivers:
  otlp:
    protocols:
      grpc:
        endpoint: 0.0.0.0:4317
processors:
  resourcedetection:
    detectors: [gcp]
    timeout: 10s
  batch:
    send_batch_max_size: 200
    send_batch_size: 200
    timeout: 5s
  memory_limiter:
    check_interval: 1s
    limit_percentage: 65
    spike_limit_percentage: 20
exporters:
  googlemanagedprometheus:
    # outside GKE: project: YOUR_PROJECT_ID, and set cluster / namespace / location resource attributes
service:
  pipelines:
    metrics:
      receivers: [otlp]
      processors: [batch, memory_limiter, resourcedetection]
      exporters: [googlemanagedprometheus]
```

The Collector's service account needs `roles/monitoring.metricWriter` (plus the Workload
Identity bindings on GKE). Google's support for the Collector path is limited, per their page.

Labels: GMP reserves `project_id`, `location`, `cluster`, `namespace`, `job` and `instance`, and
renames clashing metric labels to `exported_*`. Ours are `service`, `interrupted`,
`model_provider`, `model_name`, `worst_stage` (plus OTel's `otel_scope_*`), so nothing clashes.

### B. Managed collection with `PodMonitoring`

On GKE (managed collection is on by default for Autopilot 1.25+ and Standard 1.27+), expose a
Prometheus endpoint and point a `PodMonitoring` at it:

```yaml
apiVersion: monitoring.googleapis.com/v1
kind: PodMonitoring
metadata:
  name: voice-agent
spec:
  selector:
    matchLabels:
      app.kubernetes.io/name: voice-agent
  endpoints:
  - port: metrics
    interval: 30s
```

The catch, from reading livekit-agents 1.9.1: by default each job runs in its own process
(`JobExecutorType.PROCESS` on Linux). The worker's `prometheus_port` endpoint serves the parent
process's `prometheus_client` registry (or its multiprocess files), and OTel's
`PrometheusMetricReader` lives in each job process's memory, so the `voice.turn.*` metrics
wouldn't show up there. B fits only with `job_executor_type=JobExecutorType.THREAD`. For the
default setup, use A. (Not run against a live worker.)

Checked locally: with `PrometheusMetricReader`, the exposition is
`voice_turn_e2e_latency_seconds_bucket{le="1.0",...}`, `voice_turn_over_budget_total` and
`lk_agents_turn_e2e_latency_seconds_bucket`, exactly the names the dashboard queries.

### C. OTLP to the Telemetry API

The direction Google recommends. Collector: `otlphttp` exporter to `https://telemetry.googleapis.com`
with the `googleclientauth` extension, `GOOGLE_CLOUD_PROJECT` set, and the collector's service
account given `roles/telemetry.writer` and `roles/serviceusage.serviceUsageConsumer`. From the
SDK directly, Google advises the gRPC OTLP exporter with Application Default Credentials.

What changes: names keep their dots and get no unit or `_total` suffix, so PromQL has to quote
them inside the braces, e.g. `{"voice.turn.e2e_latency", service=~"$service"}`. The exact series
names for histogram buckets weren't spelled out in the pages I read, so look them up in
Metrics Explorer before rewriting the 9 panels. If you switch from A, both name sets exist side
by side for the overlap and queries must union them.

## Does the dashboard's PromQL work against GMP?

Yes for paths A and B, going through each query:

- **Grafana data source:** a standard Prometheus data source, but it must be set up and kept
  authorized by Google's data source syncer (OAuth tokens last an hour, the syncer refreshes
  them about every 10 minutes). URL:
  `https://monitoring.googleapis.com/v1/projects/PROJECT_ID/location/global/prometheus/api/v1/`.
  The syncer's service account needs `monitoring.viewer` and `iam.serviceAccountTokenCreator`.
- **`$service` variable:** uses `label_values(voice_turn_e2e_latency_seconds_count, service)`,
  the metric-plus-label form GMP supports. The bare `label_values(service)` form would fail.
- **Regex matchers:** GMP supports only exact matches on the metric name. The dashboard uses
  regex only on label values (`service=~`, `le=~`), which is fine.
- **"Turns over 1 s" panel:** filters `le=~"1(\\.0)?"`. Locally the exposition writes `le="1.0"`;
  I couldn't confirm how GMP renders `le` after storing the histogram, and the regex covers both
  forms. Check this panel first after the data lands.
- **`histogram_quantile` and `rate`:** supported. GMP is strongly typed (no `rate` on gauges, no
  `histogram_quantile` on counters), and our types match. A histogram with no samples gives NaN,
  so quiet services show gaps. If a `rate` window is shorter than the step, GMP widens it to the
  step. Set the data source's scrape interval in Grafana to match your export or scrape
  interval (15 s default in `setup_meter_provider`, 30 s in the PodMonitoring above) so
  `$__rate_interval` comes out sensible.
- **Staleness:** GMP has no staleness markers, so a service that stops may keep showing its last
  value for a while.
- **Functions:** PromQL parity is Prometheus 2.44; everything the dashboard uses is older.

No code or dashboard changes were needed for A or B.

## Sources

- [Get started with the OpenTelemetry Collector](https://docs.cloud.google.com/stackdriver/docs/managed-prometheus/setup-otel)
- [Migrate to the OTLP exporter](https://docs.cloud.google.com/stackdriver/docs/otlp-metrics/migrate-to-otlphttp)
- [OTLP metrics overview](https://docs.cloud.google.com/stackdriver/docs/otlp-metrics/overview)
- [Get started with managed collection](https://docs.cloud.google.com/stackdriver/docs/managed-prometheus/setup-managed)
- [Query using Grafana](https://docs.cloud.google.com/stackdriver/docs/managed-prometheus/query)
- [PromQL compatibility](https://docs.cloud.google.com/stackdriver/docs/managed-prometheus/promql-differences)
