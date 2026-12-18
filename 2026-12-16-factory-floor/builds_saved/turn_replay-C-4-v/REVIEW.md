# REVIEW: turn_replay.py against SPEC.md

Reviewed SPEC.md and turn_replay.py only. No code changed. Every input below was run
against the module; the output shown is what it returned. Most severe first.
Shorthand used below: `vad+`/`vad-` = vad speaking true/false, `audio+`/`audio-` =
agent_audio playing true/false.

## 1. Crash on huge integers ("never crash"): HIGH
`_is_num` calls `math.isfinite(x)` on a Python int. That raises `OverflowError` once the
int is too big for a float. JSON integers have no size limit.
- `replay(['{"t": 1' + '0'*400 + ', "type": "end"}'])` raises `OverflowError: int too large to convert to float`
- The same happens for a config value: `{"t":0,"type":"config","max_wait":<400-digit int>}`.
- The same happens for a keyword argument: `replay([], max_wait=10**400)`.
The spec says "never crash". Expected: `bad_t` / `bad_config` (or the default for the kwarg).

## 2. A real user turn is lost if the agent stops before the user does: HIGH
An utterance that starts while the agent is playing gets `in_playback=True`. When VAD goes
off it is dropped unless it was flagged as an interrupt. The real-speech check in `on_stt`
only runs while `agent_playing`. So when the agent stops first, a real sentence that comes
after that is never counted and the turn disappears.
```
{"t":0,"type":"stt","text":"Hi.","final":true}
{"t":0.6,"type":"agent_audio","playing":true}
{"t":1.0,"type":"vad","speaking":true}
{"t":1.1,"type":"agent_audio","playing":false}
{"t":2.0,"type":"stt","text":"Actually cancel my order.","final":true}
{"t":3.0,"type":"vad","speaking":false}
{"t":5,"type":"end"}
```
Result: only turn 1 ("Hi."), no interrupts. "Actually cancel my order." vanishes. It is
neither a turn nor an interrupt.

## 3. reply_at can be earlier than the event that decided it: HIGH
"If we only have a partial transcript, wait up to max_wait." The deadline is recomputed from
`user_end` whenever a final arrives or a config changes. If the new deadline is already in
the past, `advance` fires it at that past time. The result is a reply decided before the
data that triggered it existed.
- A final arrives after a partial-only wait:
  `vad+ @0`, partial "what time" `@0.5`, `vad- @1.0`, final "What time is it?" `@2.0`, `end @2.5`
  gives `reply_at 1.5`. The text it decided on did not exist until 2.0. Expected: about 2.0
  (reply when the final lands), or 2.0 plus some silence.
- Config arriving mid-wait: `vad+ @0`, `vad- @1.0`, `config max_wait=0.5 @2.0`, `end @3`
  gives `reply_at 1.5`, which is before the config was seen.

## 4. Pending timers handled inconsistently at log end: MEDIUM
- With no `end` event, `finish()` fires a pending reply deadline however far in the future
  it is (partial-only `"x"` at t=0 gives reply_at 3.0). It does not fire a pending overlap
  interrupt: `"Hi."`, `audio+ @0.6`, `vad+ @1.0` with no more lines gives `interrupts: []`.
- With an `end` event, a pending utterance whose deadline is after `end` is silently dropped:
  partial "hm" `@0`, `end @0.1` gives `turns: []`.
- A user still speaking when the log stops (no end) is dropped with no record.
- A tool left open with no `end` event contributes 0 to `tool_time`
  (`tool start @0.6`, no end, gives tool_time 0.0). With an `end` event it is counted up
  to the end time.
The spec doesn't say what to do here, but the two paths disagree with each other.

## 5. Agent audio that starts before our computed reply_at is lost: MEDIUM
`first_audio` is attached only on a not-playing to playing transition, and only to
`turns[-1]`. If the agent starts talking before the modelled deadline, the audio is attached
to the previous turn, or to nothing. The new turn then never gets `first_audio`.
`vad+ @0`, final "Hi." `@0.9`, `vad- @1.0`, `audio+ @1.2`, `end @3` gives turn 1 with
`first_audio None, latency None`, though the user plainly heard the agent 0.2 s after stopping.
In the same way, if turn N never got audio and the user speaks again, the agent's next
audio is charged to turn N, which inflates its latency.

