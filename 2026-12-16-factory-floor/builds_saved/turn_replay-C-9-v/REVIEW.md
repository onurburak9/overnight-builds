# REVIEW: turn_replay.py against SPEC.md

Reviewed only SPEC.md and turn_replay.py. Every example below was run against the module.
`J(...)` means each dict is passed as one JSON line. Findings run from most to least severe.
The brief leaves much unspecified. Where the code made its own choice, I say so and judge the
choice against what the brief asks for.

## 1. Real user speech is dropped as a "backchannel" after any overlap with agent audio (HIGH)

Brief: count an interrupt if the user talks over the agent long enough **or** says something
real. It never says a turn should be dropped. The code drops any segment that overlapped agent
audio for any length of time (`seg["overlap"]`) and was not flagged as an interrupt
(`_decide`). The text check in `on_stt` only runs while `self.audio` is still true. STT
normally arrives late, so real speech that touched the end of agent audio disappears with no
turn and no interrupt.

```
J({"t":1.0,"type":"agent_audio","playing":true},
  {"t":1.9,"type":"vad","speaking":true},          # 0.1 s overlap
  {"t":2.0,"type":"agent_audio","playing":false},
  {"t":3.0,"type":"stt","text":"Actually cancel that order.","final":true},
  {"t":3.2,"type":"vad","speaking":false},{"t":5,"type":"end"})
-> turns: [], interrupts: []
```

The same thing happens when the transcript arrives before the overlap starts. For example: the
user says "Hi." at t=1.5, agent audio starts at 1.6, and the user stops at 1.7. That gives no
turn at all. Expected: one turn with text "Actually cancel that order." (and probably an
interrupt, because the words are real).

## 2. "Last final transcript" is read as "newest transcript" (MEDIUM-HIGH)

Brief: the short silence applies if *their last final transcript* ends in `.`, `?` or `!`, and
`max_wait` applies only if *we only have a partial*. The code uses the newest transcript of any
kind, so one trailing partial after a finished final forces `max_wait`.

```
vad true @0, stt final "What time is it?" @0.5, stt partial "uh" @0.8, vad false @1.0
-> reply_at 4.0 (max_wait). Brief suggests 1.5 (min_silence).
```

The turn text also becomes "What time is it? uh", because the stale partial is appended.

## 3. Interrupt "says something real" only understands ASCII words (MEDIUM)

`_is_real_text` tokenises with `[a-z0-9'\-]+`. Text with no ASCII letters has no "words", so it
is never real.

```
turn "Book it." answered (audio @2), user speaks over it @3.0-3.2 (0.2 s < interrupt_min)
with final "不要" ("don't") @3.1
-> interrupts: [], and the segment is also dropped as backchannel (see 1).
```

Accented text is split into pieces ("qué" becomes "qu"). That happens to count as real, but only
by accident.

## 4. The backchannel list swallows real answers (MEDIUM)

The brief gives "yeah" and "ok" as examples. The code adds "yes", "right", "sure", "i", "see",
"got", "it" and "cool". So "Yes." or "I see it." spoken over the agent is neither an interrupt
nor a turn (combined with 1). "Yes" is often a real answer to the agent's question.
"No, I see it." does count, only because "no" is not in the list.

## 5. Transcripts outside a pending segment are silently discarded (MEDIUM)

`on_stt` ignores a transcript when `self.seg is None`. Two consequences:

- A final that arrives after a `max_wait` decision is lost. The turn keeps the partial text and
  nothing is recorded as an error:
  `vad 0-1.0, partial "what ti" @0.5, final "What time is it?" @4.5 -> turn text "what ti"`.
- A log with no `vad` events produces no turns at all:
  `J({"t":0,"type":"stt","text":"Hello there.","final":true},{"t":5,"type":"end"}) -> turns []`.

The brief does not say VAD is required.

## 6. `config` changes are applied retroactively, so reply_at can come before the config event (MEDIUM)

```
vad 0-1.0, final "Hi." @0.5, config min_silence=0.1 @1.2, end @9
-> reply_at 1.1, earlier than the config event at 1.2 that made it due
```

The decision is taken "in the past", after events at 1.2 have already been processed (tool
attribution and awaiting audio both assume time order).

## 7. A whole `config` event is rejected for one bad key (LOW-MEDIUM)

