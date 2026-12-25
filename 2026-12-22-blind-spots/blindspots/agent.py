"""A clinic booking line as a deterministic chain on LiveKit Agents. Bugs may be planted here.

Code decides every step in llm_node; no language model. Tools run through the framework, so
history, interruptions and tool calls are the real ones.
"""
from __future__ import annotations

import asyncio
import json
import re
from collections.abc import AsyncIterable
from dataclasses import dataclass, field

from livekit.agents import Agent, RunContext, function_tool, llm

from . import pipeline

DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]
MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august",
          "september", "october", "november", "december"]
HOURS = {"nine": 9, "ten": 10, "eleven": 11, "one": 13, "two": 14, "three": 15, "four": 16}
MINUTES = {"": 0, "fifteen": 15, "thirty": 30}
WORDS = {v: k for k, v in HOURS.items()}


WAIT = "I'm still working on that, one moment please."


def say_time(t: str) -> str:
    h, m = map(int, t.split(":"))
    return WORDS[h] + {0: "", 15: " fifteen", 30: " thirty"}[m]


def hear_day(text: str) -> str | None:
    found = [d for d in re.findall(r"[a-z]+", text.lower()) if d.capitalize() in DAYS]
    return found[-1].capitalize() if found else None  # "Tuesday, no, Thursday" means Thursday


def hear_time(text: str) -> str | None:
    m = re.search(rf"\b({'|'.join(HOURS)})(?: (fifteen|thirty))?\b", text.lower())
    return f"{HOURS[m[1]]:02d}:{MINUTES[m[2] or '']:02d}" if m else None


def hear_dob(text: str) -> str | None:
    m = re.search(rf"({'|'.join(MONTHS)}) (\d+)\w*,? (\d+)", text.lower())
    if not m:
        return None
    year = int(m[3])
    if year < 100:
        year += 1900 if year > 26 else 2000
    return f"{year:04d}-{MONTHS.index(m[1]) + 1:02d}-{int(m[2]):02d}"


def hear_email(text: str) -> str | None:
    t = re.sub(r" (dot|at|underscore|dash) ", lambda m: {"dot": ".", "at": "@", "underscore": "_",
                                                         "dash": "-"}[m[1]], text.lower())
    m = re.search(r"[\w.+-]+@[\w-]+\.\w+", t)
    return m[0] if m else None


def spoken_items(chat_ctx) -> list:
    """The history without system notes. When a tool's reply is talked over, LiveKit adds a system
    note AFTER the caller's new message, so items[-1] isn't always what the caller said."""
    return [i for i in chat_ctx.items if not (i.type == "message" and i.role == "system")]


def unanswered(chat_ctx) -> str:
    """Everything the caller said since the agent last spoke: a pause can split one answer in two."""
    parts: list[str] = []
    for item in reversed(spoken_items(chat_ctx)):
        if item.type != "message" or item.role != "user":
            break
        parts.insert(0, item.text_content or "")
    return " ".join(parts)


@dataclass
class Booking:
    day: str | None = None
    slots: list[str] = field(default_factory=list)
    time: str | None = None
    name: str | None = None
    dob: str | None = None
    email: str | None = None
    code: str | None = None


@dataclass
class Call:
    """Ask the framework to run a tool, after saying `first`."""
    tool: str
    args: dict
    first: str = ""


