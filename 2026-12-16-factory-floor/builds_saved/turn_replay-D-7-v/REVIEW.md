# REVIEW: turn_replay.py against SPEC.md

Scope: only places where the code contradicts a sentence SPEC.md actually contains. Ordered most
severe first. Each finding was reproduced by running `replay` on the input shown.

## Contradictions

### 1. Crash on an integer too large for a float (in `t` or in a config value)

SPEC.md: "Logs are messy: never crash; record bad lines as `(line_number, code)` ..."

`_num` calls `math.isfinite(x)` on a parsed JSON int. Python's `json` parses `1` followed by 400
zeros as an exact int, and `math.isfinite` on it raises `OverflowError`, which nothing catches.

- Input: `['{"t": 1000...0 (1 followed by 400 zeros), "type": "end"}']`
  Result: `OverflowError: int too large to convert to float` from `replay`. Expected: no crash,
  line recorded as an error (e.g. `(1, "bad_t")`).
- Same crash through a config value:
  `['{"t": 1, "type": "config", "max_wait": 1000...0 (400 zeros)}']` raises `OverflowError`
  instead of recording a bad line.

### 2. A second, long overlap within the same user turn is never counted as an interrupt

SPEC.md: "If the user talks over the agent for long enough, or says something real (not just
"yeah" / "ok"), count an interrupt."

An overlap episode is created only when `st["ep"] is None`. After a short first overlap ends,
the episode is kept (inactive) while the same user turn is still open, so a later overlap in that
turn starts no new episode and `close_overlap` returns early because the episode is not active.

Input (defaults, `interrupt_min=0.3`):
```
{"t": 0,   "type": "agent_audio", "playing": true}
{"t": 1.0, "type": "vad", "speaking": true}
{"t": 1.2, "type": "vad", "speaking": false}
{"t": 1.3, "type": "vad", "speaking": true}
{"t": 2.0, "type": "vad", "speaking": false}
{"t": 2.1, "type": "stt", "text": "yeah", "final": true}
{"t": 5,   "type": "end"}
```
The user talks over still-playing agent audio for 0.7 s (1.3 to 2.0), well over `interrupt_min`,
yet `interrupts` is `[]`.

### 3. A trailing partial overrides a finished final transcript, so `max_wait` is used

SPEC.md: "after the user stops speaking, reply after a short silence if their last final
transcript looks finished (ends in `.`, `?` or `!`), a longer one if not, and if we only have a
partial transcript, wait up to `max_wait`."

`deadline_for` picks `max_wait` whenever the most recent stt event was a partial
(`last_kind == "partial"`), even when the turn already has a final transcript. The spec reserves
`max_wait` for the case where we *only* have a partial; with a final present, the last final
decides between the short and long silence.

Input (defaults):
```
{"t": 1,   "type": "vad", "speaking": true}
{"t": 1.5, "type": "stt", "text": "Hello there.", "final": true}
{"t": 1.8, "type": "stt", "text": "and", "final": false}
{"t": 2,   "type": "vad", "speaking": false}
{"t": 9,   "type": "end"}
```
Code gives `reply_at` 5.0 (2 + `max_wait`). By the spec sentence the last final ("Hello there.")
looks finished, so 2.5 (2 + `min_silence`). (Severity lower: one could read "only have a partial"
as "the newest thing is a partial", but the sentence's wording points the other way.)

## Open questions (spec silent)

- Which code a line gets when several apply (e.g. a malformed line after `end` gets `bad_json`,
  not `after_end`; a bad-`t` line after `end` gets `bad_t`).
- Whether negative `t` is bad (`bad_t`) and whether equal timestamps count as in order.
- What makes a `config` line bad: unknown keys, zero/negative values, empty config; and whether a
  config change re-times a reply decision already pending.
- Whether `replay`'s own keyword arguments are validated.
- What counts as "something real": the backchannel word list (it includes "yes", "right",
  "sure", "cool", "got", "it", ...), whether partial transcripts count, and whether real speech
  counts when there was no VAD overlap (e.g. the agent started playing while the user was already
  speaking).
- Whether the agent starting audio while the user is already speaking counts as the user "talking
  over" the agent.
- Which turn an interrupt belongs to and is marked `interrupted` (code: the turn whose reply audio
  was playing); what `"turn"` is when agent audio played with no replied turn (code: `None`); and
  what `"at"` is (code: overlap start).
- Which turn a tool is charged to (code: the most recently replied turn, else the open turn, so a
  tool started while the user builds turn n+1 goes to turn n); overlapping tools summed; tools
  still open at the end charged up to the end time; tool time lost on turns with no transcript.
- Whether a user turn with VAD but no transcript is a turn (code: dropped).
- Where the `max_wait` window starts, and whether `reply_at` may be earlier than the stt event that
  made it due (code: a final arriving late can yield a `reply_at` before that final's own `t`).
- Late stt for a turn already replied to, stt with no open turn, empty-text stt, and repeated
  `vad`/`agent_audio` states (all silently ignored).
- How `first_audio` is found when audio is already playing at reply time, or when audio starts
  before `reply_at`.
- What `text` is for multiple finals (code: joined with spaces) and turns not yet replied by the
  end (code: `reply_at` None).
- Line numbering base and whether blank/comment lines count (code: 1-based, every line counted).
- How p50/p90 are computed (code: nearest-rank) and how columns behave when values are wider than
  the example.
