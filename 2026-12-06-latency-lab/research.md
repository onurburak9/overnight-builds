# Voice agent latency in LiveKit Agents: what to measure and what to aim for
Night of Dec 6, 2026. Checked against livekit-agents 1.9.1 source (pip, installed tonight).

## 1. Where the numbers live now
- `metrics_collected` on AgentSession is deprecated since 1.5.0 (old listeners still work, with a warning). Per-turn latency moved onto `ChatMessage.metrics` (a `MetricsReport`), delivered with the `conversation_item_added` event. Usage/cost moved to `session_usage_updated` / `session.usage`. Realtime model plugins still emit their own `metrics_collected`. [community thread](https://community.livekit.io/t/metrics-collected-is-deprecated-whats-the-right-replacement/734)
- Fields, from `livekit/agents/llm/chat_context.py` in 1.9.1:
  - User message: `started_speaking_at`, `stopped_speaking_at`, `transcription_delay`, `end_of_turn_delay`, `on_user_turn_completed_delay`.
  - Assistant message: `llm_node_ttft`, `llm_node_tps`, `llm_node_ttfs` (LLM start to first sentence reaching TTS), `tts_node_ttfb`, `playback_latency`, `e2e_latency`, `provider_request_ids`, plus `llm/tts/stt_metadata` {model_provider, model_name}.
  - `e2e_latency` = assistant `started_speaking_at` minus user `stopped_speaking_at` (`voice/agent_activity.py`). `playback_latency` is near zero for the default room output (self-reported at push, excludes network to the client), so client-side network is NOT in e2e.
- The same per-turn breakdown is also written to OpenTelemetry: span attribute `lk.e2e_latency` plus end_of_turn/transcription/on_user_turn_completed delays on the `agent_turn` span, and histogram `lk.agents.turn.e2e_latency` (`telemetry/otel_metrics.py`).
- `provider_request_ids` lets you join a slow turn to the provider's own logs.

## 2. Turn handling knobs (1.9.x, `turn_handling=` on AgentSession)
- `endpointing`: mode `fixed` | `dynamic` (EMA of past pauses, `alpha`), `min_delay` 0.5 s, `max_delay` 3.0 s defaults. With the audio turn detector the defaults drop to 0.3 / 2.5 s. [FutureAGI guide](https://futureagi.com/blog/how-to-optimize-livekit-latency-2026/)
- `preemptive_generation`: enabled by default; `preemptive_tts` off by default (only the LLM runs early); skipped for utterances over `max_speech_duration` 10 s. Needs STT that emits preflight/interim transcripts, otherwise it silently never fires ([community report](https://community.livekit.io/t/livekit-preemptive-generation-not-triggering-with-current-stt-model-missing-preflight-transcript-events/1582)).
- `interruption`: `adaptive` (ML) or `vad`; 1.8.9 made adaptive fall back to VAD without reconnecting. `user_turn_limit` {max_words} is new.
- Recent releases (from [GitHub releases](https://github.com/livekit/agents/releases)): 1.8.12 swapped the local turn detector to a "v1-mini" model that takes turn length as input; 1.8.9 added STT flushing at turn boundaries (shaves transcription_delay); 1.8.11 reports speech-end timestamps across STT plugins; 1.9.0 added multi-turn answering-machine detection (screeners, voicemail, IVR, hold).
- Cold starts: on LiveKit Cloud's Build plan agents cold-start 10 to 20 s after all sessions end; prewarm VAD/models in setup and keep `num_idle_processes` up. [FutureAGI guide](https://futureagi.com/blog/how-to-optimize-livekit-latency-2026/)

## 3. Targets people are using
- Twilio's launch budget for cascaded agents (Nov 2025): STT 350 ms (limit 500), LLM TTFT 375 (750), TTS TTFB 100 (250), ~10 ms per inter-service hop x ~8, mouth-to-ear 1,115 ms target / 1,400 limit; platform-only turn gap 885 / 1,100. Endpointing not included (fixed-silence defaults ~500 ms). [Twilio guide](https://static0.twilio.com/en-us/blog/developers/best-practices/guide-core-latency-ai-voice-agents)
- Coval public benchmarks, p95, us-east-1, Nov 4 2026 [Coval](https://www.coval.ai/blog/lowest-latency-voice-ai-stack):
  - STT (end of speech to final): Qwen3 ASR Fast 71 ms, Soniox rt v6 98, Inworld STT-1 109, AssemblyAI Universal 3.6 Pro 190.
  - LLM TTFT: Phonely Alma 502 (via its own API), GPT-4.1 630, Gemini 2.5 Flash 800.
  - TTS to first audible: vui 69 ms, Qwen3 TTS Fast 99, Inworld TTS Flash 2 102, Gradium 106.
- Takeaway: in a well-tuned 2026 stack STT and TTS are ~100 ms problems; endpointing (300 to 500 ms) and LLM TTFT (400 to 800 ms p95) are where the budget goes. Preemptive generation attacks exactly the overlap between those two.

## 4. Product-owner angle
- One number to put on a dashboard: p90 `e2e_latency` per model combo, plus % of turns over 1.0 s. Second: % interrupted turns (proxy for "agent cut in / too slow").
- A latency regression usually shows up in one stage; the tracker names the "worst stage" per breach so on-call knows whose provider to look at.
- e2e excludes the caller's network leg; for PSTN add ~100 to 200 ms each way (SIP trunk region matters).

## 5. OpenTelemetry gotchas (wake 2, 1:15 AM; read from 1.9.1 source)
- **Turn histograms land at session end, not per turn.** `job.py::_on_session_end` calls `otel_metrics.flush_turn_metrics(session.history)`, which records `lk.agents.turn.{e2e_latency,llm_ttft,tts_ttfb,transcription_delay,end_of_turn_delay,on_user_turn_completed_delay}` for every message at once. Dashboards lag by call length; a crashed worker reports nothing; only the primary AgentSession is flushed.
- **Per-call attributes on every point.** `_job_attrs()` stamps `room_id` and `job_id` (plus whatever Cloud recording adds) on each measurement. Exported to Prometheus that is one series per call per bucket. Model attrs are `model_provider` / `model_name` (LLM metadata on e2e and llm_ttft; STT metadata on transcription/end_of_turn/hook; TTS on tts_ttfb).
- **Default buckets are useless for voice.** LiveKit passes no bucket advice, so the SDK default applies: 0, 5, 10, 25, 50 ... 10000. Units are seconds, so every turn lands in the (0, 5] bucket and `histogram_quantile` returns garbage.
- **Your own MeterProvider turns off LiveKit Cloud metrics.** `traces.py::_ensure_meter_provider` skips its Cloud exporter if a non-proxy provider is already set (traces/logs unaffected).
- Fix shipped tonight: `code/otel_latency.py` (views that keep only model attrs + voice buckets 50 ms to 10 s; `LiveTurnMetrics` sink records `voice.turn.*` per turn plus `voice.turn.over_budget{worst_stage}`), 2 tests with InMemoryMetricReader, and `dashboards/grafana-voice-turn-latency.json` (9 panels). PromQL assumes Prometheus OTLP translation with suffixes (`voice_turn_e2e_latency_seconds_bucket`, `voice_turn_over_budget_total`); not run against a live Prometheus (running a downloaded Prometheus binary was refused in this sandbox).

## 6. Tail math (lab page, wake 2)
- Added a 5,000-turn Monte Carlo: each stage log-normal with the slider as median and a chosen p95/median spread.
- With LiveKit defaults (fixed 0.5 s endpointing, preemptive LLM on) and an assumed 2x LLM spread / 1.5x elsewhere: medians add to 1,185 ms mouth-to-ear, simulated p50 1,211, p95 1,808, 26.5% of turns past the 1.4 s limit. At a 3.5x LLM spread p95 goes to 2,704 ms while the median barely moves (1,215). "Turn detector tuned" cuts p95 by about 500 ms vs defaults at the same spread.
- Product read: the median looks fine on a slide; the tail is what callers feel. LLM TTFT variance (provider queueing, long prompts, tool calls) is the lever, more than shaving its median.
- The spreads are assumptions, not measurements: the morning ask is real p50/p95 per stage from Onur's prod.
