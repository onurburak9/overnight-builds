"""For models that watch a shared screen: make sure every touch mark reaches the model.

LiveKit's default sampler sends 1 frame a second while the user speaks and 0.3 otherwise, so a mark that flashes for half a
second is usually never seen. Draw the marks in your app, numbered, and keep them until the turn ends. This sampler also sends a
frame just after each touch.

Gemini Live Duplex drops frames that come less than a second after the last one (livekit-agents 1.9.7), so an extra frame would be
lost there: pass min_gap=1.0, which waits for the next frame it will accept. That only works if the marks stay on screen.

    sampler = TouchSampler(); sampler.attach(ctx.room)      # listens on the same `touch` topic as touches.py
    AgentSession(..., video_sampler=sampler)
"""
from __future__ import annotations

import time

from livekit.agents.voice import VoiceActivityVideoSampler


class TouchSampler(VoiceActivityVideoSampler):
    def __init__(self, *, extra: tuple[float, ...] = (0.15, 0.45), min_gap: float = 0.0, **kw) -> None:
        super().__init__(**kw)
        self.extra = extra  # seconds after a touch: once if the video is quick, again if it trails the data channel
        self.min_gap = min_gap  # shortest time between two frames the model accepts
        self._due: list[float] = []
        self._sent: float | None = None

    def attach(self, room) -> None:
        room.on("data_received", lambda p: self.touched() if p.topic == "touch" else None)

    def touched(self) -> None:
        now = time.time()
        self._due = sorted([*self._due, *(now + d for d in self.extra)])[-20:]

    def __call__(self, frame, session) -> bool:
        now = time.time()
        if self.min_gap and self._sent is not None and now - self._sent < self.min_gap:
            return False
        extra = bool(self._due) and now >= self._due[0]
        self._due = [d for d in self._due if d > now]
        # extra frames come on top of the normal ones and never push them back
        if super().__call__(frame, session) or extra:
            self._sent = now
            return True
        return False
