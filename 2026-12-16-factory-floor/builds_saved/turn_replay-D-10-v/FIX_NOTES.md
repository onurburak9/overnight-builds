# FIX_NOTES: turn_replay.py

Each finding was reproduced against the original code first, using the review's exact inputs.

## 1. Overlap already in progress when the agent starts: FIXED
SPEC: "If the user talks over the agent for long enough ... count an interrupt."
The code only noticed overlap when the user started speaking after the agent did, so 2.9 s of overlap counted nothing.
Fix: `on_audio(playing=true)` now starts the overlap clock at the playback start time when the user is already speaking.
Result: the review input now gives `[{"at": 2.1, "turn": 1}]`. A short in-progress overlap that is only a backchannel ("ok") is still not counted, which the new tests cover.

## 2. Real speech over the agent, transcribed after playback stopped: FIXED
SPEC: same sentence ("or says something real").
The overlap was forgotten when playback stopped, so a late transcript of that speech was missed.
Fix: when playback stops with an overlap that has not been counted, the code remembers `(overlap start, turn)` as `stale_barge`. A real transcript that arrives afterwards counts as an interrupt at that overlap.
The memory is cleared in three cases:
- the user starts new speech while the agent is silent;
- a new playback starts;
- the pending turn is replied to.
This keeps unrelated later speech from counting, which a new test covers. Result: `[{"at": 2.0, "turn": 1}]`.

## 3. Finished final followed by a partial waits max_wait: FIXED
SPEC: "reply after a short silence if their last final transcript looks finished ..., and if we only have a partial transcript, wait up to `max_wait`."
Fix: the `max_wait` rule now applies only when there is no final at all. Otherwise the last final decides between `min_silence` and `slow_silence`. Result: `reply_at` is 1.7.

## Open questions
I left every item unchanged. Turn `text` still includes a trailing partial, and interrupt `at` is still the time the overlap began.

## Checks
- The original 5 tests still pass.
- `test_fixes.py` adds 5 regression tests (findings 1 to 3, plus negative cases). All 10 pass.
- A random fuzz of 3000 messy logs through `replay` and `report` produced no crashes.
