"""Version 2 of the clinic agent: same chain, better ears for what callers really say.

Written after 20 callers showed 9 faults in agent.py, and before anyone looked at the next set of
callers. Only what changed is here; the tools, the waiting and the LiveKit hooks are version 1's.
"""
from __future__ import annotations

import asyncio
import datetime
import json
import re

from .agent import DAYS, HOURS, MONTHS, WAIT, Call, ClinicAgent, hear_dob, say_time

NEG = r"\b(?:not|can't|cannot|couldn't|don't|won't|isn't|instead of|rather than|except|no good|never)\b"
AFTER_NEG = r"^\W*(?:is|are|was|'s|sounds)?\s*(?:a bit |a little |way |just )?(?:too (?:early|late|soon)|no good|bad|out)\b|^\W*(?:doesn't|won't|isn't|is not|does not|will not|can't)\b"
YES = r"\b(?:yes|yeah|yep|yup|correct|sure|perfect|sounds good|looks good|okay|ok|absolutely|it is|that's it|that's right|you got it)\b|\bright\W*$|^\W*right\b"
NO = r"\b(?:no|nope|not|isn't|wasn't|wrong|incorrect|but|except|change|wait|hold on|actually|instead|call (?:you )?back|have to go|gotta go|got to go)\b"
HARMLESS = r"\b(?:no problem|no worries|not a problem|no changes?|nothing(?: to change| else)?|wouldn't change|don't change|not at all)\b"
LEAVING = r"\b(?:call (?:you )?back|have to go|gotta go|got to go|need to go|never ?mind|forget it|cancel)\b"
PARTICLES = "van|von|de|der|den|la|le|di|da|del|bin|al|dos|st"


def clauses(text: str) -> list[str]:
    return [c for c in re.split(r"[.!?;,]\s+|\b(?:but|so|because)\b", text.lower()) if c.strip()]


def wanted(text: str, pattern: str) -> list[str]:
    """Everything matching `pattern` that the caller didn't turn down, in the order said."""
    out = []
    for c in clauses(text):
        for m in re.finditer(pattern, c):
            if not re.search(NEG, c[: m.start()]) and not re.match(AFTER_NEG, c[m.end():]):
                out.append(m[0])
    return out


def hear_day(text: str) -> str | None:
    found = wanted(text, r"\b(?:" + "|".join(DAYS).lower() + r")s?\b")
    return found[-1].rstrip("s").capitalize() if found else None


_CLOCK = (rf"\b(?P<half>half past|quarter past) (?P<h1>{'|'.join(HOURS)})\b"
          rf"|\b(?P<h2>{'|'.join(HOURS)})(?: (?P<m2>fifteen|thirty))?\b(?! of)"
          r"|\b(?P<h3>\d{1,2})(?::(?P<m3>\d\d))?(?=\s*(?:[ap]\.?m|o'clock|\W|$))(?!\w)")


def hear_time(text: str, slots: list[str], agrees: bool = True) -> str | None:
    """The slot the caller picked: by clock time, or as the first, later, last one."""
    t = re.sub(r"\b(that|this|which|either|the|early|earlier|later|late|first|second|last|other) one\b", r"\1 pick", text.lower())
    picks = []
    for said in wanted(t, _CLOCK):
        m = re.search(_CLOCK, said)
        if m["half"]:
            h, mins = HOURS[m["h1"]], 30 if m["half"].startswith("half") else 15
        elif m["h2"]:
            h, mins = HOURS[m["h2"]], {"fifteen": 15, "thirty": 30}.get(m["m2"] or "")
        else:
            h, mins = int(m["h3"]), int(m["m3"]) if m["m3"] else None
            h += 12 if h < 8 else 0
        exact = f"{h:02d}:{mins or 0:02d}"
        near = [s for s in slots if s.startswith(f"{h:02d}:")]
        if exact in slots:
            picks.append(exact)
        elif mins is None and len(near) == 1:  # "four" when the only slot after four is four fifteen
            picks.append(near[0])
    if len(set(picks)) > 1 and re.search(r"\bor\b", t):
        return None  # "nine thirty or two?" isn't a choice
    if picks:
        return picks[-1]
    if slots:
        order = [w for w in wanted(t, r"\b(?:first|earli(?:er|est)|early|second|later|latest|late|last|afternoon|morning)\b")]
        if order:
            w = order[-1]
            half = [s for s in slots if (s < "12:00") == (w == "morning")]
            if w in ("morning", "afternoon"):
                return half[0] if len(half) == 1 else None
            return slots[0] if w.startswith(("first", "earl")) else slots[min(1, len(slots) - 1)] if w == "second" else slots[-1]
        turned_down = [s for s in slots if say_time(s) in t]
        left = [s for s in slots if s not in turned_down]
        if turned_down and len(left) == 1 and re.search(r"\bother\b", t):
            return left[0]
        if agrees and len(slots) == 1 and re.search(YES + r"|\b(?:works|fine|good|great|take it|do that)\b", t) and not re.search(NO, t):
            return slots[0]
    return None


