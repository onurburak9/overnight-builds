"""A touch in a silence means "I'm not done": keep the user's turn open a little longer.

Some people stop talking, touch, and only then say "there". LiveKit 1.9.7 can end the turn 0.3 to 0.5 s after the voice stops.
This wraps the session's turn detector so that a touch made after the voice stopped keeps the turn open for `hold` seconds more.
Speaking again cancels the wait, as it always does in LiveKit.

    log = TouchLog(describe); log.attach(ctx.room)
    agent = TouchAgent(instructions="...", touches=log, turn_handling=patient(log))   # needs a VAD, which AgentSession has by default

min_delay is how long a finger has to arrive, so use about 0.8 s here, not the default 0.3. Every turn pays that wait, touch
or not, unless you pass quick=0.3: then only turns that stop mid-sentence do.
A touch counts while the turn is still open. With a slow transcript that includes the wait for it, if the speech-to-text sends interim results.
Uses names that livekit-agents doesn't export, so pin the version and run test_hold.py after an upgrade.
"""
from __future__ import annotations

import asyncio
import re
import time
import weakref

from livekit.agents import __version__, inference
from livekit.agents.inference.eot.base import MIN_SILENCE_DURATION_MS, _BaseStreamingTurnDetectorStream


OLDEST = (1, 8, 13)  # tested on 1.8.13, 1.9.0 and 1.9.7. Up to 1.8.11 this adds about 3.5 s before every answer, with no error


def check_version(v: str = __version__) -> None:
    if tuple(int(x) for x in re.findall(r"\d+", v)[:3]) < OLDEST:
        raise RuntimeError(f"hold.py needs livekit-agents 1.8.13 or newer, this is {v}: before that it would delay every answer")


# English words after which a sentence isn't over: "he goes to", "give". The same list as in bench/turn/unsure.js.
OPEN = frozenset("""
a an the to from for with at on in into onto by of off over around behind between under near toward towards and or then but so because while
when if as like his my your their our is are was be goes go cuts passes pass put puts move moves swap um uh i we it's he's she's i'd i'll
gonna wanna want not just even all kind sort number about give gives get gets take takes make show mark highlight have has had i'd i'm want
need let let's find bring brings hit hits send sends
""".split())


def unfinished(text: str) -> bool:
    last = re.findall(r"[a-z0-9']+", text.lower().replace("\u2019", "'"))[-1:]
    return not last or last[0] in OPEN


class TouchTurnDetector(inference.TurnDetector):
    def __init__(self, touches, *, hold: float = 2.0, watch: float = 0.8, before: float = 0.15, owed: float = 1.0, most: float = 6.0,
                 max_delay: float = 2.5, quick: float | None = None, **kw) -> None:
        """hold: seconds the turn stays open after a touch. watch: how long after the voice stops to look for a first touch; use your
        min_delay, then looking costs nothing. before: a touch this long before the voice stopped counts too. owed: and one this long before counts
        when there were more touches than pointing words, so a "there" is still to come (needs TouchAgent, which knows the words). most: never hold longer
        than this in one silence. max_delay: your endpointing max_delay, which LiveKit waits anyway when the detector says "unfinished". quick: look only
        this long when the words so far could be a whole sentence, None to always look for `watch`. kw: as for inference.TurnDetector."""
        check_version()
        super().__init__(**kw)
        self.touches, self.hold, self.watch, self.before, self.most = touches, hold, watch, before, most
        self.max_delay, self.owed, self.quick, self._streams = max_delay, owed, quick, weakref.WeakSet()
        touches.hold = hold  # TouchAgent then waits as long before it takes a touch for a late one of the last turn

    def release(self) -> None:
        """Ends every hold now. Call it before `session.aclose()` or a handoff, which otherwise wait for the hold to run out."""
        for s in self._streams:
            s.let_go, s.released = True, time.time()

    def stream(self, **kw):
        s = super().stream(**kw)
        s.__class__ = _HeldStream  # the parent builds its stream by name, so there is no other place to put ours
        s.held_by, s.let_go, s.released, s._stopped, s._out, s._wait = self, False, 0.0, None, None, None
        self._streams.add(s)
        return s


class _HeldStream(_BaseStreamingTurnDetectorStream):
    """The usual stream, except that an answer waits while a touch keeps the turn open."""

    @property
    def prediction_timeout(self) -> float:  # LiveKit gives up after this long, so it has to cover the longest hold
        return super().prediction_timeout + self.held_by.most + 0.5

    def on_end_of_user_speech(self, ended_at: float) -> None:
        self._stopped = ended_at
        super().on_end_of_user_speech(ended_at)

    def predict(self, chat_ctx=None):
        self.let_go = time.time() - self.released < 1  # not for good: a detector on the session outlives the handoff it was released for
        inner = super().predict(chat_ctx)  # also ends an older wait
        self._stopped = time.time() - MIN_SILENCE_DURATION_MS / 1000  # LiveKit asks after this much silence, and says the exact time later
        self._out = asyncio.get_running_loop().create_future()
        self._wait = asyncio.create_task(self._hold(inner, self._out))
        return self._out

    def cancel_inference(self, *, timed_out: bool = False) -> None:
        if self._wait is not None:
            self._wait.cancel()
        if self._out is not None and not self._out.done():
            self._out.set_result(self._default_event(0.0))
        self._wait = self._out = None
        super().cancel_inference(timed_out=timed_out)

    async def _hold(self, inner, out) -> None:
        d = self.held_by
        await asyncio.wait([inner], timeout=super().prediction_timeout)
        if inner.done():
            event = inner.result()
        else:  # LiveKit would have gone on without an answer here, and moved from the cloud model to the local one
            event = self._default_event(1.0)
            _BaseStreamingTurnDetectorStream.cancel_inference(self, timed_out=True)
        low = await self.unlikely_threshold(None)
        watch = max(d.watch, d.max_delay) if low is not None and event.end_of_turn_probability < low else d.watch
        while not self.let_go:
            final, interim = d.touches.words()  # neither known: only a touch in the silence holds
            since = self._stopped - (d.owed if (final or interim) and d.touches.owed() else d.before)
            held = [t.got + d.hold for t in d.touches.peek() if t.got > since]
            soon = d.quick is not None and watch == d.watch and final and not interim and not unfinished(final)  # an interim: a final is still to come
            left = min(max([self._stopped + (d.quick if soon else watch), *held]), self._stopped + d.most) - time.time()
            waiting = interim and not final and time.time() < self._stopped + min(watch + 2, d.most)  # not for ever: a transcript can get lost
            if left <= 0 and not waiting:
                break
            await asyncio.sleep(0.03)
        if not out.done():
            out.set_result(event)


def patient(touches, *, min_delay: float = 0.8, max_delay: float = 2.5, hold: float = 2.0, quick: float | None = None, **kw) -> dict:
    """turn_handling for one agent or the whole session: the usual turn detector plus the hold.

    quick=0.3: only a turn that stops on a word like "to", "the" or "give" waits min_delay; the others go at 0.3 s, LiveKit's default (about 0.5 s in
    practice). English only. Needs the transcript within about 0.4 s, or a speech-to-text that sends interims. It misses a pause after a word that could end a sentence ("he screens [touch] there")."""
    detector = TouchTurnDetector(touches, hold=hold, watch=min_delay, max_delay=max_delay, quick=quick, **kw)
    return {"turn_detection": detector, "endpointing": {"min_delay": min_delay if quick is None else quick, "max_delay": max_delay}}
