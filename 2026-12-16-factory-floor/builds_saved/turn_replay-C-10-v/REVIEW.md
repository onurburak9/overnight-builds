# REVIEW: turn_replay.py against SPEC.md

Reviewed clause by clause. Every example below was run against the current code (`python3 -I`).
Shorthand: `V(t,b)` = `{"t":t,"type":"vad","speaking":b}`, `S(t,txt,f)` = stt, `A(t,b)` = agent_audio,
`BASE` = `V(0,true) V(1,false) S(1,"Hi.",true)` (turn 1 replies at 1.5).
Most severe first.

## 1. Talking over the agent is missed if the user was already speaking when the audio started (High)
Spec: "If the user talks over the agent for long enough ... count an interrupt."
The overlap timer only starts on a VAD *start* that comes while audio is playing. `on_audio(playing=true)` clears `barge_start`, so speech already in progress is never timed.
Input: `BASE, V(2,true), A(2.1,true), V(3,false), end@3.5` gives 0.9 s of overlap and `interrupts == []`.

## 2. "Something real" during playback is ignored unless a VAD start came during that playback (High)
`on_stt` requires `barge_at is not None`. A transcript with no VAD start, or one whose VAD start came before the audio, never counts.
Input: `BASE, A(2,true), S(2.2,"stop talking",true), end@3.5` gives `interrupts == []`.

## 3. A late transcript for an already replied turn creates a phantom turn (High)
Once a turn is replied, `pending` is None. Any later stt builds a new `_Pending` whose `user_end` is the stt time, even with no new VAD.
Input: `BASE, S(1.6,"Hi there.",true), end@5` gives two turns: `(1,"Hi.",1.5)` and `(2,"Hi there.",2.1)`. The user spoke once.

## 4. reply_at can be earlier than the event that made the decision possible (Medium-High)
Deadlines are recomputed lazily and fired at the time computed, even when that time is already in the past.
- Late partial: `V(0,true) V(1,false) S(5,"hel",false) end@6` gives `reply_at 4.0`, before the partial at 5.0 that existed. The agent "decided" on a transcript it did not yet have.
- Config change: `V(0,true) V(1,false) S(1,"hi",true) config@2 {slow_silence:0.5} end@3` gives `reply_at 1.5`, before the config event at 2.0. The new setting is applied retroactively.
By contrast a late *final* is clamped to its arrival (`S(5,"Hi.",true)` gives `reply_at 5`), so the two transcript kinds behave inconsistently. The inline comment "never past user_end + max_wait" is also wrong: `max(cap, last_t)` lets it go past.

## 5. Speech with no transcript never becomes a turn (Medium)
`deadline()` returns None until there is some stt, so `V(0,true) V(1,false) end@9` gives `turns == []`. The spec says only "wait up to max_wait" for partials. It is silent on having no transcript at all, but the user spoke and waited 8 s with nothing recorded.

## 6. A turn pending at `end` is dropped, yet the same log without `end` keeps it (Medium)
`BASE` followed by `end@1.2` gives `turns == []`. The same `BASE` with no `end` line gives one turn with `reply_at 1.5` (`finish()` fires all timers past the last event). The same conversation gets a different turn count depending only on whether it was closed cleanly.

## 7. Wrong error code for huge integers (Medium)
`math.isfinite` raises `OverflowError` on ints above the float range. The catch-all in `replay` then records `bad_field`.
- `{"t":999...9 (400 digits),"type":"end"}` gives `bad_field` (expected `bad_t`).
- `{"t":0,"type":"config","min_silence":999...9}` gives `bad_field` (expected `bad_config`).
More generally, the catch-all maps *any* unexpected exception to `bad_field`, and may leave state half-updated.

## 8. Backchannel list is broad and ASCII-only (Medium)
`_WORD` matches only `[a-z0-9']`, and the list includes "i", "it", "got", "see", "right", "sure", "yes".
- `"I see it, right"` over the agent is treated as not real speech (no interrupt).
- Non-Latin text: `"停"` ("stop") over the agent yields no words, so it is not real speech (`interrupts == []`).
The spec gives only "yeah" / "ok" as examples, so the list is a judgement call.

## 9. Interrupts with `turn: None` (Low-Medium)
Audio that plays before any turn exists (for example a greeting) still produces interrupts: `A(0,true) V(0.1,true) S(0.2,"wait stop",false) end@1` gives `{"at":0.1,"turn":None}`. The spec says `{"at": t, "turn": n}`. These interrupts are also counted in the report header.

## 10. Error-code choices where the spec is silent (Low)
- Tool with an invalid phase (`"phase":"pause"`) gives `bad_field`, not `bad_tool`. `bad_tool` is used only for a duplicate start of an already-open tool name. Concurrent same-name tools are treated as an error.
- A config with one valid and one unknown key (`{"min_silence":0.1,"note":"x"}`) is rejected whole as `bad_config`, so the valid key is not applied.
- Precedence: `bad_t` is checked before `bad_type`, and `after_end` before `out_of_order` and `bad_field`. A malformed line after `end` reports `after_end`, while bad JSON after `end` reports `bad_json`.
- A redundant `vad speaking:false` and an audio stop with no start are silently ignored rather than reported.
- `tool start` before any turn is `stray_tool`. A tool started while the user's next turn is pending (not yet replied) is charged to the previous turn.

## 11. Assumptions in the tool-time and latency fields (Low)
- Tools still open without `end` are closed at the last valid event time. That time might be a non-tool event much later or earlier than intended.
- Audio that starts while a new user turn is pending (before its `reply_at`) is attributed to the previous turn. If the previous turn never had audio, it gets a large latency.
- `reply_at`, `user_end` and `first_audio` keep the input's int/float type (`reply_at: 5`, `user_end: 1`). Only computed values are floats.

## 12. Report details (Low)
- The spec example layout is reproduced exactly (verified by string comparison).
- p50 is nearest-rank (lower value), so for latencies `[1.0, 2.0]` it prints `p50: 1.000`, not a 1.5 median. The spec does not define the percentile method.
- With no errors, the `errors:` line is omitted. The spec example always has errors, so this is unspecified.
- `n` values of 100 or more, or `reply_at` values of 10000 or more, widen their columns and break alignment.
- Turn text has internal whitespace and newlines collapsed to single spaces.

## 13. API edge (Low)
`replay()` raises `ValueError` for invalid keyword settings (for example `min_silence=-1`). "Never crash" arguably refers to the log, not the arguments. Defaults match the spec.
