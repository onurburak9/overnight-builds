# Review of call_flow.py against SPEC.md

Every input below was run against the module as it stands. Log lines are shown as JSON events.
`H` means `{"t":0,"type":"connect"}`, `{"t":0.5,"type":"amd","result":"human"}`. "Ambiguous"
means the brief does not settle the point, so the code's choice may or may not be what was meant.

The worked example in the brief comes out exactly right (same lines, same layout). The code also
survived a 60,000-run random fuzz of messy logs without crashing.

## High

1. **A spoken PIN collects every digit and digit word in the sentence, so a correct PIN can fail.**
   (Clause: "ask for their 4-digit PIN (spoken or keyed)".) `oh` and `o` count as `0`, and any
   other number in the sentence is added too.
   - `H`, `{"t":1,"type":"user","text":"oh, it's 1 2 3 4"}` is read as `01234`, so it is a wrong PIN.
   - `"I have 2 cards, pin 1234"` is read as `21234`.
   - `"o'clock"` adds a `0`.

2. **A spoken PIN given in parts is scored as wrong attempts.** Keyed digits build up until there
   are 4 of them, but spoken digits are checked right away.
   - `H`, `{"t":3,"type":"user","text":"one two"}`, `{"t":4,"type":"user","text":"three four"}`
     gives two wrong PINs (`retry_verify` twice), and the caller is never verified.
   - Number words like "twelve thirty four" find no digits. That counts as a no-match, not as a
     wrong PIN.

3. **"Three wrong PINs end the call" depends on `max_retries`.** Wrong PINs go through the
   re-prompt counter, so the `front_desk` hand-off can come first.
   - With `max_retries=1`: `H`, `{"t":3,"type":"user","text":"1111"}`,
     `{"t":6,"type":"user","text":"2222"}`. After two wrong PINs the code says `transfer_notice`
     and transfers to `front_desk` unverified. The outcome is never `verify_failed`.
   - Mixing silence in has the same effect with the defaults: wrong, silence, wrong gives the
     `front_desk` hand-off after only two wrong PINs.
   - The brief leaves the order between the two rules ambiguous, but this result goes against the
     plain reading.

4. **Silence after the `hours` prompt ends the call instead of re-prompting.** (Clause: "On
   silence (`no_input` after a prompt) ... re-prompt".)
   - `H`, `1234`, dtmf `3`, then nothing until `{"t":30,"type":"end"}` gives `hours`, `goodbye`,
     hangup, and outcome `completed`. There is no `retry_menu` or other re-prompt.
   - This is a reasonable product choice, but it differs from the brief's rule.

5. **The `front_desk` fallback is skipped when the failed transfer was already to `front_desk`.**
   (Clause: "If a transfer fails, try `front_desk` once before giving up".)
   - `H`, `1234`, dtmf `0`, `{"t":7,"type":"transfer","status":"busy"}` gives `transfer_failed`
     straight away, with no second try.
   - The same happens after the retry hand-off: in item 3's log the `front_desk` transfer timed out
     and the call ended `transfer_failed` with no second try.
   - Ambiguous: "once" may mean "one more try at `front_desk`" no matter where the first transfer
     went.

6. **An answering machine detected only by a beep gets the human flow.**
   - `{"t":0,"type":"connect"}`, `{"t":1,"type":"beep"}`, `{"t":30,"type":"end"}`: the beep is
     ignored while detecting. AMD times out to `unknown`, and the code greets and re-prompts the
     machine, then hands off to `front_desk`.
   - The steps are `detect, verify, transfer`. No voicemail is left.

## Medium

7. **A late AMD result is ignored, and `unknown` is treated as human.**
   - `{"t":4,"type":"amd","result":"machine"}` after the 3 s timeout is dropped, and the call stays
     in the human flow.
   - `amd: unknown` greets at once (`greet_verify` at t=1).
   - Ambiguous, but item 6 makes it matter.

8. **Low-confidence speech in a listening window is ignored completely, not treated as a no-match.**
   - `H`, `1234`, `{"t":4,"type":"user","text":"blah","conf":0.3}`: nothing happens. The re-prompt
     only comes from the `no_input` timer at t=10.
   - The brief only says such speech "shouldn't interrupt". Whether it should count as "no match"
     when no prompt is playing is ambiguous.

9. **Filler words are dropped even when they are the answer, and the filler list is wider than the
   brief's.**
   - After `hours`, `{"t":7,"type":"user","text":"ok"}` is ignored. The call then ends `completed`
     on silence, so "ok" is never taken as "yes".
   - `um`, `hmm` and `mm` are also treated as fillers.

10. **Some prompts cannot be talked over.** (Clause: "the caller can talk over them".)
    `transfer_notice`, `goodbye`, `transfer_failed` and `voicemail` ignore all input.
    - `H`, `1234`, dtmf `2`, `{"t":5,"type":"user","text":"no wait, hours please"}`: the transfer
      to `retention` goes ahead anyway.

11. **Menu speech matching is naive.**
    - The first keyword wins: "I need a person for billing" goes to agent (`front_desk`), not
      billing.
    - Negation is ignored: "not cancel" goes to `retention`.
    - Spoken option numbers ("one", "zero") never match, so they get `retry_menu`.

12. **A hangup during voicemail or while waiting for the beep is `abandoned`.**
    - machine, beep at 2, `{"t":5,"type":"hangup"}` gives `abandoned`, `hung_up_by: caller`.
    - Ambiguous: `voicemail_left` (partial) or another outcome may be intended.

13. **The `transfer` step is recorded only when the transfer action happens, not at the notice.**
    - `H`, `1234`, dtmf `1`, `{"t":5,"type":"hangup"}` (during `transfer_notice`) gives steps
      `detect, verify, menu` and outcome `abandoned`.

14. **A late transfer status is credited to the fallback queue.**
    - billing transfer at 6.0 times out, so `front_desk` is tried at 26.0. Then
      `{"t":30,"type":"transfer","status":"answered"}` gives `transferred -> front_desk`. The log
      cannot say which leg answered, and the code assumes the newest.

## Low

15. **Error-code choices the brief does not settle.**
    - Parse errors outrank `after_end`: a garbage line after `end` is `bad_json`.
    - `{"type":"dtmf","digit":1}` (a number) is `bad_field`.
    - `"conf": null` is `bad_field`.
    - Equal timestamps are not `out_of_order`.
    - Rejected lines (`out_of_order`, `dup_connect`, `stray_transfer`) are dropped, not processed.
    - Events after the call has ended (but before `end`) are ignored silently, with no code, except
      `transfer`, which gives `stray_transfer`.

16. **"The person speaks first" is loose.** Empty text, or a lone "uh", during detection marks the
    call `human` (`{"t":1,"type":"user","text":""}` gives `amd: human`). Low-confidence speech does
    not.

17. **`"that’s all"` with a curly apostrophe is not understood.** After `hours` it gives
    `retry_menu`, not `goodbye`.

18. **Action times keep the log's number type.** An integer `t` in the log gives `{"t": 3, ...}`,
    where the brief shows `1.0`. This is the same in Python but differs when written out as JSON.

19. **Summary layout edge cases.**
    - Times of 100 s or more widen the column: `100.500  say ...` no longer lines up with the
      header.
    - The `errors:` section is left out when there are no errors.
    - The output has no trailing newline.
    - The brief only shows the case with an error, so all three are ambiguous.

20. **Bad parameters crash.** `run_call(lines, prompt_len=None)` raises `TypeError`. "Never crash" is
    stated for logs, so this is only a hardening point.
    - A PIN with no digits (`pin="abcd"`) is kept as is, and a keyed PIN can then never match it.
