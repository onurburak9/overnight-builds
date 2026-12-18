# REVIEW: turn_replay.py against SPEC.md

Reviewer read only SPEC.md and turn_replay.py. Every input below was run against the module
(`J(**k)` means `json.dumps(k)`). Most severe first.

## 1. Crash: `replay` does not validate its own keyword settings ("never crash")
Spec: "Logs are messy: never crash". The four settings passed to `replay()` are used unchecked;
only `config` events are validated.
```python
replay([J(t=0,type="vad",speaking=True), J(t=1,type="vad",speaking=False), J(t=5,type="end")],
       max_wait="x")             # TypeError: int + str in _reply_deadline
replay([J(t=0,type="vad",speaking=True), J(t=0.5,type="stt",text="Hi.",final=True),
        J(t=1,type="vad",speaking=False), J(t=2,type="end")], min_silence=None)   # TypeError
```
A later `config` event would also crash comparing `min_silence > slow_silence` with bad base
values. Arguably the caller's fault rather than the log's, but nothing guards it and nothing
records it.

## 2. A rejected tool line still moves the clock and fires timers
In `line()`, `self.clock = t` and `_fire_timers(t)` run before `_check_tool`, so a `stray_tool` or
`bad_tool` line changes state, while every other error code does not.
```python
replay([J(t=0,type="vad",speaking=True),
        J(t=100,type="tool",name="x",phase="start"),   # stray_tool, but clock is now 100
        J(t=1,type="vad",speaking=False),               # out_of_order
        J(t=5,type="end")])                              # out_of_order
# errors [(2,'stray_tool'),(3,'out_of_order'),(4,'out_of_order')]; turn 1 never ends; end None
```
One bad tool line can throw away the rest of the log. With a time-ordered bad line it can also
fire a reply or interrupt early. Expected: an errored line has no effect.

## 3. Floating-point boundary makes reply and interrupt timing inconsistent
Deadlines are compared without rounding, while the boundary is otherwise inclusive (`<=`, so an
event exactly at the deadline lets the reply fire first).
```python
# exact: user_end 1.0 + 0.5 = 1.5, vad at 1.5 -> turn 1 replied at 1.5, turn 2 opens
# float: user_end 0.1 + 0.2 = 0.30000000000000004
replay([J(t=0,type="vad",speaking=True), J(t=0.05,type="stt",text="Hi.",final=True),
        J(t=0.1,type="vad",speaking=False), J(t=0.3,type="vad",speaking=True),
        J(t=5,type="end")], min_silence=0.2)
# -> only one turn, reply_at None: the resumed speech is merged into turn 1
```
The same applies to `overlap_start + interrupt_min`. Expected: an epsilon or rounded comparison.

## 4. Pending reply never fires when the log has no `end` and no later event
Timers fire only when a later line arrives. `finish()` does not run them.
```python
replay([J(t=0,type="vad",speaking=True), J(t=0.5,type="stt",text="Hi.",final=True),
        J(t=1,type="vad",speaking=False)])   # reply_at None (expected arguably 1.5)
```
The spec allows `"end": None`, so logs without `end` are expected. Whether a reply after the last
event should count is unspecified. With `end` at t, cutting off deadlines after t is reasonable.

## 5. Agent audio is credited to the previous replied turn, giving a false latency
`audio_owner = last_replied` when audio starts, even while a newer user turn is open.
```python
replay([J(t=0,type="vad",speaking=True), J(t=0.5,type="stt",text="Hi.",final=True),
        J(t=1,type="vad",speaking=False), J(t=2,type="vad",speaking=True),
        J(t=20,type="agent_audio",playing=True), J(t=30,type="end")])
# turn 1 first_audio 20, latency 19; turn 2 latency None
```
A turn that got no audio collects audio meant for later turns. That inflates p50/p90/max.

## 6. Transcripts that arrive after the reply are dropped silently
Once a turn replies, `open_turn` is None and every `stt` is ignored (no error, no text).
```python
replay([J(t=0,type="vad",speaking=True), J(t=1,type="vad",speaking=False),
        J(t=4.5,type="stt",text="Hello there.",final=True), J(t=6,type="end")])
# turn 1 text "" reply_at 4.0
```
`stt` before any `vad speaking:true` is dropped the same way. For a debugging tool, losing the
turn's text with no error code is surprising.

