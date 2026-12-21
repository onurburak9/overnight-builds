# REVIEW: turn_replay.py against SPEC.md

I checked the code only against what SPEC.md actually says. Findings are listed most severe first.

## Contradictions

### 1. Crash on a huge integer timestamp or config value
SPEC.md: "Logs are messy: never crash; record bad lines as `(line_number, code)` ..."

`_num()` calls `math.isfinite(x)` on a Python `int`. That converts the int to a float, which raises
`OverflowError` once the int is bigger than about 1e308. Nothing catches the error, so `replay`
raises instead of recording the line.

- Input: `replay(['{"t": 1' + '0'*400 + ', "type": "end"}'])`
  Result: `OverflowError: int too large to convert to float`. Expected: an error entry such as
  `(1, "bad_t")`.
- Input: `replay(['{"t": 1, "type": "config", "max_wait": 1' + '0'*400 + '}'])`
  Result: the same `OverflowError`. Expected: an error entry such as `(1, "bad_config")`.

### 2. A finished final followed by a newer partial waits `max_wait`, not the short silence
SPEC.md: "after the user stops speaking, reply after a short silence if their last final
transcript looks finished (ends in `.`, `?` or `!`), a longer one if not, and if we only have a
partial transcript, wait up to `max_wait`."

The `max_wait` case is only for when "we only have a partial". When a final exists and it ends in
`.`, the spec calls for the short silence. `schedule()` uses `max_wait` whenever any partial newer
than the last final is held.

- Input (defaults): `vad speaking=true @0`, `stt "Hi there." final @1`,
  `stt "and" partial @1.1`, `vad speaking=false @1.2`, `end @10`.
  Result: `reply_at = 4.2` (user_end 1.2 + max_wait 3.0). The spec's rule gives 1.7
  (1.2 + min_silence 0.5), because the last final "Hi there." looks finished and there is more
  than only a partial.
- Confidence: medium. The code's docstring treats this as a deliberate choice. The spec's wording,
  read literally, settles it the other way.

### 3. Talking over the agent is not counted when agent audio starts while the user is already speaking
SPEC.md: "If the user talks over the agent for long enough, or says something real (not just
"yeah" / "ok"), count an interrupt."

The code starts an overlap only on a `vad speaking=true` transition that happens while audio is
already playing. When the user is already speaking and agent audio starts, no overlap is tracked,
however long the two run together.

- Input (defaults): `stt "Hello." final @0`, `agent_audio playing=true @1`,
  `vad speaking=true @4.9`, `agent_audio playing=false @5.0`, `agent_audio playing=true @5.1`,
  `vad speaking=false @7`, `end @8`.
  Result: `interrupts == []`. The user talked while the agent played from 5.1 to 7.0 (1.9 s, well
  past interrupt_min 0.3), so by the spec's sentence one interrupt should be counted.
- Confidence: medium-low. It depends on reading "talks over the agent" as any overlap of user
  speech and agent audio, not only speech that starts during agent audio.

## Open questions (spec silent)

- **Negative `t`.** The code rejects negative `t` as `bad_t`.
- **Line numbering.** Lines are numbered from 1, counting blank and comment lines. This is
  consistent with the example `line 3`, but the spec does not say.
- **More than one problem on a line.** Only one error is recorded per line, in a fixed order
  (for example, `bad_field` is reported before `out_of_order`).
- **Config keys and values.** A config with any unknown key, a non-positive value, or a result
  where min_silence > slow_silence is rejected whole as `bad_config`.
- **"Up to `max_wait`".** When only a partial is held, the code always waits exactly `max_wait`
  from user_end. It is unclear whether anything should shorten that wait.
- **Where `user_end` comes from.** It is the last `vad speaking=false`. When there is none, it is
  the transcript's time.
- **Partial transcripts during an overlap.** These never count as "something real"; only a final
  can trigger an interrupt.
- **Which words count as filler.** The filler list is broad ("yes", "right", "sure", "great",
  "i", "it", "see", "got", ...), so "I got it right" counts as filler.
- **Which turn an interrupt belongs to.** It marks the most recently replied turn. `"turn"` is
  None if no turn has been replied to yet.
- **Filler said while the agent talks.** Filler finals during an uncounted overlap create no
  turn. A turn that holds only overlap partials is dropped.
- **Which turn a tool belongs to.** Tools go to the latest replied turn. A tool that starts
  before any reply is `stray_tool`. A tool that starts after the user stops but before reply_at
  is charged to the previous turn.
- **Tools still open at the end.** They are closed at the end time (or at the last event's time).
- **Deadlines still pending at the end.** A deadline later than `end` leaves `reply_at` None.
- **A rejected tool start can still change state.** The `advance(t)` call during tool-start
  validation can fire timers even when the line is then rejected.
- **Report details.** The percentile method (nearest rank), the column widths for large values,
  and whether `report` should print as well as return its string.
- **Odd input types.** Non-string items in `lines` are recorded as `bad_json`. Input that is not
  a list is coerced or treated as empty.