`{"t":0,"type":"config","min_silence":0.2,"note":"x"}` gives `bad_config`, and the valid
`min_silence` is also ignored. Zero is also rejected (`interrupt_min: 0` gives `bad_config`),
although it is arguably meaningful. Both are reasonable choices, but neither comes from the brief.

## 8. Error code depends on the kind of bad value, not the meaning (LOW-MEDIUM)

- Tool `phase: 1` gives `bad_field`, but `phase: "stop"` gives `bad_tool`. Both are a bad phase.
- A huge integer `t` (e.g. 400 nines) makes `math.isfinite` raise OverflowError. The generic
  handler then records `bad_field` instead of `bad_t`.
- Any unexpected exception in `_one` is recorded as `bad_field`. If it happens after state was
  changed, it breaks the docstring's promise that rejected lines change no state.
- Check order: a malformed line after `end` gives `bad_json`, not `after_end`
  (`["{\"t\":1,\"type\":\"end\"}", "nope"] -> (2, bad_json)`). This is defensible but undecided
  by the brief.

## 9. Speech resuming exactly at the deadline splits the turn (LOW)

`advance` is inclusive, so a decision due at t fires before a `vad speaking=true` at the same t:

```
vad 0-1.0, final "Hi." @0.5, vad true @1.5, final "and bye." @1.6, vad false @2.0
-> two turns: "Hi." @1.5 and "and bye." @2.5
```

Whether "resuming at the deadline" continues the turn is a tie rule the brief leaves open.

## 10. Finished-sentence test is literal (LOW)

- `So...` counts as finished (min_silence).
- `He said "stop."` and `Wait?)` count as unfinished (slow_silence, reply_at 2.2 instead of 1.5),
  because the closing quote or bracket is the last character.

## 11. Cumulative finals are duplicated in text (LOW)

Finals are concatenated. If the STT emits cumulative finals, the text repeats:
`final "What" @0.5, final "What time is it?" @0.8 -> text "What What time is it?"`.
The brief does not say whether finals are incremental.

## 12. first_audio is missed if agent audio is already playing at reply_at (LOW)

`first_audio` is only set on a playing false->true transition. If audio was already playing when
the turn is decided, the turn gets latency `-` even though the user hears the agent. (Separately,
in the example from finding 1 with "Hi.", the turn vanishes entirely.)

## 13. Tool time: overlapping runs double-count, early runs are dropped, open runs are auto-closed (LOW)

- Tools `b` and `c` both running 2-3 give `tool_time 2.0` for 1 s of wall time.
- A tool started before the first decided turn is not counted anywhere.
- Runs still open are closed at `end`, or at the last event.

The brief only says "track tool time per turn", so each of these is a choice that might not
match what was intended.

## 14. Bad keyword arguments to `replay` lose data silently (LOW)

`replay(lines, min_silence="x")` makes `advance` raise on later lines. Each such line becomes
`bad_field`, and the exception in `finish` is swallowed. Result: no turns, and the error is
blamed on line 4 of the log, not on the argument. The arguments are not validated, and
`finish()` failures are hidden by `except Exception: pass`.

## 15. report() layout edge cases (LOW)

- Matches the sample layout exactly for 1-2 digit turn numbers. At n >= 100 the `%2s` column
  widens and misaligns: `100     1.000 ...`.
- Text containing a newline breaks the table onto a new line.
- The `errors:` section is omitted when there are no errors. The sample only shows the case
  with errors.
- With no latencies, it prints `p50: -  p90: -  max: -` (undefined by the brief).
- Percentiles use nearest rank: latencies [1, 2] give p50 1.000 and p90 2.000. With other
  definitions p50 would be 1.5. The brief is silent.
- `report` crashes on malformed input: `None` gives AttributeError, `turns:[None]` gives
  AttributeError, `errors:[(1,)]` gives ValueError, and a string latency gives TypeError. The
  brief's "never crash" is about logs, so this is low severity.

## 16. Minor / documented choices (INFO)

- Negative `t` is `bad_t`. A string `t` such as `"1.5"` is `bad_t`.
- An interrupt's `turn` and `interrupted=True` go to the turn whose reply was cut off, not to the
  interrupting utterance. This is consistent with the sample (turn 1 "yes").
- Turns pending at `end` are listed with `reply_at: None`. Without `end`, they are decided at
  their due time even though the log stopped before then.
- Numbers are rounded to 6 decimals. `latency` is computed from the raw `t` minus the rounded
  `user_end`.
