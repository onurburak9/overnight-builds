"""Version 3: version 2 plus what twenty code-reading callers and real speech recognition showed.

Same chain. It hears more forms, takes every correction in a sentence, answers a question before going
back to its own, and lets the caller leave at any step.
"""
from __future__ import annotations

import datetime
import json
import re

from .agent import DAYS, MONTHS, WAIT, say_time
from . import agent2 as v2
from .agent2 import ClinicAgentV2

FIX = r"\b(?:sorry|no|actually|wait|instead|make it|change|rather|i mean|should be|let's do|correction)\b"
MOVE = r"\b(?:actually|instead|can we|could we|could i|can i|change|move|switch|rather|make it)\b"
BYE = (r"\b(?:never ?mind|forget it|(?:i'll|i will|let me|i'd rather|i need to|have to) (?:\w+ ){0,2}call(?: you)?(?: back| later| tomorrow| again)?\b"
       r"|don't (?:want to )?book|not ready to book|have to go|gotta go|got to go|need to go|wrong number|don't need (?:a|an) (?:visit|appointment)"
       r"|(?:talk|check|speak) (?:to|with) my|think about it)")
AGAIN = r"\b(?:(?:say|read|repeat|hear) (?:that|it|them|the \w+)?\s*(?:to me )?(?:again|one more time|back)|repeat|pardon|didn't (?:catch|hear|get|understand)|come again|what was that)\b|^\W*what\W*$"
AGREE = (r"\b(?:yes|yeah|yep|yup|yes please|correct|sure|perfect|absolutely|exactly|okay|ok|it is|that's it|you got it|go ahead|book it|lovely|wonderful"
         r"|(?:all|that's|sounds|looks|it's|everything's|that is) (?:all )?(?:good|right|fine|great|perfect|better))\b|\bright\W*$|^\W*right\b")
NOT_YES = r"\b(?:no|nope|not|isn't|wasn't|wrong|incorrect|but|except|change|wait|hold on|actually|instead|should be|sorry|don't|needs? to be|supposed to be)\b"
MURMUR = r"^\W*(?:mm+|hmm+|uh[- ]?huh|mm+[- ]?hmm+|m[- ]?hm+|okay|ok|right|got it|yeah)\W*$"
WEAK = r"\s+(?:otherwise|if not|or else|failing that|unless|or if)\b"
UNITS = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
HOUR = "nine|ten|eleven|one|two|three|four"


def tidy(text: str) -> str:
    """Recogniser habits: curly quotes, '9.30', '9 30', '930', 'nine-thirty', a missing space after a full stop."""
    t = text.replace("’", "'").replace("‘", "'")
    t = re.sub(r"\b(1[0-2]|0?[1-9])[.\s]?(00|15|30)\b(?=\s*(?:$|[^\w.@/-]|[.](?:\s|$)|[ap]\.?m))(?!\s*(?:of|january|february|march|april|may|june|july))", r"\1:\2", t)
    return re.sub(rf"\b({HOUR})-(fifteen|thirty)\b", r"\1 \2", t, flags=re.I)


def hear_day(text: str) -> str | None:
    return v2.hear_day(re.split(WEAK, text.lower())[0]) or v2.hear_day(text)


def hear_time(text: str, slots: list[str], agrees: bool = True) -> str | None:
    t = re.sub(r"\btoo (?:early|late)\b", "too soon", tidy(text).lower())  # not the word for picking a slot
    t = re.sub(rf"\b((?:{HOUR}|\d{{1,2}})(?::\d\d| fifteen| thirty| o'clock)?) one\b", r"\1 pick", t)  # "the four fifteen one"
    # a clock time that belongs to something else: "I have to be at work by two"
    t = re.sub(rf"\b(?:work|shift|school|meeting|class|be (?:at|in|there)|pick up|get off|start|leave|busy|until|till|before|by)\b[^.,;!?]*?\b(?:{HOUR}|\d{{1,2}}(?::\d\d)?)\b(?: (?:fifteen|thirty))?", " ", t)
    # "it's my first visit" picks nothing; "the first one" does
    t = re.sub(r"\b(first|second|last|early|late|earlier|later)\b(?! (?:one|pick|slot|time|option|appointment|of)\b)(?=\s+\w)(?! (?:please|then|works|is|if)\b)", " ", t)
    if not agrees:
        t = re.sub(r"\b(?:morning|afternoon)\b", " ", t)
    best = None
    for part in re.split(r"[.!?;]\s+|,\s+", t):
        got = v2.hear_time(part, slots, agrees)
        if got and (best is None or re.search(FIX, t)):
            best = got
    return best or v2.hear_time(t, slots, agrees)


