# Spec T5: turn_replay

Write a single Python 3 module `turn_replay.py` (standard library only). It replays a voice
agent's event log (JSON Lines), decides when the user's turns end and when the user barges in
over the agent, measures each turn's latency, and prints a fixed-format text report.

## API

```python
def replay(lines, min_silence=0.5, slow_silence=1.2, max_wait=3.0, interrupt_min=0.3) -> dict: ...
def report(result: dict) -> str: ...
```

`lines` is a list of strings, one per line of the log (a line may or may not end with `\n`).
`replay` never raises for bad log content: bad lines are recorded as errors and skipped.

## Reading the log

- Line numbers start at 1 and count every line, blank ones included. Each line is stripped of
  surrounding whitespace. An empty line, or one whose first character after stripping is `#`,
  is skipped silently (no error). (P1)
- Every other line must be a JSON object, parsed with Python's `json.loads` defaults (so the
  literals `NaN` and `Infinity` parse, and are then rejected by P3; with duplicate keys the last
  one wins). If it does not parse, or parses to something
  that is not an object, the error is `bad_json`. (P2)
- The object must have a key `t` whose value is a number (`int` or `float`, but not `bool`, and
  not NaN or infinite) and `>= 0`; otherwise the error is `bad_t`. It must have a key `type`
  whose value is one of the event types below; otherwise the error is `bad_type`. Check `t`
  before `type`: a line with both wrong gets `bad_t`. (P3)
- Each event type has required fields (below). A missing field, or a field of the wrong JSON
  type, gives `bad_field`. Booleans must be JSON `true`/`false` (not 0/1). Extra keys are
  ignored. (P4)
- An event's `t` must be `>=` the `t` of the last accepted event; otherwise the error is
  `out_of_order`. Equal times are allowed and are handled in file order. (P5)
- After an accepted `end` event, every later line that would otherwise be accepted gets the error
  `after_end` (blank and `#` lines are still skipped; a line that is bad for another reason gets
  that other error). (P6)
- Checks happen in this order: P2, P3, P4, P6, P5. A line with an error changes nothing else:
  it is not an event, it does not move time, and it fires no timers. Errors are recorded as
  `(line_number, code)` tuples in line order. (P7)

## Event types and fields

| type | fields |
| --- | --- |
| `vad` | `speaking` (bool): the user's voice activity detector |
| `stt` | `text` (string), `final` (bool): a transcript, partial or final |
| `agent_audio` | `playing` (bool): the agent's audio playback starts or stops |
| `tool` | `name` (non-empty string), `phase` (`"start"` or `"end"`) |
| `config` | none required; see C1 |
| `end` | none |

## Config

- A `config` event may set any of `min_silence`, `slow_silence`, `max_wait`, `interrupt_min`
  to a finite number `> 0` (not bool), overriding the function arguments from then on. It is only
  allowed as the first accepted event of the log (a `tool` line that got a G3 error is an
  accepted event). A `config` that is not the first accepted
  event, or that has a key other than `t`, `type` and those four, or a value that is not a
  number `> 0`, gets the error `bad_config` and changes nothing (no partial apply). This check
  comes after P5. A `bad_config` line is an error line like the P errors (P7): it is not an
  accepted event, so a valid `config` may still follow it as the first accepted event. (C1)

## Timers

- Two kinds of timer exist: a reply timer (R2, R3) and an interrupt timer (B1). Before an
  accepted event at time `t` is handled, every timer due at or before `t` fires, in time order;
  at equal due times the interrupt fires first. Firing one timer can change whether the other is
  due (both are computed again after each firing). After the event is handled, timers due at or
  before `t` fire again. (T1)
- The log has no clock of its own: time only moves with accepted events. Timers due after the
  last accepted event never fire, unless an `end` event moves time to its `t` (T1 applies to
  it like to any event). (T2)

## Words

- The words of a text are its whitespace-separated pieces, lowercased, with the characters
  `, . ? !` stripped from both ends; empty pieces are dropped. Backchannel words: `yeah`,
  `uh-huh`, `mm-hmm`, `ok`, `okay`, `right`, `sure`. Content words are the other words. (W1)

## User turns

- VAD starts as not speaking with `vad_off` = 0. `vad` with the value it already has is ignored
  (it changes no time). (U1)
- The buffer holds the final transcripts received since the last reply, each stripped of
  surrounding whitespace; an empty final adds nothing to the buffer (but still clears the
  pending partial). The latest partial since the last final or
  reply is the pending partial; a final clears it. (U2)
- When VAD is off and the buffer is not empty, a reply is due at `vad_off + silence`, where
  `silence` is `min_silence` if the last final in the buffer ends with `.`, `?` or `!`, else
  `slow_silence`. (R2)
- When VAD is off, the buffer is empty, and the pending partial has at least one word (W1), a
  reply is due at `vad_off + max_wait`; its text is the partial, stripped. (R3)