## 7. "Says something real" while the agent talks is missed when no user turn is open
The stt-interrupt path only runs when `open_turn` exists. A final transcript without a VAD start
(VAD missed the speech) never interrupts:
```python
replay([J(t=0,type="vad",speaking=True), J(t=0.5,type="stt",text="Hi.",final=True),
        J(t=1,type="vad",speaking=False), J(t=2,type="agent_audio",playing=True),
        J(t=2.5,type="stt",text="stop that",final=True), J(t=5,type="end")])
# interrupts []
```

## 8. Interrupt with `"turn": None`
Spec: an interrupt is `{"at": t, "turn": n}`. If the user talks over audio that started before
any reply (a greeting), the code emits `turn: None`.
```python
replay([J(t=0,type="agent_audio",playing=True), J(t=0.1,type="vad",speaking=True),
        J(t=1,type="vad",speaking=False), J(t=5,type="end")])
# interrupts [{'at': 0.4, 'turn': None}]
```
It also reads `turn` as the turn whose reply was cut off, not the user's interrupting turn. The
spec example (turn 1 int=yes) fits that reading, but it is not stated.

## 9. Backchannel list goes beyond the spec and tokenises naively
Spec names only "yeah" / "ok". The code also ignores "yes", "right", "sure", "okay", "hmm" and
others. "yes" or "right" can be a real answer. Multi-word fillers are not recognised: "uh huh"
(space) counts as a real interrupt, while "uh-huh" does not.
```python
... J(t=2.5,type="vad",speaking=True), J(t=2.6,type="stt",text="uh huh",final=True) ...
# interrupts [{'at': 2.6, 'turn': 1}]
```
An empty final also counts as backchannel (`all([])` is True). That is probably right.

## 10. Interrupt-duration boundary is inclusive
Overlap of exactly `interrupt_min` counts: user speaks 2.5 to 2.8 over audio with
`interrupt_min=0.3` gives an interrupt at 2.8. "Long enough" is ambiguous, so `>=` vs `>` is
undecided. See also item 3.

## 11. Error-code precedence is unspecified, and the code picks one order
The order is bad_json, then bad_t, then bad_type, then after_end, then out_of_order, then
bad_field, bad_config, bad_tool/stray_tool.
- Lines after `end` that are also malformed get bad_json, bad_type or bad_t, not after_end:
  `[J(t=0,type="end"), "nope", J(t=1,type="bogus"), J(t=-1,type="vad",speaking=True)]` gives
  `[(2,'bad_json'),(3,'bad_type'),(4,'bad_t')]`.
- An out-of-order line with bad fields reports out_of_order.
- A tool with a non-string `phase` gives bad_field, but `phase:"begin"` gives bad_tool.
- A duplicate `start` of an open tool name gives bad_tool. A start before any reply gives
  stray_tool.

## 12. Silent no-ops instead of errors for state-inconsistent events
Repeated `vad speaking:true`, `vad speaking:false` when not speaking, and duplicate
`agent_audio` on/off are all ignored with no error code. Empty `config` `{}` is accepted. Any
unknown key in `config` makes the whole line bad_config. The spec does not say which is wanted.

## 13. Tool attribution
A tool goes to `last_replied`, even if a newer user turn is already open. Two concurrent calls
with the same name cannot be tracked (the second is bad_tool). Tools still open at the end are
closed at `end` or at the last clock. Per item 2, that clock can come from a rejected line.

## 14. Turn-end rules: details the spec leaves open
- With no stt at all, the code waits `max_wait`. The spec only names the partial case.
- If the last final was empty after an earlier "Hi.", the code uses slow_silence.
- A closing quote after the period (`Done.”`) counts as unfinished.
- A partial after a final switches to max_wait. That is sensible, but it is a choice.
- A `config` line or a late stt after user_end pushes the reply to at least that event's time
  (`floor`). That is reasonable, but not in the spec.

## 15. Lines with a byte-order mark are bad_json
`"\ufeff" + J(t=0,type="end")` gives `[(1,'bad_json')]`. `strip()` does not remove a BOM.

## 16. `report` details
- The percentile method is not in the spec. The code uses nearest-rank (p90 of 2 values is the
  max).
- Columns overflow for large values: tool_time 123.4567 prints `123.457` and shifts the row.
- `.3f` rounds half-even on the binary value: latency 0.9125 prints 0.912.
- Rows are right-stripped and the output ends with "\n". Whether a trailing newline is wanted is
  not specified.
- `report` crashes on a malformed result, for example an error entry `(1,'a','b')`
  (ValueError). This matters only if "never crash" covers `report`.
- The header row and the two sample rows match the spec layout exactly when checked by hand.
