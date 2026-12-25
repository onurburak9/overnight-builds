# Four LiveKit Agents 1.9.7 behaviours worth checking
Seen on a real AgentSession with simulated speech, in virtual time and again on the ordinary clock. Not tried on LiveKit Cloud or with an LLM.

1. **A caller who speaks during a slow tool can wait up to 5 s longer, and then not hear the result.** Measured with a 12 s booking and "Hello, are
   you there?" about 3 s in: 5.7 s from the caller's last word to the reply. The tool finished about a second later, but the booking code was only
   spoken some 14 s after that, once the agent had asked "Are you still there?" and the caller had answered.
   - Why the wait: the caller's turn interrupts the speech that owns the tool, which isn't done until the tool is. `speech_handle.py` has
     INTERRUPTION_TIMEOUT = 5.0; when it runs out the log says "speech not done in time after interruption". The tools docs we read don't mention it.
   - Why no result: documented. "Recording the result doesn't prompt a reply, so the agent doesn't speak." (docs, tool definition page)
   - `ctx.with_filler()` works while the caller stays quiet, and stops once they speak: same wait, same missing result.
   - What fixed both: once the tool has run about 2 s, `await ctx.update(WAIT, template="{message}")`, then `session.say(WAIT)` every few seconds.
     This is LiveKit's async tools pattern (https://docs.livekit.io/agents/logic/tools/async.md).
   - Side effect: history then holds the tool call twice (`<call_id>` and `<call_id>_final`). Tests that count calls must allow for it; on the two
     clean slow-booking transcripts 1 of 3 graders called it a double booking and the other 2 said maybe.
   - Try: `python realtime.py slow_hello silent_slow_tool -v`, `... slow_hello filler_instead_of_update -v`, then `python realtime.py slow_hello -v`.
