# FIX_NOTES: REVIEW.md findings against SPEC.md

| # | Finding | Verdict | Why / what changed |
|---|---------|---------|--------------------|
| 1 | Huge int crashes (`OverflowError`) | **fixed** | "never crash". `_is_num` now catches OverflowError, so the line is `bad_t` / `bad_config`. |
| 2 | Float rounding makes reply late, loses first_audio | **fixed** | The due check and the first_audio check now use a shared 1e-9 tolerance (`_EPS`), and the overlap check uses the same one. The review's example now gives latency 1.2. |
| 3 | Transcript after reply fired is dropped | **fixed** | An stt with no pending turn is added to the latest turn's text. reply_at is not changed. |
| 4 | first_audio missed when audio is already playing or playing=true repeats | **fixed** | Every playing=true is checked against the latest replied turn, as the module's own rule says ("first playing=true at or after reply_at"). |
| 5 | Report columns break for wide values or newlines | **fixed** | The example's widths are now minimums. A column and its header widen together, so the example output is unchanged and wide rows stay aligned. Non-printable characters in text, such as `\n`, become spaces. |
| 6 | Interrupt `turn` can be None, ambiguous meaning | **rejected** | The spec example settles it: turn 1 (the turn whose reply was talked over) shows `int yes`, and the interrupting turn 2 shows `no`. So `turn` means the interrupted reply's turn. When agent audio plays before any reply (a greeting), no turn owns it, so `None` is more honest than a made-up n. `at` = start of the user's speech is kept and documented. |
| 7 | stt with no vad never makes a turn | **fixed** | An stt before any turn starts turn 1. With no vad, user_end and reply stay None. |
| 8 | Agent talking over the user is not an interrupt | **rejected** | The spec says "if the user talks over the agent". The agent starting while the user speaks is the reverse case. Interrupts stay defined by vad. |
| 9 | Timing settles only when a later event arrives | **rejected** | This is inherent to replaying a log, and it is documented. A log with no `end` is truncated, and guessing past its last event would invent data. |
| 10 | Partial after a final uses the final's wait | **rejected** | The spec rule is "last final transcript" plus "only a partial → max_wait". A turn with a final does not have only a partial. The text keeps confirmed finals. |
| 11 | Backchannel list broader than "yeah"/"ok" | **rejected** | The spec gives those as examples ("not just ..."). Fillers like "mhm" and "uh-huh" are the same class. Long overlap still counts in every case. |
| 12 | Error precedence invented | **rejected** | The spec lists the codes but gives no order, so some order must be chosen. It is documented in the module docstring and covered by a test. |
| 13 | Silent drops | **partly fixed** | stt with no pending turn: fixed (#3, #7). A tool still open when the log ends with no `end` is now counted up to the last accepted event. Duplicate vad/audio states, vad false with no true, and an empty config are harmless no-ops that no spec code fits, so they are left alone. |
| 14 | Config validation stricter than spec | **fixed** | The spec only says "may override". The `min <= slow <= max` ordering check was removed. It wrongly rejected valid step-by-step changes, such as lowering slow_silence then min_silence. Each value must still be a finite number > 0. |
| 15 | Bad function arguments crash | **fixed** | The four arguments are validated up front, and a bad one raises a clear `ValueError`. "Never crash" is about logs; a bad argument is a caller error and should be loud. |
| 16 | splitlines / BOM edges | **fixed** | A whole-log str or bytes is split on `\n` only, so U+2028 and similar characters stay inside the line and `\r` is stripped. A leading BOM is stripped. |
| 17 | Report details left open | **rejected** | Nearest-rank percentiles, `-` when there is no latency, no `errors:` header when there are no errors, and no trailing newline are all consistent with the example. None contradicts the spec. |

## Checks run
- `python3 -m pytest -q`: 16 passed (the 6 original tests are unchanged and still pass; 10 new regression tests are in `test_turn_replay.py`).
- 20,000 random malformed logs through `replay` and `report`: no exceptions.