def hear_name(text: str) -> str | None:
    t = re.sub(r"^(?:\W|(?:sure|yes|yeah|okay|ok|hi|hello|um|uh|well|oh|so|it's|it is|this is|i'm|i am|my name is|my name's|"
               r"the name is|the name's|name's|that's|mr|mrs|ms|sorry|no)\b\.?)+", "", text.strip(), flags=re.I)
    word = r"[^\W\d_][\w'’-]*"
    cap = r"[^\W\d_a-z][\w'’-]*"
    best = None
    for m in re.finditer(rf"\b{cap}(?: (?:{PARTICLES}|{cap}))* {cap}\b", t):
        if re.match(r"(?:I|I'm|My|It's|The|Doctor|Dr|What|Can|Is)\b", m[0]):
            continue
        best = m[0]  # the last one: "Jo Lee, sorry, Jo Leigh"
    if best:
        return best
    first = re.split(r"[.,!?]", t)[0]
    if re.fullmatch(rf"{word}(?: {word}){{1,3}}", first) and first == first.lower() and not re.search(
            r"\b(?:i|my|the|is|what|why|do|don't|can|you|a|to|name)\b", first):
        return first.title()
    return None


def hear_birth(text: str) -> str | None:
    """Month first, day first, or 3/5/1990. Only real dates in the past."""
    t = re.sub(r"\b(\d+)(?:st|nd|rd|th)\b", r"\1", text.lower())
    t = re.sub(r"\b(jan|feb|mar|apr|jun|jul|aug|sept?|oct|nov|dec)\b\.?",
               lambda m: next(x for x in MONTHS if x.startswith(m[1][:3])), t)
    found = []
    for m in re.finditer(rf"(\d{{1,2}}) (?:of )?({'|'.join(MONTHS)}),? (?:of )?'?(\d{{4}}|\d\d)\b", t):
        found.append((m.end(), m[3], MONTHS.index(m[2]) + 1, m[1]))
    for m in re.finditer(rf"({'|'.join(MONTHS)}) (?:the )?(\d{{1,2}}),? (?:of |in )?'?(\d{{4}}|\d\d)\b", t):
        found.append((m.end(), m[3], MONTHS.index(m[1]) + 1, m[2]))
    for m in re.finditer(r"\b(\d{1,2})[/-](\d{1,2})[/-](\d{4}|\d\d)\b", t):
        found.append((m.end(), m[3], int(m[1]), m[2]))
    for _, y, mo, d in sorted(found, reverse=True):
        y = int(y) + (0 if len(y) == 4 else 1900 if int(y) > 26 else 2000)
        try:
            date = datetime.date(y, mo, int(d))
        except ValueError:
            continue
        if datetime.date(1900, 1, 1) < date <= datetime.date.today():
            return date.isoformat()
    return None


def hear_email(text: str) -> str | None:
    t = f" {text.lower()} "
    t = re.sub(r"(?<=\s)((?:[a-z0-9] ){2,}[a-z0-9])(?=\s)", lambda m: m[1].replace(" ", ""), re.sub(r"(?<=\b\w)[,-](?= \w\b)", "", t))
    for say, mark in {"dot": ".", "period": ".", "at": "@", "underscore": "_", "dash": "-", "hyphen": "-", "plus": "+"}.items():
        t = re.sub(rf"\s+{say}\s+", mark, t)
    found = re.findall(r"[a-z0-9][\w.+-]*@[a-z0-9-]+(?:\.[a-z0-9-]+)*\.[a-z]{2,}", t)
    return found[-1] if found else None


