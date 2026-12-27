# Fix notes: call_flow.py after REVIEW.md

The brief is a product brief, so several findings are about readings it leaves open. Each one is
decided against the brief's wording. Fixed behaviour is described in the module docstring and covered
by new tests in `test_call_flow.py`.

| # | Finding | Decision | Why / what changed |
|---|---|---|---|
| 1 | Crash on huge integer `t` / `conf` | **Fixed** | "Never crash". `_is_num` catches `OverflowError`; the lines now give `bad_t` / `bad_field`. |
| 2 | Number words anywhere pick a menu item | **Fixed** | A menu keyword anywhere in the sentence picks its item and outranks incidental numbers. A spoken number ("one", "2") counts as a key only when it is the whole answer, apart from carrier words ("press", "option", "please") and fillers. "no, one more thing" is no longer billing, and "cancel, just one thing" is cancel. |
| 3 | Strings of fillers interrupt | **Fixed** | An utterance made only of filler words ("um, uh", "okay okay", "uh-huh") is treated as a filler. |
| 4 | Low-confidence speech before AMD decides human | **Fixed** (partly) | Empty speech and speech with `conf < min_conf` are noise in `detect` and are ignored, so the detector or the timeout decides. High-confidence filler speech still counts as a human speaking first, because a person saying "um" is still a person. |
| 5 | `#` after a keyed PIN re-prompts the menu | **Fixed** | A `#` that is the next input after a keyed PIN submitted itself at full length is ignored. It records no interrupt and no retry. |
| 6 | Float deadlines misjudge exact events | **Fixed** | Agent-computed times (prompt ends, every timer deadline) are rounded to 9 decimals. 0.47 + 3.0 is now 3.47, so the documented rule "an event on the deadline is in time" holds. |
| 7 | Status at the transfer's own start time is `stray_transfer` | **Fixed** | For `transfer` events only, a transfer that starts at that exact instant is started first (in the probe and the real call), so the status belongs to it. Other timers due at that instant (for example a transfer timeout) still don't fire, so a status exactly at the timeout still counts. |
| 8 | Failed `front_desk` transfer is never retried | **Fixed** | Brief: "If a transfer fails, try `front_desk` once before giving up." Read literally, this covers any failed transfer, front_desk included. Every call now gets one front_desk retry, and the second failure gives transfer_failed. `test_silence_handoff` was updated to match. |
| 9 | Silence after hours ends the call | **Rejected** | The hours answer is followed by the `anything_else` step, and the brief has no re-prompt for it. Silence after "anything else?" ending politely (goodbye, `completed`) is the usual design. A no-match there still re-prompts the menu. |
| 10 | `end` far after the last event invents a call tail | **Rejected** | The log runs until `end`, so no events before it means nothing happened: silence, and no transfer status. The agent's own timers (re-prompts, transfer timeout) would have run in that time. The brief's own sample also counts on timers firing between events. |
| 11 | Low-confidence speech after a prompt is a no-match | **Rejected** | The brief only says that low-confidence speech "shouldn't interrupt". Once the prompt is over, speech that was heard but not understood is the classic no-match. |
| 12 | Wrong PINs don't count as re-prompts | **Rejected** | With the defaults, counting them toward `max_retries` would hand off after two wrong PINs, so "three wrong PINs end the call" could never happen. They stay a separate limit. |
| 13 | Talking over non-listening prompts is ignored | **Rejected** | transfer_notice, goodbye, transfer_failed and voicemail take no input. Cutting them would start a transfer early or change one already announced. The brief's example (2 interrupts) agrees with this. |
| 14 | Machine hang-up during voicemail / beep wait is `abandoned` | **Rejected** | None of the outcomes fits cleanly: `voicemail_left` claims a whole message, and `no_answer` is for a log that never connects. `abandoned` with `hung_up_by: caller` describes what happened. Left as is and noted as open. |
| 15 | "yes thanks" ends the call | **Fixed** | A wish for more ("yes", "more", "another", "something") now outranks polite closers ("thanks", "all"). "nothing" and "no more" still mean no. "yes thanks" and "yes, thank you, something else" go back to the menu, and "no thanks" and "that's all" say goodbye. |
| 16 | Spoken PIN parsing | **Fixed** | Spoken and keyed digits share one buffer. A shorter run waits `no_input` for more, then is checked, so "one two" + "three four" and keys 1 2 + "three four" both give 1234. Digits are grouped into runs broken by non-digit words (fillers don't break a run), and a run of exactly PIN length is used when there is one, so "my pin is 1234, calling about 5 things" gives 1234. |
| 17a | `summary` returns rather than prints | **Rejected** | The signature is `-> str`. Returning the text is the useful form. |
| 17b | `errors:` section left out when empty | **Rejected** | The header already says `errors: 0`, and the brief shows no empty case. |
| 17c | Malformed line after `end` gives `bad_json` etc. | **Rejected** | The brief lists the codes with the malformed-line codes first. A line that can't be read is reported as what it is. |
| 17d | Out-of-phase `amd` / `beep` / `dtmf` dropped silently | **Rejected** | The brief has no code for them, and they are valid lines. |
| 17e | `amd: unknown` when the detector never answers | **Rejected** | It is a valid `amd` result, and the most honest one. |

## Checks run

- `python3 -m pytest -q`: 19 passed (9 original, one of them updated for #8, plus 10 new).
- The brief's own example log reproduces the sample summary exactly.
- A 20,000-log random fuzz (bad lines, wrong types, out-of-order times, every event type) gave no
  crash and only listed outcomes.
