# Voice Agent Latency Lab (Dec 6, 2026)

Where the time goes in a LiveKit voice turn, and how to measure it in production: an
interactive page for playing with per-stage budgets, a tested per-turn latency tracker for
livekit-agents 1.9, OpenTelemetry metrics with a Grafana dashboard, and an offline analyzer.

Original private artifact: https://claude.ai/artifact/TdUavz19szwqNvtLSutFhw

## Onur's verdict (Dec 7)

> Showing where the bottleneck was is a good idea but the other pieces for tracking latency was already covered in our prod project. Like the idea

Onur reused parts of this build in their prod project.

## Run it

```bash
cd 2026-12-06-latency-lab
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt

cd code
python -m pytest -q                                   # 9 tests
python make_demo_jsonl.py demo.jsonl                  # 400 synthetic turns
python analyze_jsonl.py demo.jsonl                    # p50/p90/p95, % over budget, blamed stage
```

Open `index.html` in a browser for the interactive lab (no build step).

To try it on a real agent: `python code/agent_example.py dev` with `LIVEKIT_URL`,
`LIVEKIT_API_KEY` and `LIVEKIT_API_SECRET` set. It writes `latency-<room>.jsonl`, which
`analyze_jsonl.py` reads.

## Files

| File | What it does |
|---|---|
| `index.html` | Interactive lab: latency waterfall with presets, preemptive LLM/TTS toggles, a 5,000-turn Monte Carlo of the tail, and a paste box for real turn logs |
| `code/turn_latency.py` | `LatencyTracker`: per-turn report from `ChatMessage.metrics` via `conversation_item_added`, budgets per stage, guilty stage, JSONL output, session summary |
| `code/otel_latency.py` | MeterProvider setup with voice-sized buckets and low-cardinality views, plus `LiveTurnMetrics`, a sink that records each turn as it lands |
| `code/analyze_jsonl.py` | Offline summary of turn logs grouped by model combo |
| `code/make_demo_jsonl.py` | Writes synthetic turn logs so the analyzer can be tried without a live agent |
| `code/agent_example.py` | Minimal LiveKit agent with the tracker wired in |
| `code/test_*.py` | Tests against real livekit-agents 1.9.1 objects |
| `dashboards/grafana-voice-turn-latency.json` | 9-panel Grafana dashboard for the `voice.turn.*` metrics |
| `docs/gcp-managed-prometheus.md` | Getting these metrics into Google Cloud Managed Service for Prometheus, and whether the dashboard works there (added Dec 7) |
| `drafts/livekit-agents-issue-draft.md` | Draft upstream issue. Not posted |
| `plan.md`, `progress.md`, `research.md`, `summary-draft.md` | The night's plan, work log, research notes and morning summary |

## Key findings

1. LiveKit's built-in `lk.agents.turn.*` histograms use OTel's default buckets (0, 5, 10 s ...),
   so every turn lands in one bucket, and they're written only at session end: a 10-minute call
   reports 10 minutes late, and a crashed worker never reports.
2. Installing your own MeterProvider silently turns off LiveKit Cloud metrics (traces and logs
   to Cloud are unaffected).
3. The median looks fine; the tail hurts. With an assumed 2x LLM spread, p50 is about 1.2 s but
   p95 about 1.8 s, and about 27% of turns go past 1.4 s mouth-to-ear. LLM time-to-first-token
   variance is the lever, more than shaving the median.
4. Per-stage budgets are noisy as alerts: on 400 synthetic turns a stage ran over its own budget
   on about 70% of turns, most of which still met 1 s end to end. The tracker only warns when
   end-to-end is over.

The latency spreads above are assumptions, not production measurements.

## Test run (Dec 7, 2026)

`9 passed` on Python 3.13 with livekit-agents 1.9.1 and opentelemetry-sdk 1.45.3. The demo run
gave p95 of 1,275 ms for gpt-4.1-mini and 1,669 ms for gpt-4.1 (synthetic data).
