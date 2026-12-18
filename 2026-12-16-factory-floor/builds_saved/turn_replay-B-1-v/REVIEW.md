# REVIEW: turn_replay.py vs SPEC.md

Reviewed SPEC.md and turn_replay.py only. I changed no code. I ran each probe below with `python3 -I` against the module.
The issues run from most to least severe. "Spec gap" means the brief does not decide the point and the code made a choice.

## 1. Crash on huge integer values (breaks "never crash")
- `{"t": 1000...000 (400 digits), "type": "end"}` raises `OverflowError: int too large to convert to float`.
  The cause is `math.isfinite(t)` in `replay` (line 338). Expected result: `(1, "bad_t")`.
- `{"t":1,"type":"config","max_wait": <400-digit int>}` raises the same OverflowError, from `_valid_setting`
  (line 24) via `_check_fields`. Expected result: `bad_config`.
- The same crash happens when such an int is passed as a keyword argument to `replay(...)`, instead of a ValueError.
  (`1e400` is safe because it parses as float inf, which `isfinite` rejects.)

## 2. `report` crashes on some malformed results
- `report(None)` raises AttributeError.
- `report({"turns": [None]})` raises AttributeError (`t.get`).
- The spec's "never crash" is written about logs, so this is a lower risk. Still, `report` already tries hard to be defensive elsewhere.

## 3. An STT final that arrives after the reply fired is dropped
- Input: vad true@0, partial "what time"@0.5, vad false@1, final "What time is it?"@4.5, end@5.
- Result: turn 1 has text `"what time"` (the partial) and reply_at 4.0. The final is silently discarded: `_stt` returns when `open_turn is None`.
  No error is recorded either.
- The same happens to an `stt` event before any `vad` (`{"t":0,"type":"stt","text":"Hello.","final":true}`). It gives no turn and no error.
- Spec gap: the brief does not say whether late text should attach to the last turn. Losing the user's actual words is likely surprising for a debugging tool.

## 4. latency missing when agent audio is already playing at reply time
- `first_audio` is set only on a `playing:false -> true` edge after `reply_at` (`_audio`, line 232).
- Input: agent_audio playing@0, vad true@0.1, vad false@1, final "Stop."@1.1, end@3.
- Result: turn 1 gets reply_at 1.5 but first_audio and latency stay None.
- Related: audio for turn N that starts late, after turn N+1 has already opened, is still credited to turn N.
  Its latency then includes the time the user was speaking again.

## 5. Interrupts with `"turn": None`
- Same input as #4. The user speaks over audio that started before any turn replied (for example a greeting).
- Result: `{"at": 0.4, "turn": None}`.
- The spec shape is `{"at": t, "turn": n}`. Either count it with None, skip it, or attach it to the current turn. The brief does not say.

## 6. Backchannel detection is exact-match on the whole final
- `"yeah, ok"` normalises to `"yeah ok"`, which is not in BACKCHANNEL. It counts as an immediate interrupt:
  agent playing@2, vad true@2.1, final "yeah, ok"@2.2 gives interrupt at 2.2.
- Likewise "ok thanks", "yeah yeah" and "uh-huh yeah" count as real speech.
- Only finals are checked; partials never trigger. Spec gap on what "just yeah/ok" covers.
- A barge only starts when the user begins speaking while audio is playing. If audio starts while the user is already talking, no interrupt can ever fire for that overlap.

## 7. Unclosed tool at end of log
- Input: turn 1 replied, tool "x" start@1.6, end@5.
- Result: tools `["x"]`, tool_time 0.0, plus error `(4, "stray_tool")`.
- The spec says "track tool time per turn". Counting until `end` (3.4 s here) is arguably more useful.
- It is also arguable whether an unclosed start should be `stray_tool` or `bad_tool`. Spec gap.
- A tool `start` before any turn is `stray_tool` (`[(1,'stray_tool'),(2,'stray_tool')]` for start@0/end@1 with no vad).
  Its matching `end` then becomes a second stray. That is a defensible but unstated choice.
- Tool time spanning several turns is charged wholly to the turn that was latest at start.

## 8. Pending replies are never fired without an `end` event or after `end`
- Timers fire only up to the last accepted `t` (or `end`).
- Input: vad true@0, vad false@1, final "Hi"@1, config slow_silence=0.6@1.5, with no end.
- Result: reply_at None, because the deadline 1.6 is past the last event 1.5.
- Same for any reply due after `end`. This is probably intended ("log ended") but not stated.

## 9. Config changes apply retroactively, at the event time rather than at the deadline
- A config that shortens a threshold below the elapsed silence fires the reply at the config's own `t`
  (post-event `fire_due(at_deadline=False)`), not at the recomputed deadline.
  Example: silence@1, final "Hi."@1, config min_silence=… at 3 when the old deadline had not yet passed.
- Not wrong per the brief, but unstated.

## 10. Config validation is stricter than the brief
- Any key other than t/type/the four settings gives `bad_config`. For example `{"t":0,"type":"config","note":"x"}` gives `(1,'bad_config')`.
  Other event types tolerate extra keys.
- `min_silence > slow_silence` after merging gives `bad_config`. This means two single-key configs that pass through an inconsistent state get rejected.
  Example: from defaults, `min_silence=2` then `slow_silence=3`. The first is rejected.
- Values must be > 0 and finite. Bool values are rejected.

## 11. Finished-sentence test is literal
- `text.rstrip().endswith((".","?","!"))`. So `He said "stop."` (closing quote) and `Really?)` count as unfinished and use slow_silence.
- The `…` ellipsis character also counts as unfinished.

## 12. Validation order decides which code wins
- The order is bad_json, bad_t, bad_type, bad_field/bad_config, out_of_order, stray_tool/bad_tool.
- So an out-of-order line with a bad field reports `bad_field`. Negative `t` and bool `t` are `bad_t`.
- After `end`, every non-blank, non-comment line is `after_end`, even garbage.
- Spec gap on precedence. The choices are consistent.

## 13. report() layout and percentiles
- It matches the example exactly; I checked by feeding the example's values.
- p50/p90 use nearest-rank: for latencies [1.0, 2.0], p50 = 1.000 and p90 = 2.000. An interpolating implementation would give 1.5 and 1.9.
  The spec does not define the percentile method.
- Columns overflow for wide values: tool_time 15.0 prints as `15.000` in a 5-wide column, and reply_at >= 10000 also overflows.
- Turn text containing a newline breaks the table onto two lines.
- The `errors:` section is omitted when there are no errors. The spec only shows the case with errors.
- The spec says report "prints". The code returns the string with a trailing newline and does not print, matching the `-> str` signature.

## 14. Minor
- `replay` raises ValueError for invalid keyword settings. That is not a log, so it is reasonable, but the case is undocumented.
- `lines` given as a single string is split with `splitlines()`. Non-string items count as `bad_json`.
- `end` is returned as a float even if the log had an int.
