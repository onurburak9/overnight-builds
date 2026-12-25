# Review 1 (sub-agent given plan.md, the code and the page only; 11:23 PM run)

Verdict: an expert would not accept it yet. The naive-vs-hardened gap and the briefing table reflect
too much of how the model and the generator were written. Tests pass (66). Depth 20+ has no truncation.

## High
1. The bridge race is assumed away. The hardened agent undoes an issued move cleanly
   (machine.py caller_hangup in bridging; human_drop in bridging sets phase "ringing" and redials).
   Model the check-then-move gap: move_participant is in flight; caller or human can leave after the
   check and before the move lands; the agent learns only after. The hardened result must survive it.
2. The naive baseline is a straw man. Hold audio dropping on answer is not how LiveKit's
   WarmTransferTask works (hold audio stays in the caller room; the consult is a separate room). This
   one line makes the "87% dead air" headline. Naive also redials a refusal up to 3 times. Fix: two
   baselines, "WarmTransferTask defaults" (hold audio on, no live-human gate before the brief, ends the
   transfer on decline/no answer and resumes the caller, no journal) and "manual quick flow"; drop the
   dead-air headline unless it holds for the realistic baseline.
3. The restart is unfair. No journal costs 10 s of silence; the journal path recovers instantly. Give
   both the same spin-up gap; the journal's value is then rooms released and a next step, not I2.
4. Briefing results are 0% or 100% by construction: name and issue always come first, escalation
   last, correction always after the old date, card_plus is nearly the transcript, scoring is verbatim
   substring. All bootstrap intervals are degenerate. Fix: shuffle fact order, sometimes correct
   before restating, add ASR-style noise and paraphrased facts, score slot by slot with fuzzy match,
   and report with intervals; drop the "safe default" claim unless it survives.

## Medium
5. AC3 not met on the page: no 95% intervals, no stale column.
6. I6 attribution: a human who hangs up themselves can't be told; only the agent closing the leg
   counts. bridged_to_absent_caller counted in both I1 and I6.
7. check.py memo keyed by state only: first_trace may not be the shortest; truncation count ignores
   depth (fine at 40, wrong if the bound binds). Use BFS for shortest traces.
8. Optimism: confirm_live_human detects machines perfectly (add an IVR / unconfirmed pickup case with a
   miss rate); caller_speaks does nothing; sim rates are per step, not per second (hold time not
   modelled); no hardened scenarios for "connect after caller left" and "retry same human".
9. AC4 partial: observe() returns machine.State internals (redialed_refused, human_left_untold) a real
   agent can't report. Define an observation record from things a test harness can see (dials made,
   audio frames to the caller, text spoken on the consult leg before confirmation, rooms left).

## Low
10. findings.md credits "+9 points" to retry and second queue together; it is the retry alone.
11. Don't quote "% of event orders" as a rate anywhere.

# Review 2 (fresh sub-agent given plan.md, code, tests, findings.md and the page; 12:17 AM run)

Verdict: not acceptable yet. 93 tests pass; checker sound and bound not binding (max depth 17 < 40).
The "0 breaks" and "live-human check not needed" claims rest on shortcuts; cue-card held-out numbers
are contaminated; findings.md quotes stale numbers.

## High
1. An IVR can never accept (machine.py: only ivr_ends on an IVR leg). A machine that passes the
   "say yes" check would also pass a spoken "say yes to take it". Makes details_after_accept look
   complete. Fix: let an IVR accept; re-run.
2. I4 is weaker than its wording: the leak flag is set only when the pickup is a machine. Fix:
   reword I4 to "no caller detail reaches a machine", or flag any unconfirmed brief.
3. A journaled restart during bridging hangs up the leg although move_participant can't be recalled;
   trace answer_human, human_accept, caller_hangup, agent_restart ends in ticket with the human never
   told, and the checker misses it (bypasses _drop_leg). Fix: keep the move pending through a restart.
4. HELDOUT2 cue words leaked: "earlier", "hoping", "fix this", "put me through", "manager" appear only
   in HELDOUT2; the issue cues are words from the planted facts. Fix: HELDOUT3 written after freezing
   the cues; drop fact-vocabulary cues.

## Medium
1. Read-back win partly built in: "Yes, {final}." has 3 words so it never loses a word; the read-back
   is never noised; the caller always corrects.
2. findings.md quotes numbers results.json no longer has (38.6/50.5/10.2/1.8, 35.2 M, 24.5 M, 43.7%,
   "seven guards", "gate prevents 16% of leaks").
3. sweep.json not in the local folder (it is in the artifact; fine there).
4. "Paired comparison" without a CI on the difference.
5. I2 time model coarse: decision, bridge and callback take 0 s; add durations and a decision timeout.
6. Scorer checks substrings, not slots.