class ClinicAgent(Agent):
    def __init__(self, backend, phone) -> None:
        super().__init__(instructions="Clinic booking line. Code runs the call.")
        self.backend, self.phone = backend, phone
        self.b = Booking()
        self.step = "day"
        self.running: str | None = None  # tool in flight
        self.nudges = 0
        self.ending = False
        self.voice_failed = False

    async def keep_talking(self, ctx: RunContext, work):
        """Wait for slow work without going silent. ctx.update() gives the floor back, so the caller
        can be answered while it runs; without it, LiveKit holds any reply for up to 5 s."""
        task = asyncio.ensure_future(work)
        done, _ = await asyncio.wait({task}, timeout=2.0)
        if not done:
            await ctx.update(WAIT, template="{message}")
        while not done:
            done, _ = await asyncio.wait({task}, timeout=5.5)
            if not done:
                self.session.say(WAIT)
        return task.result()

    # ---- tools -------------------------------------------------------------------------------
    @function_tool
    async def find_slots(self, ctx: RunContext, day: str) -> str:
        """Open times on a day."""
        self.running = "find_slots"
        try:
            return json.dumps(await self.keep_talking(ctx, self.backend.find_slots(day)))
        finally:
            self.running = None

    @function_tool
    async def book(self, ctx: RunContext, day: str, time: str, name: str, dob: str, email: str) -> str:
        """Book the visit and return its code."""
        self.running = "book"
        try:
            self.b.code = await self.keep_talking(ctx, self.backend.book(
                day=day, time=time, name=name, dob=dob, email=email))
            return self.b.code
        finally:
            self.running = None

    # ---- the chain ---------------------------------------------------------------------------
    def on_user(self, text: str) -> str | Call:
        if self.b.code:
            return self.goodbye()
        if self.running:
            return WAIT
        if self.step != "confirm" and (day := hear_day(text)) and day != self.b.day:
            return self.look_up(day)
        return getattr(self, f"on_{self.step}")(text)

    def look_up(self, day: str) -> Call:
        self.b.day, self.b.time = day, None
        self.step = "time"
        return Call("find_slots", {"day": day}, "Let me check that day.")

    def on_day(self, text: str) -> str:
        return "Sorry, which weekday works for you?"

    def on_time(self, text: str) -> str:
        t = hear_time(text)
        if t not in self.b.slots:
            return f"Sorry, I have {self.offer()} on {self.b.day}. Which one works?"
        self.b.time = t
        return self.next_question()

    def on_name(self, text: str) -> str:
        m = re.search(r"(?:my name is |it's |this is )?([A-Z][a-z]+ [A-Z][a-z]+)", text)
        if not m:
            return "Sorry, what is your first and last name?"
        self.b.name = m[1]
        return self.next_question()

    def on_dob(self, text: str) -> str:
        self.b.dob = hear_dob(text)
        return self.next_question() if self.b.dob else "Sorry, what is your date of birth, with the year?"

    def on_email(self, text: str) -> str:
        self.b.email = hear_email(text)
        return self.next_question() if self.b.email else "Sorry, what is your email, one more time?"

    def on_confirm(self, text: str) -> str | Call:
        if day := hear_day(text):
            return self.look_up(day)
        if re.search(r"\b(yes|yeah|correct|right)\b", text.lower()):
            b = self.b
            return Call("book", dict(day=b.day, time=b.time, name=b.name, dob=b.dob, email=b.email),
                        "Booking that now.")
        return "What should I change, the day or the time?"

    def next_question(self) -> str:
        b = self.b
        if not b.name:
            self.step = "name"
            return "Great. What is your first and last name?"
        if not b.dob:
            self.step = "dob"
            return f"Thanks, {b.name.split()[0]}. What is your date of birth?"
        if not b.email:
            self.step = "email"
            return "And what is your email?"
        self.step = "confirm"
        y, m, d = b.dob.split("-")
        return (f"Let me read that back. You want **{b.day}**, at **{say_time(b.time)}**, with Dr. Nguyen. "
                f"You were born {MONTHS[int(m) - 1].capitalize()} {int(d)}, {y}. "
                f"Your email is {pipeline.spell_email(b.email)}. Is that all correct?")

    def offer(self) -> str:
        times = [say_time(t) for t in self.b.slots]
        return " or ".join([", ".join(times[:-1]), times[-1]] if len(times) > 1 else times)

    def on_tool(self, name: str, output: str, failed: bool) -> str:
        if output == WAIT:
            return WAIT
        if failed and name == "book":
            return "Sorry, our system didn't answer. Is it all correct, so I can try again?"
        if failed:
            self.b.day, self.step = None, "day"
            return "Sorry, our system didn't answer. Which weekday was that again?"
        if name == "find_slots":
            self.b.slots = json.loads(output)
            if not self.b.slots:
                day, self.b.day, self.step = self.b.day, None, "day"
                return f"I have no openings on {day}. Which other weekday works for you?"
            return f"On {self.b.day} I have {self.offer()}. Which one works?"
        return self.goodbye()

    def goodbye(self) -> str:
        self.ending = True
        return (f"You're booked for **{self.b.day}**, at **{say_time(self.b.time)}**. "
                f"Your code is {' '.join(self.b.code)}. "
                "Please bring your insurance card. Goodbye!")

    # ---- LiveKit hooks -----------------------------------------------------------------------
    async def on_enter(self) -> None:
        self.session.say("Hi, this is the Oak Street Clinic booking line. Which weekday would you like?")
        self.session.on("user_state_changed", self._on_user_state)
        self.session.on("error", self._on_error)
        self.session.on("speech_created", lambda ev: asyncio.create_task(self._after(ev.speech_handle)))

    async def llm_node(self, chat_ctx, tools, model_settings):
        last = spoken_items(chat_ctx)[-1]
        if last.type == "function_call_output":
            act = self.on_tool(last.name, last.output, last.is_error)
        else:
            self.nudges = 0
            act = self.on_user(unanswered(chat_ctx))
        text = act.first if isinstance(act, Call) else act
        for piece in re.findall(r"\S+\s*", text):
            await asyncio.sleep(0.01)
            yield piece
        if isinstance(act, Call):
            yield llm.ChatChunk(id="chain", delta=llm.ChoiceDelta(role="assistant", tool_calls=[
                llm.FunctionToolCall(name=act.tool, arguments=json.dumps(act.args),
                                     call_id=f"{act.tool}-{len(chat_ctx.items)}")]))

    def tts_node(self, text: AsyncIterable[str], model_settings):
        return Agent.default.tts_node(self, pipeline.for_voice(text), model_settings)

    def _on_error(self, ev) -> None:
        self.voice_failed = ev.error.type == "tts_error"

    def _on_user_state(self, ev) -> None:
        if ev.new_state == "away" and not self.running and not self.ending:
            self.nudges += 1
            if self.nudges > 2:
                self.ending = True
                self.session.say("I can't hear you, so I'll hang up now. Please call again. Goodbye!")
            else:
                self.session.say("Are you still there?")

    async def _after(self, speech) -> None:
        """Hang up once the goodbye has been played in full."""
        await speech.wait_for_playout()
        if self.voice_failed:
            self.voice_failed = False
            self.session.say("Sorry, I cut out. " + (self.goodbye() if self.b.code else "Could you say that again?"))
            return
        said_bye = any("Goodbye" in (i.text_content or "") for i in speech.chat_items if i.type == "message")
        if said_bye and not speech.interrupted:
            await self.phone.hang_up()
        elif said_bye:
            self.ending = False

    async def on_caller_gone(self) -> None:
        """The caller hung up: let the turn they just spoke finish, tools included."""
        await asyncio.sleep(0.8)
        await self.session.drain()
