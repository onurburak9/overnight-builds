# Fix notes: REVIEW.md findings

Checks run: the 8 original tests, 8 new regression tests in `tests/test_call_flow.py` (16 pass),
and a 20,000-log random fuzz (no crash, actions always in time order). The brief's sample summary
still comes out the same.

| # | Finding | Decision | Why / what changed |
|---|---|---|---|
| 1 | Huge int `t`/`conf` crashes | **Fixed** | "Never crash". `_finite_number` catches `OverflowError`; the line becomes `bad_t` / `bad_field`. |
| 2 | Rejected `stray_transfer` moves the clock | **Fixed** | A rejected line must not change the call. Before a `transfer` line, the call state is snapshotted. Timers still advance first, so a transfer that is actually due is accepted. If it turns out stray, the snapshot is restored and the error is recorded. |
| 3 | "oh, one two three four" fails | **Fixed** | Leading "oh"/"o" is also tried as an interjection. The PIN is accepted if either reading matches it, so PIN `0123` said "oh one two three" still works. |
| 4 | `1234#` costs a menu retry | **Fixed** | A `#` that comes right after an auto-submitted keyed PIN ends that PIN. It is ignored: no interrupt, no retry. A `#` later on is still a bad key. |
| 5 | Silence after `hours` says goodbye | **Rejected** | The brief has no re-prompt for `anything_else` (no `retry_anything_else` prompt). Silence after "anything else?" is read as "no", so the call ends `completed`. A no-match there still re-prompts with `retry_menu`. |
| 6 | Failed `front_desk` transfer not retried | **Rejected** | "Try front_desk once" is a fallback to a different queue. When the first target already was `front_desk`, there is no fallback left, so the call gives up. |
| 7 | Wrong PINs share the retry budget | **Fixed** | "Three wrong PINs end the call" is its own rule. A wrong PIN re-prompts with `retry_verify` (still counted in `retries`) but no longer uses up the `max_retries` budget, which is now only for silence and no-match. |
| 8 | First keyword wins, no negation | **Fixed** | Ranking is now: topic word (billing/cancel/hours), then a request for a person, then weak words (menu digits, "open"). A word within 4 tokens after a negator ("don't", "not", ...) counts only if nothing else matched. "but/just/instead/and" end the negation. |
| 9 | Retry budget resets via `anything_else` | **Rejected** | The budget counts consecutive failures. Each loop includes a successful choice (hours), so this is progress, not a stuck caller. The log is finite, so it cannot run forever. |
| 10 | No `end` leaves timers unrun | **Rejected** | Without `end`, nothing shows that time passed beyond the last line, so firing later timers would be made up. Outcome `incomplete` is correct, and the brief has no error code for a missing end. |
| 11 | Hangup during voicemail is `abandoned` | **Rejected** | The other side hung up before the call finished, which is what `abandoned` means. The voicemail was not fully left. |
| 12 | AMD `unknown` treated as human | **Rejected** | Normal practice: if not shown to be a machine, talk to them. The brief does the same at the AMD timeout. |
| 13 | Filler/low-conf speech proves human | **Partly fixed** | Low-confidence speech (below `min_conf`) no longer ends detection, since it may be noise. Filler ("uh") is still a person speaking first, so it still counts as human. |
| 14 | "thanks" after hours re-prompts | **Fixed** | "thanks"/"thank" added to the no-words, so it ends `completed`. "okay" stays filler (no effect). |
| 15 | Partial keyed PIN then silence | **Rejected** | This is an inter-digit timeout, treated as silence. Timing it from the last key is standard. |
| 16 | "hello" over greeting uses a retry | **Rejected** | It is confident speech with no PIN, i.e. a no-match, as the brief says. |
| 17 | Error precedence | **Rejected** | One code per line. Format/field checks come first, then sequence checks. This order is consistent and the brief does not set one. |
| 18 | Hangup before connect -> `no_answer` | **Rejected** | Correct as is. |
| 19 | Events after the call ended, before `end` | **Rejected** | No code in the brief fits. Only `stray_transfer` is defined for this case. |
| 20 | `text: ""` ignored | **Rejected** | It is a string with no words, so it is treated as no speech. |
| 21 | Input over non-listening prompts ignored | **Rejected** | Barge-in only matters where the agent is listening. |
| 22 | Bad parameters not checked | **Rejected** | "Never crash" is about logs. Bad arguments are the caller's error. |
| 23 | Tie rule | **Rejected** | It is consistent and documented in the code. |
