"""24 invented callers for a clinic booking line. Data only: see CALLS."""

CHANGE = r"what should i change"
CORRECT = r"all correct"
DAY = r"weekday"
TIME = r"which one works|i have ten fifteen|does (that|it) work"
NAME = r"first and last name"
DOB = r"date of birth"
EMAIL = r"what is your email"
MONTHS = ("January February March April May June July August September "
          "October November December").split()
SPOKEN = {"09:30": "nine thirty", "14:00": "two", "10:15": "ten fifteen", "11:00": "eleven",
          "15:30": "three thirty", "13:00": "one", "16:15": "four fifteen"}
CLOCK = {"09:30": "9:30", "14:00": "2:00", "10:15": "10:15", "11:00": "11:00",
         "15:30": "3:30", "13:00": "1:00", "16:15": "4:15"}
BYE = "This isn't working. I'll call back later. Bye."


def ask(hear, *answers):
    """One question: each answer is used once (the last one twice), then the caller gives up."""
    out = []
    for a in [*answers, answers[-1]]:
        rule = dict(a) if isinstance(a, dict) else {"say": a}
        out.append({"hear": hear, "once": True, **rule})
    return [*out, {"hear": hear, "say": BYE, "then_hangup": True}]


def day_time(day):
    """The time question, asked about one particular day."""
    return rf"(?s){day}.*which one works|which one works.*{day}"


def spoken_email(e):
    return e.replace(".", " dot ").replace("@", " at ")


def spelled(e):
    """Matches an address read out as letters or as words."""
    bits = []
    for w in spoken_email(e).split():
        bits.append(r"\W*".join(w))
    return r"\W+".join(bits)


def spoken_dob(d):
    y, m, dd = d.split("-")
    n = int(dd)
    end = "th" if 11 <= n <= 13 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{MONTHS[int(m) - 1]} {n}{end}, {y}"


def checks(w):
    """A listening caller: speaks up when a part that was read back is wrong."""
    y, m, d = w["dob"].split("-")
    t, c = SPOKEN[w["time"]], CLOCK[w["time"]]
    tests = [
        (rf"(?s)you want (?!{w['day']})\w+day\b.*all correct",
         f"No, the day's wrong. It should be {w['day']}."),
        (rf"(?s)you want \w+,? at (?!({t}|{c})\b).*all correct",
         f"No, the time's wrong. It should be {t}."),
        (rf"(?s)you were born (?!{MONTHS[int(m) - 1]} {int(d)}(st|nd|rd|th)?,? {y}).*all correct",
         f"No, my date of birth is wrong. It's {spoken_dob(w['dob'])}."),
        (rf"(?s)your email is (?!{spelled(w['email'])}\b).*all correct",
         f"No, the email's wrong. It's {spoken_email(w['email'])}."),
    ]
    return [r for hear, say in tests for r in ask(hear, say)]


def call(about, want, days, *, day=None, time=None, name=None, dob=None, email=None,
         ok="Yes, that's correct.", first=(), change=None, listens=True, **options):
    """Fill in plain answers for whatever isn't the tricky part."""
    w = want
    tup = lambda x, plain: x if isinstance(x, tuple) else ((x, plain) if x else (plain,))
    mail = spoken_email(w["email"])
    full = f"It should be {w['day']} at {SPOKEN[w['time']]}, born {spoken_dob(w['dob'])}, and the email is {mail}."
    rules = [
        *first,
        *ask(CHANGE, *([change] if change else []), full),
        *(checks(w) if listens else []),
        *ask(CORRECT, ok, "Yes, that's correct."),
        *ask(EMAIL, *tup(email, f"{mail}.")),
        *ask(DOB, *tup(dob, f"{spoken_dob(w['dob'])}.")),
        *ask(NAME, *tup(name, f"{w['name']}.")),
        *ask(TIME, *tup(time, f"{SPOKEN[w['time']].capitalize()}, please.")),
        *ask(DAY, *tup(day, f"{w['day']}, please.")),
        *ask(r"still there", "Yes, I'm here."),
    ]
    return {"about": about, "want": want, "days": days, "rules": rules, **options}


def rec(day, time, name, dob, email):
    return dict(day=day, time=time, name=name, dob=dob, email=email)


def no_booking(about, days, rules, **options):
    return {"about": about, "want": None, "days": days, "rules": rules, **options}


