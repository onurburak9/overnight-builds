# Review of call_flow.py against SPEC.md

Reviewer: fresh pass, SPEC.md and call_flow.py only. Every case below was run against the module
(`run_call` with default parameters unless stated). Shorthand: `C` = `{"t":0,"type":"connect"}`,
`H` = `{"t":0.1,"type":"amd","result":"human"}` (greet_verify at 0.1, prompt ends 2.1), `E(n)` =
`{"t":n,"type":"end"}`. The spec's sample summary is reproduced exactly (checked), so the layout
issues below are only for cases the sample doesn't show.

Most severe first.

## 1. A partial keyed PIN survives a re-prompt, so a PIN split across two attempts verifies
Spec: "ask for their 4-digit PIN ... three wrong PINs end the call"; a re-prompt should start a
fresh attempt. `reprompt()` never clears `self.buf`; only the low-confidence path reaches it with
digits buffered.
Input: `C, H, dtmf "1"@3, dtmf "2"@3.5, user "mumble" conf 0.3 @4, dtmf "3"@7, dtmf "4"@7.5, E(40)`.
Result: retry_verify at 4.0, then `verified: True` from "12" + "34" across the re-prompt.
Same root: digits keyed before a retry_verify prompt are added to after it.

## 2. Fillers and low-confidence speech during detect decide "human"
Spec: low-confidence speech and "uh"/"ok" are not real input; "if the person speaks first, they're
human". The detect branch only skips empty text, so noise or an answering machine's
low-confidence greeting counts as the person speaking first.
Input: `C, user "beep message" conf 0.1 @0.5, amd machine @1, E(30)` -> amd `human`, greet_verify
played to a machine, outcome `incomplete` instead of a voicemail. `user "uh"` @0.5 does the same.

## 3. Spoken PIN parsing misses common forms and counts fragments as wrong PINs
- Hyphenated words: `user "one-two-three-four"` is tokenised as `one-two`, `three-four` (the regex
  keeps `-[a-z]+`), giving no digits, so it is a no match and the right PIN never verifies.
- "oh" for zero: with `pin="1023"`, `user "one oh two three"` -> "123" -> wrong PIN.
- Split utterances: `user "one two"` @3 then `user "three four"` @4 -> two wrong PINs. Keyed digits
  wait for 4 digits, but a spoken fragment is judged at once.
- Extra digits: `user "12345"` or "my account 5678, pin 1234" -> wrong PIN, not a no match.

## 4. Retry limits can be exceeded
Spec: "after `max_retries` re-prompts, hand off to `front_desk`".
- Wrong PINs re-prompt with retry_verify but don't count toward the per-step limit. Input: `C, H,
  user "9999"@3, E(40)` -> three retry_verify prompts (one wrong PIN plus two silences) before the
  handoff with `max_retries=2`. With `max_retries=0` a wrong PIN still re-prompts.
- Going through hours resets the menu counter (`set_step` resets `step_retries` on each step
  change), so menu re-prompts have no limit. Input: PIN, dtmf 3, "blah", dtmf 3, "blah", dtmf 3,
  "blah" ... -> 4 retry_menu prompts (`retries: 4`) with `max_retries=2`, and the loop can go on.

## 5. Menu intent misroutes
Keywords are matched one at a time, first hit wins, with no synonyms for the menu keys.
- `user "I was charged three times"` -> `times` = hours (BILLING_WORDS has `charge`/`charges` but
  not `charged`) -> outcome `completed`, not billing.
- `user "open a dispute on my invoice"` -> `open` = hours, before `invoice`.
- `user "two"` (or "option 1") in the menu -> no match, retry_menu; spoken key numbers aren't mapped.
- Negation isn't handled: "I don't want to cancel" -> retention.
- Not mapped (likely no match): "close my account", "refund", "manager", "customer service".

## 6. A failed front_desk transfer isn't retried
Spec: "If a transfer fails, try `front_desk` once before giving up." The code falls back only when
the first target wasn't front_desk. Input: PIN, dtmf "0", transfer busy @8.5 -> transfer_failed at
once, no second front_desk try. Same for the front_desk handoff after max retries. One reading of
the spec allows this, but it's the riskier one.

## 7. Caller-hangup outcomes that look wrong
"Abandoned" is used for every hangup outside a closing prompt:
- Machine path: `C, amd machine @1, beep @2, hangup @6` (machine cuts the voicemail short) ->
  `abandoned`. A hangup in vm_wait is `abandoned` too. Neither fits a machine.
- After hours was played: PIN, dtmf 3, hangup @9 in anything_else -> `abandoned`. The caller got
  what they asked for, so `completed` is arguable.
- Hangup in detect -> `abandoned` with `amd: None`.

## 8. A late transfer result goes to the fallback transfer
Transfer events have no target, so when the billing transfer times out (20 s) the next event is
applied to the front_desk fallback. Input: PIN, dtmf 1 (billing at 7.5), transfer answered @30 ->
timeout at 27.5 starts front_desk, then `transferred -> front_desk`, though the answer at 30 was
probably billing's.

## 9. DTMF during detect is used only as a "human" signal; the digit is dropped
Input: `C, dtmf 1@0.5, 2@0.6, 3@0.7, 4@0.8, E(40)` -> greet at 0.5, buffer "234" -> wrong PIN.
Spec: "spoken or keyed".

## 10. Fillers are ignored even as answers
"Uh"/"ok" should not interrupt, but the code ignores them after the prompt too. At anything_else,
`user "ok"` after hours is dropped and the silence timer says goodbye (completed). This happens to
end the same way, but "ok" as a yes would not replay the menu. "ok thanks" -> no match, retry_menu.

## 11. Error-code classification edge cases
- A huge integer `t` (`{"t": 1000…0 (400 digits), "type":"connect"}`) or huge `conf` makes
  `math.isfinite` raise OverflowError, which the outer try catches as `bad_json`. It should be
  `bad_t` / `bad_field`.
- A malformed line after `end` is `bad_json`, not `after_end` (parse errors come first). Same for
  bad_t/bad_type after end.
- `{"type":"dtmf","digit":5}` (integer) -> `bad_field`. The spec doesn't say whether a digit may be
  a number.
- When a line breaks two rules the order is fixed: bad_t before bad_type, out_of_order before
  before_connect/dup_connect. The spec gives no order.
- Events after the call ended (e.g. user speech after the agent hung up) are dropped with no error.
  A transfer event after the end is reported as `stray_transfer`.

## 12. summary() layout outside the sample
- No errors -> the last line is `errors: none`. The spec shows only the case with errors, so a
  bare `errors:` or no section may be what's expected.
- Times of 100 s or more overflow `%6.3f`: `101.000  say       voicemail` sits one column right of
  the header.
- There is no trailing newline. The sample doesn't settle this.

## 13. Lower-risk points
- An unverified caller is handed to front_desk after silence in verify. This follows the spec
  literally ("after max_retries ... front_desk"), but it skips verification.
- The PIN length comes from `pin`, not the spec's "4-digit". With `pin=""` no caller can ever
  verify.
- Parameters aren't checked. A negative `prompt_len`, `no_input` or other timeout puts timers before
  the current event, so actions can go back in time. Non-numeric values raise in
  `float()`/`int()`, outside the never-crash guard.
- Exceptions while applying an event are swallowed with `pass`. That avoids a crash, but it can
  leave the call half-updated and records no error code.
- A late `amd` result after the timeout or after early speech is ignored. amd stays `unknown`, or
  `human` even if the late result says machine.
