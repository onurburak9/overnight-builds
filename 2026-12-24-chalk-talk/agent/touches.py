"""Let a LiveKit voice agent see what the user touched while talking.

The client sends each touch on a data topic; the agent puts the turn's touches, in order, next to the words the model reads.
No word times needed, so it works with any speech-to-text. See README.md for why order is enough.

    class Coach(TouchAgent): ...
    agent = Coach(instructions=...); agent.touches.attach(ctx.room)
"""
from __future__ import annotations

import asyncio
import json
import logging
import math
import re
import time
import weakref
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field

from livekit.agents import Agent, function_tool, llm

logger = logging.getLogger("touches")
TOPIC = "touch"
REDO = "The user touched once more just after speaking. Read the last message again with all its touches and call the tool again."
POINTING = re.compile(r"\b(he|him|she|her|this|that|here|there|these|those)\b", re.I)
NOT_POINTING = re.compile(r"\b(?:that's|there's|that(?= (?:he|she|they|we|you|i|it)\b))", re.I)


def pointed(text: str) -> int:
    """How many touches the words ask for, roughly: "these two" asks for two, "I think that he" for one."""
    words = [w.lower() for w in POINTING.findall(NOT_POINTING.sub(" ", text.replace("\u2019", "'")))]
    return len(words) + sum(w in ("these", "those") for w in words)


@dataclass
class Touch:
    id: str
    seq: int
    text: str        # what the model should read, such as "(24,29) near O5"
    t: float         # client clock, seconds
    got: float = field(default_factory=time.time)


class TouchLog:
    """Keeps touches until a turn takes them. Survives late, repeated and reordered packets."""

    def __init__(self, describe: Callable[[dict], str] | None = None, keep: int = 200, max_age: float = 30.0) -> None:
        self.describe = describe or (lambda d: str(d.get("text", ""))[:120])
        self.waiting: list[Touch] = []
        self.version = 0
        self._seen: dict[str, None] = {}
        self._keep, self._max_age = keep, max_age
        self._new = asyncio.Event()
        self.on_touch: Callable[[], None] | None = None
        self.recent: deque[float] = deque(maxlen=20)  # when the last ones came, kept after a turn takes them (for cutins.py)
        self._agent: Callable[[], Agent | None] = lambda: None
        self.hold = 0.0  # set by hold.TouchTurnDetector

    def belongs_to(self, agent: Agent) -> None:
        """The agent whose turn it is, so that hold.py can see the words so far. TouchAgent does this itself."""
        self._agent = weakref.ref(agent)

    def words(self) -> tuple[str, str]:
        """The open turn as LiveKit has it: final words, and the interim after them. Its own copy, so nothing is left over from a turn that was
        cleared, skipped or cut short. Private names in 1.9.7: if they change, only a touch in the silence holds."""
        try:
            heard = self._agent()._get_activity_or_raise()._audio_recognition
            return heard._audio_transcript.strip(), heard._audio_interim_transcript.strip()
        except (AttributeError, RuntimeError, TypeError):
            return "", ""

    def attach(self, room) -> None:
        room.on("data_received", lambda p: self.receive(p.data, p.topic))

    def receive(self, data: bytes, topic: str | None = TOPIC) -> bool:
        if topic != TOPIC:
            return False
        try:
            d = json.loads(data)
            t, seq = float(d["t"]), int(d["seq"])
            touch = Touch(str(d["id"]), seq, self.describe(d), t)
        except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
            return False  # never let a bad packet end the call
        if not math.isfinite(t) or touch.id in self._seen:
            return False
        self._seen[touch.id] = None
        while len(self._seen) > self._keep:
            self._seen.pop(next(iter(self._seen)))
        self.waiting.append(touch)
        self.recent.append(touch.got)
        self.waiting.sort(key=lambda x: x.seq)
        del self.waiting[: -self._keep]
        self.version += 1
        self._new.set()
        if self.on_touch:
            self.on_touch()
        return True

    def peek(self) -> list[Touch]:
        old = time.time() - self._max_age
        self.waiting = [t for t in self.waiting if t.got >= old]
        return list(self.waiting)

    def take(self) -> list[Touch]:
        out, self.waiting = self.peek(), []
        return out

    def owed(self) -> bool:
        """More touches than pointing words so far: a "here" or "there" is probably still to come."""
        return len(self.peek()) > pointed(" ".join(self.words()))

    async def wait_for(self, n: int, timeout: float) -> bool:
        """Wait until n touches are here or the time is up."""
        end = time.monotonic() + timeout
        while len(self.peek()) < n:
            left = end - time.monotonic()
            if left <= 0:
                return False
            self._new.clear()
            try:
                await asyncio.wait_for(self._new.wait(), left)
            except asyncio.TimeoutError:
                return False
        return True


