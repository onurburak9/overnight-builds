# Real fixed bugs in livekit/agents, for replanting

Source: public clone at f9e6b9fa1 (2026-12-23). Hash, PR and date below were filled in from git by script. Symptoms and replants are my reading of the diffs and their tests; no mutant has been run on AgentSession. Only #13 and #14 were checked by running the old library function.

1. **Unheard words kept in history** - `350e516b2938`, PR #5798, 2026-05-21, first tag livekit-agents@1.5.13
   - Commit: fix(voice): race between flush and clear_buffer on interrupt leaks unplayed transcript (#5798)
   - Caller hears: Caller cuts in early; the agent later acts as if they heard the rest of the sentence.
   - Component: audio output / forwarding (generation.py, room_io/_output.py)
   - Replant: In the fake audio sink, on clear_buffer() report the segment as finished normally: PlaybackFinishedEvent(interrupted=False, playback_position=<full pushed duration>, synchronized_transcript=None). Real cause was flush() racing clear_buffer().
   - Trigger: Barge-in in the first moments of a long prompt (e.g. while the slots are being read).
2. **Discarded audio counted as played** - `40dc7eadbc7c`, PR #6728, 2026-08-10, first tag livekit-agents@1.6.10
   - Commit: fix: don't count discarded room audio as played (#6728)
   - Caller hears: After a cough pauses the agent, a few words vanish, but the position (and so the history) says they were played.
   - Component: room audio output, pause/resume (room_io/_output.py)
   - Replant: In the sink's pause(), drop queued unplayed frames but still include their duration in playback_position (skip `pushed -= discarded`).
   - Trigger: Short noise pauses the agent mid-sentence; for the history error, a real barge-in later in the same segment.
3. **TTS dies, history says all was said** - `2e003cdc599b`, PR #7670, 2026-10-09, first tag livekit-agents@1.8.6
   - Commit: fix(voice): store only the spoken part of a reply when the TTS fails (#7670)
   - Caller hears: The agent goes silent mid-sentence and never repeats the rest; the transcript shows the full sentence, uninterrupted.
   - Component: TTS failure path (agent_activity.py, generation.py)
   - Replant: Wrap tts_node: yield about 40% of the frames, then stop. Do the bookkeeping outside: say(..., add_to_chat_ctx=False) and add the full planned text to chat_ctx with interrupted=False.
   - Trigger: None needed; TTS fault on a chosen turn (best on the confirmation).
4. **Finished tool result lost on barge-in** - `3ca2494f1664`, PR #6349, 2026-07-12, first tag livekit-agents@1.6.6
   - Commit: fix(voice): preserve completed tool results in chat context on interruption (#6349)
   - Caller hears: Booking went through, but after the caller interrupts, the agent behaves as if it never happened and offers or books again.
   - Component: tool execution / chat context (agent_activity.py)
   - Replant: In the chain, write `state.booking_id` (and the function_call/output items) only after the reply speech finishes and only if not handle.interrupted, instead of right after the tool returns.
   - Trigger: Caller speaks just after the tool returns or during 'You're booked for...'.
5. **In-flight tool started twice** - `3f9560243b0d`, PR #6227, 2026-06-26, first tag livekit-agents@1.6.5
   - Commit: fix(voice): don't re-issue in-flight tool calls on a new turn (#6227)
   - Caller hears: Caller says 'hello?' during a slow booking and gets two bookings (or two confirmations).
   - Component: tool execution across turns (agent_activity.py, generation.py)
   - Replant: Remove the `if state.booking_task and not done: say('still working')` guard, so a new user turn on the BOOK step calls book() again. Fake backend must not deduplicate.
   - Trigger: Caller speaks a new turn while a slow tool is running.
6. **Falsy tool result becomes blank** - `7bfbceb00660`, PR #6551, 2026-09-02, first tag livekit-agents@1.8.0
   - Commit: fix(llm): keep falsy tool return values in make_function_call_output (#6551)
   - Caller hears: 'There are  openings on Tuesday', or a zero balance/zero slots read as nothing or as unknown.
   - Component: tool output conversion (llm/utils.py)
   - Replant: Use `str(result or '')` instead of `'' if result is None else str(result)` where the chain puts a tool result into speech/history. Needs a tool returning 0, False or [].
   - Trigger: Caller asks for a day with zero openings (or a $0 copay).
7. **Answer dropped during protected speech** - `558023115bd4`, PR #7922, 2026-11-01, first tag livekit-agents@1.8.11
   - Commit: fix(voice): keep the user turn in the chat context when the current speech cannot be interrupted (#7922)
   - Caller hears: Caller answers while the agent is reading a notice that can't be interrupted; the answer is gone and they are asked again.
   - Component: turn completion (agent_activity.py)
   - Replant: In the turn handler, `if session.current_speech and not session.current_speech.allow_interruptions: return` without storing the text. Set discard_audio_if_uninterruptible=False; under the default True the audio is dropped earlier by design.
   - Trigger: Caller talks over a say(..., allow_interruptions=False).
8. **Late final transcript never ends the turn** - `11c8ad8d74c2`, PR #7739, 2026-10-30, first tag livekit-agents@1.8.11
   - Commit: fix(voice): end a turn on a late STT final after a later END_OF_SPEECH (#7739)
   - Caller hears: Caller answers, then dead air: the agent never replies until they speak again.
   - Component: STT turn detection (audio_recognition.py)
   - Replant: turn_detection='stt'. Handler ignores a final whose END_OF_SPEECH already arrived (`if not awaiting_final: return`, flag cleared at the first EOS). Fake STT emits END_OF_SPEECH, a second END_OF_SPEECH, then the final.
   - Trigger: A two-part answer or slow STT, so the final lands after end of speech.
9. **Later words leak into or vanish from a committed turn** - `a77605ee7ad7`, PR #7811, 2026-11-10, first tag livekit-agents@1.8.12
   - Commit: fix: snapshot manually committed user turns (#7811)
   - Caller hears: 'Tuesday... no, Thursday': words said just after the commit are glued onto the previous turn or erased.
   - Component: manual turn commit (audio_recognition.py)
   - Replant: turn_detection='manual'. Keep one mutable transcript buffer: read it when the turn is delivered, not when commit is called, then clear it. Correct version copies it at commit.
   - Trigger: Push-to-talk or keypress commit, then more speech at once.
10. **Reply starts over the caller** - `63fc7fc7a637`, PR #5535, 2026-04-24, first tag livekit-agents@1.5.7
   - Commit: fix(voice): pause output when user starts speaking during thinking (#5535)
   - Caller hears: Caller adds something before the agent answers; the agent starts the outdated answer on top of them.
   - Component: interruption while 'thinking' (agent_activity.py)
   - Replant: On start of user speech, act only `if session.agent_state == 'speaking'`, ignoring 'thinking'. In an adapter: sink pause() is a no-op when no frame has played yet.
   - Trigger: Caller resumes within the gap between end of turn and first agent audio (slow tool or TTS makes it wide).
11. **False interruption resumes too early** - `e806dc5a09b8`, PR #6662, 2026-08-02, first tag livekit-agents@1.6.8
   - Commit: fix(voice): avoid dropping turns and resuming early while a speech is paused (#6662)
   - Caller hears: Agent stops for the caller, then resumes its old sentence while the turn is still being decided, talking over them or cutting out again.
   - Component: false-interruption timer (agent_activity.py)
   - Replant: Set false_interruption_timeout below endpointing max_delay (e.g. 0.3 s vs 3 s) AND replant the race in an adapter: a timer calling audio_output.resume() without checking for an open turn. HEAD defers the resume, so the config change alone may do nothing.
   - Trigger: Barge-in with a slow or late transcript and a pause mid-thought.
12. **Last sentence never reaches TTS** - `7e824e3637b0`, PR #7816, 2026-10-23, first tag livekit-agents@1.8.9
   - Commit: fix(tts): keep StreamPacer buffered tail after end_input (#7816)
   - Caller hears: The end of a message is missing: 'You're booked for Tuesday at 9.' and then no '...bring your insurance card.' History has it.
   - Component: TTS text pacing (tts/stream_pacer.py)
   - Replant: In the tts_node text adapter that buffers sentences, `return` when the input ends without yielding the leftover buffer. In the library this was an occasional race, only with text pacing on; make it deterministic or 1-in-N.
   - Trigger: None; any reply of two or more sentences.
13. **Text chunks cut inside a word** - `845fc28371e2`, PR #6439, 2026-07-17, first tag livekit-agents@1.6.6
   - Commit: fix: avoid mid-word splits in text_transforms.replace (#6439)
   - Caller hears: A replacement for one name makes other words sound broken ('ap... pointment').
   - Component: tts_text_transforms.replace (text_transforms.py)
   - Replant: Re-create the old transform: hold back a fixed tail of max(len(key))-1 characters and yield buffer[:-tail]. Then have the fake TTS treat each chunk as its own utterance. I ran the old code: 'Your appointment is with Dr. Nguyen on Tuesday.' gives ['Your ap','pointmen','t is with D','octor Win on',' Tuesday.'].
   - Trigger: None; any streamed reply with a pronunciation replacement configured.
14. **Markdown read aloud next to punctuation** - `9d370abb9624`, PR #5481, 2026-04-18, first tag livekit-agents@1.5.5
   - Commit: fix: strip markdown emphasis adjacent to punctuation (#5481)
   - Caller hears: Agent says 'asterisk asterisk Tuesday asterisk asterisk comma'.
   - Component: filter_markdown (transcription/filters.py)
   - Replant: Use the old regexes `(?<!\S)\*\*([^*]+?)\*\*(?!\S)` and the single-* twin in a custom transform. I ran the old code: '**Tuesday**,' and '*9:30*!' come through unchanged; '**Tuesday** at' is cleaned, so simple tests pass.
   - Trigger: None; a template with bold directly followed by a comma, period or '!'.
15. **Email read back without its symbols** - `c50490c7b5be`, PR #8605, 2026-11-18, first tag livekit-agents@1.8.13
   - Commit: fix(workflows): say email symbols as words when GetEmailTask spells the address (#8605)
   - Caller hears: Read-back 'j o . l e e @ ...' comes out as pauses, so the caller confirms a wrong address.
   - Component: GetEmailTask read-back (beta/workflows/email_address.py)
   - Replant: `' '.join(email)` instead of mapping . @ _ - + % to dot, at, underscore, dash, plus, percent.
   - Trigger: Caller gives an email with a dot, dash or underscore.
16. **Two-digit birth year stored literally** - `932e2b5525d3`, PR #6124, 2026-06-19, first tag livekit-agents@1.6.2
   - Commit: fix(workflows): normalize two-digit years in GetDOBTask (#6124)
   - Caller hears: Caller says 'March 5th, 90'; the read-back can sound right, but the record says year 0090.
   - Component: GetDOBTask (beta/workflows/dob.py)
   - Replant: Drop the `if 0 <= year < 100: year += ...` step before date(year, month, day). Read back with a two-digit year so speech hides it.
   - Trigger: Caller gives a two-digit year.
17. **TTS retry repeats what was already heard** - `c60d955aa928`, PR #5242, 2026-03-29, first tag livekit-agents@1.5.2
   - Commit: fix: prevent TTS retry after partial audio and replay input on retry (#5242)
   - Caller hears: 'You're booked for Tues-- You're booked for Tuesday at nine.'
   - Component: TTS retry (tts/tts.py)
   - Replant: In the TTS adapter, on error always retry with the full text, without the `pushed_duration == 0` check. The commit also fixed retries that lost input already consumed: the twin mutant retries with empty text (silence).
   - Trigger: None; TTS fault after some audio has played.
18. **Away prompt fires during a slow tool** - `5ddc8408be43`, PR #6937, 2026-08-21, first tag livekit-agents@1.7.1
   - Commit: fix(voice): agent and user state while a tool runs (#6937)
   - Caller hears: 'One moment...' then 'Are you still there?' while the caller is correctly waiting; it can lead to a hang-up.
   - Component: agent state / user_away_timeout (agent_activity.py)
   - Replant: Own idle timer that starts whenever agent speech ends, without `and not state.tool_running`. With the session's timer: run the tool outside the speech/tool machinery (plain asyncio task from the handler), so the state falls to 'listening'. Tool longer than user_away_timeout.
   - Trigger: Caller waits silently through a slow lookup after a filler line.
19. **Shutdown cuts the goodbye** - `aa1f18707b41`, PR #7839, 2026-10-20, first tag livekit-agents@1.8.9
   - Commit: fix(voice): don't cut an AgentTask's speech on shutdown() (#7839)
   - Caller hears: Line drops in the middle of (or before) 'Your confirmation number is...'.
   - Component: session shutdown inside an AgentTask (agent_session.py)
   - Replant: session.say(goodbye); session.shutdown(drain=False), or await session.aclose() without awaiting the speech. Original case: shutdown() inside an AgentTask, which cancelled queued speech even with drain=True.
   - Trigger: None; any call that ends normally. Worse with a long goodbye.
20. **Last words lost when the call closes** - `180d7a14ea32`, PR #6897, 2026-08-19, first tag livekit-agents@1.7.0
   - Commit: fix: wait for final user turn during close (#6897)
   - Caller hears: Caller says 'yes, cancel it' and hangs up: not in the transcript or acted on.
   - Component: close path (audio_recognition.py)
   - Replant: On participant disconnect/close, cancel the pending turn task instead of awaiting it (`turn_task.cancel()` before aclose()). Adapter form: fake STT drops finals after end_input.
   - Trigger: Caller hangs up right after the final sentence, before the endpointing delay ends.

## Spares

- **Own away timer ignores quiet speech** - `c57fc00c5cee`, PR #6478, 2026-07-18. STT hears the caller but VAD does not; 'are you there?' fires right after they answer. Mutant: reset the idle timer only on VAD speech, not on final transcripts.
- **say() with a missing audio file hangs** - `15d91d5d73ea`, PR #5358, 2026-04-07. One missing prerecorded prompt blocks everything queued after it. Mutant: say(audio=<iterator that never ends>).
- **Playback credited to the wrong segment** - `e687cc235934`, PR #6470, 2026-08-26. A reply cut off before its first sound is stored as spoken, because the previous segment's playback event was credited to it. Mutant: the started/finished handler has no segment id.
- **Reply skipped, preemptive one still alive** - `aabdd059beb9`, PR #9172, 2026-12-12. A turn dropped with StopResponse left its early reply running. Needs preemptive generation, so a poor fit for a chain with no LLM.

## Notes

- #13's fix had its own bug, fixed in `bff452473` (PR #7471): replacement output was scanned again on the next chunk.
- Text or history disagrees with the audio in 1, 2, 3, 12, 13, 14, 17. A transcript judge sees the intended words there.
- Need non-default settings: 7 (discard_audio_if_uninterruptible=False), 8 (turn_detection='stt'), 9 ('manual'), 12 (text pacing), 13 (a replacement table).
- All fixes are in this clone, so a mutant must re-create the fault in the agent or adapter; config alone may be masked (11 especially).
