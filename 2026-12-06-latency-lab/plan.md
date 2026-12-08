# Overnight plan, night of 2026-12-06 (first night)

Note: /mnt/project-files does not exist in this container, so brief.md / feedback.md / log.md
could not be read. Working copy lives in /home/user/overnight/nights/2026-12-06 and is mirrored
into a private artifact titled "rd overnight 2026-12-06: Voice Agent Latency Lab" (plan.md,
progress.md and code are files of that artifact) so later wakes can continue cold.

## Candidates considered
1. Voice agents / LiveKit (work): channel instructions call out LiveKit prototypes as high value. No prior night, so no rotation conflict.
2. Finance: Fed decision Wed Dec 9 + plan Doc (Alert Rules & 6-Month Action Plan). Skipped: the finance channel's 5:41 AM brief already covers Fed pre/post analysis all week.
3. Movies: weekly Roxie/BAMPFA list (main chat, Dec 7). Possible "which to see" picks guide; small, good candidate for a later night.
4. AI 65-stock scorecard artifact (Dec 7): could extend, but overlaps finance channel.
5. Post-quantum crypto / Singularity reports (Dec 3-4): curiosity reading, done already.

## Pick
Voice Agent Latency Lab: an interactive private artifact + a runnable LiveKit Agents
instrumentation module. Why: senior SWE on LiveKit voice agents; latency/turn-taking is the
#1 product-quality lever and a PO-level conversation (budget per stage, provider choices).
Evidence: channel prompt (rd), main chat Dec 6 ("anything related to my work... prototype").

## Goal for the morning
- Research note (sources) on current LiveKit Agents latency features: turn detector, preemptive generation, metrics events, provider TTFB numbers.
- Interactive latency budget page (stages, presets, waterfall).
- Python module: per-turn latency report from LiveKit metrics events, with tests against fake events.

## Checklist
- [ ] Research LiveKit Agents current version & metrics API
- [ ] Research provider latency numbers (STT, LLM TTFT, TTS TTFB) with sources
- [ ] Write research.md
- [ ] Build turn_latency.py + tests, verify with pip-installed livekit-agents import
- [ ] Build index.html latency lab
- [ ] Publish private artifact with all files
- [ ] progress.md updated with next steps
