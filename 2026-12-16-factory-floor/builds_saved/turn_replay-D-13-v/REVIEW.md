# Review of turn_replay.py against SPEC.md

Reviewed only SPEC.md and turn_replay.py. Each example below was run against the module. Helper
notation: `vad(t, s)`, `stt(t, text, final)`, `audio(t, playing)`, `end(t)` are the matching JSON
lines; settings are the defaults (0.5 / 1.2 / 3.0 / 0.3).

## Contradictions (most severe first)

### 1. A finished final transcript followed by a partial waits `max_wait`, not the short silence

> "after the user stops speaking, reply after a short silence if their last final transcript looks
> finished (ends in `.`, `?` or `!`), a longer one if not, and if we only have a partial
> transcript, wait up to `max_wait`."

`compute_deadline` uses `max_wait` whenever any partial is pending (`if p.partial or not p.finals`),
even when a final transcript exists. The spec reserves `max_wait` for the case where we *only* have
a partial; with a final present, the last final decides.

Input: `vad(0,true)`, `stt(0.8,"What time is it?",true)`, `stt(0.9,"uh",false)`, `vad(1.0,false)`,
`end(10)`. The last final ends in `?`, so the reply should come at 1.0 + 0.5 = 1.5. The code gives
`reply_at` 4.0 (1.0 + `max_wait`).

### 2. A very short overlap with the agent counts as an interrupt

> "If the user talks over the agent for long enough, or says something real (not just "yeah" /
> "ok"), count an interrupt."

The duration check measures from the start of the user's speech segment to now, and never looks at
whether the agent is still playing. So the length of the *user's speech* is compared to
`interrupt_min`, not the length of the overlap with the agent.

Input: `vad(0,true)`, `stt(0.5,"Hi.",true)`, `vad(1,false)`, `audio(2,true)`, `vad(2.5,true)`,
`audio(2.51,false)`, `vad(3.5,false)`, `stt(3.6,"yeah",true)`, `end(10)`. The user overlaps the
agent for 0.01 s and says only "yeah". The code reports `interrupts: [{"at": 2.5, "turn": 1}]`.

### 3. Long talk-over is missed when the user started speaking just before the agent

> "If the user talks over the agent for long enough ... count an interrupt."

A barge-in is only recognised if the `vad speaking:true` arrives while agent audio is already
playing. When the agent starts playing while the user is already speaking, the overlap is never
counted, however long it lasts.

Input: `vad(0,true)`, `stt(0.5,"Hi.",true)`, `vad(1,false)`, `vad(1.9,true)`, `audio(2,true)`,
`vad(4,false)`, `stt(4.1,"Hello there",true)`, `end(10)`. The user talks over the agent for 2 s
(and says something real). The code reports `interrupts: []`.

### 4. Real words said after the overlap ended still count as an interrupt

> "If the user ... says something real (not just "yeah" / "ok"), count an interrupt."

Read together with "talks over the agent", the real words are those said over the agent. The code
remembers the first barge-in for the whole pending turn (`barge_turn`) and counts any later
non-backchannel final, even from a later speech segment when the agent was silent.

Input: `vad(0,true)`, `stt(0.5,"Hi.",true)`, `vad(1,false)`, `audio(2,true)`, `vad(2.1,true)`,
`vad(2.2,false)`, `audio(2.3,false)`, `stt(2.4,"yeah",true)`, `vad(2.6,true)`, `vad(3.5,false)`,
`stt(3.6,"Book a table.",true)`, `end(10)`. The overlap was 0.1 s of "yeah"; "Book a table." was
said after the agent stopped. The code reports `interrupts: [{"at": 2.1, "turn": 1}]`.

### 5. Real words over the agent are not counted when their final arrives after the reply was decided

> "If the user ... says something real (not just "yeah" / "ok"), count an interrupt."

A final that arrives after the pending turn has been decided is only appended to that turn's text;
the interrupt check is skipped.

Input: `vad(0,true)`, `stt(0.5,"Hi.",true)`, `vad(1,false)`, `audio(2,true)`, `vad(2.1,true)`,
`vad(2.2,false)`, `stt(2.25,"Yeah.",true)`, `stt(3.0,"Cancel my order",true)`, `end(10)`. Turn 2's
text becomes "Yeah. Cancel my order", but `interrupts: []`.

## Checked and consistent

- `report` reproduces the example layout in SPEC.md exactly (verified byte for byte, given the
  example's values).
- Return keys of `replay`, turn keys, interrupt shape, error tuple shape and the nine error codes.
- Blank lines and `#` comments are skipped; no input line made `replay` raise.

## Open questions (spec silent)

- What counts as "something real": the code's backchannel list goes well beyond "yeah"/"ok"
  (e.g. "yes", "right", "sure", "cool", "um"); empty text counts as backchannel; partial (non-final)
  transcripts never count.
- What the delay is when the user stops speaking with no transcript at all (code: `max_wait`).
- Whether a final arriving later than `user_end + delay` replies at that moment (code: yes).
- Whether a turn can be interrupted more than once (code: once per turn) and which time `at` holds
  (code: start of the first barge-in segment).
- Which turn owns a tool (code: last decided turn, else last turn), whether a tool may start before
  any turn exists (code: `stray_tool`), whether duplicate open names are `stray_tool`, and whether
  open tools at end of log are counted up to the end/last event (code: yes).
- Which code wins when a line has several problems (code order: bad_json, bad_t, bad_type,
  after_end, out_of_order, field codes), and whether equal timestamps are in order (code: yes).
- Valid `config` values (code: positive finite numbers only, unknown keys make the whole line
  `bad_config`) and whether a config change re-times an already-computed deadline (code: no).
- Integers too large for a float (e.g. `"t": 1` followed by 400 zeros, or such a config value) are
  recorded as `bad_field` rather than `bad_t` / `bad_config`; the spec does not define the codes
  precisely.
- Non-string items in `lines` (code: `bad_json`); `lines` that is not iterable (e.g. `5`) raises
  `TypeError`, but the spec defines `lines` as a list of strings.
- Late finals for an already-decided turn are appended to its text; finals with no turn at all are
  dropped silently.
- Rounding of times (code: 6 decimals), percentile method (code: nearest rank), the latency line
  when there are no latencies, omitting `errors:` when there are none, the trailing newline, and
  whether `report` should print as well as return (spec says "prints this" but the signature
  returns `str`; code only returns).
