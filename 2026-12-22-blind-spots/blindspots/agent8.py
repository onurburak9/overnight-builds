"""Version 8: version 7 plus two faults the ninth set of callers found.

1. The open times were stored in the reply to the tool, not in the tool. A caller who speaks during a slow look-up ("Okay, I'll wait")
   interrupts that reply, so it never runs, and the agent offers "I have  on Friday" for the rest of the call. Now the tool stores them
   itself, and says them if its reply was skipped.
2. An email given in two breaths ("It's gloria dot stephens," ... "at example dot com") counted as two misses. Now the halves are joined.
"""
from __future__ import annotations

import asyncio
import json
import re

from livekit.agents import RunContext, function_tool

from .agent3 import hear_email
from .agent7 import ClinicAgentV7


class ClinicAgentV8(ClinicAgentV7):
    def __init__(self, backend, phone) -> None:
        super().__init__(backend, phone)
        self.half_email = ""
        self.offered = True  # the caller has been told how the look-up went
        self.failed = False

    @function_tool
    async def find_slots(self, ctx: RunContext, day: str) -> str:
        """Open times on a day."""
        self.running, self.offered, self.failed = "find_slots", False, False
        try:
            slots = await self.keep_talking(ctx, self.backend.find_slots(day))
        except Exception:
            self.failed = True
            asyncio.create_task(self.offer_if_skipped(day))
            raise
        finally:
            self.running = None
        if self.b.day == day:
            self.b.slots = slots
            asyncio.create_task(self.offer_if_skipped(day))
        return json.dumps(slots)

    async def offer_if_skipped(self, day: str) -> None:
        """LiveKit doesn't announce a result whose turn was interrupted. Give its own reply a moment, then say it."""
        await asyncio.sleep(1.0)
        while not self.offered and self.session.agent_state in ("thinking", "speaking") or self.session.user_state == "speaking":
            await asyncio.sleep(0.2)
        if not self.offered and self.b.day == day and not self.b.time and not self.ending:
            self.session.say(self.on_tool("find_slots", json.dumps(self.b.slots), self.failed))

    def on_tool(self, name: str, output: str, failed: bool) -> str:
        said = super().on_tool(name, output, failed)
        if name == "find_slots" and "still working" not in said:
            self.offered = True
        return said

    def on_user(self, text: str):
        if not self.offered and not self.running and self.step == "time" and (self.failed or not self.b.slots):
            return self.on_tool("find_slots", "[]", self.failed)  # full that day, or no answer, and nobody has said so yet
        got = super().on_user(text)
        if not self.running:
            self.offered = True  # any answer from here on names the times again
        return got

    def on_email(self, text: str):
        half, self.half_email = self.half_email, ""
        if not hear_email(text):
            if half and (whole := hear_email(f"{half} {text}")):
                return super().on_email(f"{half} {text}")
            if re.search(r"\w+ (?:dot|underscore|dash) \w+\W*$", text, re.I) and not re.search(r"\bat\b|@", text):
                self.half_email = re.sub(r"\W+$", "", text)
                return "Go on, and the rest of your email?"
        return super().on_email(text)
