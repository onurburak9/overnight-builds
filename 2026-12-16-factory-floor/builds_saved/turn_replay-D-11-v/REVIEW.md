# Review of turn_replay.py against SPEC.md

I checked only what SPEC.md actually says. Findings are listed most severe first. I ran each input
shown below against the current module. No code was changed.

## Findings (code contradicts SPEC.md)

### 1. A large integer in a log line crashes `replay` with OverflowError

SPEC.md: "Logs are messy: never crash; record bad lines as `(line_number, code)` ..."

`_is_num` calls `math.isfinite(v)`. For a JSON integer too large to fit in a float, that call
raises `OverflowError` instead of returning False. Nothing catches the error, so the whole
`replay` call fails rather than recording the line as bad.

- Input: `replay(['{"t": ' + '9'*400 + ', "type": "end"}'])` raises
  `OverflowError: int too large to convert to float`. Per the spec this should be a recorded
  error, presumably `bad_t`.
- The same crash happens in a config value:
  `replay(['{"t": 1, "type": "config", "max_wait": ' + '9'*400 + '}'])` raises `OverflowError`
  (presumably this should be `bad_config`).

### 2. Real words said over the agent do not count as an interrupt when the transcript arrives after VAD ends

SPEC.md: "If the user talks over the agent for long enough, or says something real (not just
"yeah" / "ok"), count an interrupt."

The code checks for real speech only while an overlap is open (`self.ov_start is not None`). The
overlap closes on `vad speaking:false`. A transcript that arrives after that point, which is
normal STT lag, never counts as an interrupt, even though the user said something real over the
agent. The code also throws the utterance away as a "backchannel" at VAD-off. The real transcript
then stays in `finals` and is merged into the next turn's text.

- Input (one event per line):
  ```
  {"t":0,"type":"agent_audio","playing":true}
  {"t":1.0,"type":"vad","speaking":true}
  {"t":1.2,"type":"vad","speaking":false}
  {"t":1.4,"type":"stt","text":"cancel my order","final":true}
  {"t":3,"type":"agent_audio","playing":false}
  {"t":5,"type":"vad","speaking":true}
  {"t":5.5,"type":"stt","text":"What time is it?","final":true}
  {"t":6,"type":"vad","speaking":false}
  {"t":7,"type":"end"}
  ```
- Result: `interrupts: []`, and the only turn has text `"cancel my order What time is it?"`.

### 3. `latency` is not `first_audio - user_end` for the values the code returns

SPEC.md: "A turn is a dict with ... `latency` (`first_audio - user_end`) ..."

This one is minor. `latency` is computed from the unrounded times and then rounded on its own.
It can therefore differ from the returned `first_audio - user_end` by 1e-6.

- Input: vad true at 0, stt final `"Hi."` at 0.1, vad false at `1.0000004`, agent_audio playing
  at `1.5000006`, end at 2.
- Result: `user_end` = 1.0 and `first_audio` = 1.500001, but `latency` = 0.5 (not 0.500001).

## Checked and consistent

- `report` layout: a log built to reproduce the SPEC example gives the same header, the same
  column widths, the "-" for a missing latency, the latency line and the `errors:` block
  character for character.
- The return keys of `replay`, the turn dict keys and the interrupt dict keys match the spec.
- Blank lines and `#` comments are skipped.
- The three silence rules are applied as the spec describes: `min_silence` after `.`/`?`/`!`,
  `slow_silence` otherwise, and `max_wait` when there are only partials.

## Open questions (spec silent)

- **`replay()` arguments:** `replay()` raises `ValueError` when it gets invalid settings, for
  example `min_silence=2.0` with the default `slow_silence=1.2`. The spec's "never crash" is
  stated about logs, not about function arguments.
- **What makes a config bad:** the spec does not define what makes a `config` event `bad_config`.
  The code rejects:
  - unknown keys
  - empty configs
  - values that are not positive numbers
  - any result that breaks `min_silence <= slow_silence <= max_wait`, for example
    `{"min_silence": 2.0}` with the defaults
- **Meaning of `stray_tool` and `bad_tool`:** the spec does not define either code. The code
  uses `bad_tool` for a second start of a tool that is already running, and `stray_tool` for an
  end with no matching start.
- **Error code order:** the spec does not say which code wins when a line has several problems.
  For example, a malformed line after `end` gets `bad_json`, not `after_end`.
- **Line numbering:** whether line numbers are 1-based and whether blank or comment lines are
  counted (the code counts them).
- **Bad `t` values:** whether a negative `t` or a boolean `t` is `bad_t`.
- **Blank tool names:** whether a blank tool `name` is `bad_field`.
- **"Wait up to `max_wait`":** the code always waits exactly `max_wait` after `user_end` when
  there are only partials.
- **Tool time:**
  - tools started before the first turn are not counted
  - tools still open at EOF with no `end` event are not counted
  - tools still open at `end` are closed at the end time
- **Short backchannel over the agent:** an utterance that overlaps agent audio and does not
  become an interrupt makes no turn at all.
- **Who talks over whom:** the code counts an interrupt when the agent starts playing while the
  user is already speaking.
- **When `first_audio` is set:** only on a false-to-true change of `playing`, at or after
  `reply_at`, and only for the latest turn. Audio that plays before a pending reply fires is
  credited to an older turn that has no `first_audio` yet.
- **Transcripts with no VAD:** a transcript with no surrounding VAD events never makes a turn,
  and its text carries over into a later turn.
- **Turn text:** finals joined by spaces, with any trailing partial dropped. A partial is used
  only when there are no finals.
- **End-of-log rules:**
  - with no `end` event, pending deadlines and overlap timers still fire at EOF
  - after `end`, they fire only if due by the end time
- **Rounding:** results are rounded to 6 decimals.
- **`report` edge cases:**
  - how p50 and p90 are computed (the code uses nearest-rank)
  - the latency line when no turn has a latency: `latency p50: -  p90: -  max: -`
  - leaving out the `errors:` block when there are no errors
  - columns wider than the example, for example a tool time of 10 or more
  - turn text containing newlines
