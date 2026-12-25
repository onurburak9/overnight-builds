"""The agent team's own glue between the chain and the phone. Bugs may be planted here."""
from __future__ import annotations

import re
import time
from collections.abc import AsyncIterable

from livekit import rtc
from livekit.agents.voice import io

SPOKEN = {"Nguyen": "Win"}  # how the voice should say names it gets wrong
SYMBOLS = {".": "dot", "@": "at", "_": "underscore", "-": "dash", "+": "plus"}


def strip_markdown(text: str) -> str:
    """The voice must never read formatting marks."""
    return re.sub(r"\*+([^*]+?)\*+", r"\1", text)


def spell_email(email: str) -> str:
    """'jo.lee@x.com' -> 'j o dot l e e at x dot com' (domain words stay whole)."""
    local, _, domain = email.partition("@")
    out = [SYMBOLS.get(c, c) for c in local] + ["at"]
    out += [SYMBOLS.get(p, p) for p in re.split(r"([.-])", domain) if p]
    return " ".join(out)


async def sentences(text: AsyncIterable[str]) -> AsyncIterable[str]:
    """Hand the voice whole sentences, so it never starts on half a word."""
    buf = ""
    async for piece in text:
        buf += piece
        while m := re.search(r"[.!?]\s", buf):
            yield buf[: m.end()]
            buf = buf[m.end():]
    if buf.strip():
        yield buf


async def for_voice(text: AsyncIterable[str]) -> AsyncIterable[str]:
    async for s in sentences(text):
        s = strip_markdown(s)
        for name, say in SPOKEN.items():
            s = s.replace(name, say)
        yield s


class Speaker(io.AudioOutput):
    """Plays the agent's audio on the call and tells the session how much was played."""

    def __init__(self, phone) -> None:
        super().__init__(label="speaker", capabilities=io.AudioOutputCapabilities(pause=True),
                         sample_rate=phone.rate)
        self.phone = phone
        phone.on_first_frame = lambda: self.on_playback_started(created_at=time.time())
        phone.on_drained = self._drained

    async def capture_frame(self, frame: rtc.AudioFrame) -> None:
        await super().capture_frame(frame)
        self.phone.queue(frame)

    def flush(self) -> None:
        super().flush()
        self.phone.end_segment()

    def clear_buffer(self) -> None:
        if self.phone.busy:
            played = self.phone.clear()
            self.on_playback_finished(playback_position=played, interrupted=True)

    def pause(self) -> None:
        super().pause()
        self.phone.pause()

    def resume(self) -> None:
        super().resume()
        self.phone.resume()

    def _drained(self, played: float) -> None:
        self.on_playback_finished(playback_position=played, interrupted=False)
