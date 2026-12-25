"""Seeded synthetic support calls with planted facts, for scoring what a handoff brief carries.

Two phrase banks: DEV (used while writing the slot extractor) and HELDOUT (written separately, never
used to tune it). Every call plants the four facts a human needs for their first action (who, what is
wrong, what was already tried, what the caller wants), plus a date that the caller corrects mid-call
in some calls, and the turn where the caller asks for a person.
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field

NAMES = ["Maya Chen", "Luis Ortega", "Priya Nair", "Sam Okafor", "Elena Rossi", "Jordan Lee",
         "Aisha Khan", "Tom Becker", "Nora Lindqvist", "Diego Alvarez", "Hana Sato", "Ben Adler"]

DOMAINS = {
    "billing": {
        "issue": ["charged twice for December", "a late fee I shouldn't have", "a refund that never arrived"],
        "tried": ["checked the app", "called last week", "emailed support"],
        "wants": ["a refund", "the fee removed", "a written confirmation"],
    },
    "outage": {
        "issue": ["internet down since this morning", "the router keeps rebooting", "no signal upstairs"],
        "tried": ["restarted the router", "swapped the cable", "ran the app's line test"],
        "wants": ["a technician visit", "a credit for the downtime", "a replacement router"],
    },
    "appointment": {
        "issue": ["my install appointment was missed", "the visit was booked for the wrong address",
                  "nobody confirmed the visit"],
        "tried": ["waited all afternoon", "used the reschedule link", "called the local office"],
        "wants": ["a new appointment", "a manager to call me back", "the visit fee waived"],
    },
    "lockout": {
        "issue": ["I'm locked out of my account", "the reset code never comes", "my login says suspended"],
        "tried": ["reset my password twice", "tried another browser", "checked spam for the code"],
        "wants": ["my account unlocked", "the suspension explained", "a new reset code by text"],
    },
}

DATES = ["the 9th", "the 12th", "the 14th", "the 18th", "the 22nd", "the 27th"]

DEV = {
    "name": ["Hi, this is {name}.", "My name is {name}.", "It's {name} here."],
    "issue": ["I'm calling because {issue}.", "The problem is {issue}.", "So basically {issue}."],
    "tried": ["I already {tried}.", "I've {tried} already.", "Before calling I {tried}."],
    "wants": ["What I want is {wants}.", "I'd like {wants}.", "I need {wants}."],
    "date": ["It happened on {date}.", "This was on {date}."],
    "correct": ["Actually, sorry, it was {date}.", "Wait, I mean {date}."],
    "escalate": ["Can I talk to a person?", "I want to speak to a human."],
    "filler": ["Okay.", "Yeah.", "Right, that's what I said.", "Hold on, let me check."],
}

HELDOUT = {
    "name": ["Yeah hi, {name} calling.", "You've got {name} on the line.", "{name}, I'm the account holder."],
    "issue": ["Long story short, {issue}.", "I've got an issue: {issue}.", "Here's the thing, {issue}."],
    "tried": ["I mean I {tried}, didn't help.", "Already {tried}, no luck.", "And yes, I {tried}."],
    "wants": ["Honestly I just want {wants}.", "Bottom line, I'm after {wants}.", "Can you get me {wants}?"],
    "date": ["That was {date}, I think.", "Pretty sure it was {date}."],
    "correct": ["No scratch that, {date}.", "Hmm no, make that {date}."],
    "escalate": ["Get me someone real please.", "Can you transfer me to an agent?"],
    "filler": ["Mm-hm.", "Sure.", "Give me a sec.", "Like I said."],
}

# Written at 12:25 AM on Dec 21, before the cue extractor in brief.py, and never used to tune it.
HELDOUT2 = {
    "name": ["{name} here, hi.", "Hello, the account's under {name}.", "Um, {name}, calling about my account."],
    "issue": ["What's going on is {issue}.", "Ugh, {issue}.", "My problem today: {issue}."],
    "tried": ["I tried what I could, I {tried}.", "Earlier I {tried}.", "I {tried} and nothing changed."],
    "wants": ["Ideally {wants}.", "I'm hoping for {wants}.", "What would fix this is {wants}."],
    "date": ["It started {date}.", "Around {date}."],
    "correct": ["Sorry no, {date}.", "Correction, {date}."],
    "escalate": ["Put me through to a manager.", "I need a real person."],
    "filler": ["Uh-huh.", "Yep.", "One second.", "As I said."],
}

# Written at the 12:17 AM run on Dec 21, after brief.CUES_V2 was frozen, and never used to change
# it. (Review 4 M3: the minute stamps once written here and in brief.py disagreed, and the quoted
# file hash was of brief.py, which gained other code later. The cue lists themselves are pinned
# by FROZEN_CUES_SHA256 in brief.py and a test.)
HELDOUT3 = {
    "name": ["Hey, {name} speaking.", "So my name's {name}.", "{name} here, the account holder."],
    "issue": ["Okay so {issue}, and it's driving me nuts.", "The reason I'm calling, {issue}.",
              "Right now {issue}."],
    "tried": ["So far I've {tried}.", "I went ahead and {tried}.", "First thing I did was I {tried}."],
    "wants": ["All I'm asking for is {wants}.", "I'd really appreciate {wants}.",
              "What I'm looking to get is {wants}."],
    "date": ["This all began {date}.", "We're talking {date} here."],
    "correct": ["Oops, I meant {date}.", "Let me fix that, {date}."],
    "escalate": ["Could I please speak with a supervisor?", "Is there an actual person I can talk to?"],
    "filler": ["Okay.", "Mhm.", "Got it.", "Uh, yeah."],
}

AGENT_LINES = ["I'm sorry to hear that.", "Let me look into it.", "Can you tell me more?",
               "Thanks, got it.", "I understand.", "One moment while I check."]


@dataclass
class Call:
    seed: int
    domain: str
    facts: dict                      # name, issue, tried, wants, date (final), old_date (if corrected)
    turns: list = field(default_factory=list)   # (speaker, text)


def make_call(seed: int, bank: dict) -> Call:
    r = random.Random(seed)
    domain = r.choice(sorted(DOMAINS))
    d = DOMAINS[domain]
    facts = {"name": r.choice(NAMES), "issue": r.choice(d["issue"]), "tried": r.choice(d["tried"]),
             "wants": r.choice(d["wants"])}
    date = r.choice(DATES)
    corrected = r.random() < 0.4
    final = r.choice([x for x in DATES if x != date]) if corrected else date
    facts["date"] = final
    if corrected:
        facts["old_date"] = date

    caller = []
    caller.append(r.choice(bank["name"]).format(**facts))
    order = ["issue", "date", "tried", "wants"]
    if r.random() < 0.5:
        order[2], order[3] = order[3], order[2]
    for k in order:
        if k == "date":
            caller.append(r.choice(bank["date"]).format(date=date))
            if corrected and r.random() < 0.5:
                caller.append(r.choice(bank["correct"]).format(date=final))
                corrected = False
        else:
            caller.append(r.choice(bank[k]).format(**facts))
        if r.random() < 0.4:
            caller.append(r.choice(bank["filler"]))
    if corrected:   # the correction comes late, after other facts
        caller.append(r.choice(bank["correct"]).format(date=final))
    caller.append(r.choice(bank["escalate"]))

    turns = []
    for line in caller:
        turns.append(("caller", line))
        if r.random() < 0.7:
            turns.append(("agent", r.choice(AGENT_LINES)))
    return Call(seed=seed, domain=domain, facts=facts, turns=turns)


def dev_calls(n: int = 300, start: int = 0) -> list[Call]:
    return [make_call(start + i, DEV) for i in range(n)]


def heldout_calls(n: int = 400, start: int = 100_000) -> list[Call]:
    return [make_call(start + i, HELDOUT) for i in range(n)]


# ---------------------------------------------------------------- v2: less tidy calls (review H4)

def make_call_v2(seed: int, bank: dict, noise: float = 0.0, confirm: bool = False) -> Call:
    """Fact order shuffled (name first only 60% of the time), the agent sometimes repeats the date
    back before the caller corrects it, the caller sometimes adds a line after asking for a person,
    and with `noise` > 0 each caller line may lose one word (an ASR drop).

    confirm=True: after a correction the agent reads back the date it heard ("Just to confirm: not
    the 9th, it's the 14th?"), and the caller says yes or corrects it again (up to two rounds). The
    read-back uses its own random stream, so the rest of the call is the same as with confirm=False.
    """
    r = random.Random(seed * 7919 + 17)
    domain = r.choice(sorted(DOMAINS))
    d = DOMAINS[domain]
    facts = {"name": r.choice(NAMES), "issue": r.choice(d["issue"]), "tried": r.choice(d["tried"]),
             "wants": r.choice(d["wants"])}
    date = r.choice(DATES)
    corrected = r.random() < 0.4
    final = r.choice([x for x in DATES if x != date]) if corrected else date
    facts["date"] = final
    if corrected:
        facts["old_date"] = date

    keys = ["issue", "date", "tried", "wants"]
    r.shuffle(keys)
    if r.random() < 0.6:
        keys.insert(0, "name")
    else:
        keys.insert(r.randrange(1, len(keys) + 1), "name")

    turns = []

    def say(line):
        if noise and r.random() < noise:
            w = line.split()
            if len(w) > 3:
                del w[r.randrange(len(w))]   # any word, the first too (review 4 L7)
                line = " ".join(w)
        turns.append(("caller", line))

    rc = random.Random(seed * 104729 + 3)

    def say_c(line):
        # Review 2 M1: short replies can lose a word too (so "Yes, the 14th." may lose the date).
        if noise and rc.random() < noise:
            w = line.split()
            if len(w) > 2:
                del w[rc.randrange(len(w))]
                line = " ".join(w)
        turns.append(("caller", line))

    def read_back():
        heard = _last_date(turns[-1][1]) or date
        for _ in range(2):
            if heard == final:
                turns.append(("agent", f"Just to confirm: not {date}, it's {heard}?"))
                say_c(f"Yes, {final}.")
                return
            turns.append(("agent", f"Just to confirm, it's still {heard}?" if heard == date
                          else f"Just to confirm: not {date}, it's {heard}?"))
            if rc.random() < MISS_READ_BACK:
                say_c("Yep.")      # the caller isn't listening closely and agrees to the wrong date
                return
            say_c(f"No, it's {final}.")
            heard = _last_date(turns[-1][1]) or heard

    pending_correction = False
    for k in keys:
        if k == "date":
            say(r.choice(bank["date"]).format(date=date))
            if corrected and r.random() < 0.5:
                turns.append(("agent", f"Okay, {date}."))   # agent repeats the old date back
            if corrected and r.random() < 0.5:
                say(r.choice(bank["correct"]).format(date=final))
                if confirm:
                    read_back()
            elif corrected:
                pending_correction = True
        else:
            say(r.choice(bank[k]).format(**facts))
        if r.random() < 0.3:
            say(r.choice(bank["filler"]))
        if r.random() < 0.5:
            turns.append(("agent", r.choice(AGENT_LINES)))
    if pending_correction:
        say(r.choice(bank["correct"]).format(date=final))
        if confirm:
            read_back()
    say(r.choice(bank["escalate"]))
    if r.random() < 0.4:
        say(r.choice(bank["wants"]).format(**facts))   # one more line after asking for a person
    return Call(seed=seed, domain=domain, facts=facts, turns=turns)


MISS_READ_BACK = 0.15   # assumed: a caller agrees to a wrong read-back 15% of the time


def _last_date(text: str):
    found = [d for d in DATES if d in text]
    return max(found, key=text.rfind) if found else None


def dev_calls_v2(n: int = 300, start: int = 0) -> list[Call]:
    return [make_call_v2(start + i, DEV) for i in range(n)]


def heldout_calls_v2(n: int = 400, start: int = 100_000, noise: float = 0.15,
                     confirm: bool = False) -> list[Call]:
    return [make_call_v2(start + i, HELDOUT, noise, confirm) for i in range(n)]


def heldout2_calls_v2(n: int = 400, start: int = 200_000, noise: float = 0.15,
                      confirm: bool = False) -> list[Call]:
    return [make_call_v2(start + i, HELDOUT2, noise, confirm) for i in range(n)]


def heldout3_calls_v2(n: int = 400, start: int = 300_000, noise: float = 0.15,
                      confirm: bool = False) -> list[Call]:
    return [make_call_v2(start + i, HELDOUT3, noise, confirm) for i in range(n)]
