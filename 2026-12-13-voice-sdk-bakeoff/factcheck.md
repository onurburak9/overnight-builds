# Fact-check: README.md, summary-draft.md, index.html (2026-12-14)

Sources: bakeoff/results/runs50_v4, s05_v3, bargein_*.json; page_template.html + build_page.py (index.html data block matches the JSONs; rebuilt text rendered with node).

## High

1. **index.html Method (hard-coded in page_template.html):** "Full delays: 20 runs × 5 turns per profile."
   Data: every runs50_v4 file has runs=50, n=250 (the page's own bars say "n 250").
   Fix: "Full delays: 50 runs × 5 turns per profile."
2. **"real VADs" where only scripted ones were run.** README: "so with real VADs the default gap is ~270 ms, not 0.5 s"; index.html (JS, f-vadgap): "so with real VADs on both the default gap here is about 274 ms"; template fallback text: "With real VADs on both...". Data: LiveKit used a scripted FakeVAD; Pipecat had no VAD at all, just a start frame delayed 200 ms (`--vad-start-ms 200`). README Limits itself says "VAD is scripted ... not Silero".
   Fix (README): "so with both SDKs' default VAD timings scripted in, the gap is ~274 ms, not 0.5 s (no real VAD was run)." Same wording on the page (template line in the f-vadgap JS and the span fallback).

## Medium

3. **README:** "The ideal is the sum of the fake delays with streaming TTS." Data: sentence profiles use a sentence ideal (530 ms median vs 450 for streaming profiles; baseline_sentence ideal = 530). The page says "the sum of those delays for the text each mode waits for".
   Fix: "The ideal is the sum of the fake delays for the text each mode waits for (first token for streaming, first sentence for sentence modes)."
4. **README:** "every millisecond above the sum of the fake delays is the SDK's own cost or a waiting rule it applies." The plain-asyncio baseline with no SDK is still 1.9-3.0 ms over ideal, so part of every "framework" figure is harness/asyncio/timer cost. Fix: "...is the SDK's cost, a waiting rule it applies, or the ~2-3 ms a plain asyncio loop also pays (baseline rows)."
5. **summary-draft.md:** "about 4 to 10 ms a turn over a plain asyncio floor of 2 to 3 ms." The 4.3-10.4 ms figures are over the ideal and already include that floor; over the floor they are ~2.4-7.4 ms. Fix: "about 4 to 10 ms a turn over the ideal (a plain asyncio loop with the same fakes: 2 to 3 ms)."
6. **Framework range differs across docs.** README/summary "about 4 to 10 ms"; page hero "5 to 6 ms" (streaming only, and uses framework_ms incl. hold: 4.5 for Pipecat token_10ms) while the same page's bar shows "+4.3 framework" for that row. Fix: in the hero use the less-hold value (compute `fk(k)-hold`), giving "4 to 6 ms", and label it "with token streaming"; keep "4 to 10 ms (all modes)" in README/summary.
7. **False-interruption contrast stated without the caveat the page gives.** README: "on a false interruption (0.6 s of speech, no words), resumes the same reply ... Pipecat cuts and replies again 5.6 s later"; summary: "On a false interruption LiveKit resumes the same reply 2 s after speech ends; Pipecat cuts and replies again." Data: the LiveKit case had the scripted VAD; the Pipecat false run had no VAD delay (signal at 0 ms; vad200 ran bargein only). The page calls this "in this setup, not a fair SDK comparison". Fix: add to both: "(Pipecat run without a VAD delay, so not like-for-like)". Also, 5.6 s is from speech start (t_second_audio 5639 ms), not from the cut: "replies again 5.6 s after the user starts".
8. **index.html stale line:** "Testing both with a VAD-like start signal is the next step." LiveKit with a scripted VAD (bargein + false) and Pipecat with a 200 ms start frame (bargein) were both run and are in the table. Fix: "LiveKit with a scripted VAD paused and resumed (table, last column); Pipecat's false interruption with a delayed start frame is not yet run."
9. **The ~150 ms output hold is a fake-specific number, and its explanation does not fit the half-delay data.** README "that costs ~150 ms"; summary "adds ~151 ms". Data: hold 151.3 ms (full) and 152.4 ms (half delays), i.e. it does not scale with the fake delays, so "waited for the next per-token TTS request" (page bullet) is not shown by the data. Fix: "here that added ~151 ms (same at half delays, so its size is not explained yet); set it to 1 if you stream tiny TTS pieces."
10. **Pipecat barge-in "with scripted VADs" (summary).** Pipecat had no VAD, only a delayed start frame. Fix: "with scripted VAD timings (LiveKit: fake VAD; Pipecat: start frame delayed by start_secs 0.2 s)".
11. **README Files:** "older sets kept for comparison". bakeoff/results/ holds only runs50_v4, s05_v3 and bargein_*.json; no older sets (progress.md mentions results/prev/, absent). Fix: delete the clause.

## Low

12. **README "Framework" column** is framework_ms less output hold, computed from medians (Pipecat defaults 7.9 vs JSON framework_ms 8.1; token 4.4 vs JSON 155.7). Fix header: "Framework (less hold)", as on the page.
13. **README "framework cost stays the same" at half delays:** mostly true (LiveKit stream 5.6->6.3, defaults 6.3->6.2, Pipecat token_10ms 4.5->4.5) but LiveKit matched 10.4->12.1 and matched_short 8.9->10.5; Pipecat defaults p90 jumps to 93.6 (turn 4 hold). Fix: "stays about the same (within ~2 ms)".
14. Gap wording: README "~270 ms" vs summary/page "274 ms" (504.55-230.75=273.8). Use "~274 ms" everywhere. Hold: README "~150" vs summary "~151"; pick "~151".
15. index.html bullet: "Pipecat ... stopped and, 5 s later, asked the user to repeat" vs table 5.6 s (user_turn_stop_timeout 5.0 + reply). Fix: "about 5.6 s after the user started".
16. index.html: "p90 over ideal about 90 ms with 40 ms chunks" - data 93.6. Fix "about 94 ms".
17. index.html: "Real speech is roughly 250 to 400 ms a word" is not measured here; mark as an estimate or drop.
18. index.html f-stream: "beat the sentence modes by 82, 84, 105 ms" - ~80 ms of each is the fake script's first-sentence length (ideal 530 vs 450), not SDK behaviour; add "on this script".

## Verified OK

- All 10 README table rows (overhead median/p90, mode wait, output hold, framework-less-hold) match runs50_v4 to 0.1 ms; 50 runs x 5 turns = 250 turns each.
- Merge cost: matched - matched_short = +20.0 median, +61.4 p90; per-turn +63/+63/+21 ms on turns 2, 3, 5 (sentences under 20 chars), 0 elsewhere.
- Mode waits halve at half delays (20->10, 40->20); s05_v3 is 10 runs.
- Barge-in: Pipecat stop 24.8 ms, decision 0.9 ms; LiveKit vad=None stop 101.0, from signal 0.2 ms; LiveKit VAD 504.55 ms (+4.55 over 0.5 s); false: pause 505, resume 2603.7 ms = 2.0 s after 0.6 s speech end; Pipecat vad200 stop 230.75 ms; history 0/2 (Pipecat), 21/2 (LiveKit no sync), 0/2 (sync).
- SDK defaults checked in installed wheels: Pipecat VAD_START_SECS 0.2, audio_out_10ms_chunks 4; LiveKit min_duration 0.5, resume_false_interruption True, false_interruption_timeout 2.0, blingfire min_sentence_len 20.
- 27 tests (pytest cache nodeids); concepts.md has 17 concept rows; versions 1.18.0 / 1.9.2 in every JSON.
- index.html data block and computed figures (+20 merge, +61 p90, +28/+20/+8 Pipecat, +18 at half delays, barge-in table) match the JSONs; index.html equals the template plus data.
