# Review of call_flow.py against SPEC.md

Scope: SPEC.md and call_flow.py only. I ran each example input below against the module, using
`python3` with stdin scripts and no files written. I changed no code. Line numbers refer to call_flow.py.

## Contradictions (most severe first)

### 1. A huge integer in a numeric field crashes `run_call`

SPEC.md: "Logs are messy: never crash; record bad lines as `(line_number, code)` with codes
`bad_json`, `bad_t`, ..."

`_is_num` (line 76-77) calls `math.isfinite(x)` on a Python int. For an int too large for a float,
that raises `OverflowError`, which nothing catches. JSON can hold such integers, and `json.loads`
parses them without error.

- Input: `run_call(['{"t": 999...9 (400 nines), "type": "connect"}'])` raises
  `OverflowError: int too large to convert to float`. The line should have been recorded as
  `bad_t`.
- Input: `run_call(['{"t":0,"type":"connect"}', '{"t":1,"type":"user","text":"x","conf": 999...9 (400 nines)}'])`
  raises the same `OverflowError`, through `_check_fields` (line 99). It should have been
  recorded as `bad_field`.

### 2. Speech made only of "uh" / "ok" fillers interrupts a prompt and counts as a no-match

SPEC.md: "Prompts last `prompt_len`; the caller can talk over them, but "uh" / "ok" or
low-confidence speech shouldn't interrupt."

The filler test (line 350) only matches when the whole normalised utterance is exactly one entry
in `FILLERS`. A mix of fillers such as "uh, ok", "ok ok" or "uh... okay" therefore passes the
test. It is logged as a barge-in, which cuts the prompt, and is then handled as a no-match, which
re-prompts and adds to `retries`.

- Input: `connect` t=0, `amd` human t=0.5 (greet_verify plays 0.5-2.5), `user` "uh, ok" t=1.0,
  `user` "1234" t=1.5, `end` t=20.
  - Got: interrupts `[{t:1.0, prompt:greet_verify}, {t:1.5, prompt:retry_verify}]`, then a
    `retry_verify` prompt, and `retries` ends at 3.
  - With "Uh." in place of "uh, ok": no interrupt at 1.0, no retry_verify, and `retries` ends
    at 2.
- "ok ok" and "uh... okay" give the same result as "uh, ok".

### 3. Silence after the hours answer ends the call instead of re-prompting

SPEC.md: "On silence (`no_input` after a prompt) or no match, re-prompt; after `max_retries`
re-prompts, hand off to `front_desk`."

`hours` is a prompt that listens. The code itself lists it in `LISTENING_PROMPTS`, arms a
silence timer for it and records barge-ins over it. Yet silence after it says `goodbye` and
hangs up with outcome `completed` (line 287-288), with no re-prompt. A no-match after the same
prompt does re-prompt (`_else_no_match`, line 414-416), so the two are handled differently.

- Input: `connect` t=0, `amd` human t=0.5, `user` "1234" t=3, `dtmf` "3" t=6, `end` t=30.
  - Got: hours at 6.0, then `goodbye` at 13.0 (6 + 2 + 5), `hangup` at 15.0, outcome
    `completed`, retries 0.
  - The spec's rule calls for a re-prompt at 13.0.

(This finding rests on `hours` counting as "a prompt" in that sentence. The code treats it as one
everywhere else.)

## Open questions (spec silent)

- **Failed transfer to front_desk.** When the failed transfer was already to `front_desk`
  (agent choice, or a hand-off), the code does not try `front_desk` again. It says
  `transfer_failed` and hangs up. Example: menu `0`, transfer busy at 9.0, outcome
  `transfer_failed`. "Try `front_desk` once before giving up" can be read either way.
- **Retries per question or per call.** `max_retries` is counted per question: the count resets
  after a correct PIN and again on "yes" after hours. After hours, though, a no-match carries on
  the menu's count.
- **Wrong PINs and `retries`.** A wrong PIN re-prompts with `retry_verify`, but it does not add to
  `retries` or count toward `max_retries`. It also still re-prompts after `max_retries`
  silence/no-match re-prompts have been used up.
- **Partial or odd PIN input.** These count as a wrong PIN:
  - a keyed partial PIN followed by silence;
  - a spoken digit count that isn't 4;
  - "oh" read as 0, so "oh, it's one two three four" becomes `01234`;
  - keyed digits mixed with a spoken PIN.
- **Leftover keyed digits.** Keyed digits are kept across a low-confidence no-match re-prompt.
- **Input that decides AMD is thrown away.** The speech or key that decides `human` during
  detect is not used as the PIN. Example: "1234" at t=1 before any `amd` gives greet_verify,
  then retry_verify twice, and `verified` stays false. A filler or low-confidence utterance
  during detect also counts as "speaks first".
- **AMD `unknown` and AMD timeout.** Both are handled as human, and the timeout reports
  `amd = "unknown"`.
- **Machine with no beep.** With no beep within `beep_timeout`, the voicemail is left anyway
  (outcome `voicemail_left`). Speech during wait_beep is ignored.
- **Talking over non-listening prompts.** The caller talking over `transfer_notice`, `goodbye`,
  `transfer_failed` or `voicemail` is ignored and not recorded in `interrupts`.
- **Low-confidence speech after a prompt.** It counts as a no-match: it re-prompts and adds to
  `retries`.
- **Menu input matching nothing or several choices.** Speech that matches more than one intent
  (for example "cancel billing") is a no-match. So are DTMF keys outside 1/2/3/0.
- **Timer boundaries.** An event exactly on a deadline counts as in time. At `end`, timers due
  at or before the end time fire first. A transfer result at the same instant the transfer is
  placed is flagged `stray_transfer`. Example: transfer_notice ends at 5.5 and `transfer`
  answered at 5.5 gives `(5, stray_transfer)` and outcome `incomplete`.
- **Caller hang-up outcomes.**
  - During anything_else, the outcome is `completed`.
  - During goodbye or transfer_failed, the planned outcome stands.
  - During voicemail, wait_beep, transferring or a transfer notice, the outcome is `abandoned`.
- **Events after the call has finished.** Events after the call is done but before `end` (for
  example `user` after `hangup`) are silently ignored, with no error code, unless they are
  transfers, which give `stray_transfer`.
- **Error code precedence.** A malformed line after `end` gets `bad_json` / `bad_t` /
  `bad_type` / `bad_field` rather than `after_end`. `out_of_order` is checked only against
  accepted lines. Negative `t` and `conf` outside 0-1 are rejected. Integer DTMF digits 0-9 are
  accepted.
- **Input that is not a list.** `run_call(5)` raises `TypeError`. The spec says `lines` is a list
  of strings, so this is outside what it describes. A `str` or `bytes` input is split into lines,
  and `None` is treated as empty.
- **`summary` with no errors.** It prints no `errors:` line, and shows `-` for a missing `amd` /
  `ended_at`. The spec's example always has errors.

## Checked and consistent

- `summary` on a log rebuilt from the spec's example reproduces the example's text exactly.
- 30,000 random fuzzed logs, with random parameters, produced no crash other than finding 1.
