# Handoff Lab: findings (night of Dec 20; numbers refreshed at the 12:17 AM run)

All numbers come from a model, not live calls. The model follows LiveKit's agent-assisted (warm)
transfer: caller room plus a separate consult room dialed over SIP, then `move_participant` to
bridge. "% of calls" lines use assumed rates in `handoff/sim.py` (`Rates`), 20,000 simulated calls,
not traffic data. Exhaustive results are over every order of events up to 40 steps (no path reaches
the bound). Shares of event orders are never quoted as rates. Every number below is in results.json.

## The rules (invariants)

I1 every call ends with a next step for the caller (bridged to a live human, callback or ticket);
I2 no more than 3 s of silence on hold; I3 every leg, room and hold track released at the end;
I4 no caller detail reaches a machine (voicemail, IVR or recording); I5 never redial a no, at most
two dials per target; I6 a briefed human is told when the caller leaves; I7 (time model only) no
more than 45 s waiting on one answered leg's yes or no.

## Transfer correctness

- **WarmTransferTask defaults** (what LiveKit's docs describe: hold audio in the caller room, the
  human told if the caller hangs up, the caller resumed on a failed transfer, no redial of a refusal)
  bridge 36.2% of calls, book a callback for 45.0% and file a ticket for 14.2%. They speak the
  caller's details to a machine on 9.9% of calls (no live-human gate, details in the first brief),
  bridge into an empty room on 3.6%, and leave 0.9% stuck after a worker crash.
- **Hardened + one retry** (ten guards on top of the defaults; an eleventh, decision_timeout, only acts with the time model) bridges 67.8%, books a callback for
  16.8%, files a ticket for 15.4%, and breaks no rule: 121,450,921 event orders, 2,460 states, and
  0 breaks in the simulation. Without the retry: 58.7% bridged, also clean.
- **Manual quick flow** (hand-rolled: the agent's one audio track moves to the consult leg, a refusal
  is redialed) bridges cleanly on 40.9%; 22.8% bridge into an empty room and 10.0% bridge only after
  redialing a no. It is the worst case, not the norm.
- **Guards, taken out one at a time** (share of calls that then break a rule):
  - Hold audio while briefing: 87% get more than 3 s of silence.
  - Close the consult room on failure: 50% leak a room.
  - Always end on a next step: 32% end with nothing.
  - Never redial a no: 15% redial someone who said no (for +1.4 points of bridges).
  - Holding details until the human accepts: 2.8% speak details to an IVR. A keypress accept:
    2.3% (see the IVR section).
  - Human still there when the move lands: 1.8%. Tell the human the caller left: 1.8%.
  - Journal for restarts, hold audio from outside the worker: 1.6% each.
  - Caller still there before the bridge: 1.3%.
  - No rule broken, but bridges lost: second queue (67.8% to 48.8%), one retry (to 58.7%), answering
    "hello?" on hold (to 58.3%).
  - No rule broken and no bridges lost: the live-human check (covered by holding details back and
    the keypress accept) and passing the caller's hangup to the consult side (covered by the caller
    check before the bridge).
- **The move can't be recalled.** Once `move_participant` is issued, a caller hangup, a human drop or
  a worker restart only takes effect when the move lands. The hardened agent reconciles after it
  lands: it tells a human who is left alone and files a ticket, or comes back to a caller who is left
  alone. A restarted worker reads its journal and waits for the move. (Review 2 found the earlier
  model hung up the leg on a restart mid-move; fixed.)
- LiveKit's docs leave two things to the integrator: a live-human check before the brief (the
  transfer agent's `voicemail_detected` tool means the brief may already have started) and cleanup on
  worker shutdown (the example README says shutdown can still prevent cleanup).

## An IVR on the human's line (review 1 M8, review 2 H1)

Assumed: 1 in 6 machine pickups is a menu or recording that the spoken "say yes to take a transfer"
check takes for a person, and it may also match a spoken accept.
- The spoken check alone is not enough. A guard that holds the details back until the human accepts
  isn't enough either, if the accept is spoken: the menu "accepts", hears the details and is moved
  into the caller's room.
- What closes it: accept by keypress ("press 1 to take this call"), which a recording can't do,
  plus details only after the accept. With both, the hardened agent is clean.
- Sweep of the IVR share, 0 to 1 in 3 machine pickups (`ivr_sweep.json`, 10,000 calls each). Speaks
  details to a machine: the spoken check alone 0% to 5.5%; details after a spoken accept 0% to 4.5%;
  a keypress accept with details in the first brief 0% to 5.6%; both together 0% at every share. The
  defaults stay at ~9.8% (they brief every machine). The sim lets an IVR "accept" at the same rate a
  human does, which is pessimistic for spoken accepts; the ordering, not the size, is the finding.

