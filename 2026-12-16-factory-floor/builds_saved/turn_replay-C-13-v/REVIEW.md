# REVIEW: turn_replay.py against SPEC.md

Fresh read of SPEC.md and turn_replay.py only. Each item names the spec clause, what the code does, and an input that shows it. Results marked "(ran)" were checked by calling `replay`/`report` from a throwaway stdin script. No code was changed. Items are ordered from most severe to least.

`J(...)` below stands for `json.dumps({...})`. All settings are defaults unless stated.

---

## 1. "talks over the agent for long enough": the code measures speech length, not overlap with agent audio
`check_duration` compares `now - seg_start` with `interrupt_min`. That is how long the user has been speaking since a segment that *began* during agent audio. It does not measure how long the user and the agent were both audible. If the agent stops almost straight away, this still counts.

Input (ran):
```
J(t=0,type=vad,speaking=true), J(t=0.2,type=stt,text="Hi.",final=true), J(t=0.3,type=vad,speaking=false),
J(t=0.9,type=agent_audio,playing=true), J(t=1.0,type=vad,speaking=true),
J(t=1.05,type=agent_audio,playing=false), J(t=1.5,type=vad,speaking=false), J(t=1.5,type=stt,text="yeah",final=true)
```
The overlap is only 0.05 s and the words are a backchannel, yet the result is `interrupts: [{"at": 1.0, "turn": 1}]` and turn 1 has `interrupted: true`.

## 2. Talk-over is missed when the agent starts while the user is already speaking
A barge-in is only armed on a `vad speaking:true` *edge* that happens while `agent_playing` is true. If agent audio starts in the middle of a user segment, the overlap is never counted, however long it lasts.

Input (ran): user speaks 0–0.3 saying "Hi.", which gives a reply at 0.8. The user starts talking again at 0.9. `agent_audio playing:true` comes at 1.0, and the user keeps talking until 3.0. That is 2 s of overlap, and the result is `interrupts: []`.

## 3. A "real words" interrupt is credited to an earlier, too-short barge-in after the agent has stopped
`pending.barge_turn` stays set for the whole pending turn. Any later non-backchannel final in that turn counts as an interrupt, even when it was said in a later segment after the agent had gone quiet. Its `at` is the time of the first barge.

Input (ran):
```
... turn 1 "Hi." replied, J(t=0.9,agent_audio,playing=true),
J(t=1.0,vad,true), J(t=1.1,vad,false),          # 0.1 s blip over agent (< interrupt_min)
J(t=1.2,agent_audio,playing=false),
J(t=1.4,vad,true), J(t=1.9,stt,"Tell me more.",final=true), J(t=2.0,vad,false)
```
The result is `interrupts: [{"at": 1.0, "turn": 1}]`, but "Tell me more." was said while no agent audio was playing.

## 4. Non-Latin or numeric speech is treated as a backchannel, so no interrupt is counted
`_is_backchannel` keeps only `[a-z'-]` runs. If no word is left after that, it returns True. A real utterance in another script, or one made only of digits, is therefore never "something real".

Input (ran): the user barges in over agent audio with a 0.1 s segment, and the final is `"停下"` ("stop"). The result is `interrupts: []`. The same happens with a final of `"42"`.

## 5. Decisions on exact ties are thrown off by floating-point error
The deadline is `user_end + delay`, compared with `<=` and no tolerance, although `check_duration` does use `1e-9`. A sum that should land exactly on an event's `t` can come out just past it.

Input (ran), with `min_silence=0.2`:
`vad true @0`, `stt "hi." final @0.1`, `vad false @0.1`, `vad true @0.3`.
The deadline is `0.1+0.2 = 0.30000000000000004 > 0.3`, so the turn does not fire. The user "resumes", and turn 1 ends with `reply_at: null`, `user_end: null`. With exact arithmetic the reply would have been decided at 0.3, and a new turn would have started.

## 6. A final arriving exactly at the deadline is too late (tie-break order)
`fire(t)` runs before the event at time `t` is applied. A final whose `t` equals the deadline is therefore treated as a late final: the reply is decided under the earlier (partial or no-transcript) rule, and the text is only appended afterwards.

Input (ran), with `max_wait=0.5`: `vad true @0`, `vad false @1`, `stt "Hi." final @1.5`. The result is `reply_at 1.5` with text "Hi.". The spec doesn't say which event wins a tie, so this should be decided deliberately and tested.

## 7. A reply is decided past the end of the log only when there is no `end` event
- With no `end` event: `vad true @0`, `vad false @1` gives `reply_at: 4.0` (ran), which is later than the last event, at 1.
- The same log plus `end @2` gives `reply_at: null` (ran).

The same unfinished silence produces different results depending on whether `end` is present. The spec doesn't say what happens to a turn still waiting at end of log.

## 8. A turn with no transcript at all still gets a reply after `max_wait`
The spec says to wait up to `max_wait` "if we only have a partial transcript". With no stt at all, the code also uses `max_wait` and decides a reply with empty text.

