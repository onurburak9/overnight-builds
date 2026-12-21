# REVIEW: turn_replay.py against SPEC.md

Reviewer read only SPEC.md and turn_replay.py. No code was changed. Each item was checked by
running `replay`/`report` on the input shown, unless marked "not run".

Most severe first.

## 1. `replay` raises OverflowError on very large integer numbers (API: "never raises"; P3, C1)

P3 accepts any finite `int` for `t`, and `is_num` deliberately accepts huge ints (it catches the
OverflowError from `math.isfinite`). But later arithmetic mixes that int with float parameters
(`vad_off + sil`, `max(vad_on, play_start) + interrupt_min`, `vad_off + max_wait`), and Python
cannot convert the int to float, so `replay` crashes.

With H written out as a literal 401-digit int (10**400):
```
{"t":H,"type":"vad","speaking":true}
{"t":H,"type":"vad","speaking":false}
{"t":H,"type":"stt","text":"hi.","final":true}
```
Result: `OverflowError: int too large to convert to float`. The same happens with a valid first
`config` such as `{"t":0,"type":"config","max_wait":H}` followed by
`{"t":1,"type":"stt","text":"hi","final":false}`. The spec says `replay` never raises for bad
log content; such a value is either valid (then it must not crash) or should be rejected. Even
if `replay` survived, `report` would also raise formatting such a value with `.3f`.

## 2. Turn text with embedded newlines breaks the fixed report format (O2, O4)

Finals are only stripped at the ends, so a JSON `\n` inside the text survives into the turn text
and into the report row, splitting it over two lines.

```
{"t":0,"type":"stt","text":"a\nb.","final":true}
{"t":1,"type":"end"}
```
Report row comes out as ` 1     0.500        -  0.000  no   a` followed by a stray line `b.`.
The spec does not say how to handle this, so it may be spec-conformant, but the output no longer
has one line per turn. Spec gap rather than a clear bug.

## 3. Float rounding in due-time comparisons (R2, R4, T1) - possible divergence

Due times are computed with float addition and compared with `<=`. A hand calculation of the
spec gives a reply that the code does not produce:

```
{"t":0,"type":"config","min_silence":0.2}
{"t":0.1,"type":"vad","speaking":true}
{"t":0.1,"type":"vad","speaking":false}
{"t":0.1,"type":"stt","text":"x.","final":true}
{"t":0.3,"type":"end"}
```
By the spec the reply is due at 0.1 + 0.2 = 0.3 and `end` at 0.3 should fire it. The code
computes 0.30000000000000004 > 0.3, so `turns` is empty. The spec does not say whether exact or
float arithmetic is meant; flagging as ambiguous.

## 4. Turn `reply_at` can go backwards across turns (R4 partial case) - spec-literal but odd

```
{"t":5,"type":"stt","text":"a.","final":true}
{"t":10,"type":"stt","text":"b","final":false}
```
Turn 1 fires at 5 (R4, `user_end` 0). The partial at 10 makes an R3 reply due at 0 + 3.0 = 3,
which R4 says fires at its due time, so turn 2 has `reply_at` 3.0 < turn 1's 5. The code follows
the spec literally; it is listed because a reader (or test) expecting monotonic `reply_at` would
see this as a bug. No change needed unless the spec meant otherwise.

## 5. Non-str lines crash (API: `lines` is a list of strings)

`replay([b'{"t":0,"type":"end"}'])` raises `TypeError` in `line.startswith("#")`. Outside the
spec's stated input type, so low severity.

## 6. Python's notion of whitespace is wider than JSON/ASCII (P1, W1) - minor ambiguity

`str.strip()` and `str.split()` treat characters such as U+00A0 and U+001F as whitespace.
E.g. during playback, `{"t":1,"type":"stt","text":"no\u001fno","final":true}` counts as two
content words and fires an interrupt (checked: `[{'at': 1, 'turn': None}]`). A line wrapped in
U+00A0 is accepted rather than giving `bad_json`. The spec just says "whitespace", so this is a
reading choice, not a clear violation.

## Clauses checked with no difference found

P1, P2 (non-object -> `bad_json`, NaN/Infinity -> `bad_t`), P3 (bool/NaN/negative/missing `t`,
`t` before `type`), P4 (bool not 0/1, non-empty `name`, `phase` values), P5, P6 (after_end checked
before out_of_order, after other P errors), P7, C1 (first accepted event counts G3-error tools;
bad_config after P5; no partial apply; a bad config does not consume the "first" slot), T1
(interrupt first on ties, recomputed after each firing, fire before and after), T2, W1, U1, U2,
R2, R3, R4 (final fires at `t`; partial fires at past due time), R5, R6, G1-G5, B0-B4, B6, E1,
O1, O3-O7 (nearest-rank uses exact integer ceil).
