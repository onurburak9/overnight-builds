"""Scripted callers. Each answers what it hears, so a bug changes what happens next."""
ANSWERS = [
    {"hear": r"change, the day", "say": "Nothing, it's correct, yes."},
    {"hear": r"all correct", "say": "Yes, that's right."},
    {"hear": r"email", "say": "jo dot lee at example dot com"},
    {"hear": r"date of birth", "say": "March 5th, 90"},
    {"hear": r"last name", "say": "Jo Lee"},
    {"hear": r"which one works", "say": "Nine thirty please."},
    {"hear": r"weekday", "say": "Tuesday please."},
    {"hear": r"still there", "say": "Yes, I'm here."},
]


def but(*first: dict) -> list[dict]:
    return [*first, *ANSWERS]


WANT = dict(day="Tuesday", time="09:30", name="Jo Lee", dob="1990-03-05", email="jo.lee@example.com")
CALLS = {
    "plain": dict(about="Answers every question once.", rules=ANSWERS, want=WANT),
    "changes_mind": dict(
        about="At the read-back, asks for Thursday instead.", want={**WANT, "day": "Thursday", "time": "11:00"},
        rules=but({"hear": r"Tuesday, at.*all correct", "say": "No, make it Thursday.", "once": True},
                  {"hear": r"Thursday I have.*works", "say": "Eleven please."})),
    "self_correct": dict(
        about="Says one day, then corrects it in the same breath.", want={**WANT, "day": "Thursday", "time": "15:30"},
        rules=but({"hear": r"weekday", "say": "Tuesday, no, sorry, Thursday."},
                  {"hear": r"Thursday I have.*works", "say": "Three thirty."})),
    "full_day": dict(
        about="Asks for a day with no openings first.", want={**WANT, "day": "Wednesday", "time": "10:15"},
        rules=but({"hear": r"no openings", "say": "Then Wednesday."},
                  {"hear": r"weekday", "say": "Monday please."},
                  {"hear": r"Wednesday I have.*works", "say": "Ten fifteen is good."})),
    "barge_in": dict(
        about="Picks a time before the agent has finished listing them.", want=WANT,
        rules=but({"hear": r"have nine", "say": "Nine thirty works for me.", "during": True, "delay": 0.1})),
    "barge_code": dict(
        about="Talks over the booking code and asks for it again.", want=WANT,
        rules=but({"hear": r"Your code is", "say": "Sorry, what was that code?", "during": True})),
    "cough": dict(
        about="Coughs during the read-back.", want=WANT,
        rules=but({"hear": r"You were born", "noise": 0.8, "during": True})),
    "slow_book": dict(
        about="The clinic system takes 12 s to book. The caller waits quietly.", want=WANT, rules=ANSWERS,
        backend={"book_s": 12.0}),
    "slow_hello": dict(
        about="The booking takes 12 s and the caller says hello after 2.", want=WANT,
        rules=but({"hear": r"Booking that now", "say": "Hello, are you there?", "once": True, "wait": 2.0}),
        backend={"book_s": 12.0}),
    "lookup_fails": dict(
        about="The first look-up times out.", want=WANT, rules=ANSWERS,
        backend={"fail_first": "find_slots"}),
    "goes_quiet": dict(
        about="Says nothing when asked for a birth date, until nudged.", want=WANT,
        rules=but({"hear": r"date of birth.*still there", "say": "Sorry, March 5th, 90."},
                  {"hear": r"date of birth", "say": "March 5th, 90", "wait": 30.0})),
    "pauses": dict(
        about="Gives the birth date in two pieces with a pause.", want=WANT,
        rules=but({"hear": r"date of birth", "parts": [("March 5th,", 0.6), ("90", 0)]})),
    "adds_more": dict(
        about="Adds a correction just as the agent is about to answer.",
        want={**WANT, "day": "Thursday", "time": "11:00"},
        rules=but({"hear": r"weekday", "parts": [("Tuesday please.", 1.3), ("No, actually Thursday.", 0)]},
                  {"hear": r"Thursday I have.*works", "say": "Eleven please."})),
    "slow_ears": dict(
        about="Speech recognition returns its text late.", want=WANT, rules=ANSWERS, caller={"stt_delay": 1.6}),
    "yes_and_gone": dict(
        about="Says yes at the read-back and hangs up at once.", want=WANT,
        rules=but({"hear": r"all correct", "say": "Yes, that's right, bye.", "then_hangup": True})),
    "voice_drops": dict(
        about="The voice service dies part way through the booking message.", want=WANT, rules=ANSWERS,
        tts={"fail_on": "Your code"}),
}

DAYS = {"changes_mind": ["Tuesday", "Thursday"], "self_correct": ["Thursday"], "full_day": ["Monday", "Wednesday"],
        "lookup_fails": ["Tuesday", "Tuesday"], "adds_more": ["Tuesday", "Thursday"]}
for name, call in CALLS.items():
    call["days"] = DAYS.get(name, ["Tuesday"])
