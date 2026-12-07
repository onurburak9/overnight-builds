"""OpenTelemetry setup for voice-turn latency that a dashboard can actually use.

Checked against livekit-agents 1.9.1 source. Three things in the built-in metrics bite in prod:

1. LiveKit records its ``lk.agents.turn.*`` histograms only at session end
   (``job.py::_on_session_end`` -> ``otel_metrics.flush_turn_metrics(session.history)``).
   A 10-minute call shows up on the dashboard 10 minutes late, and a crashed worker never
   reports its turns. ``LiveTurnMetrics`` records the same numbers as each reply lands,
   under ``voice.turn.*`` so the two never double count.
2. Every measurement carries per-job attributes (``room_id``, ``job_id``, and more when Cloud
   recording is on). In Prometheus that is one series per call per bucket. ``voice_views()``
   keeps only model_provider / model_name (and the attributes you whitelist) and sets
   buckets that resolve the 0.2 to 3 s range voice cares about (the OTel default buckets
   jump 0, 5, 10, 25 ... and are in the unit the instrument reports, here seconds, so
   every turn lands in the first bucket).
3. Installing your own MeterProvider makes LiveKit skip its Cloud metrics exporter
   (``traces.py::_ensure_meter_provider``). Traces and logs to LiveKit Cloud are unaffected.
   Decide which backend owns metrics before calling ``setup_meter_provider``.

Usage::

    from otel_latency import setup_meter_provider, LiveTurnMetrics
    setup_meter_provider(exporter=OTLPMetricExporter(endpoint=...))   # once per process
    ...
    tracker = LatencyTracker(Budget(), sink=LiveTurnMetrics(service="support-agent"))
"""

from __future__ import annotations

from typing import Any, Iterable, Sequence

from opentelemetry import metrics as metrics_api
from opentelemetry.sdk.metrics import Counter, Histogram, MeterProvider
from opentelemetry.sdk.metrics.export import MetricReader, PeriodicExportingMetricReader
from opentelemetry.sdk.metrics.view import ExplicitBucketHistogramAggregation, View

# Seconds. Dense where voice turns live, a few wide buckets for the tail.
VOICE_BUCKETS: tuple[float, ...] = (
    0.05, 0.1, 0.15, 0.2, 0.25, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9,
    1.0, 1.1, 1.2, 1.4, 1.6, 2.0, 2.5, 3.0, 5.0, 10.0,
)

DEFAULT_KEEP = ("model_provider", "model_name")

# Our live instruments: (stage key in TurnReport, instrument name, description)
LIVE_INSTRUMENTS: tuple[tuple[str, str, str], ...] = (
    ("e2e", "voice.turn.e2e_latency", "User stops speaking to agent's first audio"),
    ("endpointing", "voice.turn.endpointing", "End of speech to turn decision"),
    ("transcription", "voice.turn.transcription", "End of speech to final transcript"),
    ("on_user_turn_completed", "voice.turn.hook", "on_user_turn_completed duration"),
    ("llm_ttft", "voice.turn.llm_ttft", "LLM time to first token"),
    ("tts_ttfb", "voice.turn.tts_ttfb", "TTS time to first byte"),
)


def voice_views(keep_attributes: Iterable[str] = DEFAULT_KEEP,
                buckets: Sequence[float] = VOICE_BUCKETS) -> list[View]:
    """Views for LiveKit's built-in turn histograms and our live ones: low-cardinality
    attributes and voice-sized buckets."""
    keep = set(keep_attributes)
    agg = ExplicitBucketHistogramAggregation(boundaries=list(buckets))
    live = keep | {"service", "interrupted"}
    return [
        View(instrument_name="lk.agents.turn.*", instrument_type=Histogram,
             attribute_keys=keep, aggregation=agg),
        View(instrument_name="voice.turn.*", instrument_type=Histogram,
             attribute_keys=live, aggregation=agg),
        View(instrument_name="voice.turn.*", instrument_type=Counter,
             attribute_keys=live | {"worst_stage"}),
    ]


def setup_meter_provider(*, exporter: Any | None = None, reader: MetricReader | None = None,
                         keep_attributes: Iterable[str] = DEFAULT_KEEP,
                         export_interval_s: float = 15.0,
                         set_global: bool = True) -> MeterProvider:
    """Build (and by default install globally) a MeterProvider with the voice views.

    Pass either an OTLP/Prometheus ``exporter`` (wrapped in a periodic reader) or a ready
    ``reader`` (e.g. ``InMemoryMetricReader`` in tests, ``PrometheusMetricReader``).
    Call it before the first job starts: the OTel global is set-once.
    """
    if reader is None:
        if exporter is None:
            raise ValueError("pass exporter= or reader=")
        reader = PeriodicExportingMetricReader(exporter, export_interval_millis=int(export_interval_s * 1000))
    provider = MeterProvider(metric_readers=[reader], views=voice_views(keep_attributes))
    if set_global:
        metrics_api.set_meter_provider(provider)
    return provider


class LiveTurnMetrics:
    """A ``LatencyTracker`` sink that records each turn the moment it completes."""

    def __init__(self, *, service: str | None = None, meter_provider: Any | None = None) -> None:
        meter = (meter_provider or metrics_api.get_meter_provider()).get_meter("voice-turn-latency")
        self._service = service
        self._hist = {
            key: meter.create_histogram(name, unit="s", description=desc)
            for key, name, desc in LIVE_INSTRUMENTS
        }
        self._over = meter.create_counter("voice.turn.over_budget",
                                          description="Turns whose e2e exceeded the budget, by worst stage")

    def __call__(self, report: Any) -> None:
        attrs: dict[str, Any] = {"interrupted": bool(report.interrupted)}
        if self._service:
            attrs["service"] = self._service
        llm = (report.models or {}).get("llm")
        if llm:
            provider, _, name = llm.partition("/")
            attrs["model_provider"], attrs["model_name"] = (provider, name) if name else ("", provider)
        if report.e2e is not None:
            self._hist["e2e"].record(report.e2e, attributes=attrs)
        for key, _, _ in LIVE_INSTRUMENTS[1:]:
            v = report.stages.get(key)
            if v is not None:
                self._hist[key].record(v, attributes=attrs)
        if "e2e" in report.breaches:
            self._over.add(1, attributes={**attrs, "worst_stage": report.worst_stage or "unknown"})