## What the human is told

Five facts the human needs for a first move: who, what's wrong, the date, what was tried, what they
want. Messy calls (v2): shuffled order, the agent sometimes repeats the old date back, a line after
asking for a person, 15% of held-out caller lines lose one word (speech recognition), and a text fact
counts if 75% of its words arrive. Spoken, all five facts (95% interval):

| Brief | Dev | Held-out (seen) | Held-out 2 | Held-out 2 + read-back | Seconds (held-out 2, or HELDOUT3 on its rows; no read-back) |
| --- | --- | --- | --- | --- | --- |
| Last 4 turns | 0% | 0% | 0% | 0% | 9.2 |
| Full transcript | 100% | 84% (80-87) | 88% (84-91) | 88% (85-92) | 24.5 |
| Regex slot card | 100% | 0% | 0% | 0% | 1.8 |
| Regex card + unused lines | 100% | 84% (80-87) | 88% (84-91) | 88% (85-92) | 16.1 |
| Cue-word card (first cues, contaminated) | 73% | 20% | 29% (24-34) | 29% (24-34) | 9.5 |
| Cue-word card + unused lines (first cues) | 92% | 78% | 79% (75-83) | 80% (76-84) | 13.8 |
| Frozen cue card, on HELDOUT3 (clean) | 78% |  |  | 1% (0-2) | 8.2 |
| Frozen cue card + unused lines, on HELDOUT3 | 100% |  |  | 83% (80-86) | 15.4 |
| Full transcript, on HELDOUT3 | 100% |  |  | 84% (80-87) | 27.6 |

The last three rows: the "Held-out 2 + read-back" column is HELDOUT3 with read-back; without it,
HELDOUT3 gives 1%, 80% and 81%. Refreshed at the 3:17 AM run after the simulated word drop was
allowed to hit any word, the first included (review 4 L7): held-out moved by up to 3 points
(held-out 2 up, held-out down), HELDOUT3 by 1 point or less. Their seconds are HELDOUT3 without read-back. "Card + unused lines" matching
the full transcript is true by construction on held-out banks: the card is empty there, so that
brief is the caller's lines, and every planted fact is in a caller line (review 4). Last 4 turns
counts agent and caller turns, so it holds about two caller lines.