## 6. "Last final looks finished" ignores a newer partial: MEDIUM
`vad+ @0`, final "Hello." `@0.5`, partial "and also" `@0.8`, `vad- @1.0` gives
`reply_at 1.5` (min_silence). The user was mid-sentence according to the newest transcript.
Arguably this should be slow_silence or max_wait. The spec's literal wording ("their last
final transcript") supports the code, so this is an ambiguity, not a clear bug.

## 7. An empty or whitespace final overrides a finished one: LOW-MEDIUM
Final "Done." `@0`, then final `"  "` `@0.1`, `end @5` gives `reply_at 1.2` (slow_silence).
`last_final` becomes `""`, which does not end in punctuation, even though no new words came.

## 8. A late final after the reply splits one utterance into two turns: LOW
`vad+ @0`, final "Hi." `@0.9`, `vad- @1.0`, final "there." `@1.6` gives turns
`("Hi.", 1.5)` and `("there.", 2.1)`. The second one has no VAD at all. Defensible, but noted.

## 9. Interrupt attribution: LOW (ambiguous)
- An interrupt with no prior turn (for example over a greeting) is recorded as
  `{"at":0.1,"turn":None}`. The spec says `"turn": n`.
- The interrupt is charged to `turns[-1]`, the turn being replied to, and that turn gets
  `interrupted: True`. The spec doesn't say whether `interrupted` marks the turn that was
  talked over or the user turn that did the talking.
- The backchannel list is much wider than the spec's examples ("yeah"/"ok"). "yes", "right",
  "sure", "k", "oh" and "huh" are all treated as not real, so "right" over the agent is not
  an interrupt. Repeating a word ("no no") does count.

## 10. Error-code precedence and boundaries: LOW (spec silent)
- Checks run in this order: bad_json, bad_t, bad_type, after_end, out_of_order,
  bad_field/bad_tool/bad_config. A garbage line after `end` is reported as `bad_json`, not
  `after_end` (`["{t:1,end}", "nope", ...]` gives `(2,'bad_json')`). A line with an earlier
  `t` and a missing field is `out_of_order`, not `bad_field`.
- `t < 0` is `bad_t`. A tool `phase` that is not a string is `bad_field`; any other string is
  `bad_tool`. A duplicate `start` of an open tool is `bad_tool`. `start` before any turn and
  `end` of an unopened tool are both `stray_tool`. All of these are guesses the spec doesn't fix.
- One bad key rejects the whole config line (other valid keys are not applied). A negative
  value is rejected. Zero is accepted. `slow_silence < min_silence` is not checked.
- Invalid keyword arguments (for example `max_wait=-1`) silently fall back to the defaults
  instead of raising or being reported.
- The tool start time is attributed to `turns[-1]` even when a new utterance is pending.

## 11. report() layout edge cases: LOW
- The example layout is matched exactly for the sample rows (checked column by column).
- A turn number of 100 or more widens the `#` column (`"100     1.000 ..."`), which breaks
  the alignment.
- Text containing a newline breaks the table (`"a\nb"` prints `b` on its own line).
- p50/p90 use nearest-rank: [0.1, 0.2, 0.3, 0.4] gives p50 0.200 and p90 0.400. The spec
  doesn't define percentiles, so interpolation would give different numbers.
- With no errors, the `errors:` header is omitted. With no latencies it prints
  `latency p50: -  p90: -  max: -`. Neither case is shown in the spec.
- There is no trailing newline.
- `report` crashes on a malformed result, for example `tool_time: "x"` raises TypeError. The
  "never crash" rule is stated for logs, so this is minor.

## 12. Other notes
- `replay` also accepts a single str or bytes (split into lines), and bytes items are decoded.
  These are extensions, not violations.
- Line numbers are 1-based and count blank and comment lines. That is consistent with the
  spec's example.
