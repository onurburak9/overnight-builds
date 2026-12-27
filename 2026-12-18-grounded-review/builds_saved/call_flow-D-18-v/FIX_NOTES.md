# Fix notes: call_flow.py

Only the two "Contradictions" in REVIEW.md were looked at as fix candidates. Everything under
"Open questions (spec silent)" was left as it is.

## 1. Utterances made only of "uh" and "ok" interrupt prompts -> FIXED

Spec: "the caller can talk over them, but "uh" / "ok" or low-confidence speech shouldn't interrupt."
An utterance such as "Uh, ok" or "um okay" is made up only of those words, yet the code treated it
as real speech: it interrupted the prompt and then counted as a no-match retry.

Change: `_speech_kind` now also returns `filler` when every word of the utterance is a one-word
filler from the existing `FILLERS` set (`"uh huh"` is taken out as a phrase first). Any real word
mixed in ("uh, 1 2 3 4") still counts as speech. The filler list itself was not extended. Text with
no words at all (for example just `'`) goes down its old path, and the detection step is unchanged
(a filler there still counts as speaking first, which is an open question).

Check: the review's input now gives no interrupts. Its 2 retries now come only from the silence
timers (7.5, 14.5), not from the fillers.

## 2. A failed `front_desk` transfer is not retried on `front_desk` -> FIXED

Spec: "If a transfer fails, try `front_desk` once before giving up." The sentence makes no exception
for a failed transfer that was already to `front_desk`. The code skipped the extra try in that case.

Change: `_transfer_result` drops the `queue != front_desk` condition. After any failed transfer,
the agent makes one more transfer to `front_desk`. If that one fails too, it says `transfer_failed`
and hangs up. There is still only one fallback per call. The module docstring was updated to match.

Check: for the review's input (key 0, busy at 5.0), the result is now transfer `front_desk` at 4.0,
transfer `front_desk` at 5.0, then a timeout at 25.0, `transfer_failed` and a hangup at 27.0. The
billing -> front_desk path from the spec's example is unchanged.

## Tests

- The earlier engineer's 6 tests in `test_call_flow.py` still pass, the spec's example summary included.
- Two regression tests were added (`test_fix_filler_combinations_do_not_interrupt` and
  `test_fix_failed_front_desk_transfer_retried_once`). Result: 8 passed.
- A fuzz run of 3,000 random messy logs through `run_call` and `summary` finished with no crash.