- If a final is handled while VAD is off and the reply due time is already at or before the
  event's `t`, the reply fires at `t`. A partial never does this: if a partial makes an R3
  reply due at a time already past, that reply fires at its due time (`reply_at < t`). (R4)
- VAD turning on cancels the reply timer (buffer and partial are kept; the timer is computed
  again from the next VAD off). (R5)
- A reply's text is the buffer's finals joined with single spaces (or the partial, for R3).
  When a reply fires, a new turn is created and the buffer and pending partial are cleared. (R6)

## Turns and the agent

Each reply creates a turn dict with these keys:

- `n`: 1, 2, 3, ... in reply order. `text`: the reply text. `reply_at`: the time the reply
  fired. `user_end`: the `vad_off` value the reply was timed from (R2, R3, and also R4). (G1)
- `first_audio`: the `t` of the first `agent_audio` with `playing: true` that starts a playback
  (agent audio was not already playing) at or after `reply_at`, while this is still the latest
  turn. `None` if there is none. `latency`: `first_audio - user_end`, or `None`. (G2)
- `tools` (list of names, in the order they started) and `tool_time` (float, starts `0.0`):
  a `tool` event belongs to the latest turn if there is a turn and its `first_audio` is
  `None`; otherwise its error is `stray_tool`. A `start` for a name already open in that turn,
  or an `end` for a name not open, gets `bad_tool`. Each `end` adds `end_t - start_t` to
  `tool_time`. A name may run again after it ended (it then appears twice in `tools`). When a
  new turn is created, tools still open in the previous turn are dropped (they add nothing). (G3)
- When a turn's `first_audio` is set, every tool still open in it is closed at that time (its
  time is added). Tools still open at the end of the log add nothing. (G4)
- `interrupted`: `False` until an interrupt hits a playback that this turn's `first_audio`
  started (B6). (G5)

Errors from G3 are recorded like P errors, and the line changes nothing else (it does still move
time and fire timers, since it is an accepted event).

## Barge-in

- Agent audio starts as not playing. `agent_audio` with the value it already has is ignored.
  (B0)
- While agent audio is playing and no interrupt has fired in this playback:
  - If VAD is on, an interrupt is due at `max(vad_on_time, playback_start) + interrupt_min`.
    VAD going off, or playback stopping, before then cancels it. (B1)
  - A transcript (partial or final) with at least 2 content words (counting repeats: `no, no`
    has 2) fires an interrupt at the
    event's `t`, and the transcript is then handled as normal user speech (U2, R4). (B2)
  - Any other transcript is ignored: it is not added to the buffer and does not replace the
    pending partial. (B3)
- At most one interrupt fires per playback. After it, until playback stops, transcripts are
  handled normally. A new playback can be interrupted again. (B4)
- Interrupts are recorded in `result["interrupts"]` as dicts `{"at": time, "turn": n}`, where
  `n` is the turn whose `first_audio` started this playback, or `None` if the playback started
  no turn's `first_audio`. (B6)

## End

- An `end` event fires timers as in T1, then sets `result["end"]` to its `t`. Without an
  accepted `end`, `result["end"]` is `None`. (E1)

## Result

`replay` returns `{"turns": [...], "interrupts": [...], "errors": [...], "end": ...}` with the
turn dicts in `n` order, interrupts in time order (at equal times, in the order they fired), and
errors as `(line_number, code)` tuples sorted by line number. (O1)

## Report

`report(result)` returns this text, every line ending with `\n` (O2):

```
TURN REPORT
turns: 2  interrupts: 1  errors: 1
 #  reply_at  latency  tools  int  text
 1     1.700    0.912  0.250  yes  What time is it?
 2     6.000        -  0.000  no   ok
latency p50: 0.912  p90: 0.912  max: 0.912
errors:
  line 3: bad_json
```

- Line 2 counts `result["turns"]`, `result["interrupts"]` and `result["errors"]`. (O3)
- The column header line is exactly as shown. Each turn row is
  `f"{n:>2}  {reply_at:>8.3f}  {latency_field:>7}  {tool_time:>5.3f}  {int_field}  {text_field}"`,
  where `latency_field` is `f"{latency:.3f}"` or `-` if `None`, `int_field` is `yes` or `no `
  (with a trailing space, so the text column lines up), and `text_field` is the text, or its
  first 27 characters followed by `...` if it is longer than 30 characters. (O4)
- The latency line uses only turns whose latency is not `None`, sorted ascending. `pK` is the
  nearest-rank percentile: the value at 1-based position `ceil(K / 100 * count)`. `max` is the
  largest. Each is formatted `.3f`. With no latencies the line is
  `latency p50: -  p90: -  max: -`. (O5)
- With no errors the last line is `errors: none`. Otherwise `errors:` and then one line per
  error, `  line <number>: <code>`, in result order. (O6)
- With no turns, the header line is still printed and no rows follow it. (O7)