def written(touches: list[str]) -> str:
    return "touches in order: " + ("; ".join(f"#{i} {t}" for i, t in enumerate(touches, 1)) or "none")


class TouchAgent(Agent):
    """Keeps the touches beside the message (in `extra`) and writes them in only when the model is called, so the
    transcript stays clean and an early (preemptive) reply is thrown away only when a touch arrived after it began."""

    late_wait = 0.0  # seconds to hold the reply when more was pointed at than touched. Usually not worth it: see results/late.txt
    late_fix = 1.0   # seconds after the turn ended in which a touch that was still owed makes the agent answer again
    late_hold = 0.5  # first wait this long: people touch before they speak, so if they start talking the touch is for the next turn
    redo_tools = False  # True only if every tool may safely run twice (drawing is fine, booking is not)

    def __init__(self, *a, describe=None, touches: TouchLog | None = None, max_age: float = 30.0, **kw) -> None:
        super().__init__(*a, **kw)
        self.touches = touches or TouchLog(describe, max_age=max_age)  # handing off to another TouchAgent? give it this one's `touches`
        if self.touches._agent() is None:  # built for a later handoff? then the agent that is talking keeps the log until on_enter
            self.touches.on_touch = self._touched
            self.touches.belongs_to(self)
        self._used_by_early_reply: int | None = None
        self._turn: tuple[llm.ChatMessage, int, float] | None = None  # the last turn, how much it pointed at, when it ended
        self._redo: asyncio.Task | None = None
        self._ran_tool = False  # did the newest reply call a tool?

    async def on_enter(self) -> None:  # the log may be shared: the agent that is talking now owns it
        self.touches.on_touch = self._touched
        self.touches.belongs_to(self)

    async def text_input(self, session, ev) -> None:
        """For typed messages, which never reach `on_user_turn_completed`. Pass it as the room's text callback:
        RoomOptions(text_input=TextInputOptions(text_input_cb=agent.text_input))"""
        self._turn = None
        await session.interrupt()
        msg = llm.ChatMessage(role="user", content=[ev.text], extra={"touches": [t.text for t in self.touches.take()]})
        session.generate_reply(user_input=msg)

    async def on_user_turn_completed(self, turn_ctx: llm.ChatContext, new_message: llm.ChatMessage) -> None:
        await TouchAgent.on_enter(self)  # again here, for a subclass whose own on_enter doesn't call this one
        pointing = pointed(new_message.text_content or "")
        if self.late_wait > 0 and len(self.touches.peek()) < pointing:
            await self.touches.wait_for(pointing, self.late_wait)
        stale = self._used_by_early_reply is not None and self._used_by_early_reply != self.touches.version
        new_message.extra["touches"] = [t.text for t in self.touches.take()]
        if stale:  # any change to turn_ctx makes the session drop the early reply and ask again
            turn_ctx.add_message(role="system", content="The user touched the screen again while finishing the sentence.")
        self._used_by_early_reply = None
        self._turn = (new_message, pointing, time.monotonic())

    def _touched(self) -> None:
        """A touch came in. If the turn just ended and still owed one, it belongs there and not to the next turn."""
        if self._turn is None or (self._redo and not self._redo.done()):
            return
        msg, pointing, ended = self._turn
        if time.monotonic() - ended > self.late_fix or len(msg.extra["touches"]) >= pointing or self.session.user_state == "speaking":
            return
        self._redo = asyncio.create_task(self._answer_again(msg))

    async def _answer_again(self, msg: llm.ChatMessage) -> None:
        end = time.monotonic() + max(self.late_hold, self.touches.hold)
        while time.monotonic() < end:
            await asyncio.sleep(0.05)
            if self.session.user_state == "speaking" or self._turn is None or self._turn[0] is not msg:
                return  # they went on talking: the touch waits for that turn
        again = self.redo_tools or not self._ran_tool  # a tool can't be taken back, so never run it twice: only note the touch for later
        if again:
            try:
                await self.session.interrupt()
            except RuntimeError:
                return  # this reply may not be interrupted: leave the touch for the next turn
            again = self.redo_tools or not self._ran_tool  # it may have called one just now
        ctx = self.chat_ctx.copy()
        # an adopted early reply keeps its own copy of the message, with another id
        kept = ctx.get_by_id(msg.id) or next((m for m in reversed(ctx.items) if m.type == "message" and m.role == "user"), None)
        if kept is None or kept.text_content != msg.text_content:
            return
        kept.extra["touches"] = msg.extra["touches"] = [*msg.extra["touches"], *(t.text for t in self.touches.take())]
        await self.update_chat_ctx(ctx)
        if again:
            self.session.generate_reply(**({"instructions": REDO} if self._ran_tool else {}))

    async def llm_node(self, chat_ctx, tools, model_settings):
        ctx = chat_ctx.copy()
        if self.redo_tools:  # after an interruption LiveKit 1.9.7 tells the model not to repeat its calls: here it should
            ctx.items[:] = [i for i in ctx.items if i.id != "lk.unheard_results_note"]
        users = [i for i in ctx.items if i.type == "message" and i.role == "user"]
        since = ctx.items[ctx.items.index(users[-1]) + 1:] if users else []
        if not any(i.type == "function_call_output" for i in since):
            self._ran_tool = False  # a new reply, not the second half of one that used a tool
        for i, m in enumerate(users):
            got = m.extra.get("touches")
            if got is None and m is users[-1]:  # an early reply: the turn isn't over, so use what is here so far
                got = [t.text for t in self.touches.peek()]
                self._used_by_early_reply = self.touches.version
            if got:
                k = ctx.items.index(m)
                ctx.items[k] = m.model_copy(update={"content": [*m.content, f"[{written(got)}]"]})
        async for chunk in Agent.default.llm_node(self, ctx, tools, model_settings):
            if getattr(getattr(chunk, "delta", None), "tool_calls", None):
                self._ran_tool = True
            yield chunk


