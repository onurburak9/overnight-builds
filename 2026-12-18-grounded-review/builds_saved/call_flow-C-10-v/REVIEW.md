# Review of call_flow.py against SPEC.md

Reviewer: fresh pass. I read only SPEC.md and call_flow.py and changed no code. I ran every input below
against the module (`python3`, stdlib), plus a 20,000-case random fuzz of messy logs. The fuzz hit
no crash in `run_call` or `summary`.

The worked example in the spec reproduces exactly. I rebuilt it as: connect 0, amd human 1.0,
"1234" at 2.5, a bad line at 4, "billing" at 3.5, busy at 6.0, answered at 9.0. The summary text
matches the spec character for character, with steps `detect, verify, menu, transfer`.

Shorthand below: `C` = `{"t":0,"type":"connect"}`, `H` = `{"t":0.5,"type":"amd","result":"human"}`.
`P` = `{"t":3,"type":"user","text":"1234"}`, the correct PIN.

The findings run most severe first. "Differs" means the code contradicts the brief. "Might" means
the brief is silent or ambiguous, and the code picked one reading that a tester could dispute.

## 1. Filler speech before AMD marks a machine as human (differs, medium)
Brief: "if the person speaks first, they're human", and "uh" / "ok" shouldn't interrupt. In detect,
`on_user` only checks that the speech is confident and non-empty. A lone filler word therefore ends
detection, and the later AMD `machine` result is ignored.
- Input: `C, {"t":1,"type":"user","text":"ok"}, {"t":1.5,"type":"amd","result":"machine"}, {"t":30,"type":"end"}`
- Got: amd `human`. The agent says `greet_verify` at 1.0, runs two `retry_verify` prompts and
  starts a transfer to `front_desk`.
- Expected: filler is ignored, so this becomes a machine call with a voicemail.
- `"uh"` alone at t=1 behaves the same way.

## 2. Rejected lines still move the clock, so a real connect becomes `out_of_order` (differs, medium)
`last_t` is updated before the `before_connect`, `dup_connect` and `stray_transfer` checks. An
event the code refuses still sets the ordering baseline.
- Input: `{"t":5,"type":"user","text":"hi"}, {"t":1,"type":"connect"}, {"t":9,"type":"end"}`
- Got: errors `[(1,'before_connect'), (2,'out_of_order')]` and outcome `no_answer`.
- The only connect in the log is thrown away because of a line already reported as bad.
- The same baseline feeds `ended_at` for `incomplete` calls (see 14).

## 3. Spoken and keyed PIN entry (might, medium)
Brief: "4-digit PIN (spoken or keyed)". The code has several edge behaviours here:
- **Mixed entry fails.** Keyed `1`, `2`, then spoken "three four" gives a PIN attempt of `"34"`,
  which is wrong. The spoken digits replace the key buffer instead of adding to it.
  - Input: `C, H, dtmf 1 @3, dtmf 2 @3.2, user "three four" @3.5`
  - Got: `retry_verify`, and the caller is never verified.
- **Partial spoken digits count as a wrong PIN.** "one two" counts as one of the three strikes.
  "twelve" (no digit tokens) counts as a no-match retry instead. Any digit count is tried as a PIN,
  even though the PIN has 4 digits.
- **"oh" is not read as zero.** "one two three oh" is tried as `"123"` and counts as a wrong PIN.
- **Low-confidence speech while keying wipes the digits.** The buffer is cleared and the caller is
  re-prompted.

## 4. Silence after the hours prompt ends the call, with no re-prompt (might, medium)
Brief: "On silence (`no_input` after a prompt) ... re-prompt". In `anything_else`, a `no_input`
timeout goes straight to `goodbye` and outcome `completed`.
- Input: `C, H, P, dtmf 3 @5, end @30`
- Got: `hours` at 5, `goodbye` at 12, hangup at 14, outcome `completed`, retries 0.
- Defensible: silence after "anything else?" can reasonably mean no. But it does not follow the
  general silence rule.

## 5. Low-confidence speech in `anything_else` plays `retry_menu` without entering menu (differs, low-medium)
The confident-but-unmatched path calls `enter("menu")` before `no_match`. The low-confidence path
calls `no_match` while still in `anything_else`.
- Input: `C, H, P, dtmf 3 @5, user "blah" conf 0.3 @7.5`
- Got: `retry_menu` at 7.5, but the step is still `anything_else`. The next silence then gives
  `goodbye` / `completed` instead of a second menu retry.
- So the same "retry_menu" prompt leads to different behaviour depending on how it was reached.

## 6. Wrong-PIN re-prompts are not counted in `retries` (might, low-medium)
A wrong PIN plays `retry_verify`, but neither `retries` nor `step_retries` goes up.
- Input: `C, H, user "1111" @3, user "1234" @6`
- Got: actions include `retry_verify`, but `retries: 0`.
- A reader of the summary would expect the retries count to match the number of `retry_*` prompts.

