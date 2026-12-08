# Progress

## Wake 1 (11:30 PM start, Dec 6)
- Done: picked topic (see plan.md). Installed livekit-agents 1.9.1 in /home/user/overnight/venv (container-local, will vanish) and read its source.
- Key finding: per-turn latency now lives on ChatMessage.metrics (MetricsReport) delivered via the
  `conversation_item_added` session event (metrics_collected deprecated since 1.5.0). Fields:
  user msg: started/stopped_speaking_at, transcription_delay, end_of_turn_delay, on_user_turn_completed_delay;
  assistant msg: llm_node_ttft, llm_node_tps, llm_node_ttfs, tts_node_ttfb, playback_latency, e2e_latency,
  provider_request_ids, llm/tts/stt_metadata {model_name, model_provider}.
  e2e_latency = assistant started_speaking_at - user stopped_speaking_at (voice/agent_activity.py).
- Turn options (TurnHandlingOptions): endpointing {mode fixed|dynamic, min_delay 0.5, max_delay 3.0},
  interruption {enabled, mode adaptive|vad}, preemptive_generation {enabled True, preemptive_tts False, max_speech_duration 10}.
- Done (wake 1): code/turn_latency.py (tracker, Budget, summary, format_summary), code/test_turn_latency.py (5 pass vs real livekit objects), code/agent_example.py (imports OK; AgentSession builds with the turn_handling config), research.md with sources.
- Next: build index.html (Latency Lab: budget waterfall with presets + preemptive toggle + paste JSONL from the tracker), publish private artifact with all files.

## State at end of wake 1 (about 11:45 PM PT, Dec 6)
- PUBLISHED (private, owner only): artifact "Voice Agent Latency Lab", slug d7a56178-b06e-47e2-b52c-b11af49e2056,
  https://claude.ai/artifact/TdUavz19szwqNvtLSutFhw . Files: index.html, research.md, plan.md, progress.md,
  code/turn_latency.py, code/test_turn_latency.py, code/agent_example.py.
- /mnt/project-files does not exist in this container, and the local folder (/home/user/overnight) will
  not survive. THE ARTIFACT IS THE SOURCE OF TRUTH: next wake, call mcp__claude-artifacts__list_files /
  read_file on that slug to get plan/progress/code, then republish with publish_files (patch mode, base_version).
- Verified: 5 pytest tests pass against real livekit-agents 1.9.1 objects; agent_example imports; AgentSession
  accepts the turn_handling config; page script passes node --check. Page NOT visually checked (no headless browser here).

## Wake 2 (1:15 AM PT, Dec 7)
- Container again had no /mnt/project-files; rebuilt venv (livekit-agents 1.9.1) and code from this artifact. 5 original tests still pass.
- NEW finding from 1.9.1 source (see research.md sec 5): lk.agents.turn.* OTel histograms are flushed only at session end (job.py _on_session_end), carry room_id/job_id on every point, and use the SDK default buckets (0,5,10,25... s) so every turn sits in one bucket. Own MeterProvider disables LiveKit Cloud metrics.
- Built code/otel_latency.py (voice_views, setup_meter_provider, LiveTurnMetrics sink) + 2 tests; dashboards/grafana-voice-turn-latency.json (9 panels, JSON valid, PromQL NOT run: a downloaded Prometheus binary was refused by the sandbox's safety check).
- Lab page: new "The tail" section (5,000-turn log-normal Monte Carlo, pin A/B compare). Tested in jsdom. Defaults @2x LLM spread: p50 1,211, p95 1,808, 26.5% over 1.4 s.
- Built code/analyze_jsonl.py + tests (8/8 pass).

## Wake 3 (3:15 AM PT, Dec 7)
- turn_latency.py: over-budget WARNING became one short line; full JSON moved to DEBUG.
- analyze_jsonl.py: preemptive_hit_pct + preemptive_saved_p50. 9/9 tests pass.
- index.html: linked analyze_jsonl.py and the upstream draft. node --check passes.
- NEW drafts/livekit-agents-issue-draft.md (verified against 1.9.1 source). NOT posted.
- Wrote a head-start summary-draft.md.

## Wake 4 (5:15 AM PT, Dec 7) = finish
- /mnt/project-files still missing. Restored code from the artifact, rebuilt venv (livekit-agents 1.9.1 + opentelemetry-sdk + pytest). 9/9 tests passed before changes.
- Smoke-tested the analyzer CLI on 400 synthetic turns (2 models). Output is sensible (gpt-4.1 p95 1,669 ms vs mini 1,275 ms; preemptive saved ~240 ms on ~40% of turns).
- Found and fixed a real noise problem: stage-only budget overruns (e2e still fine) fired WARNING on ~70% of turns. Now WARNING only when e2e is over budget; stage-only overruns log at INFO. Test updated to assert both levels. 9/9 pass.
- NEW code/make_demo_jsonl.py: writes synthetic turns through the real tracker so the analyzer can be tried without a live agent. Ran it: works.
- index.html: Offline line now mentions make_demo_jsonl.py and the e2e-only WARNING.
- summary-draft.md finalized (includes a one-line bullet for the Overnight Builds Index).
- Republished the artifact (patch). Still private, owner only. Nothing sent, posted or shared.

## For the 6:45 report run
- Read summary-draft.md in this artifact (slug d7a56178-b06e-47e2-b52c-b11af49e2056). It has what was made, findings, what to look at first, decisions for Onur and the index bullet.
- Note for future nights: /mnt/project-files was not mounted in any of tonight's four runs, so brief.md / feedback.md / log.md were never read and no files were written there. The artifact holds everything.

## Open questions for Onur
- Which STT/LLM/TTS do they run in prod? Presets could match their stack.
- Self-hosted Prometheus/Grafana, Datadog, or LiveKit Cloud for agent metrics? The fix differs.
- Worth an upstream issue to livekit/agents? (Drafted only; nothing posted.)