NAME_WORD = r"[^\W\d_a-z][\w'’-]+"
NOT_NAME = {w.capitalize() for w in "yes yeah no nope sure okay ok sorry hi hello what why how it the my i'm that's this well um uh thanks thank please first last name mother father wife husband son daughter can could do is and oh so right correct actually you i".split()} | set(DAYS) | {m.capitalize() for m in MONTHS}


def hear_name(text: str) -> str | None:
    """The patient's full name: the first one said, unless the caller corrects it."""
    t = re.sub(r"\b[A-Z](?:[-. ,]+[A-Z]\b)+\.?", " ", text.replace("’", "'"))  # spelled-out letters
    t = re.sub(r"\b(?:first|last) name(?: is|'s)?\b", " ", t, flags=re.I)
    names = [n for part in re.split(r"[.!?,;]\s+|\b(?:actually|instead)\b", t) if (n := v2.hear_name(part))
             and not re.search(rf"\b(?:at|on|for|{HOUR}|{'|'.join(DAYS)})\b", n, re.I)]
    if not names:
        return None
    return names[-1] if re.search(r"\b(?:sorry|no|i mean|actually)\b", t, re.I) and len(names) > 1 else names[0]


def lone_names(text: str) -> list[str]:
    t = re.sub(r"\b(?:first|last) name(?: is|'s)?\b", " ", text.replace("’", "'"), flags=re.I)
    return [w for w in re.findall(NAME_WORD, t) if w not in NOT_NAME]


def number_words(t: str) -> str:
    """'tward eighty eight' -> 'tward88', 'o eight' -> '08', inside an email's first half."""
    val = {**{w: str(i) for i, w in enumerate(UNITS)}, **{w: str(20 + 10 * i) for i, w in enumerate(TENS)}}
    t = re.sub(rf"\b({'|'.join(TENS)})[ -]({'|'.join(UNITS[1:10])})\b", lambda m: str(int(val[m[1]]) + int(val[m[2]])), t)
    t = re.sub(rf"\b({'|'.join([*UNITS, *TENS])})\b", lambda m: val[m[1]], t)
    t = re.sub(r"(?<!\S)((?:[a-z] )+[a-z])(?!\S)", lambda m: m[1].replace(" ", ""), t)
    return re.sub(r"(?<=[a-z0-9]) (?=\d+\b)", "", t)


def hear_email(text: str) -> str | None:
    t = re.sub(r"\s+", " ", text.lower().replace("’", "'"))
    whole = bool(re.search(r"\b(?:all )?one word\b|\bno spaces?\b|\ball together\b", t))
    t = re.sub(r",?\s*\b(?:all (?:as )?one word|one word|no spaces?|all together|all lower ?case|lower ?case)\b,?", " ", t)
    t = re.sub(r"\b(?:reach|email|e-mail|write|write to|contact|get|find) (?:me|us|him|her|them) at\b", " it's ", t)
    t = re.sub(r"\b(?:address|email|e-mail|one|it|that)(?: is|'s)(?: at)?\b", " it's ", t)
    m = re.search(r"(?:^|.*\b(?:it's|is|sorry|sure|okay|no|yes)\b[,.]?\s+|.*[.,!?]\s+)?(.+?)(\s+at\s+|@)(.+)$", t)
    if m and not re.search(r"@", m[1]):
        head = number_words(m[1])
        if whole:
            head = re.sub(r"\s+(?!dot\b|underscore\b|dash\b|hyphen\b|plus\b)(?<!dot )(?<!underscore )(?<!dash )(?<!hyphen )(?<!plus )", "", head)
        t = f"{t[: m.start(1)]}{head}{m[2]}{m[3]}"
    t = re.sub(r"\bdot(com|org|net|edu)\b", r"dot \1", t)
    t = re.sub(r"\s*@\s*", "@", t)
    t = re.sub(r"(?<=\w)\s*-\s*dot\s*-?\s*(?=\w)", " dot ", t)
    return v2.hear_email(t)


