# REVIEW: turn_replay.py against SPEC.md

Scope: only SPEC.md and turn_replay.py were read. No code was changed. Inputs below were run with
`python3 -I` against the module as it is.

## Contradictions (most severe first)

### 1. `replay` crashes on an integer that is too large for a float (in `t` or in a config setting)

Spec sentence broken: "Logs are messy: never crash; record bad lines as `(line_number, code)` with codes ..."

`_is_num` calls `math.isfinite(v)` on a JSON integer. Python's `json` turns a long run of digits
into an unbounded `int`, and `math.isfinite` raises `OverflowError` for an int above about 1.8e308.
`replay` does not catch this, so it crashes when it should record `bad_t` / `bad_config`.

Concrete input (one line each, a 1 followed by 400 zeros):

```
{"t": 1000...000, "type": "end"}
```
-> `OverflowError: int too large to convert to float` (expected: `(1, "bad_t")`, or similar).

```
{"t": 0, "type": "config", "max_wait": 1000...000}
```
-> same `OverflowError` (expected: a recorded error such as `bad_config`).

### 2. An empty (or whitespace-only) final transcript is not treated as the "last final transcript"

Spec sentence broken: "reply after a short silence if their last final transcript looks finished
(ends in `.`, `?` or `!`), a longer one if not, and if we only have a partial transcript, wait up to
`max_wait`."

The code drops a final whose stripped text is empty (`if txt: p.finals.append(txt)`), so it never
becomes the "last final transcript". Two effects:

a) Only an empty final, no partials: the spec's "a longer one if not" (`slow_silence`) applies,
since there is a final transcript and it does not end in `.`, `?` or `!`; nor is it the case
"we only have a partial transcript". The code waits `max_wait` instead.

```
{"t":0,"type":"vad","speaking":true}
{"t":1,"type":"vad","speaking":false}
{"t":1.1,"type":"stt","text":"","final":true}
{"t":2.3,"type":"agent_audio","playing":false}
{"t":5,"type":"end"}
```
Code: `reply_at` = 4.0 (1 + max_wait 3.0). Spec: last final is "" and does not look finished, so
the wait is `slow_silence` and the reply is due at 2.2 (seen at the 2.3 event).

b) An earlier finished final followed by an empty final: the last final is the empty one, so the
spec gives the longer wait. The code still uses the earlier "Hi." and gives the short one.

```
{"t":0,"type":"vad","speaking":true}
{"t":0.5,"type":"stt","text":"Hi.","final":true}
{"t":0.9,"type":"stt","text":" ","final":true}
{"t":1,"type":"vad","speaking":false}
{"t":5,"type":"end"}
```
Code: `reply_at` = 1.5 (min_silence). Spec reading: 2.2 (slow_silence).

(Severity is moderate. This depends on counting an empty final event as a "final transcript",
which the spec's wording supports but does not spell out.)

### 3. `latency` is not exactly `first_audio - user_end` (low severity)

Spec sentence broken: "A turn is a dict with ... `latency` (`first_audio - user_end`) ..."

`as_dict` rounds every time value to 9 decimals with `_r`, so the returned `latency` is not equal
to the returned `first_audio - user_end`.

```
{"t":0,"type":"vad","speaking":true}
{"t":0.6,"type":"stt","text":"Hi.","final":true}
{"t":0.788,"type":"vad","speaking":false}
{"t":1.7,"type":"agent_audio","playing":true}
{"t":5,"type":"end"}
```
Returned: `first_audio` 1.7, `user_end` 0.788, `latency` 0.912, while `1.7 - 0.788` is
0.9119999999999999, so `turn["latency"] == turn["first_audio"] - turn["user_end"]` is False.
This is a float-representation difference only. The report output is not affected.

## Open questions (spec silent)

- Line numbering: are line numbers 1-based? Do blank and `#` lines count? The code says 1-based, counting every line.
- When one line has several faults, which code wins (for example, out of order and also a bad field)? Does `after_end` come before `bad_t`?
- Is the `end` time on its own a `bad_t`, and is a negative `t` valid? Are equal timestamps in order?
- What counts as `bad_field` for each type, for example an empty tool name, or extra or missing fields?
- What makes a config `bad_config`? The code requires every setting to be > 0, finite, and in the order min_silence <= slow_silence <= max_wait. It rejects the whole event if one field is bad.
- What `stray_tool` and `bad_tool` mean exactly, for example a tool before any turn, an end with no start, or a second start with the same name.
- When a turn starts and ends, whether speech that resumes before the reply joins the same turn, and which vad event sets `user_end`.
- The wait when there is no transcript at all: the code uses `max_wait`. Also whether the reply may come before a transcript that arrives late.
- When the reply "fires": the code needs an observed event at or after the deadline, and otherwise leaves `reply_at` as None.
- `stt` events with no turn waiting for a reply (before any speech, or after the reply fired): the code drops them without recording an error.
- Turn `text` when there are several finals, or only partials.
- Which agent audio counts as `first_audio`. The code takes only a not-playing to playing change at or after `reply_at`. Audio already playing when the reply fires, or audio that starts before `reply_at`, gives `latency` None.
- Interrupt details:
  - whether the agent starting to talk over a user who is already speaking counts;
  - whether overlap is added up across several speech segments;
  - which words count as backchannel;
  - whether a non-backchannel final that comes after the turn's reply still counts;
  - what `at` is;
  - which turn is the "interrupted" one;
  - `turn: None` when no turn had a reply.
- Tool attribution to "the latest turn", and how a tool still open at `end` is handled.
- Which percentile method is used for p50/p90, and what the latency line shows when no turn has a latency.
- Whether the `errors:` section is printed when there are no errors.
- Report layout when a value is wider than its column (a large `reply_at`, turn numbers of 100 or more) or when the text contains a newline.
- How `report` behaves on input that `replay` did not produce.
- Rounding of values in the returned dict, beyond the latency definition covered in finding 3.