- The last 4 turns never carry who is calling or why (the name arrives 12% of the time).
- A correction is the most fragile fact. When speech recognition drops the corrected value, every
  brief passes on the old date: the old date is the last one heard on 8.7% of corrected HELDOUT3
  calls (4.0% on held-out 2, 6.3% on held-out). The agent reading the correction back ("Just to
  confirm: not the 9th, it's the 14th?") brings that to 1.3% (1.2%, 2.5%). Paired over the same
  calls, the drop is 7.3 points (95% interval 3.3 to 11.3) on HELDOUT3, and all five facts rise by
  2.5 points (1.0 to 4.3). After review 2 the read-back can fail: short replies can lose a word, and
  a caller agrees to a wrong read-back 15% of the time (an assumption). The size of the read-back gain is set by those
  inputs (review 4): the simulated caller always knows the right date and says it last, which is
  what the last-date-wins scorer rewards, so the drop is roughly the word-drop rate times (1 minus
  the 15% miss rate). Treat it as an estimate from assumptions; it also costs a caller turn (the
  full transcript goes from 27.6 to 29.7 s spoken). A sweep (`scripts/readback_sweep.py` ->
  `readback_sweep.json`, HELDOUT3, 400 paired calls) shows the gain grows with the word-drop rate and shrinks only somewhat with the miss rate: with
  5% / 15% / 30% of caller lines losing a word, the old date is the one heard on 3.3 / 8.7 / 11.3%
  of corrected calls, and read-back cuts that by 2.0 / 7.3 / 8.7 points at the assumed 15% miss
  rate, or 1.3 / 6.0 / 6.0 points if callers agree to a wrong read-back half the time (a miss only
  matters when the agent misheard). So the read-back's value rests mostly on how often speech
  recognition drops the corrected value, which only real calls can measure.
- The cue-word card looked like it beat the regex card on unseen phrasing (29% vs 0% on held-out
  2), but review 2 found its cue list held words that appear only in held-out 2, and issue cues taken
  from the planted facts. So the cues were cut back to general English and the DEV bank and frozen
  (`brief.CUES_V2`, pinned by a hash of the lists and a test), and only then was a third bank written (HELDOUT3).
  On it, the frozen cue card alone carries all five facts on 0.7% of calls (issue 39%, wants 41%).
  The 29% was contamination. With the caller's unused lines it carries 80% (76-84%) in 15.4 s,
  the same as the full transcript's 81% (77-84%) in 27.6 s. Read-back cuts the stale date from
  8.7% to 1.3% on HELDOUT3 too (review 4 caught an older "0%" here).
- Scored slot by slot (review 2 M6: is each fact in its own field, not just somewhere in the brief),
  the frozen cue card on HELDOUT3 puts the name in the right field 93% of the time, the issue 39%,
  what was tried 61%, and what the caller wants 0% (41% of calls carry it, always in the wrong
  field). A human scanning a card by field would miss the request entirely.
- The first cue list's worst miss is a lesson for rule-based escalation checks: "a manager to call
  me back" holds "manager", so its "asked for a person" filter threw the line away (9% of calls).
  The frozen list doesn't hold "manager"; its 0% for "wants" in-field comes from no cue matching
  HELDOUT3's wording (review 4).
- Takeaway: rules give speed, not coverage. Any rule-based card should carry the caller's unused
  lines. In production an LLM fills the card through tool calls during the call; that was not tested.
- Regex card + unused lines equals the full transcript on facts at two thirds of the time, and never
  gives both dates. On held-out phrasing it is really "all caller lines" (the card is empty).

## Does it depend on the assumed rates?

Across 81 rate combinations (rerun Dec 21 on the current model, with the IVR events and every
guard): the human's answer rate 8% to 25% per ring step, voicemail 1% to 6%, hangups in silence 4%
to 20%, the caller speaking on hold 3% to 20%. The hardened agent bridges 24 to 39 points more calls
than the defaults (median 30) and never breaks a rule; the defaults speak caller details to a
machine on 3.8% to 25.6% of calls (`handoff/sweep.py`, `sweep.json`; the page shows each mix as a
dot). With the time model on and 10% silent legs (`python3 -m handoff.sweep --timed`,
`sweep_timed.json`) the gap narrows to +18 to +37 points (median +25; silence drawn per target, rerun after review 3 and again after the repeated "hello?" change: unchanged)
and the hardened agent still breaks no rule in any mix, I7 included. The timed assumptions
themselves are varied in the time model section below.

## Answering the caller on hold (assumption-heavy)

WarmTransferTask turns off the caller's input during the transfer, so "hello, are you still there?"
gets no answer. The model assumes an unanswered caller hangs up at the silence rate (10% per step,
not 2%). Under that assumption the hardened agent bridges 58.3% without this guard and 67.8% with
it. The direction is the point; a real measurement would settle the size.

## Giving the decision and the bridge a duration (review 2 M5; reworked after review 3; IVR window rule and repeated "hello?" at 3:17 AM,
numbers from that rerun)

`machine.TIMED` (off for every other number here) gives the human's decision 5 s ticks, the move
2 s, and adds one guard, `decision_timeout`: hang up a leg that hasn't accepted or declined after
20 s (not a refusal, so one retry is allowed). Without it the agent waits up to 60 s, which stands
for "forever": a silent leg never ends by itself (review 3 H3). It adds one rule, **I7: after a
human answers, the caller waits at most 45 s for that leg's yes or no** (review 3 H2).
`scripts/timed_check.py` -> `timed.json` (about 10 min).

Silence is now drawn per target, not per leg (review 3 M3): if a target's last answered leg was
silent, its next one is silent with chance `silent_repeat` = 0.8 (assumed; the same person a minute
later). Every sim number below uses that, unless it says otherwise.

- **The accept window is now a rule guard.** Hardened + retry stays clean (131.2 billion event
  orders, 45,288 states, depth 70, no truncation). Without the window it breaks I7 and nothing
  else. Taking out any other guard breaks the same rules with time as without it. In the sim, the
  no-window agent breaks I7 on 0.6% of calls with no silent legs, 7.4% at 10%, 14.2% at 20% and
  20.8% at 30%; with a 20 s or 40 s window, 0% in every case.
- How often a guard's rule breaks when it is removed moves with time (sim, 10% silent legs, the
  "worst rule" share): telling the human the caller left 2.0% -> 5.1% of calls; no-redial 15% ->
  21%; the fallback 33% -> 43%; closing rooms on failure 51% -> 59%.