def questions(text: str) -> str | None:
    """Things callers ask that have nothing to do with the step."""
    t = text.lower()
    if re.search(r"\b(?:pharmacy|refill|prescription)\b", t):
        return "This is the clinic's booking line, so I can't help with prescriptions. I can only book a visit."
    if re.search(r"\bbring\b", t):
        return "Just bring your insurance card."
    if "?" in text and re.search(r"\b(?:where|how (?:long|much|do)|cost|parking|address|insurance|who|doctor|why)\b", t):
        if re.search(r"\b(?:who|which doctor|what doctor)\b", t):
            return "You'd see Dr. Nguyen."
        if re.search(r"\bwhy\b", t):
            return "The clinic needs it for your record."
        return "I don't have that here, but the front desk can tell you."
    return None


class ClinicAgentV3(ClinicAgentV2):
    def __init__(self, backend, phone) -> None:
        super().__init__(backend, phone)
        self.half_name = ""
        self.day_month = ""      # "October 12" while the year is missing
        self.cut_off = False     # the agent's last line was talked over
        self.too_late = False    # asked for a change while the booking was going through

    ASK = {"day": "Which weekday works for you?", "name": "What is your first and last name?",
           "dob": "What is your date of birth, with the year?", "email": "What is your email?"}

    def ask_again(self) -> str:
        if self.step == "time":
            return f"On {self.b.day} I have {self.offer()}. Which one works?"
        return self.next_question() if self.step == "confirm" else self.ASK[self.step]

    async def llm_node(self, chat_ctx, tools, model_settings):
        said = [i for i in chat_ctx.items if i.type == "message" and i.role == "assistant"]
        self.cut_off = bool(said) and said[-1].interrupted
        async for x in super().llm_node(chat_ctx, tools, model_settings):
            yield x

    def on_user(self, text: str):
        text = tidy(text)
        if self.b.code:
            return self.after_booking(text)
        if self.running == "book" and re.search(MOVE, text.lower()):
            self.too_late = True
            return "That booking is already going through, one moment."
        if self.running:
            return WAIT
        if re.search(BYE, text.lower()) and not re.search(r"\bdon't (?:have to go|need to call)\b", text.lower()):
            self.ending = True
            return "Okay, I haven't booked anything. Please call again when you're ready. Goodbye!"
        got = getattr(self, f"on_{self.step}")(text)
        if isinstance(got, str) and got.startswith(("Sorry", "What should I change")):
            if re.search(AGAIN, text.lower()):
                return self.ask_again()
            if answer := questions(text):
                return f"{answer} {self.ask_again()}"
        return got

    def after_booking(self, text: str) -> str:
        t = text.lower()
        day, time = hear_day(text), hear_time(text, self.b.slots, agrees=False)
        if re.search(MOVE, t) or (day and day != self.b.day) or (time and time != self.b.time):
            self.too_late = False
            return "It's already booked, so please call the front desk to change it. " + self.goodbye()
        if re.search(r"\b(?:a pen|hold on|hang on|one (?:second|moment|sec)|just a (?:second|moment|sec|minute)|wait)\b", t) and "code" not in t:
            self.ending = False
            return "Sure, take your time."
        return super().after_booking(text)

    def goodbye(self) -> str:
        said = super().goodbye()
        if self.too_late:
            self.too_late = False
            said = said.replace("Please bring", "I couldn't change it in time, so please call the front desk for that. Please bring")
        return said

    def other_day(self, text: str):
        day = hear_day(text)
        if day and day != self.b.day:
            self.wish = text
            return self.look_up(day)
        return None

    def on_time(self, text: str):
        if moved := self.other_day(text):
            return moved
        if t := hear_time(text, self.b.slots):
            self.b.time = t
            return self.next_question()
        return super().on_time(text)

    def also(self, text: str):
        """A new day or time said along with an answer: 'Mark Hill. Actually, could we do Thursday?'"""
        if re.search(MOVE, text.lower()):
            if moved := self.other_day(text):
                return moved
            if (t := hear_time(text, self.b.slots, agrees=False)) and t != self.b.time:
                self.b.time = t
        return None

    def on_name(self, text: str):
        name, alone = hear_name(text), lone_names(text)
        if not name and len(alone) == 1 and self.half_name and alone[0] != self.half_name:
            name = f"{self.half_name} {alone[0]}"
        elif not name and len(alone) == 2:
            name = " ".join(alone)
        if name:
            self.b.name = name
            return self.also(text) or self.next_question()
        self.half_name = alone[0] if len(alone) == 1 else self.half_name
        return super().on_name(text)

    def on_dob(self, text: str):
        dob = v2.hear_birth(text)
        if not dob and self.day_month and (y := re.search(r"\b(?:19|20)\d\d\b|(?<!\d)'?(\d\d)\s*[.!]?\s*$", text)):
            dob = v2.hear_birth(f"{self.day_month}, {y[1] or y[0]}")
        if dob:
            self.b.dob = dob
            return self.also(text) or self.next_question()
        t = text.lower()
        md = re.search(rf"\b({'|'.join(MONTHS)})\w* (?:the )?(\d{{1,2}})(?!\d)", t)
        dm = re.search(rf"\b(\d{{1,2}})(?:st|nd|rd|th)? (?:of )?({'|'.join(MONTHS)})\b", t)
        if md or dm:
            self.day_month = f"{md[1]} {md[2]}" if md else f"{dm[2]} {dm[1]}"
            return "And which year? Please say your date of birth, with the year."
        return super().on_dob(text)

    def on_email(self, text: str):
        if email := hear_email(text):
            self.b.email = email
            return self.also(text) or self.next_question()
        return super().on_email(text)

    def fixes(self, text: str) -> bool:
        """Take every correction in the sentence. True if anything changed."""
        b, t, before = self.b, text.lower(), json.dumps(vars(self.b))
        email, dob = hear_email(text), v2.hear_birth(text)
        if email:
            b.email = email
        elif m := re.search(r"\bdot (com|org|net|edu|co|gov|io|me)\b(?!.*\bat\b)", re.sub(r"\bnot (?:dot )?\w+", " ", t)):
            b.email = re.sub(r"\.\w+$", f".{m[1]}", b.email)
        if dob:
            b.dob = dob
        elif re.search(r"\b(?:birth\w*|born|year)\b", t):
            y, mo, d = b.dob.split("-")
            wanted = re.sub(r"\bnot (?:the |in )?\d+\w*", " ", t)
            if year := re.search(r"\b(?:19|20)\d\d\b", wanted):
                y = year[0]
            month = re.search(rf"\b({'|'.join(MONTHS)})\b", wanted)
            if month:
                mo = f"{MONTHS.index(month[1]) + 1:02d}"
            if day := re.search(rf"\b(\d{{1,2}})(?:st|nd|rd|th)\b|\b(?:{'|'.join(MONTHS)}) (\d{{1,2}})\b(?!:)", wanted):
                d = f"{int(day[1] or day[2]):02d}"
            try:
                datetime.date.fromisoformat(f"{y}-{mo}-{d}")
                b.dob = f"{y}-{mo}-{d}"
            except ValueError:
                pass
        rest = re.sub(r"\S+(?: dot \S+)* at \S+(?: dot \S+)+", " ", text) if email else text
        if time := hear_time(rest, b.slots, agrees=False):
            b.time = time
        if "name" in t and not email and (name := hear_name(re.split(r"\bname(?: is|'s| should be)?\b|\bit's\b", text)[-1])):
            b.name = name
        return json.dumps(vars(b)) != before

    def on_confirm(self, text: str):
        t = re.sub(v2.HARMLESS, " yes ", text.lower())
        if re.match(MURMUR, text.lower()) and self.cut_off:
            return self.next_question()  # "mm-hmm" over the read-back: carry on, don't book on it
        if moved := self.other_day(text):
            self.fixes(re.sub("|".join(DAYS), "", text, flags=re.I))
            return moved
        if self.fixes(text):
            return self.next_question()
        if re.search(AGAIN, t):
            return self.next_question()
        murmur = re.match(MURMUR, text.lower()) is not None
        if (murmur or re.search(AGREE, t)) and not re.search(NOT_YES, t):
            return super(ClinicAgentV2, self).on_confirm("yes")
        if not re.search(NOT_YES, t) and not re.search(r"\b(?:time|day|email|name|birth\w*|year)\b", t):
            return "What should I change, the day, the time, your name, your birth date or your email?"
        return super().on_confirm(re.sub(r"\b(?:yes|yeah|okay|ok|sure|correct)\b", " ", text, flags=re.I))

    def on_tool(self, name: str, output: str, failed: bool) -> str:
        wish = self.wish
        said = super().on_tool(name, output, failed)
        if name == "find_slots" and not failed and output != WAIT and wish and self.b.slots and not self.b.time:
            if t := hear_time(wish, self.b.slots, agrees=False):
                self.b.time = t
                return f"I have {say_time(t)} on {self.b.day}. " + self.next_question()
        return said