2. **`chat_ctx.items[-1]` in llm_node isn't always the caller.** When a tool's reply is talked over, a system message ("Your last reply may not
   have told the user these results...", generation.py) is added after the caller's new message. Try: `python realtime.py barge_in reads_last_item -v`.

Dropped after checking: history missing 13 words after a barge-in showed up only in virtual time; on the ordinary clock it was within 3 words.

3. **A caller who speaks while the agent announces a handoff cancels it.** "Sure, I'm putting you through to billing now..." + tool returns the next Agent; caller
   says "Okay, thanks." before the sentence ends: 6 of 6 calls stayed with the first agent, in real time (`python handoff_with_audio.py real`). The tool output is
   replaced by an error, "the agent handoff was interrupted and did not happen" (generation.py, `_interrupted_tool_output`; the interrupted branch in
   agent_activity.py never calls update_agent). Documented on the tools definition page ("An interrupted agent handoff never takes effect"), not on the
   agents-handoffs page. Fixed by `ctx.disallow_interruptions()` as the tool's first line, or `session.update_agent()` in the tool: 6 of 6 moved each. Speaking after the
   announcement, while the tool still runs, is harmless. Not tested: a language model may retry, since it sees the error.
   Shapes (`handoff_variants.py`, simulated time, caller speaks 1.6 to 4.5 s after asking): announcement in the same reply as the tool call 0 of 8 moved; no announcement 8 of 8; `session.say()` inside the
   tool, awaited or not, 16 of 16. With Piper voices and LiveKit's Silero (`handoff_real_voice.py`, needs the speech models): "Mm-hmm", "Okay", "Thanks", "Okay, thanks",
   "Great, thank you so much" x 8 voices, 40 of 40 cancelled, 0 of 40 with disallow_interruptions(). Same in three reruns; a reviewer's rerun got 5 of 8 for "Mm-hmm" (no transcript there: the agent only paused, then resumed).
   Interruption mode was "vad", the default for self-hosted production; hosted, `dev` and `console` default to "adaptive" (agent_activity.py, near line 6486). The hosted model can't run here, but
   `handoff_adaptive.py [real]` puts a detector with a fixed answer in its slot: speech that starts in the first second of agent speech goes to plain voice detection whatever the detector says
   (backchannel_boundary, default (1, 1)), so 0 of 2 moved; later, 0 of 5 when it says interruption and 5 of 5 when it says listening noise. backchannel_boundary=(0, 1) closes the first second. Same in real and simulated time.
   If the model speaks before a tool that itself announces with session.say(): 4 of 8 lost (`handoff_variants.py`, "words, then say").
   Retry: 4 fresh Claude sub-agents x 2 histories (retry/): 8 of 8 said it didn't go through and called the tool again. Not tried on small voice models.
   **AgentTask and WarmTransferTask** (`transfer_task.py`, real voices, simulated time): `_inline_task_slot` (agent_activity.py near 1565) refuses a task whose speech was already interrupted: "the speech that awaited the inline
   task is interrupted". Straight to the task: 20 of 20 fine. After a 3 s look-up: 10 of 20. After `ctx.wait_for_playout()`: 4 of 20. LiveKit's warm-transfer example unchanged: 20 of 20; when the model says a sentence first: 8 of 20.
   With disallow_interruptions(): 100 of 100, also with discard_audio_if_uninterruptible off. Cost: by default the caller's words in that time are thrown away (push_audio, near 1832).
   A trap for tests: scripted ears that skip the session's audio input ignore that discard, and first made LiveKit's example look broken. Only real audio showed it isn't.
   `handoff_lint.py` finds these shapes: 38 tools that return an agent in python-agents-examples and livekit/agents/examples, none protected, 18 of them announce from inside the tool.
   Best fix for a plain handoff: `session.update_agent()` in the tool (survives; the caller can cut in; also the form that works on the 2.0 beta).
   A real correction ("Wait, not billing, the pharmacy.", `handoff_correction.py`, tools of 0.2, 3 and 6 s): lost with update_agent() (4 of 6) and with disallow_interruptions() (5 of 6), kept by the first agent as documented (6 of 6). Cause: update_agent() blocks new turns
   ("skipping user input, speech scheduling is paused"). A first version of this test injected the words with generate_reply(user_input=...), which skips that path, and said the new agent hears them: wrong.
   LiveKit's source has a TODO on it (agent_activity.py near 3320: "should we forward this new turn to the next agent/activity?"). `handoff_listen.py` works round it: `switch()` waits for the announcement and the transcript, lets thanks
   through and leaves anything else to the first agent. Measured in `handoff_listen_test.py` (blind remarks, synthetic voices, listen/): on the last, clean set 120 of 120 remarks that needed an answer reached an agent and 109 of 200 happy callers went straight through. A caller who starts as the announcement ends is lost in the documented form too (0 of 60 reached an agent). disallow_interruptions() with a tool that outlasts
   the announcement passes on only the tail of the remark ("Instead."). A text message typed during the announcement has no transcript event and reaches history only after the tool, so `switch()` treats an interruption without voice as "don't switch"; that also means `handoff_check.py`, which interrupts without voice, can't test it.
   What a model does with `switch()`'s refusal (listen/next_turn, two fresh Claude sub-agents, 24 histories each): happy callers transferred again 23 of 24, the other asked first; all 24 that needed an answer got one.
   Returning None from the tool stops the first agent from speaking once more after the switch (generation.py, reply_required).
   GetEmailTask, GetNameTask, TaskGroup (`task_check.py`, real time): 9 of 9 refused after a 3 s look-up, 9 of 9 fine straight away or with the line; the model sees "An internal error occurred".
   `handoff_check.py` runs any agent class with a remark over the tool. On livekit-examples medical_office_triage, unchanged: 3 of 3 pass when only the tool speaks, 0 of 3 when the model speaks first (`check_livekit_triage.json`).
   Not fixable in a tool: a caller who speaks before the model has streamed its tool call. The tool never runs.
4. **State saved when the reply to a tool is written is lost if the caller speaks first.** No error. Save it inside the tool. `python speaks_during_tool.py` shows
   it with only livekit-agents installed; `late.py` and `late_real.py` measure it on the booking agent (21 of 36 lost in version 7; 7 of 7 repeats in real time).
   `function_tools_executed` still fires on an interrupted turn, by the source.
   Since when: with speaks_during_tool.py the save survives on 1.6.0-1.6.4 and is lost on 1.6.5, 1.7.0, 1.8.0, 1.9.7. The cancelled handoff (3) is the same on 1.6.0, 1.8.0 and 1.9.7.
5. **2.0 beta (2.0.0b3, Dec 19; Rust core).** `python v2_beta.py` in its own venv, real time. AgentSession is now VoiceSession; Agent isn't subclassed: `@agent.tool`, `@agent.on_enter`, `@session.llm_node`.
   Lost state is still there (0 of 4 kept when the caller spoke while the tool ran; 5 of 5 when saved in the tool). Returning `billing`, `(billing, "text")` or `(billing, ToolResult("text"))` from a tool was
   refused ("the tool returned an invalid output") though ToolResult's docstring describes the last form; `session.update_agent(billing)` in the tool worked 12 of 12. No public 2.0 docs found.

**Handing over after `ctx.update()`.** `await ctx.update(...)` and then `return NextAgent()` never hands over, even when nobody speaks (1.9.7, 8 of 8 calls): the tool runs in the background by then and
LiveKit drops the agent it returns. `session.update_agent()` in the tool worked 4 of 4. Test: `test_an_agent_returned_after_ctx_update_is_dropped_even_in_silence` in tests/test_handoff_check.py.