Input (ran): `vad true @0`, `vad false @1`, `end @10` gives turn 1 with `text ""` and `reply_at 4.0`. VAD noise with no words arguably should not produce a reply, or should at least be flagged.

## 9. Finals followed by a newer partial: waits `max_wait`, but the text drops the partial
`compute_deadline` uses `max_wait` whenever `partial` is non-empty, even after finals. `text_of` ignores the partial when finals exist.

Input (ran): `vad true @0`, `stt "Hi." final @0.5`, `stt "and" partial @0.6`, `vad false @1` gives `reply_at 4.0` and text "Hi.". The spec's "only have a partial" could be read as "no final at all", which would give 1.5.

## 10. `lines` that is not a list: crash, or one error per character
- `replay(5)` raises `TypeError: 'int' object is not iterable` (ran). The `for` loop is outside the try, which breaks "never crash".
- `replay('{"t":0,"type":"end"}')`, a single string instead of a list, iterates over its characters and reports 20 `bad_json` errors (ran).

## 11. A huge integer `t` is reported as `bad_field`, not `bad_t`
`math.isfinite(int)` raises `OverflowError` for ints beyond float range. The catch-all `except` then records `bad_field`.

Input (ran): `{"t": 999…9 (400 digits), "type": "end"}` gives `errors: [(1, "bad_field")]`.

More generally, the catch-all labels *any* internal exception as `bad_field`, and it can leave state half-updated. For example, a bad keyword argument such as `slow_silence="x"` would make `compute_deadline` raise after `speaking`/`user_end` were already set.

## 12. Config changes don't re-time an open silence
A `config` event changes `cfg`, but an already computed `pending.deadline` is not recomputed.

Input (ran): `"Hi."` final, `vad false @1` (deadline 1.5), `config min_silence=2.0 @1.2`, `end @5` gives `reply_at 1.5`. Whether a new setting should apply to a silence that is already running is unspecified.

## 13. Config validation choices the spec doesn't make
- A config with one valid key and one unknown or invalid key is rejected whole: `config min_silence=1.0, foo=1` gives `bad_config` (ran), and `min_silence` is not applied. An alternative would be to apply the valid keys.
- A value of `0` is rejected (`v <= 0`), so `interrupt_min: 0` is impossible.
- An empty config `{"t":..,"type":"config"}` is accepted silently.
- Keyword arguments to `replay` are never validated (for example, negative values or `None`).

## 14. Error-code precedence and scope (spec is silent)
- `bad_t` is checked before `bad_type`. A garbage line after `end` gets `bad_json`/`bad_t`/`bad_type`, not `after_end`.
- A negative `t` is `bad_t` (ran). The spec doesn't say negative times are invalid.
- A missing `name` or a bad `phase` on a tool event is `bad_tool`, not `bad_field`.
- A duplicate `start` of an already-open tool is `stray_tool` (ran). So is a tool `start` before any turn exists.
- An `stt` event before any turn, and a late *partial*, are dropped with no error.
- An out-of-order event is discarded completely rather than flagged and applied.

## 15. Tool time goes to the previous decided turn while the next turn is in progress
The owner is `decided[-1]` whenever any turn has been decided. A tool started while turn 2 is pending (the user is speaking) is charged to turn 1.

Input (ran): turn 1 decided at 1.5, user speaks from 2.0, `tool x start @2.1`, `end @2.5` gives turn 1 with `tools ["x"]` and `tool_time 0.4`, and turn 2 with `0.0`. This is plausible (the agent is still working on turn 1), but the spec only says "per turn". Tools still open at end of log are counted up to `end`, or to the last event when there is no `end`.

## 16. Interrupt `at` is the start of user speech, not the moment it qualified
For a duration interrupt, `at` is `barge_at`, the time the user began talking. It is not `barge_at + interrupt_min`, and not the time of the qualifying final. The spec only says `"at": t`.

## 17. `report` layout edge cases
- A newline in `text` (for example, stt text `"a\nb"`) splits a table row across two lines (ran).
- `%2s` for `#` and `%5s` for tools overflow at turn 100 and above, or at tool_time ≥ 100 s (`"123.000"`), which misaligns the columns.
- The output ends with a trailing `"\n"`. The example block has none, so an exact string comparison could fail either way.
- p50/p90 use nearest-rank, so for latencies `[1, 2]`, p50 is `1.000`. An interpolated median would give `1.500`. The spec doesn't say which method to use.
- With no latencies, the line printed is `latency p50: -  p90: -  max: -`. With no errors, the `errors:` section is left out. Neither case is shown in the spec.
- Checked: the spec's example rows reproduce exactly from an equivalent result dict (ran).

## 18. Minor data-shape points
- `reply_at`, `latency` and `tool_time` are rounded to 6 decimal places, but `user_end` and `first_audio` are kept raw, so `latency` may not equal `first_audio - user_end` exactly.
- `first_audio` is only set when agent audio switches from off to on after the turn is decided. If audio was already playing when the reply is decided, that turn never gets a `first_audio` or `latency`.
- The `_BACKCHANNEL` list goes beyond the spec's "yeah" and "ok". For example, "right", "sure", "cool" and "yes" are all treated as not real.
