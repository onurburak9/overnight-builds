# REVIEW: turn_replay.py against SPEC.md

Reviewed only SPEC.md and turn_replay.py. No code changed. Each item below was checked by running
`replay`/`report` on the input shown (with `python3 -I`). Items are ordered most severe first. The
brief is a product brief, not a full spec, so many items are "might differ": the code picks one
reading where the brief allows several.

## 1. A real word said over the agent is missed when its transcript arrives after the speech ends (high)
Spec: "If the user talks over the agent ... or says something real (not just "yeah" / "ok"), count an interrupt."
Code: the overlap state is cleared on `vad speaking:false` (`_on_vad`). A transcript only counts if it
arrives while that overlap is still open. STT finals usually arrive after VAD ends, so short real
interruptions are lost.
```
vad on 0, vad off 1, stt "Hi." final 1, agent_audio playing 1.6,
vad on 2.0, vad off 2.1, stt "stop please" final 2.3, end 5
```
-> `interrupts: []`. The 0.1 s overlap is below `interrupt_min`, and "stop please" came 0.2 s after VAD
stopped while the agent was still playing.

## 2. No interrupt when the agent starts playing while the user is already speaking (high)
Code: an overlap is created only on the vad-on edge (`if self.playing:` in `_on_vad`). If
`agent_audio playing:true` arrives while `speaking` is already true, no overlap is ever tracked,
however long both continue.
```
vad on 0, stt "Hi." final 1, vad off 1, vad on 1.4, agent_audio playing 1.6, vad off 3.0, end 5
```
-> 1.4 s of talking over the agent, `interrupts: []`.

## 3. A huge integer `t` is reported as `bad_json`, not `bad_t` (medium)
`_num` calls `math.isfinite` on a huge int, which raises `OverflowError`. The catch-all in `replay`
then records the line as `bad_json`.
`{"t": 1000...(400 zeros), "type": "end"}` -> `[(1, 'bad_json')]`. Expected: `bad_t`.

## 4. Invalid keyword settings are not validated, and the error lands on an unrelated line (medium)
`replay(..., max_wait="x")` is accepted. The first deadline computation raises `TypeError`, which is
caught and recorded as `(2, 'bad_json')` against a valid `vad` line.
`[vad on 0, vad off 1]` with `max_wait="x"` -> `errors: [(2, 'bad_json')]`.
Negative values are also accepted silently.

## 5. A config event is rejected for an ordering rule the spec doesn't state (medium)
Spec: `config` "may override the four settings". Code also requires
`min_silence <= slow_silence <= max_wait` on the merged settings and rejects the whole event otherwise.
- `{"t":0,"type":"config","max_wait":1.0}` with defaults (slow_silence 1.2) -> `bad_config`.
- With `replay(lines, max_wait=1.0)`, every later config is rejected, even
  `{"t":0,"type":"config","interrupt_min":0.2}`, because the starting settings already break the rule.

## 6. A pending reply never fires at `end`, or when the log stops (medium)
Spec: "reply after a short silence". Code: a deadline later than the last event leaves `reply_at` as
None, even when an `end` event closes the log.
`vad on 0, vad off 1, stt "Hi." final 1, end 1.2` -> `reply_at: None`. The deadline is 1.5, and
nothing says the session ended before it.
Similarly, an overlap still running past `interrupt_min` at the end of the log is never counted.

## 7. A final transcript that arrives after the reply is dropped from the turn text (medium)
Transcripts with no open turn are ignored. When the reply fired on `max_wait` with only a partial,
the late final is lost.
`vad on 0, stt "what ti" partial 0.5, vad off 1, stt "What time is it?" final 4.5, end 5`
-> `text: "what ti"`, `reply_at: 4.0`.

