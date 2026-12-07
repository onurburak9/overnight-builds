# Summary draft, night of Dec 6 (final, written at the 5:15 wake)

**Topic:** Voice Agent Latency Lab: where the time goes in a LiveKit voice turn, and how to measure it in prod.

**Where:** private artifact "Voice Agent Latency Lab" (owner only), https://claude.ai/artifact/TdUavz19szwqNvtLSutFhw . Everything below is a file of that artifact.

**What was made**
- Interactive lab page: per-stage latency waterfall with presets (LiveKit defaults, tuned turn detector, Twilio budget, Coval p95, PSTN), preemptive LLM/TTS toggles, a "tail" Monte Carlo (5,000 turns, p95 vs median, pin A/B compare), and a paste box for real turn logs.
- code/turn_latency.py: per-turn report from livekit-agents 1.9 ChatMessage.metrics (conversation_item_added; metrics_collected is deprecated), budgets per stage, guilty stage, JSONL output.
- code/otel_latency.py + dashboards/grafana-voice-turn-latency.json: per-turn OTel metrics recorded live, voice-sized buckets, no per-call attributes; 9-panel Grafana dashboard.
- code/analyze_jsonl.py: offline p50/p90/p95 by model combo, % over budget, most-blamed stage, how often preemptive generation saved time and how much.
- code/make_demo_jsonl.py (new at 5:15): writes 400 synthetic turns so the analyzer can be tried without a live agent.
- drafts/livekit-agents-issue-draft.md: upstream issue text. NOT posted.
- 9 tests pass against real livekit-agents 1.9.1 objects (re-run at 5:15).

**Key findings**
1. LiveKit's built-in lk.agents.turn.* histograms use OTel default buckets (0, 5, 10 s ...), so every turn lands in one bucket, and they're written only at session end (a 10-minute call reports 10 minutes late; a crashed worker never reports).
2. Installing your own MeterProvider silently turns off LiveKit Cloud metrics (traces and logs to Cloud are unaffected).
3. The median looks fine; the tail hurts. With an assumed 2x LLM spread, p50 ~1.2 s but p95 ~1.8 s and ~27% of turns past 1.4 s mouth-to-ear. LLM TTFT variance is the lever, more than shaving the median.
4. (5:15 smoke test) Per-stage budgets are noisy as alerts: on 400 synthetic turns, a stage ran over its own budget on ~70% of turns, most of which still met 1 s e2e. The tracker now only WARNs when e2e is over; stage-only overruns are INFO.

**Look at first:** the lab's "The tail" section (drag the LLM spread slider), then the issue draft.

**Decisions only Onur can make**
- Share real per-stage p50/p95 from prod (the spreads above are assumptions), or run make_demo_jsonl.py -> swap in a real latency-*.jsonl.
- Which metrics backend owns agent metrics (Prometheus/Grafana, Datadog, LiveKit Cloud); point 2 above decides this.
- Whether to open the upstream issue (check employer policy first). Nothing was posted.

**Not checked:** the page's look in a real browser (no page-render tool ran in these sessions); the dashboard's PromQL against a live Prometheus.

**Index bullet (for Overnight Builds Index):** Dec 6: Voice Agent Latency Lab, a private interactive page plus a tested LiveKit 1.9 per-turn latency tracker, OTel/Grafana setup and offline analyzer (artifact link above).