## Low
- test_machine.py:124 asserts "... or True". rooms_open clamps hide double closes. check.py memo
  ignores depth (harmless at depth 17). Page: "Four guards" vs five; ablation bar shows the largest
  single rule. With details_after_accept, the 15 s brief and human_knows=True still happen before
  accept.


## Review 3 (1:17 AM run, fresh sub-agent; time model focus)

# Review 3 (fresh eyes, time model focus)

**Verdict:** Not as it stands. The core checker and guards are solid, but the time-model section claims more than its model can show. Its headline numbers can't be regenerated from the committed script. Its "30 to 40 s" and "break-even near 20%" claims rest on an unstated assumption and one line is false.

Checked: `pytest -q`: 110 passed in 31 s. I reran `scripts.timed_check` and both sweeps on a copy in /tmp. The checker counts, `sim` rows, ablations and both sweep summaries match timed.json, sweep.json and sweep_timed.json exactly (sweep_timed: +18.3 to +38.0, median +26.0; sweep: +24.0 to +38.8, median +30.0). Plan criteria: 1 met (naive/WTT break rules, hardened clean, state counts reported). 2 met (21 + 3 scenarios). 3 met, but "per channel" is the same text at a different words/s. 4 met (docstring stub). 5 not re-verified: I didn't render the page, and desk.png/phone.png are the only evidence.

## High

**H1. timed.json can't be reproduced, and the page breaks if you try.** `scripts/timed_check.py:33-73` writes no `timeout_sweep` and no `sim_ablation` key. timed.json has both, and they are the source for findings.md:149-157 (10/15/20/30/40 s sweep, guard-by-guard 16/12/11 points). `index.html:174` reads `d.timeout_sweep`. A clean rerun therefore drops those numbers, and the wait chart shows "Could not load timed.json." (I confirmed the key set on my rerun.) Fix: add the timeout sweep (loop over `DECISION_TIMEOUT_S`, restored afterwards) and the timed/untimed sim ablation to timed_check.py. Then regenerate and diff against the current file.

**H2. "The timeout is about outcomes, not rules" holds by construction.** `check.py:10-17` has no invariant on total hold time or on progress. `machine.py:141-143` stops `decision_tick` at `DECISION_CAP_S`. After that, every enabled event (hangup, drop, accept, restart) ends the wait. The checker has no "nothing happens" step, so an agent that waits forever on a silent leg is invisible to it. "Clean, no truncation, even without the timeout" (findings.md:142-145) is what the model assumes, not something it found. Fix: add I7, a maximum caller hold after the human answers (for example 90 s). Either keep `hold_s` in State, or keep `decision_tick` enabled with `decision_s` saturating at the cap and report a lasso/cycle as a liveness break. Then rerun the ablation. I expect `decision_timeout` to become a rule guard.

**H3. The break-even depends on an unstated assumption: silent legs still hang up by themselves.** `sim.py:56-62` zeroes accept and decline on a silent leg but keeps `human_drop` at `t_drop`, the same rate as the caller's hangup. Past the cap, `decision_tick` is gone and `rng.choices` (sim.py:91) normalises what is left, so the wait settles in zero seconds, about 50/50 between drop and caller hangup. So a "silent" leg ends on its own and frees the no-timeout agent to retry, at no cost in time. I patched `weights` so silent legs never drop (4 seeds × 10k calls). The 20 s timeout's gain over no timeout became -3.4 / 0.0 / +3.2 points at 0 / 10 / 20% silent, against -3.5 / -2.2 / -0.6 in timed.json. Break-even moves from ~20% to ~10%. Fix: make the silent leg's drop rate its own knob (default 0: a phone set down doesn't hang up). Report break-even as a range over that knob and over `t_accept`.

## Medium

**M1. One line is false.** findings.md:151-152 says "30 to 40 s is never worse than about 0.5 points". timed.json `timeout_sweep` at 0% silent: 30 s = 63.4% vs none = 64.8%, which is -1.4 points. Over 8 seeds I got -1.2. Only 40 s fits the sentence. Fix: say "40 s". Also note that the 30-40 s choice comes from the assumed 30%-per-5-s accept rate (P(no decision by 20 s) ≈ 13% for a live human). That makes it a restated input, not a finding. Better advice: set the window at about the p95 of measured time-to-decision.

**M2. "No guard's value changes" overstates what was shown.** The exhaustive ablation is identical (`ablation_changed` = {}). But in `sim_ablation` the rate at which each guard's rule breaks moves a lot with time on: tell_human 2.0→4.9%, no_redial 15→21%, fallback 33→42%, close_room 51→59%. That contradicts findings.md:156-157 ("about the same rate"). Fix: say "no guard protects a different rule". Report the timed break rates and their size.

**M3. A silent leg gets a fresh draw on every redial** (`sim.py:86-87`). The same human who walked off is given a 90% chance of being present on the retry. This favours timeout + retry, which is the policy the section recommends. Fix: draw silence per target (or per person), not per leg, or add a correlation knob.

