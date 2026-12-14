# Overnight 2026-12-13: Voice SDK bake-off (Pipecat vs LiveKit Agents)

## Candidates (score 1-5: value / fit with feedback / ambition / checkable = total)

| # | Candidate | Source / evidence | V | F | A | C | Total |
|---|-----------|-------------------|---|---|---|---|-------|
| 1 | Voice SDK bake-off: run Pipecat (pipecat-ai 1.18.0) next to LiveKit Agents (livekit-agents 1.9.2) offline with scripted fake STT/LLM/TTS, measure framework overhead, interruption and end-of-turn behaviour, publish an interactive side-by-side | "Overnight project ideas" Doc, Dec 11 feedback ("a new voice agent SDK"); Onur's job (LiveKit); both wheels install here | 5 | 5 | 4 | 5 | 19 |
| 2 | AI "software factory": planner/builder/tester agents that build a small app unattended | Ideas Doc, Dec 11 feedback | 4 | 5 | 5 | 2 (no model API key in the run; would be a mock) | 16 |
| 3 | Clip factory: long stream to short clips (transcript + scene scoring) | Ideas Doc (Dec 10 conversation) | 3 | 4 | 4 | 3 (no sample video, ffmpeg unknown) | 14 |
| 4 | Basketball product surface: interactive Walzr-style shot/season visual | Ideas Doc; nine-cat-shots-poc; Walzr inspiration | 4 | 4 | 3 | 2 (stats.nba.com blocked on night 5) | 13 |
| 5 | Turn budget lab v2 / latency lab extensions | artifacts Dec 6 + Dec 11 | 2 | 2 | 2 | 4 | 10 (already built twice) |

Rotation: Dec 11 voice, Dec 12 hot sauce, so voice is allowed tonight, and this is new ground (a second SDK), not a repeat: the Dec 6 and Dec 11 labs modelled latency with sliders; tonight measures two real frameworks.

## Pick: #1, and why
It is the one idea Onur named that can be checked tonight with real numbers and real code, and it helps them as an engineer (what does a switch or a hybrid cost) and as a product owner (what each framework makes easy or hard).

## Spec
**Problem.** Onur builds on LiveKit Agents. Pipecat is the other big open source voice agent framework. Comparing them by docs is cheap and shallow; nobody has a same-script, same-fake-services harness that shows how each one handles a turn, a barge-in and end of turn, and what each framework itself adds to latency.

**Who.** Onur, as an engineer deciding whether ideas (or parts) from Pipecat are worth adopting, and as a product owner explaining trade-offs.

**Done means (acceptance criteria):**
1. `bakeoff/` runs both frameworks with no network and no API keys: one command per framework drives the same 5-turn scripted conversation through fake STT, LLM and TTS with fixed, configurable delays.
2. Per turn, each harness logs timestamps for: user stops speaking, final transcript, LLM first token, TTS first audio, agent audio out. A results JSON holds the medians and p90 over at least 50 runs, and framework overhead = measured end-to-end minus the sum of the fake delays.
3. A barge-in scenario (user speaks while the agent talks) runs on both; the log shows how long each takes to stop agent audio and what happens to the cut-off reply in the chat history.
4. A concept map table: 12+ concepts (pipeline, frames vs events, VAD, turn detection, interruptions, function tools, context/history, transport, telephony, metrics, testing utilities, deployment) with the exact class or module name in each SDK and the source file it was read from.
5. A private interactive page: side-by-side turn timelines from the real results JSON, the overhead numbers, the barge-in comparison and the concept map, readable on a phone.
6. Tests: pytest for the harness timing math and both harness runs (smoke), plus a jsdom or headless-browser check of the page.

**Demo for the morning.** Open the page, pick a turn, see both frameworks' timelines on one axis; toggle the barge-in scenario; read "what I'd borrow from Pipecat" (3 bullets, with source links).

**Out of scope.** Real STT/LLM/TTS vendors, real WebRTC rooms, telephony, a recommendation to migrate.

**Milestones (one run each):**
- M1 (12:17): install both in venvs, read each SDK's pipeline/session source; minimal fake services that run in each.
- M2 (1:17): 5-turn scripted conversation + timestamp logging in both; results JSON over 50 runs.
- M3 (2:17): barge-in scenario in both; history handling captured.
- M4 (3:17): concept map from source; page with real results.
- M5 (4:17): review + fix; tests.
- M6 (5:17): FINISH: README, summary-draft, page polish, screenshots.

**Test plan.** pytest: timing math on synthetic events; each harness completes the script with expected transcript order; overhead >= 0; barge-in stops audio. Page: jsdom load with the results JSON, no console errors; puppeteer screenshots desktop + phone.

**Risks.** (a) LiveKit AgentSession may need a room/transport: use its text/console or testing mode, or drive the voice pipeline with a fake audio input; read livekit/agents/voice for how tests do it. (b) Fake services must use each SDK's real base classes or the numbers mean nothing. (c) Event-loop timing noise in a container: report medians/p90 and repeat runs. (d) Comparing frameworks on fakes measures orchestration only; say so on the page.

## Plan challenge (sub-agent, Dec 13 11:30 PM) and what changed
1. Headline is no longer "framework overhead" alone: on fakes it is a few ms, near container noise. Added a no-framework asyncio baseline with the same fakes as the noise floor.
2. Main experiment is now defaults vs matched settings (end of turn, TTS text aggregation/filters, preemptive generation), run per SDK.
3. VAD/turn models: user speech is faked through STT events (LiveKit turn_detection="stt") and Proposed*SpeakingFrame (Pipecat ExternalUserTurnStrategies); the page says so. Optional later: real smart-turn/silero onnx on a WAV (Pipecat ships them).
4. Exact hook points, one clock (time.perf_counter, in-process): t0 = scripted speech end; "first audio" = first audio frame at the sink (LiveKit AudioOutput.capture_frame, Pipecat first TTSAudioRawFrame at a recorder after TTS).
5. Criterion 1 made checkable: runs with a socket guard that fails on any outbound connection.
6. Barge-in: inject user speech a fixed 300 ms after first agent audio; record time-to-stop and history result; add a false-interruption case (short burst, no transcript).
7. Concept map moved earlier and pinned to file paths in the installed wheels; only concepts present in both.
8. "What I'd borrow" bullets must each cite a measured difference or a source file.
9. Delays scaled down where useful; check results hold when scaled; budget runs.
10. Versions pinned (pip freeze saved). Page simplified: static render of results JSON + one headless check.
