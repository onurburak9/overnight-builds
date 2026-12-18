# REVIEW: turn_replay.py against SPEC.md

Reviewed SPEC.md and turn_replay.py only. No code was changed. Each finding below was checked by
running the input against the module, except where it says "not run". They are listed most severe first.

## 1. Crash: a huge integer in `t` or in a config value (breaks "never crash")
`_num` calls `math.isfinite(x)` on an int. That raises OverflowError when the int is too big
for a float.
- `replay(['{"t":1' + '0'*400 + ',"type":"end"}'])` gives **OverflowError**. It should give `bad_t`.
- `replay(['{"t":0,"type":"config","max_wait":1' + '0'*400 + '}'])` gives **OverflowError**. It should give `bad_config`.

## 2. A rejected tool line still changes state (the `stray_tool` path)
For a tool `start`, validation calls `advance(t)` before the line is known to be good. If the line
is then rejected as `stray_tool`, timers have already fired up to its `t`, but `last_t` has not
moved. A later line with an earlier timestamp is still accepted, and it runs against state that
has already moved forward.
Input:
`agent_audio playing@0`, `vad speaking@1`, `tool start x@5` (stray), `vad stopped@1.1`, `end@6`.
The result is the interrupt `{"at":1.3,"turn":None}` plus error `(3,"stray_tool")`. With line 3
ignored, the overlap lasts only 0.1 s, so no interrupt should fire.

## 3. Real speech during a short barge-in is missed when the final transcript comes after VAD stops
The spec says an interrupt counts if the user "says something real". The code only counts a
*final* transcript that arrives *while* the overlap is open. When the overlap ends, a non-filler
partial heard during it is thrown away, along with its turn. In practice STT finals usually
arrive after VAD reports the user stopped.
Input:
`stt "Hi." final@0`, `agent_audio playing@1`, `vad speaking@2`, `stt "stop" partial@2.1`,
`vad stopped@2.2`, `stt "Stop." final@2.4`.
The result is `interrupts: []`. Turn 2 "Stop." is kept, but no interrupt is recorded.

## 4. No interrupt when the user is already talking as the agent starts playing
An overlap only starts when VAD goes from not speaking to speaking while audio plays.
`agent_audio playing=true` never starts one.
Input:
`stt "Hi." final@0`, `agent_audio playing@0.1`, `vad speaking@1`, `agent_audio stopped@1`,
`agent_audio playing@2`, `vad stopped@5`.
The user talks over the agent for 3 s and gets `interrupts: []`.

## 5. An interrupt can carry `"turn": None`
The spec defines an interrupt as `{"at": t, "turn": n}`. When the agent plays audio before any
turn has replied, such as a greeting, the code still records the interrupt with `turn: None`.
Input:
`agent_audio playing@0`, `vad speaking@1`, `end@2` gives `[{"at":1.3,"turn":None}]`.
The spec does not say whether to drop it or keep it.

## 6. A final transcript followed by a newer partial waits `max_wait`, not `min_silence`
The spec says "if we only have a partial transcript, wait up to max_wait". The code also uses
`max_wait` when finals exist and a newer partial is present.
Input:
`vad speaking@0`, `stt "Hello." final@0.5`, `stt "and" partial@0.6`, `vad stopped@1`.
The code gives `reply_at 4.0`. A literal reading ("last final looks finished") gives 1.5.
This is a defensible choice, but it is a choice the spec does not make.

## 7. Invalid tool fields are reported as `bad_field`, never `bad_tool`
The spec lists both codes without defining them. In the code, a tool event with no `phase` or
an empty `name` gives `bad_field`. `bad_tool` is used only for a second `start` of a name that
is already open.
Input: `{"t":1,"type":"tool","name":"x"}` gives `(1,"bad_field")`. The spec may intend `bad_tool` here.

## 8. Mid-turn config changes do not reschedule a pending reply
Input:
`stt "Hi." final@1` (deadline 1.5), then `config min_silence=2, slow_silence=3 @1.1`, then `end@5`.
The code gives `reply_at 1.5`, which uses the old setting. The spec does not say which setting applies.

## 9. Punctuation check stops at a trailing quote or bracket
`'He said "go."'` ends in `"`, so it counts as unfinished and waits `slow_silence`: the code
gives `reply_at 2.2` instead of 1.5. `"so..."` counts as finished (not run).

## 10. The filler list is broad, so some real replies count as filler
The list includes `right`, `sure`, `yes`, `got`, `it`, `i`, `see` and `great`. A final
"I got it" or "Sure" said during the agent's audio is dropped as filler.
Input: barge-in with final `"I got it"` gives `interrupts: []`, and the text is not kept as a turn.

## 11. Report layout breaks on wide or multi-line values
- A `tool_time` of 10 or more overflows the 5-wide column: `12.500` shifts the `int`/`text`
  columns one place to the right.
- A `text` containing a newline splits the row across two lines (`"b\nc"`).
- A turn number of 100 or more overflows `%2s` (not run).

## 12. Percentiles use nearest-rank
With latencies [1.0, 2.0], p50 is 1.000 (nearest-rank). Interpolating gives 1.5. The spec does
not name a method, and the spec's own example (one value) cannot tell the two apart.

## 13. Smaller points the spec leaves open (the code's choice is noted)
- A reply deadline equal to the time of a `vad speaking=true` still fires. Input: `"Hi." final@1`,
  `vad speaking@1.5` gives `reply_at 1.5`.
- A line that is both bad and after `end` or out of order reports the field error:
  `bad_field`/`bad_config` comes before `after_end`/`out_of_order`.
- Line numbers count blank and `#` lines. A non-string list item is reported as `bad_json`.
- A turn whose deadline falls after `end` keeps `reply_at None`.
- `report` always prints `errors:`, even when there are none.
- `max_wait < min_silence` is accepted in config. Only `min_silence <= slow_silence` is checked.
