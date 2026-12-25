"""Don't book on half a sentence: a tool that can't be undone waits until the user has really gone quiet.

LiveKit 1.9.7 may close a turn 0.3 to 0.5 s after the voice stops. A model that gets "book me a table for" may already call a tool, and a tool that has
started keeps running when the user speaks on. Attach once, before the first turn, then put two lines at the top of each tool that matters:

    quiet = Quiet(session)

    @function_tool
    async def book(ctx: RunContext, people: int):
        if held := await quiet.settled(ctx):  # None once the user has been quiet for 1.5 s
            return held                       # they spoke again: nothing is booked, and the model is told so
        ...

The wait counts from when the voice stopped, so the turn's own delay and the model's thinking time are already part of it.
What `held` does: if the user's voice stopped the reply, the next turn has both halves of the sentence, so it only leaves a note. If the reply goes on
(an uninterruptible one, `min_words`, a short word), it hands the model the new words, or says that none came through, and lets it speak.
Don't raise StopResponse for this: LiveKit writes it down as an empty result that isn't an error, which reads as if the booking went through.
A pause longer than `secs` still gets through, so read back what a booking says before you make it. With push-to-talk you don't need this.
A cough at the wrong moment can make the model ask once for nothing. If the words come very late, the model may see them twice.
Tested with LiveKit's own voice and turn detectors; not with a speech-to-speech model.
"""
from __future__ import annotations

import asyncio
import time

from livekit.agents import ToolResult


class Quiet:
    def __init__(self, session, *, secs: float = 1.5, most: float = 10.0) -> None:
        """secs: how long the user has to be quiet. most: never keep a tool waiting longer; in noise that doesn't end, the model has to ask."""
        self.session, self.secs, self.most = session, secs, most
        self.held = 0  # tool calls that were not carried out, for your metrics
        self._stopped = 0.0  # when the voice last stopped. 0: nobody spoke yet, as with a typed message
        self._replies = 0
        self._spoke = 0  # how often the user started to speak
        self._finals: list[str] = []
        self._interim = ""
        self._last_final = 0.0
        self._asked: int | None = None  # how many finals there were when noise last made the model ask
        self._tasks: set[asyncio.Task] = set()
        self._mark: dict[str, tuple[int, int, str]] = {}  # reply -> (spoke, finals, interim) when it was made, so words said while the model was thinking count too
        session.on("user_state_changed", self._state)
        session.on("user_input_transcribed", self._heard)
        session.on("speech_created", lambda ev: self._begin(ev.speech_handle.id))

    def _begin(self, reply: str) -> tuple[int, int, str]:
        self._replies += 1
        self._mark[reply] = self._spoke, len(self._finals), self._interim
        while len(self._mark) > 50:
            self._mark.pop(next(iter(self._mark)))
        return self._mark[reply]

    def _state(self, ev) -> None:
        if ev.new_state == "speaking":
            self._spoke += 1
        elif ev.old_state == "speaking":
            self._stopped = getattr(ev, "speech_timestamp", None) or ev.created_at

    def _heard(self, ev) -> None:
        if ev.is_final:
            if ev.transcript.strip():
                self._finals.append(ev.transcript.strip())
                self._last_final = time.time()
        self._interim = "" if ev.is_final else ev.transcript.strip()

    async def settled(self, ctx, secs: float | None = None) -> ToolResult | None:
        """None: go ahead. Otherwise return what you get as the tool's result, and do nothing else."""
        secs, begun, reply = self.secs if secs is None else secs, time.time(), ctx.speech_handle
        spoke, finals, early = self._mark.get(reply.id) or self._begin(reply.id)
        said_yes = self._asked is not None and len(self._finals) > self._asked  # they answered the question: go by the words, the voice detector hears only noise
        while True:
            if reply.interrupted:
                self.held += 1
                self._later(self._nudge(len(self._finals)))
                return ToolResult("Not done: the user was still talking when this was called. Read everything they said and call it again if it still fits.", reply_required=False)
            new = self._finals[finals:]
            if new and early and new[0] == early:  # the reply was made from an early transcript, and this is the same one made final
                new = new[1:]
            calm = time.time() - self._last_final >= secs if said_yes else self.session.user_state != "speaking" and time.time() - self._stopped >= secs
            if calm and not new and (said_yes or self._spoke == spoke):
                self._asked = None
                return None
            if calm or time.time() - begun > self.most:
                break
            await asyncio.sleep(0.03)
        self.held += 1
        said = " ".join(x for x in [*new, self._interim] if x)
        self._begin(reply.id)  # the same reply may call the tool again
        if said:
            return ToolResult(f'Not done: the user went on talking after this was called and said: "{said}". Take that into account and call it again if it still fits.')
        self._asked = len(self._finals)
        return ToolResult("Not done: there was speech or noise after this was called and no words came through. Say what you are about to do and ask if that is right.")

    def _later(self, coro) -> None:
        self._tasks.add(t := asyncio.create_task(coro))
        t.add_done_callback(self._tasks.discard)

    async def _nudge(self, finals: int, wait: float = 2.5) -> None:
        """A noise can stop the reply too, and then no turn follows: after 2.5 quiet seconds without a word, let the model try again."""
        replies, end = self._replies, time.time() + self.most
        while time.time() < end:
            await asyncio.sleep(0.1)
            if len(self._finals) > finals or self._interim or self._replies != replies or self.session.agent_state in ("speaking", "thinking"):
                return
            if self.session.user_state != "speaking" and time.time() - self._stopped >= wait:
                try:
                    self.session.generate_reply()
                except RuntimeError:
                    pass  # the call is over
                return