class ClinicAgentV2(ClinicAgent):
    def __init__(self, backend, phone) -> None:
        super().__init__(backend, phone)
        self.wish = ""  # what the caller said along with the day: "Friday at one"
        self.quiet: asyncio.Task | None = None

    # ---- the chain ---------------------------------------------------------------------------
    def on_user(self, text: str):
        if self.b.code:
            return self.after_booking(text)
        if self.running:
            return WAIT
        return getattr(self, f"on_{self.step}")(text)

    def after_booking(self, text: str) -> str:
        t = text.lower()
        if re.search(r"\b(?:change|different|wrong|cancel|move|instead|actually)\b", t):
            return "It's already booked, so please call the front desk to change it. " + self.goodbye()
        return self.goodbye()

    def other_day(self, text: str):
        day = hear_day(text)
        if day and day != self.b.day:
            self.wish = text
            return self.look_up(day)
        return None

    def on_day(self, text: str):
        return self.other_day(text) or "Sorry, which weekday works for you?"

    def on_time(self, text: str):
        if moved := self.other_day(text):
            return moved
        if t := hear_time(text, self.b.slots):
            self.b.time = t
            return self.next_question()
        if re.search(r"\b(?:neither|none|no good|another day|different day|other day)\b", text.lower()):
            self.b.day, self.step = None, "day"
            return "Okay. Which other weekday works for you?"
        return f"Sorry, I have {self.offer()} on {self.b.day}. Which one works?"

    def on_name(self, text: str):
        if name := hear_name(text):
            self.b.name = name
            return self.next_question()
        return self.other_day(text) or "Sorry, what is your first and last name?"

    def on_dob(self, text: str):
        if dob := hear_birth(text) or hear_dob_loose(text):
            self.b.dob = dob
            return self.next_question()
        return self.other_day(text) or "Sorry, what is your date of birth, with the year?"

    def on_email(self, text: str):
        if email := hear_email(text):
            self.b.email = email
            return self.next_question()
        if moved := self.other_day(text):
            return moved
        if re.search(r"\b(?:don't|do not|haven't|no)\b.*\b(?:one|email|have|use)\b", text.lower()):
            return "I do need one to book. A family member's is fine. What is the email, one more time?"
        return "Sorry, what is your email, one more time?"

    def on_confirm(self, text: str):
        """At the read-back: take any correction first, then a clear yes. Anything else is a no."""
        b, t = self.b, re.sub(HARMLESS, " ", text.lower())
        email, dob = hear_email(text), hear_birth(text)
        if moved := self.other_day(text):
            return moved
        if email and email != b.email:
            b.email = email
            return self.next_question()
        if dob and dob != b.dob:
            b.dob = dob
            return self.next_question()
        said_no = re.search(NO, t)
        time = None if email or dob else hear_time(text, b.slots, agrees=False)
        if time and time != b.time:
            b.time = time
            return self.next_question()
        if said_no or not re.search(YES, t):
            name = hear_name(re.split(r"\bname(?: is|'s)?\b|\bit's\b", text)[-1]) if "name" in t else None
            if name and name != b.name:
                b.name = name
                return self.next_question()
            for word, part in (("email", "email"), ("name", "name"), ("birth", "dob"), ("born", "dob"), ("year", "dob")):
                if word in t:
                    setattr(b, part, None)
                    return self.next_question()
            if re.search(r"\btime\b|\bearlier\b|\blater\b", t) and "call" not in t:
                self.step, b.time = "time", None
                return f"Sure. On {b.day} I have {self.offer()}. Which one works?"
            if re.search(r"\bday\b", t):
                b.day, self.step = None, "day"
                return "Sure. Which weekday works for you?"
        if re.search(YES, t) and not said_no:
            return super().on_confirm("yes")
        if re.search(LEAVING, t):
            self.ending = True
            return "Okay, I haven't booked anything. Please call again. Goodbye!"
        return "What should I change, the day, the time, your name, your birth date or your email?"

    def on_tool(self, name: str, output: str, failed: bool) -> str:
        said = super().on_tool(name, output, failed)
        wish, self.wish = self.wish, self.wish if output == WAIT else ""
        if name == "find_slots" and not failed and output != WAIT and self.b.slots:
            if wish and (t := hear_time(wish, self.b.slots, agrees=False)):
                self.b.time = t
                return f"I have {say_time(t)} on {self.b.day}. " + self.next_question()
        return said

    # ---- silence, and a goodbye that was cut off ----------------------------------------------
    def _on_user_state(self, ev) -> None:
        if self.quiet:
            self.quiet.cancel()
            self.quiet = None
        if ev.new_state == "away":
            self.quiet = asyncio.create_task(self._nudge())

    async def _nudge(self) -> None:
        """LiveKit reports 'away' once, so a caller who never answers needs a loop."""
        while not self.ending:
            if not self.running:
                self.nudges += 1
                if self.nudges > 2:
                    self.ending = True
                    self.session.say("I can't hear you, so I'll hang up now. Please call again. Goodbye!")
                    return
                await self.session.say("Are you still there?").wait_for_playout()
            await asyncio.sleep(self.session.options.user_away_timeout or 8.0)

    async def _after(self, speech) -> None:
        await super()._after(speech)
        if speech.interrupted:
            self.ending = False


def hear_dob_loose(text: str) -> str | None:
    """Version 1's reading, kept only when it is a real date in the past."""
    try:
        d = hear_dob(text)
        return d if d and datetime.date.fromisoformat(d) <= datetime.date.today() else None
    except ValueError:
        return None
