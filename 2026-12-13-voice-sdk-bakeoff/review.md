# Review 2 (Dec 14, 3:24 AM, sub-agent given plan.md + code + results/runs20_v3, s05_v2, bargein; page check run: passes)

Verdict: not yet acceptable. Setup and timing math hold up (nearest-rank pct, chunk_end_index, mode_ideal_ms checked against data), but three page lessons mislead.

## High
- R2-H1 Pipecat token +156 ms labelled "framework": it is the 40 ms output-chunk hold triggered by the fake's 30 ms first word (TTS out ~454 ms, write_audio_frame ~605 ms; same at half delays). Fix: separate "output buffer hold" stage from tts_audio_out_ms.
- R2-H2 "False interruptions behave in opposite ways" is the harness setup (LiveKit vad=None; with VAD, LiveKit defaults min_interruption_duration 0.5 and resume_false_interruption=True, voice/turn.py ~209; Pipecat ExternalUserTurnStrategies cuts on any start). Fix: reword as "in this setup" with those defaults.
- R2-H3 "Borrow Pipecat's history rule" misleads: RoomIO turns transcript sync on by default (room_io.py ~178) and the _sync run shows LiveKit then drops the cut text too; Pipecat stored 0 of 2 heard words. Fix: both drop the cut sentence in default deployment; 21 words only with a custom sink.

## Medium
- R2-M1 build_page.py default RESULTS=bakeoff/results has no profile files. Fix: default runs20_v3.
- R2-M2 concepts.md "40 ms p90" vs page +62; pooled p90 is the deterministic turn 2/3 merges, not tail. Fix: per-turn wording.
- R2-M3 Barge-in headline 25 vs 101 ms is the scripted transcript delay. Fix: lead with "from signal" (24.8 vs ~0.2).
- R2-M4 LiveKit defaults' one-token filter hold goes in the ideal (mode wait 0) while Pipecat's lookahead counts as mode wait. Fix: count both as mode wait.
- R2-M5 "about 80 ms" loose (81 and 104). Fix: exact figures.
- (criterion 2) 20 runs, plan says >= 50; no LiveKit TTS-first-audio stamp.

## Low
- Footer lists progress.md/research.md not in the build folder.
- Socket guard misses DNS / UDP sendto.
- Page check is puppeteer outside pytest.

# Review 1 (Dec 14, 12:30 AM, static sub-agent review; nothing run while the 50-run benchmark was going)

Verdict: not yet acceptable to an expert. Concept map and source reading hold up; main finding plausible; but the headline numbers mix mode waits, different measurement points and scripted delays.

## High
- H1 FIXED Dec 14 1:17 run (common.mode_ideal_ms from the text TTS got + lookahead; results split mode_wait_ms / framework_ms; page segment + stage table). Ideals miss waits built into each mode, so they show as "overhead". Sentence ideal (common.py ideal_first_audio_ms) counts no lookahead: Pipecat SimpleTextAggregator._check_sentence_with_lookahead waits for the next char; LiveKit BufferedSentenceStream.push_text (tokenize/token_stream.py ~192) waits for the next sentence to start. LiveKit matched also ignores min_sentence_len=20 merging. Fix: ideal with lookahead_tokens=1 and a min_sentence_len merge rule; split "mode wait" from "framework overhead". (LiveKit defaults hold_tokens=1 is right: filters.py splits on " ,.?!;".)
- H2 FIXED Dec 14 1:17 run (Pipecat sink = SinkTransport, a BaseOutputTransport; stamped at write_audio_frame. Found: default 40 ms output chunks hold the fake's 30 ms first word in TOKEN mode, +150 ms; token_10ms profile). "First audio" measured at different points: LiveKit at AudioOutput.capture_frame (after forwarding); Pipecat at a Recorder straight after TTS, no output transport. Fix: Pipecat sink = SpeakerTransport from bargein_pipecat.py, record at write_audio_frame.
- H3 FIXED Dec 14 1:17 run (both report last sample played, t_signal_ms and t_from_signal_ms; Pipecat also t_decision_ms; page rows + text). Barge-in times not comparable: LiveKit 101 ms = scripted 100 ms transcript delay + ~1 ms; LiveKit stop = pause/clear_buffer call, Pipecat stop = end of last chunk played. Fix: one definition (last sample played); report time from trigger signal separately from the scripted signal delay.
- H4 Page bars used p90(first audio) - p90(ideal), not p90 of overhead (LiveKit matched showed +71.5 vs +93 in the figure). FIXED 12:40 AM: bars use overhead stats.

## Medium
- Claims inflated: the 20-char merge alone is matched - matched_short (+21.6 median, +41 p90), not all of +49/+93; 27 ms is not "one token gap" (20 ms) but gap + ~7; "~5 ms on matched settings" came from stream/token profiles. FIXED in page text 12:40 AM (figures now computed from data).
- Headline figures hard-coded. FIXED: filled from embedded data.
- build_page.py read results/ while the benchmark overwrote it. Mitigated: rebuilt only after the 50-run finished; n shown per profile.
- Barge-in uses ExternalUserTurnStrategies/Proposed frames (no VAD start_secs). FIXED: noted on page.
- Criterion 2: needs >= 50 runs (rerun at 50 done 12:17 run), per-stage medians only in one sample run. FIXED Dec 14: stages_ms in every results file, stage table on page.
- Criterion 5: no barge-in toggle; bars drawn from configured delays except "extra". OPEN (low value; table is clearer).

## Low
- build_page.py round(None) if a turn had no first audio; page "at 0 ms" if txt_ms null. FIXED.
- Google Fonts external request on a private page; page_check hid it. FIXED: system fonts.
- concepts.md: ModelUsageCollector is in metrics/usage.py. FIXED.
- harness_pipecat.py "matched" profile = defaults (dead). FIXED (removed).
- Smoke tests: write_results unit test ADDED (also found and fixed: per_turn crashed when a turn had no first audio). Transcript order / history checks still OPEN.