## 8. A config change doesn't affect a deadline that is already pending (low/medium)
Spec: "config (may override the four settings)". Timing isn't stated. Code applies the change only
to deadlines computed later.
`vad on 0, vad off 1` (deadline 4.0 from max_wait 3) `, config max_wait 5 / slow 4 / min 0.5 at 1.1, end 4.5`
-> `reply_at: 4.0`, not 6.0.
Likewise `interrupt_min` is captured when the overlap starts.

## 9. Tool time is lost in two cases (low/medium)
Spec: "Track tool time per turn".
- A tool still running at `end` adds no time, even though the end time is known.
  `vad on 0, tool x start 0.5, end 2` -> `tools: ['x'], tool_time: 0.0` (1.5 could be argued).
- A tool started before any turn is attributed to nothing and disappears from the output.
  `tool x start 0, tool x end 1` -> no trace in the result.

## 10. Error codes for tool lines are a judgement call (low)
- A missing `phase`, or a missing/empty `name`, gives `bad_field`, not `bad_tool`.
  `{"t":0,"type":"tool","name":"x"}` -> `bad_field`.
- A phase other than start/end gives `bad_tool`.
- A start of an already-running name also gives `bad_tool`.

The brief lists `bad_tool` without defining it, so the split between `bad_field` and `bad_tool` may
not match intent.

## 11. The error code chosen when several apply is an arbitrary precedence (low)
Precedence is `bad_config` before `after_end`/`out_of_order`, and `bad_tool` (bad phase) before
`after_end`/`out_of_order`.
A malformed config after `end` -> `bad_config`, not `after_end`. A reader might expect `after_end`
to win for anything after the end.

## 12. Interrupt `turn` can be None (low)
Spec: interrupt is `{"at": t, "turn": n}`. If agent audio plays before any reply (a greeting) and
the user talks over it, `turn` is None.
`agent_audio playing 0, vad on 1, vad off 1.3, end 3` -> `[{'at': 1.3, 'turn': None}]`.
This also shows that an overlap of exactly `interrupt_min` counts (`>=`); "long enough" doesn't say
whether `>` or `>=` is meant.

## 13. `first_audio` is missed while audio is already playing (low)
`first_audio` is set only on the `playing:false -> true` edge. If agent audio is already playing
when a turn's reply fires (continuous or overlapping playback), that turn gets
`first_audio`/`latency` None.
Conversely, audio that starts after turn 2 has opened, but before turn 2 replies, is credited to
turn 1:
`vad on 0, stt "Hi." final 1, vad off 1, vad on 1.6, agent_audio playing 2, vad off 2.1, end 5`
-> turn 1 `first_audio 2, latency 1`. This is defensible, but it is a choice.

## 14. Percentile method is unspecified (low)
`report` uses nearest-rank. Latencies [1.0, 2.0] -> `p50: 1.000` (an interpolated median would give
1.500) and `p90: 2.000`.

## 15. Small output inconsistencies (low)
- `end` is not rounded, unlike the other times: `end` at `0.1+0.2` -> `0.30000000000000004`.
- Turn text ignores empty finals but doesn't fall back to the partial:
  partial "hello" then final "" -> `text: ''`.
- A UTF-8 BOM at the start of a line gives `bad_json`.
- `report` columns overflow past width (reply_at 12345.679 shifts the row; turn n >= 100 too).
- With no latencies, `report` prints `latency p50: -  p90: -  max: -`.
- With no errors, `report` omits the `errors:` header.
- Neither of the last two layouts is specified.

## 16. Last final versus a later partial (low)
Spec says "last final transcript", and the code follows it literally.
`stt "Hello." final, stt "and then" partial, vad off` -> `min_silence`, although the user is
evidently mid-sentence.

## Verified as matching
- The `report` output for the spec's example result is byte-identical to the brief's layout.
- Blank and `#` lines are skipped; line numbers are 1-based.
- `out_of_order` and `after_end` are detected; bad lines don't move the last-seen time.
- Deadlines use min, slow or max silence as the brief describes.
- `latency = first_audio - user_end`.
- The result dict keys match the brief.
