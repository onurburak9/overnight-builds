"""Weighted Monte Carlo over the same state machine: "% of calls", not "% of event orders".

Every rate below is an assumption, stated so it can be changed (the page shows them as knobs).
None comes from measured traffic. They are rough per-step chances for a contact center line:
"""
from __future__ import annotations

import random
from dataclasses import dataclass, asdict

from .check import violations
from . import machine as _machine
from .machine import Policy, State, enabled_events, start, step


@dataclass(frozen=True)
class Rates:
    answer_human: float = 0.15     # per 5 s ring tick
    answer_machine: float = 0.025  # human's line goes to voicemail / an IVR, per tick, and the
                                   # live-human check catches it
    answer_ivr: float = 0.005      # a machine pickup that the check misses (1 in 6 machine pickups)
    ivr_ends: float = 0.15         # per step, the IVR or recording hangs up
    busy: float = 0.02
    reject: float = 0.01
    unavailable: float = 0.01
    hangup_on_hold: float = 0.02   # caller gives up, per step, while hold audio plays
    hangup_in_silence: float = 0.10  # per step while the caller hears nothing, or after an
                                     # unanswered "hello?"
    caller_speaks: float = 0.10
    accept: float = 0.80           # after the brief
    decline: float = 0.15
    human_drop: float = 0.05
    drop_mid_bridge: float = 0.03
    restart: float = 0.002         # worker restart, per step
    # Time model only (machine.TIMED): per 5 s decision tick instead of an instant decision.
    t_accept: float = 0.30
    t_decline: float = 0.06
    t_drop: float = 0.02
    t_silent_drop: float = 0.0     # per tick, a silent leg hangs up by itself (a phone set down
                                   # doesn't; review 3 H3)
    silent_leg: float = 0.0        # share of answered legs that never accept or decline (the person
                                   # walked off, put the phone down, or is talking to someone else)
    silent_repeat: float = 0.8     # review 3 M3: if a target's last answered leg was silent, the
                                   # chance its next one is too (the same person a minute later).
                                   # None means draw fresh with silent_leg, as before.


def weights(s: State, r: Rates, silent: bool = False) -> dict:
    ev = enabled_events(s)
    timed = "decision_tick" in ev or (s.phase == "awaiting_decision" and _machine.TIMED)
    w = {}
    for e in ev:
        if e == "caller_hangup":
            w[e] = (r.hangup_in_silence if (not s.hold_audio or s.caller_unanswered)
                    else r.hangup_on_hold)
        elif e == "caller_speaks":
            w[e] = r.caller_speaks
        elif e in ("answer_human", "answer_machine", "answer_ivr", "busy", "reject", "unavailable",
                   "ivr_ends"):
            w[e] = getattr(r, e)
        elif e == "human_accept":
            w[e] = 0.0 if (timed and silent) else (r.t_accept if timed else r.accept)
        elif e == "human_decline":
            w[e] = 0.0 if (timed and silent) else (r.t_decline if timed else r.decline)
        elif e == "human_drop":
            w[e] = (r.drop_mid_bridge if s.phase == "bridging"
                    else ((r.t_silent_drop if silent else r.t_drop) if timed else r.human_drop))
        elif e == "agent_restart":
            w[e] = r.restart
        elif e == "bridge_complete":
            w[e] = 1.0
    for t in ("tick", "decision_tick"):
        if t in ev:
            w[t] = max(0.0, 1.0 - sum(w.values()))
    if not any(w.values()):
        # A silent leg past the wait cap with hold audio on: only the caller's hangup is left.
        w = {e: (1.0 if e == "caller_hangup" else 0.0) for e in w} if "caller_hangup" in w else w
    return w


def simulate(p: Policy, n: int = 20_000, rates: Rates = Rates(), seed: int = 1) -> dict:
    rng = random.Random(seed)
    outcomes, inv = {}, {}
    steps_total = 0
    for _ in range(n):
        s = start(p)
        silent, prev_phase = False, s.phase
        was_silent = {}                    # target -> its last answered leg was silent
        for _ in range(200):
            if s.terminal:
                break
            if _machine.TIMED and s.phase == "awaiting_decision" and prev_phase != s.phase:
                if rates.silent_repeat is not None and s.target in was_silent:
                    silent = rng.random() < (rates.silent_repeat if was_silent[s.target]
                                             else rates.silent_leg)
                else:
                    silent = rng.random() < rates.silent_leg
                was_silent[s.target] = silent
            prev_phase = s.phase
            w = weights(s, rates, silent)
            evs, ws = zip(*w.items())
            s = step(s, rng.choices(evs, ws)[0], p)
            steps_total += 1
        o = s.outcome or "unfinished"
        if o == "bridged" and (s.bridged_to_nobody or s.bridged_to_absent_caller):
            o = "bridged_broken"   # human moved into an empty room, or caller into one with nobody
        elif o == "bridged" and s.redialed_refused:
            o = "bridged_after_redialing_a_no"
        outcomes[o] = outcomes.get(o, 0) + 1
        for v in set(violations(s)):
            inv[v] = inv.get(v, 0) + 1
    return {"policy": p.name, "n": n, "rates": asdict(rates),
            "outcomes": {k: v / n for k, v in sorted(outcomes.items())},
            "violations": {k: v / n for k, v in sorted(inv.items())},
            "any_violation": None}


def any_violation_rate(p: Policy, n: int = 20_000, rates: Rates = Rates(), seed: int = 1) -> float:
    """Untimed only: it ignores silent_leg (use simulate()["violations"] with the time model)."""
    rng = random.Random(seed)
    bad = 0
    for _ in range(n):
        s = start(p)
        for _ in range(200):
            if s.terminal:
                break
            evs, ws = zip(*weights(s, rates).items())
            s = step(s, rng.choices(evs, ws)[0], p)
        bad += bool(violations(s))
    return bad / n
