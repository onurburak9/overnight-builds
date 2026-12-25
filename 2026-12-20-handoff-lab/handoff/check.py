"""Invariants I1-I6 and a bounded exhaustive checker over every order of environment events."""
from __future__ import annotations

from dataclasses import dataclass, field

from .machine import (MAX_DECISION_WAIT_S, MAX_SILENCE_S, Policy, State, enabled_events, start, step)

GOOD_OUTCOMES = {"bridged", "callback", "ticket"}

INVARIANTS = {
    "I1": "every call ends in one terminal state that gives the caller a next step",
    "I2": f"the caller never sits in silence on hold for more than {MAX_SILENCE_S} s",
    "I3": "every resource is released at the end (consult leg, consult room, hold audio)",
    "I4": "no caller detail reaches a machine (voicemail, IVR or recording)",
    "I5": "no redial loop: never redial a target that declined, rejected or went to a machine, and at most two dials per target",
    "I6": "a briefed human is told when the caller leaves, before the consult leg ends",
    "I7": f"after a human answers, the caller waits at most {MAX_DECISION_WAIT_S} s for that leg's yes or no (time model only)",
}


def violations(s: State) -> list[str]:
    """Invariants broken in state s. Safety ones (I2, I4, I5, I6) hold at every step; I1 and I3 at the end."""
    v = []
    if s.max_silence_s > MAX_SILENCE_S:
        v.append("I2")
    if s.leak:
        v.append("I4")
    if max(s.dials) > 2 or s.redialed_refused:
        v.append("I5")
    if s.human_left_untold:
        v.append("I6")
    if s.max_decision_s > MAX_DECISION_WAIT_S:
        v.append("I7")
    if s.terminal:
        ok = (s.outcome in GOOD_OUTCOMES and not s.bridged_to_nobody
              and not s.bridged_to_absent_caller)
        if not ok:
            v.append("I1")
        if s.leg not in ("none",) or s.rooms_open or s.hold_audio:
            v.append("I3")
    return v


@dataclass
class Report:
    policy: str
    states: int = 0
    terminals: int = 0
    paths: int = 0
    max_depth: int = 0
    violating_paths: dict = field(default_factory=dict)   # invariant -> count of terminal paths
    first_trace: dict = field(default_factory=dict)       # invariant -> shortest event list
    outcomes: dict = field(default_factory=dict)
    truncated: int = 0

    @property
    def clean(self) -> bool:
        return not self.violating_paths and not self.truncated


def check(p: Policy, depth: int = 14) -> Report:
    """Enumerate every event order up to `depth` events. Counts paths, distinct states, and keeps
    the shortest trace for each broken invariant. A path still running at the bound is reported
    as truncated (so a clean result can't hide a never-ending transfer)."""
    r = Report(policy=p.name)
    seen: set[State] = set()
    # Memoised count of terminal paths below a state, per invariant set, to keep this fast.
    memo: dict[State, tuple] = {}

    def walk(s: State, trace: tuple, d: int) -> tuple:
        seen.add(s)
        r.max_depth = max(r.max_depth, d)
        bad_here = violations(s)
        for inv in bad_here:
            if inv not in r.first_trace or len(trace) < len(r.first_trace[inv]):
                r.first_trace[inv] = trace
        if s.terminal:
            key = (s.outcome, tuple(sorted(set(bad_here))))
            return ((key, 1),)
        if s in memo:
            return memo[s]
        evs = enabled_events(s)
        if d >= depth or not evs:
            out = ((("__truncated__", ()), 1),)
            memo[s] = out
            return out
        acc: dict = {}
        for e in evs:
            for key, n in walk(step(s, e, p), trace + (e,), d + 1):
                acc[key] = acc.get(key, 0) + n
        out = tuple(acc.items())
        memo[s] = out
        return out

    for (outcome, bad), n in walk(start(p), (), 0):
        r.paths += n
        if outcome == "__truncated__":
            r.truncated += n
            continue
        r.terminals += n
        r.outcomes[outcome] = r.outcomes.get(outcome, 0) + n
        for inv in bad:
            r.violating_paths[inv] = r.violating_paths.get(inv, 0) + n
    r.states = len(seen)
    return r


def replay(p: Policy, trace) -> list[State]:
    s = start(p)
    out = [s]
    for e in trace:
        s = step(s, e, p)
        out.append(s)
    return out


def shortest_traces(p: Policy, depth: int = 40) -> dict:
    """Breadth-first: for each broken invariant, a shortest event list that breaks it."""
    from collections import deque
    out: dict = {}
    seen = {start(p)}
    q = deque([(start(p), ())])
    while q:
        s, trace = q.popleft()
        for inv in violations(s):
            out.setdefault(inv, trace)
        if s.terminal or len(trace) >= depth:
            continue
        for e in enabled_events(s):
            n = step(s, e, p)
            if n not in seen:
                seen.add(n)
                q.append((n, trace + (e,)))
    return out
