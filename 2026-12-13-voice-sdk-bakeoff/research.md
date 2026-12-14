# Research (Dec 13, 11:25 PM run)

Sources are the installed wheels (read by sub-agents, paths relative to site-packages):
pipecat-ai 1.18.0 (`pipecat/`) and livekit-agents 1.9.2 (`livekit/agents/`). Both run offline with fakes; demos in bakeoff/.

## Pipecat 1.18.0
- `PipelineTask`/`PipelineRunner` are deprecated since 1.3: `PipelineWorker` (pipeline/worker.py), `WorkerRunner` (workers/runner.py).
- Frames (frames/frames.py): TranscriptionFrame(finalized), LLMContextFrame -> LLMFullResponseStart/LLMTextFrame/End, TTSStarted/TTSAudioRawFrame/TTSTextFrame/TTSStopped, VAD*/Proposed*/User{Started,Stopped}SpeakingFrame, InterruptionFrame (a SystemFrame; no StartInterruptionFrame, no allow_interruptions in 1.18).
- Fakes: subclass STTService/LLMService/TTSService; LLMService base does not forward frames; settings objects must be complete (STTSettings, LLMSettings with 10 fields, TTSSettings).
- Turns: default start [VADUserTurnStartStrategy, TranscriptionUserTurnStartStrategy], stop [TurnAnalyzerUserTurnStopStrategy(LocalSmartTurnAnalyzerV3)]; smart-turn v3.2 and silero onnx ship inside the wheel. ExternalUserTurnStrategies for scripted runs. turns/user_stop/ has speech_timeout, external, eager, classifier, llm_turn_completion.
- Interruptions: LLMUserAggregator._on_user_turn_started -> broadcast_interruption(); FrameProcessor._start_interruption cancels and flushes; LLMAssistantAggregator commits only text that reached it (TTSTextFrame = spoken) as truncated assistant message; cut before any audio = no assistant message.
- TTS defaults to SENTENCE text aggregation (waits for punctuation or LLM end: +82 ms in demo); TOKEN mode serialises run_tts per token.
- Metrics: PipelineParams(enable_metrics=True) -> MetricsFrame with TTFB/Processing/TextAggregation; cancelled work still emits metrics. BotStartedSpeakingFrame needs an output transport.
- Demo: speech end -> first audio 539 ms = 100 STT + 200 LLM + ~82 sentence wait + 150 TTS + <1 ms/hop.

## LiveKit Agents 1.9.2
- AgentSession (voice/agent_session.py) -> AgentActivity (voice/agent_activity.py) -> AudioRecognition (voice/audio_recognition.py, _run_eou_detection) -> llm_node -> tts_node -> generation.py forwarding -> AudioOutput.capture_frame.
- start() with no room and no job context uses session.input.audio / session.output.audio as assigned. Custom AudioOutput must call on_playback_started / on_playback_finished or wait_for_playout hangs. No fakes ship (tests/ not in wheel); testing.fake_job_context still wants a room.
- turn_handling={"turn_detection": "stt"|"manual"|..., "endpointing": {"min_delay", "max_delay"}, "preemptive_generation": {...}, "interruption": {enabled, mode, min_duration 0.5, min_words, resume_false_interruption, false_interruption_timeout 2.0}}; flat args deprecated for v2.0. vad=None or default inference.VAD("silero").
- Per-turn metrics in ChatMessage.metrics: transcription_delay, end_of_turn_delay, llm_node_ttft, llm_node_ttfs, tts_node_ttfb, playback_latency, e2e_latency. metrics_collected is deprecated.
- Interrupted reply: ChatMessage interrupted=True with forwarded_text (playback-aligned only with TranscriptSynchronizer; a custom sink stores the generated-so-far text). No audio played = reply skipped.
- Defaults to watch: tts_text_transforms (filter_markdown, filter_emoji) holds back one token (~21 ms); preemptive generation on; user_away_timeout 15 s; aec_warmup 3 s.
- Demo: speech end -> first audio 478 ms = 100 + 200 + 20 (token held by text filter) + 150 + ~5 ms.