- Waiting costs bridges: callers hang up on hold while the human thinks. With no accept window and
  no silent legs, hardened + retry bridges 64.8% against 67.8% with instant decisions; the defaults
  fall from 36.2% to 32.1% (decision per 5 s: accept 30%, decline 6%, drop 2%; all assumed).
- **Bridges, window vs no window** (4 seeds x 10,000 calls, paired; mean, then min to max over
  seeds). No silent legs: every window costs (10 s -11.7 points, 20 s -2.9, 30 s -0.9, 40 s -0.2).
  10% silent: 20 s -0.5, 30 s +1.5, 40 s +2.1 (+1.6 to +2.5). 20%: 20 s +1.6, 40 s +4.0. 30%:
  20 s +3.2, 40 s +5.4. Drawing silence per target lowers the gains: with a fresh draw on each
  redial (the old model) 40 s gained +2.5 at 10% and +7.6 at 30%; if the same person always stays
  away (`silent_repeat` 1.0), +1.2 and +3.8 (`repeat_sensitivity` in timed.json).
- **Varying the timed assumptions** (review 3 M4; silent share {0, 10, 30%} x accept per 5 s
  {15, 30, 50%}, 2 seeds x 10,000): a 40 s window costs at most 2.0 points (slow humans, no
  silent legs) and gains up to +6.1 (30% silent); a 20 s window ranges from -9.1 (slow humans, no
  silence) to +6.4. The no-window agent breaks I7 on 0% to 24% of calls across the grid
  (`timed_grid`).
- What it suggests: put a timer around the wait for connect_to_caller / decline_transfer
  (WarmTransferTask's docs describe no accept window). Set it near the p95 of measured time to
  decide, and under the 45 s rule; 40 s is that point under these assumed rates, so the number
  restates an input. With a window the agent keeps the rule on every call; without one it trades
  0.2 to 2.0 points of bridges on calm days for a caller left waiting on a silent line.
- Guard by guard in the sim (10% silent legs, same seed): the guards that keep the caller company
  matter more once the human takes time. Without hold audio during the brief the hardened agent
  loses 16 points of bridges; without answering "hello?" on hold, 11; without the one retry, 10.
- Four timed adapter scenarios (`TIMED_SCENARIOS`) are judged on outcome and the seven rules
  only (review 3 L5: the fake human answers any dial, so an agent that picks another target isn't
  failed for "event not possible"): a human who goes silent (hardened hangs up after 20 s and
  retries; the defaults wait 50 s and break I7), silent twice then the second queue declines, a
  slow yes inside the window, and a menu that says "yes" but never presses 1 (the hardened agent
  waits out the window and moves to the second queue; an agent that takes a spoken yes breaks I4).
- One accept-window rule for every leg (review 3 L3, fixed at the 3:17 AM run). With the time
  model on, an IVR whose "yes" matches the accept prompt but never presses 1 now stays on the line
  until the same window runs out as for a silent human; at expiry, a leg that said "yes" without
  pressing counts as a refusal (most likely a machine, never redialed), and a leg that said
  nothing does not (one retry). Untimed, the expiry is instant with the same rule, so no untimed
  number moved. Timed numbers moved by 0.5 points or less; hardened + retry stays clean.
- Known limits of the time model: `TIMED` is still a module switch, now set through
  `machine.model()`, which always restores it; scripts/timed_check.py now uses it everywhere and
  gives the same timed.json (review 3 L1, partial: not safe across threads);
  in the sim an unanswered "hello?" raises the hangup rate once, and repeats add nothing.
- Repeated "hello?" (review 3 L2, done at the 3:17 AM run in a cheaper form than the reverted
  2:40 try): with time on, the caller may ping once more for each 10 s waited on the current leg,
  up to 4 in all. It grows the timed state space 1.4x (hardened + retry stays clean) and moves
  bridges by 0.4 points or less (10% silent, 10,000 calls: hardened 56.7 -> 57.1%, without
  answering "hello?" 45.5 -> 45.8%), so answering on hold is worth the same ~11 points.
- Why the headline numbers stay untimed: no guard's value changes with time except the accept
  window, the exhaustive check has about 18x fewer states without durations (2,460 vs 45,288), and the timed section's inputs
  (time to decide, silent legs) are more assumed than the event rates. The timed numbers are a
  second view, quoted with their own baseline, not a replacement.

## Caveats

Synthetic calls, regex and cue words in place of LLM slot filling, assumed rates, coarse time
in the headline numbers (the decision and the bridge take 0 s there; the time model section above
adds durations: the only guard whose value changes is the accept window, which then protects I7). The earlier wording of each section, with older numbers, is in the artifact's
version history.
