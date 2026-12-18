# FIX_NOTES: turn_replay.py

1. Huge JSON integer crashes `replay` (OverflowError in `_is_num`) -> **FIXED**.
   Contradicts "Logs are messy: never crash; record bad lines as `(line_number, code)`".
   `_is_num` now catches `OverflowError` and treats the value as not a number, so the line is
   recorded as `bad_t` (for `t`) or `bad_config` (for a setting). Regression test
   `test_huge_int_does_not_crash` added.

2. Empty / whitespace-only final transcript not used as the "last final transcript" -> **REJECTED**.
   The spec never says whether an `stt` final with empty text is a "final transcript"; an empty
   string is just as readable as "no transcript". The reviewer itself notes the spec "does not spell
   it out". The code's choice (ignore empty finals) is a behaviour the spec does not settle, so it
   is left unchanged.

3. `latency` not bit-equal to returned `first_audio - user_end` -> **REJECTED**.
   The spec defines latency as the quantity `first_audio - user_end`; the code computes exactly
   that and rounds it to 9 decimals like every other returned time. The mismatch is float
   representation only (0.912 vs 0.9119999999999999). Rounding of returned values is listed under
   open questions, so this is not a real contradiction and is left as is.

Open questions: untouched.

Checks run: `python3 -m pytest -q` (7 passed), plus direct `python3 -I` runs of the reviewer's
inputs for finding 1 (now `[(1, 'bad_t')]` and `[(1, 'bad_config')]`, no crash).