## First finding
On identical fakes the gap is not framework code (both <~5 ms) but defaults: Pipecat's TTS waits for a full sentence; LiveKit streams tokens to TTS but its text filter holds one token. Matched settings needed for a fair run.

## Text-to-TTS chunking, the real difference (11:35 PM run)
- Pipecat `utils/text/simple_text_aggregator.py` (SimpleTextAggregator.aggregate -> _check_sentence_with_lookahead, lines ~72-165): after end punctuation it waits for a lookahead character (the next token) before calling `match_endofsentence`, so "Hello. N" is split correctly and "Dr." is not. Cost: one token gap (~20 ms here) per reply. Short sentences are sent alone.
- LiveKit `voice/agent.py` tts_node (~line 625): a non-streaming TTS is wrapped in `tts.StreamAdapter(sentence_tokenizer=tokenize.blingfire.SentenceTokenizer(retain_format=True, ...))`; `tokenize/blingfire.py` SentenceTokenizer defaults min_sentence_len=20, stream_context_len=10, so a first sentence under 20 characters ("Sunny and mild.", "You're welcome.") is merged with the next one. Cost here: up to a whole extra sentence (~80-100 ms). Fix: wrap the TTS yourself with `tts.StreamAdapter(tts=..., sentence_tokenizer=tokenize.blingfire.SentenceTokenizer(min_sentence_len=...))`.
- LiveKit streaming TTS gets tokens as they come; default tts_text_transforms (filter_markdown, filter_emoji) hold one token (~20 ms).
- Noise floor (baseline_asyncio.py, same fakes, plain asyncio): 2-3 ms over the ideal.

## Barge-in and false interruption (bargein_*.py, 5 runs each)
- Pipecat stops 25.6 ms after the user-start frame (at most one 40 ms output chunk keeps playing). Sources: processors/aggregators/llm_response_universal.py _on_user_turn_started (~1555); transports/base_output.py MediaSender.handle_interruptions (~625).
- LiveKit with vad=None stops ~101 ms after user start: START_OF_SPEECH is ignored while speaking (voice/agent_activity.py on_start_of_speech ~2854); the final transcript triggers _interrupt_by_audio_activity (~2784, ~3017). min_words (0) applies on this path; min_duration (0.5 s) only on the VAD path (on_vad_inference_done ~2925). With a real VAD the stop would come from VAD instead (not measured: no real audio).
- History after a cut at 300 ms: Pipecat stores no assistant message (only fully played sentences are committed: services/tts_service.py _push_spoken_text ~2024); at 1500 ms it stored the first sentence. LiveKit stores all generated text with interrupted=True when the sink gives no synchronized transcript (voice/generation.py _ForwardOutput.forwarded_text ~715); with TranscriptSynchronizer it stores what was released (none at 300 ms, 9 of 10 heard words at 1500 ms).
- False interruption, 200 ms start with no transcript: Pipecat cuts the bot and, after user_turn_stop_timeout 5.0 s, adds a developer message asking the user to repeat (turns/empty_user_turn.py) and replies again. LiveKit keeps talking; resume_false_interruption only acts after a pause, which needs a transcript when vad=None (agent_activity.py _pause_enabled ~5800).

