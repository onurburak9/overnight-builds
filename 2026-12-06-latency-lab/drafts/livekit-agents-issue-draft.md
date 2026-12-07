# DRAFT, not posted. For Onur to edit and open themselves if they want it upstream.

**Title:** Per-turn OTel histograms: add bucket advice, and an option to record each turn as it completes

**Repo:** livekit/agents (checked against livekit-agents 1.9.1)

## What happens today
- `lk.agents.turn.*` histograms (`telemetry/otel_metrics.py`) are created with `unit="s"` and no
  `explicit_bucket_boundaries_advisory`, so the SDK default boundaries (0, 5, 10, 25, ... 10000) apply.
  Almost every voice turn falls in the (0, 5] bucket, so `histogram_quantile` over these series can't
  tell an 800 ms turn from a 2.5 s one.
- They are recorded in one batch from `job.py` at session end (`flush_turn_metrics(session.history)`),
  so a dashboard trails by the length of the call, and a worker that dies mid-call records nothing for it.

## Proposal
1. Pass bucket advice sized for voice turns, e.g.
   `[0.05, 0.1, 0.15, 0.2, 0.25, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0, 1.2, 1.4, 1.6, 1.8, 2.0, 2.5, 3, 5, 10]`.
   Needs opentelemetry-api >= 1.23 (advisory param); users can still override with a View.
2. Optional: record each turn when its assistant message lands (`conversation_item_added`), behind a flag
   such as `record_turn_metrics="per_turn" | "session_end"`, keeping today's behaviour as default.
3. Docs note: the per-measurement job attributes (`_job_attrs`) are intentional (process-lifetime meter
   provider, reused workers), but exported to Prometheus they make one series per call. A doc snippet
   showing a View that keeps only `model_provider`/`model_name` would save people a cardinality incident.
4. Docs note: installing your own MeterProvider silently disables the LiveKit Cloud metrics exporter
   (`traces.py::_ensure_meter_provider`). A log line at INFO when that happens would help.

## Repro / workaround
A small sink that records per turn with voice buckets and a View that drops per-call attrs, with tests
using `InMemoryMetricReader`: (link to a gist or branch if Onur chooses to share one; nothing shared yet).

---
Notes for Onur (not part of the issue):
- Point 3 and 4 are doc-only and the least contentious; point 1 is a one-line change per histogram.
- Point 2 changes when data is emitted; LiveKit may prefer it stays at session end for Cloud. Worth
  asking in their Slack first if you'd rather not open a cold PR.
- Check your employer's policy on upstream contributions before posting.