**M4. The timed sweep doesn't vary the timed assumptions.** `sweep.py:15-20` varies only the four untimed rates. `silent_leg`, `t_accept`, `t_decline`, `t_drop` and the timeout stay fixed. The "+18 to +38" (findings.md:124-126) therefore says nothing about how robust the time model is. Fix: add `silent_leg` {0, 0.1, 0.3} and `t_accept` {0.15, 0.3, 0.5} to the timed grid, or run a second small grid.

**M5. Single seeds are compared without intervals.** The timed comparisons use one seed (21) with no CI. The page claims "about ±0.5 points of noise", which was never computed. Over 8 seeds, the paired SD of (20 s - none) at 20% silent was 0.15 points, so the noise claim is loose in the other direction. Fix: report paired differences with bootstrap CIs over seeds, as the briefing table already does.

## Low

**L1. TIMED is a mutable module global.** `machine.py:29` and `sim.py:45,86` read it. `timed_check.py:35,48,56,70` flip it without try/finally, so an exception there leaves it on for the rest of the process. It also mutates `DECISION_TIMEOUT_S` with no restore. It isn't safe under pytest-xdist or in-process reuse. `Rates.silent_leg` is silently ignored when TIMED is off (`test_timed.py:65` relies on this). Fix: pass a `Model(timed, tick_s, timeout_s, cap_s)` config into `enabled_events`/`step`/`simulate`, and leave it out of the state hash only if it's held constant per run.

**L2. Time doesn't advance per step.** Instant events (`caller_speaks`, `agent_restart`) take a share of each step's probability mass (`sim.py:67-69`), so the hazards are per step, not per 5 s. `caller_pings < 1` (`machine.py:127`) lets a caller say "hello?" once per call, even over a 60 s wait. That understates `answer_caller_on_hold` in the timed model. Fix: let the caller ping once per N seconds of hold, and normalise instant events separately from the tick.

**L3. The IVR keypress path is inconsistent with the new window.** `machine.py:328-331`: an IVR "accept" with no keypress is an instant refusal that is never redialed. An IVR that times out through `decision_timeout` (`machine.py:271-274`) counts as not refused and is redialed. In TIMED mode they describe the same event (no keypress inside the window). Fix: route both through one window-expiry path with one refusal rule.

**L4. Mixed baselines.** findings.md:146-148 compares an untimed 20k/seed-1 run (36.2%, 67.8%) with timed 10k/seed-21 runs. The 61.3% includes the 20 s timeout's own cost. Waiting alone gives 64.8%. Fix: compare at the same n and seed, and quote the no-timeout number for "waiting costs".

**L5. TIMED_SCENARIOS can fail a correct agent.** In `adapter.py:111-120` the scenarios script the hardened policy's own choice (retry the same target). An agent that rightly moves to the second queue fails with "event not possible" rather than on an outcome or invariant. The defaults fail the test (`test_timed.py:79`) for the same reason. Fix: say what to expect as outcome + invariants + bounded hold. Let the fake human answer any dial.

**L6. Small mismatches.** findings.md:23 says "ten guards". HARDENED_RETRY has 11 more than WTT now that `decision_timeout` is included. The scenario "no answer, retry the same human" (adapter.py:100) sends `busy`. `sim.any_violation_rate` (sim.py:107) ignores `silent_leg`.

## Review 4 (3:17 AM run, briefing half only, fresh sub-agent)

Verdict: the briefing findings hold as hedges ("rules give speed, not coverage", "carry the unused
lines") but not as measured benefits. No High.

- M1 read-back gain set by its own inputs -> FIXED in wording + readback_sweep.json (gain tracks
  the word-drop rate; the miss rate barely matters).
- M2 findings said read-back takes HELDOUT3 stale to 0%; results.json says 1.3% -> FIXED.
- M3 freeze can't be checked: timestamps in calls.py vs brief.py disagree (HELDOUT3 "12:43" vs cues
  frozen "12:44"), quoted hash 9d4a756f is of an older brief.py, and the frozen-cue test never
  checked HELDOUT3 -> test added against HELDOUT3 (passes); timestamps / separate cue file OPEN.
- M4 "manager" miss belongs to the first cue list, not the frozen one -> FIXED in wording.
- L5 card + unused lines = full transcript by construction on held-out -> stated next to the table.
- L6 seconds column mixes banks; last-N counts all turns -> stated under the table; split OPEN.
- L7 the simulated word drop never removes a line's first word (calls.py:150), inflating name
  accuracy -> FIXED (any word can drop); results.json rerun, table refreshed: held-out moved up to
  3 points, HELDOUT3 1 point or less, name in-field on HELDOUT3 93% either way.
- L8 word overlap counted anywhere in the brief: measured ~0.5% inflation -> left.
- L9 no 95% intervals in the read-back column -> FIXED.
- L10 cue card skips the rest of a line holding a date -> OPEN (not triggered by these banks).