## Scale check (12:17 AM run, Dec 14): half delays, 10 runs x 5 turns
Median overhead over ideal at full vs half delays: baseline sentence 2.9 / 2.3, baseline stream 1.8 / 1.5, Pipecat defaults 26.9 / 14.8, Pipecat token 4.2 / 3.5, LiveKit defaults 6.4 / 5.2, LiveKit stream 5.7 / 5.5, LiveKit matched 49.0 / 29.0 (p90 92.6 / 52.1), LiveKit matched_short 28.9 / 18.6.
Reading: the orchestration cost (stream profiles) stays ~flat in ms, so it is fixed per turn. Pipecat defaults and LiveKit matched/matched_short shrink about in half with the delays: their extra is token waiting (sentence lookahead / merged short sentence), not framework code. Files: bakeoff/results/*_s05.json.

## Dec 14, 1:17 AM run (FIX)
- `pipecat/transports/base_output.py` (1.18.0): `handle_audio_frame` buffers audio and only queues a chunk once `_audio_chunk_size` (= 10 ms of bytes x `TransportParams.audio_out_10ms_chunks`, default 4) is reached; the remainder is padded and flushed on `TTSStoppedFrame` (`_enqueue_flushed_audio_buffer`). With the harness now ending at a real output transport (review H2), Pipecat TOKEN mode with the fake's 30 ms first-word audio waited ~150 ms (the next per-token TTS request) before its first chunk went out. `audio_out_10ms_chunks=1` removes it (profile token_10ms).
- `livekit/agents/tokenize/token_stream.py` BufferedSentenceStream.push_text emits a sentence only once the tokenizer returns a second token (next sentence started), i.e. one-token lookahead; `tokenize/_basic_sent.py` merges spans until `len(buff) > min_sentence_len`. The harness now derives each mode's wait from the text TTS actually got (common.mode_ideal_ms) instead of modelling the tokenizer.

## Dec 14, 2:17 AM run: the half-delay Pipecat p90
- results/s05_v2/pipecat_defaults.json (10 runs, half delays, 40 ms chunks): median over ideal +17, p90 +92. Per turn, only turn 4 moves: first audio 337 ms vs ideal 245. Its first sentence "You're welcome." is 2 words, so the fake TTS returns 2 x 15 ms = 30 ms of audio, under the 40 ms that `BaseOutputTransport` buffers (`audio_out_10ms_chunks=4`). The audio waits until the next sentence's TTS audio arrives (~75 ms TTS first byte later). Same cause as the token-mode +155 ms finding.
- With `--chunks 1` (results/s05_v2/pipecat_defaults_10ms.json): turn 4 260 ms, p90 over ideal +18; turns 0-3 unchanged (within 1-2 ms). At full delays a 2-word sentence is 60 ms of audio, so it never shows.
- Realism: real speech is ~250-400 ms per word, so a burst under 40 ms needs an unusually chunked TTS. Treat it as a fake-TTS edge that matters only for a TTS that sends a tiny first burst and then pauses.
- Session drift: Pipecat defaults framework cost was 5.7 ms in the 1:17 run and 6.9-7.0 ms at 2:30 on the same container image; 10 ms chunks add ~0.3 ms. Compare profiles only within one batch (runs20_v3 was run as one batch for that reason).
- harness_pipecat.py got `--chunks N` to override audio_out_10ms_chunks; run.sh runs defaults with `--chunks 1` as profile file pipecat_defaults_10ms.json.


## LiveKit with a scripted VAD (4:17 AM run, Dec 14)

bargein_livekit.py --vad adds FakeVAD (vad.VAD subclass) whose stream reports speech while now()
is inside a window the driver sets; one INFERENCE_DONE per 10 ms input frame. Bargein: 0.7 s of
speech from inject, final transcript at +0.7 s. False: 0.6 s of speech, END_OF_SPEECH, no
transcript. 20 runs (results/bargein_livekit_vad.json, bargein_vad.log): bargein pause at 504.6 ms
median (signal = min_duration 0.5 s from voice/turn.py defaults; on_vad_inference_done in
voice/agent_activity.py:2920 interrupts once speech_duration >= min_duration), clear_buffer when
the transcript lands at ~700 ms, next reply +1147 ms. False: pause at ~505 ms, resume at ~2610 ms =
speech end 600 + false_interruption_timeout 2.0 s, same reply finishes, interrupted=False, one LLM
call. Pipecat's real VAD confirms a start after start_secs = 0.2 s (audio/vad/vad_analyzer.py
VAD_START_SECS), which this harness skips by injecting the turn-start frame directly.

Pipecat with the VAD start delay scripted (bargein_pipecat.py --vad-start-ms 200, 20 runs,
results/bargein_pipecat_vad200.json): stop 230.8 ms after speech start (200 + ~31 ms, the decision
plus the 40 ms chunk in flight). Default gap against LiveKit with a VAD: ~274 ms. Neither harness
runs a real VAD model, so VAD processing and frame timing are not in these numbers.
