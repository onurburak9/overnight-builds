# FIX_NOTES: turn_replay.py

## 1. Interrupt before the first turn is never counted -> FIXED
SPEC: "If the user talks over the agent for long enough, or says something real (not just
"yeah" / "ok"), count an interrupt." The code dropped the interrupt when no turn was committed.
Now `_interrupt()` always appends to `interrupts`. Which turn it belongs to is listed as an open
question, so the existing rule (last committed turn) is kept unchanged; when there is no committed
turn the entry is `{"at": t, "turn": None}` and no turn is marked `interrupted`. Reviewer's input
now gives `interrupts == [{"at": 0.8, "turn": None}]`.

## 2. Latency missing when agent audio starts before the replayed reply_at -> FIXED
SPEC: "how long the user waited before hearing the agent" and "`latency` (`first_audio -
user_end`)". Agent audio that started after the user finished but before the replayed `reply_at`
was given to no turn. Now such audio (user silent, `user_end` set, segment not a backchannel) is
stored on the pending segment and copied into the turn as `first_audio`/`latency` when it is
created. If the user resumes speaking, the stored value is cleared (behaviour then is as before).
`reply_at` is unchanged. Reviewer's input now gives `first_audio` 1.2, `latency` 0.2.

## Open questions
Left as they are, per instructions.

## Checks
- Existing tests plus two new regression tests: `pytest -q` -> 7 passed.
- Reviewer's two inputs re-run; SPEC example report unchanged.
- 3000-log random fuzz: no crash, `report()` works, no negative latency.