## 7. A failed `front_desk` transfer gets no second try (might, low)
Brief: "If a transfer fails, try `front_desk` once before giving up." When the first target is
already `front_desk` (an agent request, or a hand-off after retries run out), the code goes
straight to `transfer_failed`.
- Input: `C, H, P, dtmf 0 @5, transfer busy @8`
- Got: one `transfer front_desk`, then `transfer_failed`.
- The alternative reading is one more `front_desk` attempt. The brief does not settle it.

## 8. Caller hangup during the voicemail is `abandoned` (might, low)
- Input: `C, amd machine @1, beep @2, hangup @8` (mid-message)
- Got: outcome `abandoned`, by `caller`.
- A machine hanging up mid-voicemail is still a "voicemail" call. `voicemail_left` (partial) is
  another possible reading.
- A hangup during `goodbye` or `transfer_failed` keeps the outcome already decided. Voicemail is
  deliberately treated differently from those.

## 9. Log ends while the final prompt is playing: `incomplete` (might, low)
- Input: `C, H, P, dtmf 3 @5, user "no thanks" @6` (no end event)
- Got: `goodbye` said at 6, outcome `incomplete`, `ended_at` 6.0.
- The decided outcome `completed` is overwritten.
- The same thing happens with an `end` event before the goodbye or voicemail finishes. The pending
  hangup at a later time never fires.

## 10. A late transfer status is credited to the fallback queue (might, low)
On `transfer_timeout` the code places the `front_desk` fallback right away. A late `answered`
from the first queue then arrives, and nothing in the event says which leg it belongs to.
- Input: `billing` placed at 7, no status until 27.5 → `front_desk` placed at 27 → `answered` @27.5.
- Got: `transferred_to: front_desk`.
- Unavoidable with this event format, but worth stating.

## 11. Transfer events after the call is over are handled inconsistently (low)
The code treats a transfer status differently depending on how the call ended:
- After the caller hangs up mid-transfer, `transfer_target` is never cleared. A later `transfer`
  event is silently ignored.
  - Input: `C, H, P, dtmf 1 @5, hangup @8, transfer answered @9`
  - Got: no error.
- After `transfer_failed`, the target is cleared, so the same kind of late event is reported as
  `stray_transfer`.
- Other events after the call finishes are dropped silently, with no code. The brief has no code
  for them.

## 12. Intent matching takes the first keyword and ignores negation (might, low)
- Input: menu speech "not cancel, billing"
- Got: transfer to `retention`.
- "billing and also cancel" also goes to billing only.

## 13. The filler list misses common backchannels (might, low)
- Input: "uh huh" during the menu prompt
- Got: an interrupt, plus a `retry_menu` re-prompt (counts as a no-match).
- "huh" is not in `FILLER`. "yeah" / "right" / "sure" during prompts also interrupt.

## 14. `ended_at` for `incomplete` can come from a rejected line (low)
With no `end` event, `ended_at` = `last_t`. That value includes lines refused as `before_connect`,
`dup_connect` or `stray_transfer` (same cause as 2).

## 15. Validation edge cases (might, low)
- **Precedence:** `{"type":"zzz"}` reports `bad_t`, not `bad_type`. Checks run json → t → type →
  fields. The brief gives no order.
- **DTMF digit as a number:** `{"t":3,"type":"dtmf","digit":1}` is `bad_field`. Messy logs
  often use ints.
- **Byte-order mark:** a line starting with a BOM (`\ufeff{"t":0,"type":"connect"}`) is
  `bad_json`. The whole call becomes `no_answer`.
- **Plain string input:** `run_call('{"t":0,...}')` iterates the characters. Every character is
  reported as a `bad_json` line. It doesn't crash.
- Accepted as intended: `conf: null`, booleans rejected as `t`/`conf`, NaN/Infinity rejected, and
  blank or `#` lines skipped while still counting toward line numbers.

## 16. Summary columns misalign at t ≥ 100 (low)
`%6.3f` overflows its column.
- Input: connect @100, amd machine @100.5, `leave_voicemail=False`
- Got: row `100.500  hangup`, which is one character wider than the header's `     t`.

## 17. Bad parameter values crash (low; the brief's "never crash" is about logs)
`max_retries=float('inf')` → OverflowError, `no_input='x'` → ValueError, `min_conf=None` → TypeError.

## 18. Decisions the brief leaves open (informational)
- **`steps` can repeat a step.** It dedupes only consecutive entries, so hours → "maybe" gives
  `detect, verify, menu, anything_else, menu, transfer`.
- **AMD `unknown` and an AMD timeout are treated as human.** Both greet, with amd `unknown`.
- **No beep within `beep_timeout`:** the voicemail is left anyway at the deadline (outcome
  `voicemail_left`).
- **Silence in verify:** after `max_retries` the caller is handed to `front_desk` unverified.
- **Ties at the same timestamp:** an event exactly on a wait deadline is in time. A prompt's end
  action happens before an event at the same time, so a caller hangup at the instant goodbye ends
  gives `hung_up_by: agent`. The module docstring records this.
- **Low-confidence speech after a prompt counts as a no-match** (re-prompt, counted in retries).
  The brief only says it shouldn't interrupt.
- **`hung_up_by`** uses `agent` / `caller` / `None`. The brief does not list values.
- **The summary's errors section** is printed only when there are errors.
