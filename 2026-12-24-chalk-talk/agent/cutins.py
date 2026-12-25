"""How often does your agent answer before the user has finished? Counts it in live calls, changes nothing.

    cut = CutIns(on_case=lambda c: log.info("cut in: %s", c)); cut.attach(session)        # any LiveKit agent
    cut.attach(session, touches=agent.touches)                                             # also: was a touch in the gap?

A cut-in here: the turn was closed, and the user spoke again within `within` seconds of falling silent. That is an upper bound. It also
catches afterthoughts, "mm-hm" and "hello?", so read a few cases before you trust the rate. Prometheus names:
voice_user_turns_total, voice_cut_ins_total{answer="heard|unheard", touch="yes|no"}, voice_cut_in_gap_seconds.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from prometheus_client import Counter, Histogram

TURNS = Counter("voice_user_turns", "User turns the agent closed")
CUTS = Counter("voice_cut_ins", "Closed turns after which the user soon spoke again", ["answer", "touch"])
GAP = Histogram("voice_cut_in_gap_seconds", "Silence between the two halves", buckets=(0.3, 0.5, 0.8, 1, 1.25, 1.5, 2, 3))


@dataclass
class Case:
    first_half: str
    gap: float      # seconds of silence between the two halves
    heard: bool     # had the agent already started to speak?
    touched: bool   # did a touch land in the silence?


class CutIns:
    def __init__(self, *, within: float = 2.0, on_case: Callable[[Case], None] | None = None) -> None:
        self.within, self.on_case = within, on_case
        self.turns = self.cuts = 0
        self._stopped: float | None = None  # when the voice stopped
        self._closed: str | None = None     # the words of the turn that was closed in this silence
        self._heard = False
        self._touches = None

    def attach(self, session, touches=None) -> None:
        self._touches = touches
        session.on("user_state_changed", self._user)
        session.on("agent_state_changed", self._agent)
        session.on("conversation_item_added", self._item)

    def _agent(self, ev) -> None:
        if ev.new_state == "speaking":
            self._heard = True

    def _item(self, ev) -> None:
        if getattr(ev.item, "role", None) == "user":
            TURNS.inc()
            self.turns += 1
            self._closed, self._heard = ev.item.text_content or "", False

    def _user(self, ev) -> None:
        at = getattr(ev, "speech_timestamp", None) or ev.created_at
        if ev.new_state != "speaking":
            if ev.old_state == "speaking":
                self._stopped = at
            return
        closed, stopped, self._closed, self._stopped = self._closed, self._stopped, None, None
        if closed is None or stopped is None or at - stopped > self.within:
            return
        touched = any(stopped - 0.15 < t <= at for t in getattr(self._touches, "recent", ()))
        case = Case(closed, round(at - stopped, 2), self._heard, touched)
        self.cuts += 1
        CUTS.labels("heard" if case.heard else "unheard", "yes" if touched else "no").inc()
        GAP.observe(case.gap)
        if self.on_case:
            self.on_case(case)
