# REVIEW: turn_replay.py against SPEC.md

Reviewed SPEC.md and turn_replay.py only. No code changed. Each item gives a concrete input
(JSON Lines, one event per line) and what the code returns, checked by running `replay`.
Most severe first.

## 1. "Never crash" is broken by huge integers (High)

`_num` calls `math.isfinite(v)` on ints; Python raises `OverflowError` for ints above ~1e308.
`json.loads` happily parses such ints.

- `{"t": 1000...000 (401 digits), "type": "end"}` -> `OverflowError: int too large to convert to float`
- `{"t": 0, "type": "config", "max_wait": 1000...000}` -> same crash.

Expected: `bad_t` / `bad_config` (or treat as a number), never an exception.

Related, lower: the keyword arguments of `replay` are not validated. `replay(lines, max_wait="x")`
crashes with TypeError as soon as a turn needs a deadline.

## 2. A config event can set reply_at in the past (High)

The new settings are applied, then `fire(t)` recomputes the pending deadline, which can now be
earlier than the config event itself.

```
{"t":0,"type":"vad","speaking":true}
{"t":1,"type":"vad","speaking":false}
{"t":2,"type":"config","max_wait":0.5}
{"t":3,"type":"end"}
```
-> turn 1 `reply_at: 1.5`, although at t=2 the agent had not replied yet. A replay cannot
decide something before the information arrived; reply_at should be 2.0 (or the old
deadline 4.0, if config only applies to later turns). The same retroactive effect applies to
`interrupt_min` in `check_overlap`. The spec says only that config "may override the four
settings"; when it takes effect is unspecified, but a reply time earlier than the event that
caused it is not a plausible reading.

## 3. Agent audio is credited to the wrong turn (High for latency numbers)

`first_audio` goes to `last_replied`, the most recent turn whose reply already fired. Audio
that starts after the user's new turn ended, but before its computed reply_at, is credited to
the previous turn, inflating its latency.

```
{"t":0,"type":"vad","speaking":true}
{"t":1,"type":"vad","speaking":false}
{"t":1.1,"type":"stt","text":"Hi.","final":true}
{"t":3,"type":"vad","speaking":true}
{"t":4,"type":"vad","speaking":false}
{"t":4.1,"type":"stt","text":"Bye.","final":true}
{"t":4.3,"type":"agent_audio","playing":true}
{"t":9,"type":"end"}
```
-> turn 1 `first_audio 4.3, latency 3.3`; turn 2 `first_audio null`. The audio plainly
answers turn 2 (latency 0.3). The spec defines latency as "how long the user waited before
hearing the agent", which points to turn 2.

Also: if `agent_audio playing:true` was already on (never turned off) when a reply fires,
that turn never gets a first_audio.

## 4. Interrupt invented after the log stops (Medium)

With no `end` event, `check_overlap(None)` at close-out records an interrupt at
`start + interrupt_min` even though no event shows the overlap lasted that long.

```
{"t":0,"type":"vad","speaking":true}
{"t":1,"type":"vad","speaking":false}
{"t":1.5,"type":"stt","text":"Hi.","final":true}
{"t":2,"type":"agent_audio","playing":true}
{"t":2.1,"type":"vad","speaking":true}
```
-> `interrupts: [{"at": 2.4, "turn": 1}]`, turn 1 `interrupted: true`; the last event is at
2.1. The spec says "talks over the agent for long enough"; nothing shows 0.3 s elapsed.
(Pending replies are also resolved at their deadline with no end, which is a documented
choice but has the same "beyond the log" issue.)

## 5. User talking over an agent that started second is never an interrupt (Medium)

An overlap only begins when `vad speaking:true` arrives while the agent already plays. If
the agent starts while the user is speaking, no overlap is tracked, even with a real final
transcript.

```
{"t":0,"type":"vad","speaking":true}
{"t":0.2,"type":"agent_audio","playing":true}
{"t":1.5,"type":"stt","text":"tell me about the weather","final":true}
{"t":2,"type":"end"}
```
-> `interrupts: []`. The spec's "talks over the agent for long enough, or says something
real" arguably covers this.

## 6. Interrupt with `turn: null` (Medium)