class RealtimeTouchAgent(Agent):
    """For speech-to-speech models, which may never call `on_user_turn_completed`: each touch goes into the model's
    conversation as soon as it lands, as a short user text. Only for models with `capabilities.mutable_chat_context`.
    Tested against a fake model only. How a real one weighs these notes, or whether it answers them, is unknown."""

    def __init__(self, *a, describe=None, **kw) -> None:
        super().__init__(*a, **kw)
        self.touches = TouchLog(describe)
        self.touches.on_touch = self._touched
        self._sending: asyncio.Task | None = None
        self._count = 0
        self._refused: bool | None = None

    def _touched(self) -> None:
        if self._refused is None:  # also covers a subclass that has its own on_enter
            self._look()
        if self._refused:
            return
        if self._sending is None or self._sending.done():
            self._sending = asyncio.create_task(self._send())

    async def on_enter(self) -> None:
        self._look()

    def _look(self) -> None:
        """An error raised here would only end up in a log, so say it loudly and send nothing. Better: call check(model) before start()."""
        try:
            self.check(self.llm if isinstance(self.llm, llm.RealtimeModel) else self.session.llm)
            self._refused = False
        except ValueError as e:
            self._refused = True
            logger.error("touches are NOT reaching the model: %s", e)

    @staticmethod
    def check(model) -> None:
        """Refuse models that would drop the touches without a word. Read from livekit-agents 1.9.7."""
        caps = getattr(model, "capabilities", None)
        local_only = type(model).__module__.endswith("_realtime.meta")  # says it is changeable, but only the next connection hears of it
        if caps is None or not getattr(caps, "mutable_chat_context", False) or local_only:
            raise ValueError(f"{type(model).__name__} takes no new context during a call, so it would never see the touches")

    async def _send(self) -> None:
        await asyncio.sleep(0)  # let packets that came together go together
        while got := self.touches.take():
            ctx = self.chat_ctx.copy()
            lines = []
            for t in got:
                self._count += 1
                lines.append(f"#{self._count} {t.text}")
            ctx.add_message(role="user", content=f"[touched while speaking: {'; '.join(lines)}]", extra={"touch": True})
            await self.update_chat_ctx(ctx)


def touch_tool(log: TouchLog, wait: float = 0.3):
    """The route that needs nothing from the model but tool calls, so it also fits GPT-Live, Gemini Live Duplex and Muse:
    the model asks what was touched when it hears "this" or "there". Costs one tool round trip per turn that points.

        log = TouchLog(describe); log.attach(ctx.room); Agent(instructions=..., tools=[touch_tool(log)])
    """

    @function_tool(name="what_the_user_touched", description=(
        "The user touches the screen while talking. Call this whenever they say he, him, this, that, here or there, before "
        "you act or answer. Returns what they touched since your last call, in order. People often touch just before the word. "
        "A touch may be accidental. If one is missing, ask."))
    async def what_the_user_touched() -> str:
        if not log.peek():
            await log.wait_for(1, wait)
        return written([t.text for t in log.take()])

    return what_the_user_touched
