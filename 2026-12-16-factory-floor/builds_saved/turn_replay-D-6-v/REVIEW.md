# Review of turn_replay.py against SPEC.md

Scope: only SPEC.md and turn_replay.py were read. No code was changed.

## Contradictions (most severe first)

### 1. A log line with a very large integer crashes `replay` (OverflowError)

Breaks: "Logs are messy: never crash; record bad lines as `(line_number, code)` with codes `bad_json`,
`bad_t`, ..."

`_num()` calls `math.isfinite(v)`, which raises `OverflowError` for an int too large to become a
float. JSON integers of a few hundred digits parse fine (they are under Python's int-string limit),
so the exception escapes `replay` instead of the line being recorded as an error.

Inputs (each crashes with `OverflowError: int too large to convert to float`):

- `replay(['{"t": 1' + '0'*400 + ', "type": "end"}'])`
  (expected: the line recorded, e.g. as `bad_t`)
- `replay(['{"t": 1, "type": "config", "max_wait": 1' + '0'*400 + '}'])`
  (expected: the line recorded, e.g. as `bad_config`)

The same path is reached by any field checked with `_num` (`t` and every `config` value).

No other contradictions were found. The `report` layout was checked by passing in the result that
the SPEC.md example describes: the output matches the example byte for byte. The result keys, turn
keys, interrupt shape, error tuple shape and error codes all match SPEC.md.

## Open questions (spec silent)

- **Invalid keyword settings.** `replay(lines, min_silence=0)` (or non-finite values, or
  `slow_silence < min_silence`) raises `ValueError`. SPEC.md's "never crash" sits in the sentence
  about messy logs; it does not say what happens to bad arguments.
- **A real final transcript that arrives just after the user stops speaking, while agent audio is
  still playing.** Example: audio plays from t=0; vad on at 1.0, off at 1.2 (shorter than
  `interrupt_min`); final "Stop, wrong city." at 1.4; end at 5. The code counts no interrupt,
  because it only checks finals while VAD says the user is speaking. SPEC.md says "or says something
  real (not just "yeah" / "ok"), count an interrupt" but does not say whether the transcript must
  arrive during the overlap.
- **Which words count as a backchannel.** SPEC.md gives only "yeah" / "ok". The code also treats
  "yes", "right", "sure", "got it", "i see", "cool", "nice", "um" and others as backchannels, as
  well as any phrase made only of those words (e.g. "yeah ok sure") and text with no letters or
  digits.
- **Late transcripts.** `reply_at = max(user_end + silence, t of transcript)`, so a partial that
  first arrives at t=5 after speech ends at t=1 gives `reply_at` 5, more than `max_wait` after
  `user_end`. A transcript arriving at exactly the deadline time, or after the turn was decided,
  is dropped. A final followed by a newer partial uses the final's rule and drops the partial text.
- **Speech with no transcript, and transcripts with no speech.** Neither ever becomes a turn.
- **Interrupt bookkeeping.** At most one interrupt per audio playback; `turn` is None for audio that
  started before any decided turn; the interrupt belongs to the turn decided before the audio
  started.
- **Error precedence and definitions.** `after_end` is checked before `bad_json`; negative `t` is
  `bad_t`; equal `t` is not `out_of_order`; a non-string list item is `bad_json`; line numbers are
  1-based and count blank and comment lines; `stray_tool` and `bad_tool` follow the module
  docstring's definitions; a tool never ended is reported on its start line and not counted.
- **Config.** Unknown keys, or a result with `slow_silence < min_silence`, reject the whole event;
  a config with no setting keys is accepted as a no-op; new values apply to a pending turn.
- **Pending turn at `end` / no `end`.** At `end`, a pending turn is kept only if its deadline is
  <= the end time. With no `end`, it is committed at its deadline.
- **Report details.** p50/p90 use nearest-rank; the `errors:` block is left out when there are no
  errors; columns widen past their width for large values; an empty text leaves trailing spaces;
  times are rounded to 6 decimals, and `latency` is rounded from the unrounded difference.
