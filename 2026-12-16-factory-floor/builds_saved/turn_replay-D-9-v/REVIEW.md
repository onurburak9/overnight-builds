# REVIEW: turn_replay.py against SPEC.md

Scope: only SPEC.md and turn_replay.py were read. Every input below was run against the module.
Inputs are given as JSON Lines events, one per line, in order.

## Contradictions (most severe first)

### 1. A partial after a finished final makes the user wait `max_wait`

SPEC.md says: "after the user stops speaking, reply after a short silence if their last final
transcript looks finished (ends in `.`, `?` or `!`), a longer one if not, and if we only have a
partial transcript, wait up to `max_wait`."

The code (`_deadline`) looks only at the *newest* transcript. If the newest one is a partial, it
waits `max_wait` even when a finished final already exists. In that case we do not "only have a
partial transcript", so the spec's rule for the last final should apply.

Input (defaults):
```
{"t":0,"type":"vad","speaking":true}
{"t":0.8,"type":"stt","text":"Hello.","final":true}
{"t":0.9,"type":"stt","text":"and","final":false}
{"t":1.0,"type":"vad","speaking":false}
{"t":10,"type":"end"}
```
Spec: the last final, "Hello.", looks finished, so reply_at = 1.0 + min_silence = 1.5.
Code: reply_at = 4.0 (1.0 + max_wait).

### 2. Something real said over the agent is not counted when its transcript arrives after the agent stops

SPEC.md says: "If the user talks over the agent for long enough, or says something real (not just
"yeah" / "ok"), count an interrupt."

The code counts a "real words" interrupt only if the transcript event arrives *while agent audio
is still playing* (`on_stt` checks `self.audio`). In practice speech-to-text lags behind speech.
So when the user talks over the agent and says something real, but the transcript lands just after
the agent goes quiet, no interrupt is counted. The segment is then also discarded as a backchannel.

Input (defaults):
```
{"t":0,"type":"vad","speaking":true}
{"t":0.5,"type":"stt","text":"Hi there.","final":true}
{"t":1,"type":"vad","speaking":false}
{"t":2,"type":"agent_audio","playing":true}
{"t":3,"type":"vad","speaking":true}
{"t":3.1,"type":"vad","speaking":false}
{"t":3.2,"type":"agent_audio","playing":false}
{"t":3.4,"type":"stt","text":"stop please","final":true}
{"t":10,"type":"end"}
```
Spec: the user spoke over the agent and said something real ("stop please"), so one interrupt
should be counted. Code: `interrupts == []`, turn 1 `interrupted == False`, and "stop please"
appears in no turn.

(I checked the `report` layout against the example in SPEC.md, feeding it the same data. The
output matched character for character.)

## Open questions (spec silent)

- **Which words count as backchannel.** SPEC.md only gives "yeah" / "ok" as examples. The code's
  list also has "yes", "right", "sure", "cool", "i", "it", "got" and "see". So "I see it" said
  over the agent is never a word-based interrupt, and a plain "yes" never is either.
- **Speech over the agent that is not an interrupt.** The code drops it entirely: no turn, and its
  text is lost. SPEC.md's example shows "ok" as an ordinary turn, but that turn may not have
  overlapped the agent.
- **Transcripts that arrive after the decision.** These are ignored. For example, a partial "what"
  is decided at 4.0, then a final "what time is it?" arrives at 4.5. The turn text stays "what".
- **Segments with no transcript at all.** These are treated as noise and make no turn.
- **Decisions due after `end`.** The turn is still listed, with reply_at None. Without an `end`,
  pending decisions are taken at their due time.
- **A `config` event that lowers a wait mid-silence.** The decision can then be dated before the
  config event's own `t`.
- **Which turn an interrupt belongs to.** The code uses the most recent decided turn, or None if
  there is none yet.
- **Agent audio that starts after the user has begun speaking again.** It gets no first_audio or
  latency.
- **Meaning and precedence of each error code.** SPEC.md lists the codes but does not define them.
  Some cases:
  - A line that is not JSON after `end` gets `bad_json`, not `after_end`.
  - A JSON value that is not an object gets `bad_json`.
  - A negative `t` gets `bad_t`.
  - A `t` or config value too large for a float (e.g. an integer with 400 digits) comes out as
    `bad_field`, from the catch-all, rather than `bad_t` / `bad_config`.
  - A `config` with one unknown key rejects the whole event.
  - Zero or negative settings get `bad_config`.
  - The meanings of `stray_tool` and `bad_tool` are the code's own choices.
- **Tool runs before the first turn.** They are attributed to no turn, so their time is dropped.
  Tool runs still open are closed at `end`, or at the last event.
- **Percentile method for p50/p90** (nearest-rank in the code). Also not settled: what the latency
  line shows when there are no latencies ("-"), and leaving out the `errors:` section when there
  are no errors.
- **When a transcript counts as "finished".** Trailing whitespace is ignored before the check for
  `.`, `?` or `!`. Text that ends in a closing quote after the punctuation is not covered by the
  spec.
- **Non-list input to `replay`, e.g. `replay(5)`.** This raises TypeError. SPEC.md says `lines` is
  a list of strings, and "never crash" is about messy logs, so this is not counted as a
  contradiction.
