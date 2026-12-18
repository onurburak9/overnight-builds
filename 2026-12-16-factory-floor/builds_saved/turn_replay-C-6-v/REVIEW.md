# Review: turn_replay.py against SPEC.md

Reviewed only SPEC.md and turn_replay.py. Inputs below were run against the module with
`python3 -c`; results are quoted. Most severe first.

## 1. Crash on huge integer numbers (breaks "never crash")
`_num` calls `math.isfinite` on a Python int; ints above float range raise OverflowError.
- `{"t": 1000...0 (401 digits), "type": "vad", "speaking": true}` -> `OverflowError: int too large to convert to float`
- `{"t": 1, "type": "config", "max_wait": <same int>}` -> same crash.
Expected: `bad_t` / `bad_config`.

## 2. A final transcript said just after the user stops, during agent audio, is never an interrupt
Brief: "says something real ... count an interrupt". Code only counts a final while VAD still
reports speech (`overlap_start()` needs `user_speaking`), but STT finals normally arrive after
VAD goes off.
- `agent_audio playing=true @0`, `vad true @0.1`, `vad false @0.25`, `stt final "stop that" @0.4`, `end @5`
  -> `interrupts: []` (overlap 0.15 < 0.3 and the final came after VAD off). Likely should be 1.
Non-final (partial) transcripts never trigger an interrupt either.

## 3. Stale final decides a resumed turn; later partial is dropped from text
Deadline uses `finals[-1]` even when the user resumed and only a newer partial exists.
- `vad true @0`, `stt final "Book a flight." @1`, `vad false @1.1`, `vad true @1.2`,
  `stt partial "to Bos" @1.4`, `vad false @1.5`, `end @9`
  -> turn text `"Book a flight."`, `reply_at 2.0` (min_silence). The brief says "if we only have
  a partial transcript, wait up to max_wait"; the newest speech is only partial, so 4.5
  (1.5 + max_wait) and text including "to Bos" are arguably expected.

## 4. Logs without VAD (or STT before VAD) produce no turns, silently
Transcripts are ignored when no turn is open; no error is recorded.
- `stt final "hello." @1`, `end @5` -> `turns: []`, `errors: []`.
The brief's "logs are messy" suggests this should at least be visible; not specified.

## 5. "Looks finished" check misses closing quotes/brackets
Only the very last character is tested against `.?!`.
- final `He said "stop."` (vad 0-1) -> `reply_at 2.2` (slow_silence) instead of 1.5.
Same for `Really?)` or trailing emoji. Conversely `...` (trailing off) counts as finished.

## 6. report(): columns overflow and can crash on odd input
- `tool_time 12.5` prints `12.500` in a 5-wide column, shifting `int` and `text`
  (` 1     1.000    1.000  12.500  no   x`). Same for `n >= 100`, `reply_at >= 100000`.
- `report` crashes (`TypeError`) if a time field is not numeric, e.g. `reply_at: "bad"`;
  `n` missing prints `None`. Only matters if report gets hand-built dicts.
- With no latencies it prints `latency p50: -  p90: -  max: -`; with no errors the `errors:`
  header is omitted. Both are guesses (brief example only shows the populated case).
- p50/p90 use nearest-rank; brief does not define the percentile method.

## 7. replay() raises on bad arguments / non-iterable input
- `replay(lines, min_silence=0)` -> `ValueError`; `replay(None)` -> `TypeError`.
Arguably outside "logs are messy", but the brief says "never crash".

## 8. UTF-8 BOM on first line rejected
`"\ufeff{\"t\":1,\"type\":\"end\"}"` -> `(1, "bad_json")`; `str.strip` does not remove the BOM,
so a file saved with a BOM loses its first event.

## 9. A stray tool start still "takes effect"
Docstring says a rejected line has no effect, but `stray_tool` starts are classified after
`last_t` is updated and timers fire.
- `tool start x @5` (no turn), then `end @4` -> errors `[(1, stray_tool), (2, out_of_order)]`;
  the `end` is lost because the rejected line moved the clock.

## 10. Error precedence is an implementation choice
`after_end` > `bad_json` > `bad_t` > `bad_type` > `out_of_order` > field errors.
- `{"type": "bogus"}` -> `bad_t`, not `bad_type`.
- Negative `t` is `bad_t`; the brief does not say negatives are bad.
- Non-string list items become `bad_json`.

## 11. Config rules stricter than the brief
"config (may override the four settings)" - code rejects the whole event for any unknown key
or when `slow_silence < min_silence` after merging.
- `{"t":1,"type":"config","min_silence":2}` (default slow 1.2) -> `bad_config`.
- An empty config `{"t":1,"type":"config"}` is accepted silently.

## 12. Backchannel list is a guess
"yes", "right", "sure", "cool", "nice", "oh" are treated as non-interrupts, and any
all-backchannel phrase too ("okay sure right"). "no" is "real". The brief only names "yeah"/"ok".
Dead code: `.replace("-", " ")` in `_normalize` never matches (hyphens are already spaces).

## 13. Smaller semantic choices worth confirming
- Backchannel-only speech ("ok", "yeah") during agent audio still becomes its own turn
  (consistent with the brief's example turn 2 "ok").
- `first_audio`: audio already playing when a turn is decided is not counted; the next
  `playing=true` is. Early audio that starts before a turn's deadline is credited to the
  previous turn if that one was still waiting for audio.
- A tool never ended keeps its name in `tools` but adds no time.
- With an `end` event, a turn whose deadline is after `end` is dropped; without `end`, it is
  kept. A user still speaking at log end is dropped in both cases.
- An overlap still running at the last event (no later event) is never checked for interrupt.

## Checked and matching
The brief's sample report layout reproduces exactly for a log built to match it (header,
row widths, `yes`/`no ` padding, `-` for no latency, `line 3: bad_json`). Result keys, turn
keys, interrupt shape, error codes, blank/`#` skipping, rounding are as described.