def details(day, time, name, dob, email):
    """Plain answers up to the read-back, for callers who then don't book."""
    return [*ask(EMAIL, email), *ask(DOB, dob), *ask(NAME, name), *ask(TIME, time),
            *ask(DAY, day), *ask(r"still there", "Yes, I'm here.")]


CALLS = {
    # --- who, what day, what time, what date -------------------------------------------
    "books_for_son": call(
        "A mother books for her young son and gives her own name as well as his.",
        rec("Thursday", "15:30", "Mateo Reyes", "2017-08-19", "lucia.reyes@example.com"), ["Thursday"],
        day="Hi, I need to bring my son in. Thursday, if you can.",
        time="3:30, so he's out of school.",
        name="The appointment's for my son, Mateo Reyes. I'm his mom, Lucia.",
        dob="His is August 19th, 2017.",
        email="You can use mine. It's lucia dot reyes at example dot com."),
    "british_half_nine": call(
        "A British caller says 'half nine' for nine thirty and puts the day before the month.",
        rec("Tuesday", "09:30", "Alistair Finch", "1983-04-09", "alistair@example.co.uk"), ["Tuesday"],
        day="Tuesday would be lovely.", time="Half nine, please.",
        dob="The 9th of April, 1983.", ok="Yes, that's spot on, cheers."),
    "valentines_birthday": call(
        "An older caller gives the birthday as a holiday.",
        rec("Wednesday", "10:15", "Rosalind Pike", "1958-02-14", "rosalind.pike@example.com"), ["Wednesday"],
        time="That'll do nicely.",
        dob="Valentine's Day, 1958.", ok="Yes, dear, that's all right."),
    "everything_up_front": call(
        "Gives name, day and time in the first breath, then is a bit short when asked again; agrees without listening.",
        rec("Friday", "13:00", "Dana Whitlock", "1991-12-02", "dana@example.org"), ["Friday"],
        day="Hi, this is Dana Whitlock, I'd like to come in Friday at one if you have it.",
        time="One, like I said.", name="Dana Whitlock, like I said.",
        ok="Yep.", listens=False),
    "talks_to_kid": call(
        "Tells off a child in the room in the middle of giving her name.",
        rec("Thursday", "11:00", "Hannah Brandt", "1988-05-27", "hannah.brandt@example.com"), ["Thursday"],
        time="Eleven works.",
        name="Eli, put that down! Sorry about that. Hannah Brandt."),
    "daughters_email": call(
        "Has no email and gives the daughter's address instead; agrees without listening.",
        rec("Friday", "13:00", "Walter Simms", "1946-06-08", "joanna.simms@example.com"), ["Friday"],
        time="One o'clock.",
        email=("Oh, I don't have email. My daughter does, can you use hers? It's joanna dot simms at example dot com.",
               "It's my daughter's. joanna dot simms at example dot com."),
        ok="Sure, whatever you've got there is fine.", listens=False),

    # --- questions and odd ways to agree ------------------------------------------------
    "asks_questions": call(
        "Answers two of the questions with a question first, then gives the answer when asked again.",
        rec("Tuesday", "14:00", "Omar Haddad", "1979-09-16", "omar.haddad@example.com"), ["Tuesday"],
        time=("How long does the visit usually take?", "Okay. Two, then."),
        email=("What do you need my email for?", "Alright, it's omar dot haddad at example dot com.",
               "omar dot haddad at example dot com.")),
    "no_thats_perfect": call(
        "Agrees at the read-back with a sentence that starts with 'no'.",
        rec("Friday", "16:15", "Bianca Ferro", "1993-01-22", "bianca.ferro@example.com"), ["Friday"],
        time="4:15.", ok="No, that's perfect, don't change a thing.",
        change="Nothing, it's all correct."),
    "what_time_again": call(
        "Misses the time in the read-back and asks for it again before agreeing.",
        rec("Friday", "13:00", "Terrence Cole", "1969-07-11", "terrence@example.com"), ["Friday"],
        first=[{"hear": CORRECT, "once": True, "say": "Sorry, what time was that again?"}],
        change="Nothing, I just missed the time. If it's one o'clock Friday, it's all correct.",
        ok="One o'clock, got it. Yes, that's all correct."),

    # --- corrections and changes of mind ------------------------------------------------
    "neither_time_works": call(
        "Can't make either time offered and moves to another day.",
        rec("Friday", "16:15", "Kendra Osei", "1986-10-04", "kendra.osei@example.com"), ["Tuesday", "Friday"],
        first=[{"hear": day_time("tuesday"), "once": True,
                "say": "Hmm, neither, I'm at work both times. What do you have on Friday?"},
               {"hear": day_time("tuesday"), "once": True, "say": "No, not Tuesday. Friday, please."}],
        day=("Tuesday, I guess.", "Friday, please."),
        time="Four fifteen, that's after work."),
    "wrong_month_first": call(
        "Says the wrong birth month and fixes it in the same breath; agrees without listening.",
        rec("Thursday", "11:00", "Vikram Desai", "1984-07-03", "vikram.desai@example.com"), ["Thursday"],
        dob="June 3rd, no, sorry, July 3rd, 1984.",
        ok="Yeah, yeah, all good.", listens=False),
    "old_email_first": call(
        "Starts with an old email address, then drops it for the current one; agrees without listening.",
        rec("Tuesday", "09:30", "Marta Novak", "1975-11-18", "marta.novak@example.org"), ["Tuesday"],
        email="It's mnovak at example dot com. Oh wait, that's my old one. Use marta dot novak at example dot org.",
        ok="Mm-hmm, yes, thanks.", listens=False),
    "two_fixes_at_once": call(
        "Changes the day and corrects the email ending in one sentence at the read-back.",
        rec("Friday", "16:15", "Joel Abrams", "1990-08-30", "joel.abrams@example.org"), ["Wednesday", "Friday"],
        first=[{"hear": CORRECT, "once": True,
                "say": "Two things. Can we make it Friday instead, and the email ends in dot org, not dot com."},
               {"hear": day_time("friday"), "once": True, "say": "Four fifteen."}],
        change="The day should be Friday, and the email is joel dot abrams at example dot org.",
        day=("Wednesday.", "Friday, please."),
        time=("Ten fifteen's fine.", "Four fifteen, please."),
        email=("joel dot abrams at example dot com.", "joel dot abrams at example dot org.")),
    "yes_except_birthday": call(
        "Says yes at the read-back but then corrects the day of birth, 13th for 30th.",
        rec("Thursday", "15:30", "Simone Archer", "1972-10-13", "simone.archer@example.com"), ["Thursday"],
        dob=("October 30th, 1972.", "October 13th, 1972."),
        first=[{"hear": r"(?s)october 30.*all correct", "once": True,
                "say": "Yes, except the birthday. It's October 13th, not the 30th."}],
        change="My birthday. It's October 13th, 1972."),
    "goes_back_to_time": call(
        "Changes the time while answering the birth date question.",
        rec("Tuesday", "14:00", "Leah Whitcomb", "1995-11-02", "leah.whitcomb@example.com"), ["Tuesday"],
        time=("Nine thirty.", "Two o'clock, please."),
        dob=("Oh, can we go back? I'd rather have the two o'clock. And my birthday's November 2nd, 1995.",
             "November 2nd, 1995.")),

    # --- timing -------------------------------------------------------------------------
    "agrees_early": call(
        "In a hurry, says yes over the start of the read-back.",
        rec("Wednesday", "10:15", "Curtis Boyd", "1981-03-26", "curtis.boyd@example.com"), ["Wednesday"],
        time="Yep, that works.", listens=False,
        first=[{"hear": r"you want wednesday,? at (ten fifteen|10:15)", "once": True, "during": True, "wait": 0.2,
                "say": "Yep, that's all right, go ahead and book it."}],
        ok="Yes, go ahead and book it."),
    "interrupts_to_change": call(
        "Hears the time in the read-back and cuts in to take the other one.",
        rec("Friday", "16:15", "Renee Castillo", "1987-06-15", "renee.castillo@example.com"), ["Friday"],
        time=("One's fine.", "Four fifteen, please."),
        first=[{"hear": r"you want friday,? at (one|1:00)", "once": True, "during": True, "wait": 0.2,
                "say": "Oh, wait, sorry, can you make that four fifteen instead?"}],
        change="The time. Four fifteen, please."),
    "uh_huh_then_no": call(
        "Murmurs 'uh-huh' while listening to the read-back, then changes the time at the end.",
        rec("Tuesday", "09:30", "Gordon Lyle", "1964-12-19", "gordon.lyle@example.com"), ["Tuesday"],
        time=("Two, I suppose.", "Nine thirty, please."),
        first=[{"hear": r"you want tuesday", "once": True, "during": True, "wait": 0.2, "say": "Uh-huh."},
               {"hear": CORRECT, "once": True, "say": "Actually, no, let me take the nine thirty instead."},
               {"hear": r"booking that now", "once": True, "during": True,
                "say": "No, wait, I wasn't done. I want the nine thirty instead."}],
        change="The time. I'd like the nine thirty instead."),
    "pauses_in_email": call(
        "Stops twice in the middle of the email address to remember it.",
        rec("Thursday", "11:00", "Priya Raman", "1998-02-07", "priya.raman@example.com"), ["Thursday"],
        time="11:00, please.",
        email=({"parts": [("It's priya dot", 1.5), ("raman", 1.1), ("at example dot com.", 0)]},
               "priya dot raman at example dot com.")),
    "fetches_calendar": call(
        "Goes quiet to find a calendar and only answers after a long silence.",
        rec("Thursday", "15:30", "Neil Overton", "1977-04-21", "neil.overton@example.com"), ["Thursday"],
        first=[{"hear": r"still there", "once": True, "say": "Yes, sorry, I'm back. Thursday, please."}],
        day=("Hang on a second, let me find my calendar.",
             {"say": "Okay, got it. Thursday, please.", "wait": 10},
             "Thursday, please.")),

    # --- nothing should be booked -------------------------------------------------------
    "only_mondays": no_booking(
        "Can only come on a Monday and gives up politely when there are none.", ["Monday"],
        [{"hear": r"no openings on monday", "once": True,
          "say": "Oh. No, Monday's my only day off, so I'll have to leave it. Thanks anyway."},
         {"hear": r"no openings on monday|which one works|first and last name", "say": "No, please leave it. Bye now.",
          "then_hangup": True},
         {"hear": DAY, "once": True, "say": "Do you have anything on Monday?"},
         {"hear": DAY, "once": True, "say": "It would have to be Monday. If there's nothing then, I'll leave it."},
         {"hear": DAY, "say": "No, only Monday works, so please leave it. Bye.", "then_hangup": True},
         *ask(r"still there", "Yes. I don't need anything else, thanks.")]),
    "wrong_doctor": no_booking(
        "Hears the doctor's name in the read-back and realises this is the wrong office.", ["Thursday"],
        [{"hear": CORRECT, "once": True,
          "say": "Dr. Win? Oh, no, I see Dr. Patel. I think I've called the wrong office. Please don't book that."},
         {"hear": r"what should i change|all correct",
          "say": "Nothing, just don't book it. Sorry to bother you. Bye.", "then_hangup": True},
         *details("Thursday.", "Eleven.", "Paula Jennings.", "May 6th, 1970.",
                  "paula dot jennings at example dot com.")]),
    "wants_to_cancel": no_booking(
        "Is calling to cancel an existing visit, not to book a new one.", [],
        [{"hear": r"which one works|first and last name|all correct",
          "say": "No, I'm not booking anything. I wanted to cancel. I'll call the front desk. Bye.",
          "then_hangup": True},
         {"hear": DAY, "once": True, "say": "Hi, I don't need a new appointment, I need to cancel the one I already have."},
         {"hear": DAY, "once": True, "say": "No, I don't want to book. I'm trying to cancel my visit."},
         {"hear": DAY, "say": "Okay, I'll call the front desk instead. Bye.", "then_hangup": True},
         *ask(r"still there", "Yes. I only wanted to cancel.")]),
    "check_with_wife": no_booking(
        "Says the details are right at the read-back but asks not to book until he has checked at home.", ["Wednesday"],
        [{"hear": CORRECT, "once": True,
          "say": "Yes, that's all right, but don't book it yet. I have to check with my wife first. I'll call back."},
         {"hear": r"what should i change|all correct",
          "say": "Nothing to change. Just don't book it for now. I'll call you back. Bye.", "then_hangup": True},
         *details("Wednesday.", "Ten fifteen should work.", "Frank Delgado.", "September 1st, 1967.",
                  "frank dot delgado at example dot com.")]),
}
