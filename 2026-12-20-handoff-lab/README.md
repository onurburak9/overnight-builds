# Handoff Lab (night of Dec 20)

A model-checked study of warm call transfer for voice agents, built around LiveKit's
agent-assisted transfer (caller room, consult room dialed over SIP, `move_participant` to bridge).
It asks two questions: which guards an integration needs so a transfer never breaks a caller, and
what the human should hear before taking the call.

All numbers come from a model with assumed rates and synthetic calls, not live traffic.

Open `index.html` through a local web server to see the results page.

## Key findings

- WarmTransferTask's documented defaults bridge 36.2% of simulated calls and speak the caller's
  details to a machine on 9.9%. Ten more guards (hold audio while briefing, a live-human check,
  details only after a keypress accept, cleanup on hangup, a restart journal, a callback fallback,
  one retry and others) bring that to 67.8% bridged with no rule broken: checked over every event
  order up to 40 steps (121 million orders, 2,460 states) and across 81 mixes of the assumed rates
  (the gap holds at +24 to +39 points).
- An IVR on the human's line needs two guards together: accept by keypress and details only after
  the accept. Either one alone still leaks details to a machine.
- With time in the model, an accept window around the human's decision is the only guard whose
  value changes. A 40 s window costs at most 2.0 points of bridges on calm days and keeps the 45 s
  wait rule on every call.
- Briefing: the last 4 turns never carry who is calling; rule-based cards are fast but brittle on
  new phrasing, so carry the caller's unused lines with them (about the full transcript's coverage
  in about half the spoken time). Reading a corrected date back to the caller cuts stale dates
  from 8.7% to 1.3% of corrected calls, a gain that depends on how often speech recognition drops
  words.

Full numbers, with their caveats, are in findings.md.

## How to run

```
python3 -m pytest -q                  # 126 tests, about 1 min
python3 -m handoff.results            # results.json (about 3 min)
python3 -m scripts.timed_check        # timed.json, time model (about 13 min)
python3 -m handoff.sweep              # sweep.json; add --timed for sweep_timed.json
python3 scripts/ivr_sweep.py .         # ivr_sweep.json (takes the folder path)
python3 -m scripts.readback_sweep     # readback_sweep.json
python3 -m http.server                # then open index.html
```

Standard library only (pytest for the tests); built and tested with Python 3.13.

## Files

- `handoff/machine.py`: the transfer state machine, every guard as a Policy flag, the time model.
- `handoff/check.py`: the seven rules (I1-I7) and the exhaustive, memoised checker.
- `handoff/sim.py`: weighted Monte Carlo over assumed rates (`Rates`).
- `handoff/sweep.py`: 81 rate mixes, untimed or timed.
- `handoff/calls.py`: synthetic calls, DEV and three held-out phrase banks, word drops, read-back.
- `handoff/brief.py`: brief policies (last turns, full transcript, regex card, cue card, card plus
  unused lines), scoring, slot accuracy, paired bootstrap.
- `handoff/adapter.py`: the harness to run the same scenarios against a real agent
  (`AgentUnderTest`, 21 plus 4 timed scenarios, what a harness can observe, LiveKit plug-in notes).
- `handoff/results.py`, `scripts/*.py`: produce the JSON files the page reads.
- `index.html`: the page. `findings.md`: the full numbers. `research.md`: the sources. `review.md`: four reviews.

plan.md and progress.md, which the reviews and some comments mention, were working notes and are not in the repo.

## Limits

Synthetic calls; regex and cue words stand in for LLM slot filling; the rates are assumptions;
the time model is a module switch, and its hardened agent uses a 20 s accept window
(`decision_timeout_s`) while the window sweep points to about 40 s under the assumed rates. The
next useful step is running `adapter.py`'s scenarios against a real LiveKit agent with a fake SIP
endpoint.

## Trying it on a real LiveKit agent

`handoff/adapter.py`'s docstring maps each scenario event to a fake participant or a fake SIP
endpoint. A first pass, in order of what the model says matters most:

1. Hold audio reaches the caller while the agent briefs the human (silence over 3 s is the most
   common break when it doesn't).
2. No caller detail is spoken before the human presses 1: play a voicemail greeting and a menu
   that says "yes", and check what the transfer agent said to each.
3. The caller hanging up during the brief or during `move_participant` ends with no leg, room or
   hold track left, and with the human told.
4. Kill the worker mid-transfer: the caller gets a callback or a ticket, never dead air.
5. A human who answers and goes silent: the agent hangs up within its accept window and tries
   once more. WarmTransferTask has no accept-window option in its docs, so this is a timer around
   `connect_to_caller` / `decline_transfer`.

Each step maps to a scenario in `adapter.SCENARIOS` (21) or `adapter.TIMED_SCENARIOS` (4); wrap
the agent in an `AgentUnderTest` and `run_suite` (add `timed=True` for all 25) reports outcome
and rule breaks per scenario. `Observation` lists the fields a harness can record from outside a
real agent; a test shows they give the same verdicts as the model on every reachable state.
