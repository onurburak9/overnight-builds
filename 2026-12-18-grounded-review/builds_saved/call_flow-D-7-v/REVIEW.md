# Review of call_flow.py against SPEC.md

Only SPEC.md and call_flow.py were read. Probes used the module as is (no code changed).
Event lists below are JSON Lines, one object per line, run with default parameters.

The summary example in SPEC.md comes out exactly as written. This log produces it line for line:
connect 0, amd human 1.0, dtmf 1/2/3/4 at 2.0/2.2/2.4/2.5 (with `{bad` as line 4), dtmf "1" 3.5,
transfer busy 6.0, transfer answered 9.0, end 9.5.

A fuzz run of 20,000 random messy logs (lists of strings) did not crash. Every outcome, step,
prompt and error code it returned was one SPEC.md lists.

## Contradictions (most severe first)

### 1. Silence after the `hours` prompt ends the call instead of re-prompting

SPEC.md: "On silence (`no_input` after a prompt) or no match, re-prompt; after `max_retries`
re-prompts, hand off to `front_desk`."

The code starts a `no_input` timer after `hours`, so it treats `hours` as a prompt that waits for
an answer. When that timer runs out it says `goodbye` and ends the call as `completed`. It does not
re-prompt, and the retry counter never moves (`fire`, branch `anything_else`). A no-match at the
same step does re-prompt (`retry_menu`), so the code handles the two cases in that sentence
differently.

Input:
```
{"t":0,"type":"connect"}
{"t":0.5,"type":"amd","result":"human"}
{"t":1,"type":"user","text":"1234"}
{"t":2,"type":"dtmf","digit":"3"}
{"t":30,"type":"end"}
```
Result: say `hours` at 2.0, say `goodbye` at 9.0, hangup at 11.0, outcome `completed`, retries 0.
Under the sentence above, 9.0 should bring a re-prompt (`retry_menu`), and handoff should come only
after `max_retries` re-prompts.

(This rests on reading "after a prompt" as covering `hours`. The code reads it that way too, since
it starts the silence timer there. If the brief meant only the verify and menu prompts, this moves
to the open questions.)

No other behaviour that SPEC.md settles was found to be broken.

## Open questions (spec silent)

- **A failed transfer that was already going to `front_desk`.** SPEC.md says "If a transfer fails,
  try `front_desk` once before giving up". When the failed queue was `front_desk` (an agent
  request, or the handoff after too many retries), the code gives up at once with
  `transfer_failed`. Example: PIN, then dtmf "0", then transfer busy gives `transfer_failed` with
  only one transfer action. The brief doesn't say whether that first try counts as the "once".
- **Talking over the non-question prompts.** "the caller can talk over them" names no prompts.
  During `transfer_notice`, `goodbye` and `transfer_failed`, the code ignores speech and keys and
  records no interrupt. Example: "actually cancel" at 2.5 during the `transfer_notice` that starts
  at 2.0 is dropped.
- **How `max_retries` is counted.** The code keeps separate counters for verify and menu, so a call
  can get up to 2 x `max_retries` re-prompts. The `retries` field counts both, but wrong-PIN
  re-prompts (`retry_verify`) don't count toward either.
- **Whether a wrong PIN counts as a "no match".** Wrong PINs have their own limit of three, apart
  from `max_retries`.
- **Spoken PINs that are not 4 digits.** "one two" or "5" counts as a wrong PIN, so three short
  utterances give `verify_failed`. A keyed PIN, by contrast, waits for 4 digits. Number words such
  as "twelve thirty-four" are read as no match.
- **Keys before the AMD result.** The code takes a key press before the AMD result as a human ("if
  the person speaks first" covers speech only). Speech before AMD that is filler or low confidence
  also counts as a human.
- **AMD timeout or `unknown`.** Both are treated as a person, with `amd` set to "unknown".
- **No beep within `beep_timeout`.** The voicemail is left anyway. The wait is measured from the
  AMD result, not from connect.
- **Caller hangup.** A hangup while the voicemail plays, before the beep, or during a transfer
  gives `abandoned`. A hangup during `goodbye` or `transfer_failed` keeps that outcome.
  `hung_up_by` values are "agent", "caller" or None.
- **Where fillers and low-confidence speech go.** After a prompt, fillers are ignored and do not
  count as no match. Low-confidence speech counts as no match. Only "uh"/"ok" are named, and
  variants such as "uhhh" are not treated as fillers. Speech with `conf` equal to `min_conf` is
  not low.
- **Spoken menu choices.** Spoken "one" or "1" in the menu is no match (only keys map to numbers).
  An utterance with two intents is no match. What happens after `hours` ("yes", "no", an option)
  is not specified.
- **Timing ties.** An event stamped exactly at a deadline is handled before the timer. As a result,
  a `transfer` event at the very instant the transfer starts (`transfer_notice` + `prompt_len`) is
  recorded as `stray_transfer`.
- **Which error code applies.** A JSON integer too large for a float in `t` or `conf` (e.g. 400
  digits) is recorded as `bad_json`, not `bad_t` or `bad_field`. A bad line after `end` gets its
  parse code, not `after_end`. A line with several faults gets the first code in the order json, t,
  type, field. Events after the call has already ended (other than after `end`) are dropped
  without an error.
- **Input outside "a list of strings".** A non-iterable `lines` (e.g. `5`) raises TypeError.
  Unusual parameter types (e.g. `max_retries=None`) can raise. A logic error inside an event
  handler is recorded as `bad_field` against that line.
- **Summary layout for times of 100 s or more.** These print 7 characters wide, so the `t` column
  no longer lines up. The layout when there are no errors is also not specified (the code omits
  the `errors:` block).