If the agent plays before any reply fired, the interrupt is recorded with `turn: None`, and
no turn is marked interrupted.

```
{"t":0,"type":"agent_audio","playing":true}
{"t":0.1,"type":"vad","speaking":true}
{"t":1,"type":"stt","text":"wait stop","final":true}
{"t":2,"type":"end"}
```
-> `interrupts: [{"at": 0.4, "turn": null}]`. The spec's interrupt shape is
`{"at": t, "turn": n}`; a null n is not described.

## 7. An empty final falls back to an older final's punctuation (Medium)

`deadline` looks at `finals[-1]`, but empty finals are not appended, so a later empty final
(after a newer partial) reuses an older one.

```
{"t":0,"type":"vad","speaking":true}
{"t":0.5,"type":"stt","text":"Hello.","final":true}
{"t":0.6,"type":"stt","text":"and","final":false}
{"t":0.7,"type":"stt","text":"","final":true}
{"t":1,"type":"vad","speaking":false}
{"t":9,"type":"end"}
```
-> reply_at 1.5 (min_silence, "looks finished") although the user's latest words were "and".

## 8. Silence is capped at max_wait (Low-Medium, undocumented in spec)

`silence = min(silence, max_wait)`. With `slow_silence=1.2, max_wait=1.0`, a final without
punctuation replies after 1.0, not 1.2. The spec only says partial transcripts "wait up to
max_wait". Also, a final arriving after max_wait pushes reply_at to that final's time
(e.g. partial at 1.2, final "what time is it?" at 4.5, user_end 1 -> reply_at 4.0 because
the partial deadline fired at 4.0 first, and the late final is still appended to the
already-replied turn's text). Text then shows words the agent had not heard when it replied.

## 9. Invalid tool phase reported as bad_field, not bad_tool (Low, ambiguous)

`{"t":0.1,"type":"tool","name":"x","phase":"mid"}` -> `bad_field`. The spec lists a
`bad_tool` code; a reader may expect a malformed tool event (bad phase / missing name) to be
`bad_tool`. The code uses `bad_tool` only for double start and never-ended start.

## 10. Bad lines after `end` are not `after_end` (Low, ambiguous)

Validation runs before the after_end check:

```
{"t":0,"type":"end"}
{oops
{"t":-1,"type":"vad","speaking":true}
```
-> errors `[(2, "bad_json"), (3, "bad_t")]`. Equally valid reading: everything after end is
`after_end`. Likewise an earlier-timestamp line after end is `after_end`, not `out_of_order`.

## 11. Silent drops with no error code (Low)

- `stt` before any `vad` (no turn yet) is ignored with no error:
  `{"t":0,"type":"stt","text":"hello","final":true}` -> no turn, no error.
- `vad speaking:false` while not speaking, repeated `speaking:true`, repeated
  `agent_audio playing:true` are ignored silently.
- Tool start before any turn is `stray_tool` (spec does not say; fine but a choice).

## 12. Backchannel speech still opens a turn and gets a reply (Low, matches example)

"yeah"/"ok" during agent playback creates a new turn with its own reply_at. The spec example
(turn 2 "ok", reply_at 6.000) suggests this is intended, so noted only.

## 13. Tool attribution and timing (Low)

Tool time is credited wholly to the turn current at `start`, even when the tool ends in a
later turn; `tools` may list a name twice if it ran twice. Names are not normalised
(`" x"` vs `"x"` are different tools). Spec only says "track tool time per turn".

## 14. report() details (Low)

- Percentiles use nearest-rank: latencies `[0.5, 1.5]` -> p50 0.500, p90 1.500
  (interpolation would give 1.000 / 1.400). Spec example has one value, so it cannot decide.
- Text containing a newline breaks the table (turn text `"a\nb"` prints `b` on its own line).
- `n` >= 100 widens the `#` column and shifts the row.
- Example layout itself is reproduced exactly (checked column widths for both example rows).

## 15. Minor parsing choices

- "Looks finished" ignores trailing quotes/brackets (`Really?"` -> slow_silence) and treats
  `...` as finished.
- Non-object JSON (`[1,2]`, `3`) is `bad_json`; could be argued as `bad_type`.
- Non-string list elements in `lines` are reported as `bad_json` (reasonable).
