# Brief: turn_replay (product brief, not a full spec)

We want a small Python 3 module, `turn_replay.py` (standard library only), for debugging our voice
agent. It reads the agent's event log (JSON Lines) and tells us, for each user turn, when the
agent decided the user had finished and how long the user waited before hearing the agent.

```python
def replay(lines, min_silence=0.5, slow_silence=1.2, max_wait=3.0, interrupt_min=0.3) -> dict: ...
def report(result: dict) -> str: ...
```

`lines` is the log as a list of strings. Each event has a time `t` (seconds) and a `type`:
`vad` (`speaking`: bool), `stt` (`text`, `final`: bool), `agent_audio` (`playing`: bool),
`tool` (`name`, `phase` "start"/"end"), `config` (may override the four settings) and `end`.

Behaviour we want: after the user stops speaking, reply after a short silence if their last final
transcript looks finished (ends in `.`, `?` or `!`), a longer one if not, and if we only have a
partial transcript, wait up to `max_wait`. If the user talks over the agent for long enough, or
says something real (not just "yeah" / "ok"), count an interrupt. Track tool time per turn.
Logs are messy: never crash; record bad lines as `(line_number, code)` with codes `bad_json`,
`bad_t`, `bad_type`, `bad_field`, `out_of_order`, `after_end`, `bad_config`, `stray_tool`,
`bad_tool`. Skip blank lines and `#` comments.

`replay` returns `{"turns": [...], "interrupts": [...], "errors": [...], "end": t or None}`. A
turn is a dict with `n`, `text`, `reply_at`, `user_end`, `first_audio`, `latency`
(`first_audio - user_end`), `tools`, `tool_time`, `interrupted`. An interrupt is
`{"at": t, "turn": n}`.

`report` prints this (match the layout):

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
