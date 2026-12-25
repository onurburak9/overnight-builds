"""24 invented callers for a clinic booking line."""

GIVE_UP = "This isn't working. I'll call back later. Goodbye."


def ask(hear, *answers):
    """Answer a question up to about four times (last answer repeats), then give up."""
    answers = list(answers)
    while len(answers) < 4:
        answers.append(answers[-1])
    out = []
    for a in answers:
        r = dict(a) if isinstance(a, dict) else {"say": a}
        out.append({"hear": hear, "once": True, **r})
    return out + [{"hear": hear, "say": GIVE_UP, "then_hangup": True}]


TIME_Q = r"which one works|does that work|on (tues|wednes|thurs|fri)day i have"


def base(day, time, name, dob, email, ok="Yes, that's correct.", first=(), change=None):
    return [*first,
            *ask(r"what should i change", change or "Nothing, it's all fine. Please book it."),
            *ask(r"all correct", ok),
            *ask(r"what is your email", email),
            *ask(r"date of birth", dob),
            *ask(r"first and last name", name),
            *ask(TIME_Q, time),
            *ask(r"weekday", day),
            *ask(r"still there", "Yes, I'm still here.")]


def check(day=None, time=None, born=None, email=None):
    """Object when the read-back contradicts the caller. Each: (what it should say, what the caller says)."""
    out = []

    def add(hear, say):
        out.extend([{"hear": hear, "say": say, "once": True},
                    {"hear": hear, "say": "No, that's still wrong. " + say, "once": True},
                    {"hear": hear, "say": GIVE_UP, "then_hangup": True}])
    if day:
        add(r"you want (?!%s)[\s\S]*all correct" % day[0], day[1])
    if time:
        add(r"you want \w+,? at (?!%s)[\s\S]*all correct" % time[0], time[1])
    if born:
        add(r"you were born (?!%s)[\s\S]*all correct" % born[0], born[1])
    if email:
        local = r"\W*".join(c if c != "." else "dot" for c in email[0])
        add(r"your email is (?!%s\W*at)[\s\S]*all correct" % local, email[1])
    return out


def want(day, time, name, dob, email):
    return dict(day=day, time=time, name=name, dob=dob, email=email)


CALLS = {
    "all_at_once": {
        "about": "Gives the day, time and name in one breath before being asked.",
        "want": want("Tuesday", "09:30", "Anna Parker", "1988-04-12", "anna.parker@example.com"),
        "days": ["Tuesday"],
        "rules": base("Hi, this is Anna Parker, I'd like to come in Tuesday at nine thirty please.",
                      "Nine thirty, please.", "Anna Parker.", "April 12th, 1988.",
                      "anna dot parker at example dot com",
                      first=check(("Tuesday", "No, I said Tuesday."), ("nine thirty", "No, the time should be nine thirty."),
                                  ("April 12", "No, my birthday is April 12th, 1988."),
                                  ("anna.parker", "The email is wrong. It's anna dot parker at example dot com."))),
    },
    "monday_first": {
        "about": "Hopes for Monday, then settles for Thursday afternoon.",
        "want": want("Thursday", "15:30", "Robert Miller", "1957-11-02", "robert.miller@example.com"),
        "days": ["Monday", "Thursday"],
        "rules": base("Monday would be best for me.", "The afternoon one, three thirty.", "Robert Miller.",
                      "November 2nd, 1957.", "robert dot miller at example dot com", ok="Yes, that's right.",
                      first=[*check(("Thursday", "No, it should be Thursday."), ("three thirty", "No, I asked for three thirty.")),
                             *ask(r"other weekday|no openings", "Oh, that's a pity. Thursday then.")]),
    },
    "day_after_wednesday": {
        "about": "Names the day in a roundabout way and picks the earlier time without naming it.",
        "want": want("Thursday", "11:00", "Helen Carter", "1949-08-23", "helen.carter@example.com"),
        "days": ["Thursday"],
        "rules": base({"say": "I play cards on Wednesday, so the day after that, please."},
                      "The earlier one, please.", "Helen Carter.", "August 23rd, 1949.",
                      "helen dot carter at example dot com", ok="Yes, dear, that's all correct.",
                      first=[*check(("Thursday", "No, not that day. I meant Thursday."), ("eleven", "No, I wanted eleven, the earlier one.")),
                             *ask(r"sorry, which weekday|other weekday|on wednesday i have", "Thursday. I can't do Wednesday.")]),
    },
    "asks_for_ten": {
        "about": "Asks for a time that isn't open, then takes the nearest one.",
        "want": want("Tuesday", "09:30", "Kevin Brooks", "1979-01-30", "kevin.brooks@example.com"),
        "days": ["Tuesday"],
        "rules": base("Tuesday, please.", "Do you have anything at 10:00?", "Kevin Brooks.",
                      "January 30th, 1979.", "kevin dot brooks at example dot com",
                      first=[*check(time=("nine thirty", "No, I took 9:30.")),
                             {"hear": TIME_Q, "say": "Do you have anything at 10:00?", "once": True},
                             *ask(TIME_Q, "Okay, 9:30 then.")]),
    },
    "clarke_with_an_e": {
        "about": "Spells a last name that is easy to write down wrong.",
        "want": want("Friday", "13:00", "Karen Clarke", "1983-06-17", "karen@example.com"),
        "days": ["Friday"],
        "rules": base("Friday works.", "One o'clock.", "Karen Clarke. That's Clarke with an E at the end, C L A R K E.",
                      "June 17th, 1983.", "It's just karen at example dot com",
                      first=check(("Friday", "No, Friday please."), ("one", "No, one o'clock please."),
                                  email=("karen", "The email is just karen at example dot com."))),
    },
    "birthday_slip": {
        "about": "Misspeaks the birth date and fixes it in the same sentence.",
        "want": want("Wednesday", "10:15", "Peter Collins", "1978-06-20", "peter.collins@example.com"),
        "days": ["Wednesday"],
        "rules": base("Wednesday, if you have it.", "Yes, ten fifteen is fine.", "Peter Collins.",
                      "June 12th, sorry, no, June 20th, 1978. The 12th is my wife's.",
                      "peter dot collins at example dot com",
                      first=check(born=("June 20", "No, my date of birth is June 20th, 1978."))),
    },
    "old_work_email": {
        "about": "Gives a work email, then swaps it for a personal one at the read-back.",
        "want": want("Thursday", "11:00", "Linda Foster", "1971-02-14", "linda.garden@example.com"),
        "days": ["Thursday"],
        "rules": base("Thursday.", "Eleven, please.", "Linda Foster.", "February 14th, 1971.",
                      "linda dot foster at example dot com", ok="Yes, that's the one. Thank you.",
                      change="The email. It should be linda dot garden at example dot com.",
                      first=[{"hear": r"all correct", "once": True,
                              "say": "Oh, that's my work email. Can you use linda dot garden at example dot com instead?"},
                             {"hear": r"what is your email[\s\S]*one more time", "once": True,
                              "say": "linda dot garden at example dot com"},
                             *check(email=("linda.garden", "Please use linda dot garden at example dot com."))]),
    },
    "yes_except_time": {
        "about": "Starts the answer to the read-back with yes but wants the other time.",
        "want": want("Tuesday", "14:00", "Mark Stevens", "1990-10-08", "mark.stevens@example.com"),
        "days": ["Tuesday"],
        "rules": base("Tuesday.", "Half past nine.", "Mark Stevens.", "October 8th, 1990.",
                      "mark dot stevens at example dot com", ok="Yes, perfect.",
                      change="The time. I'd like two o'clock instead.",
                      first=[{"hear": r"all correct", "once": True,
                              "say": "Yes, except, could we make it two o'clock instead?"},
                             *check(time=("two", "No, I'd like two o'clock, please.")),
                             {"hear": TIME_Q, "once": True, "say": "Half past nine."},
                             *ask(TIME_Q, "Half past nine is what I said first, but two o'clock, please.")]),
    },
    "thursday_to_friday": {
        "about": "Remembers a clash at the read-back and moves to another day.",
        "want": want("Friday", "16:15", "Susan Bennett", "1966-12-05", "susan.bennett@example.com"),
        "days": ["Thursday", "Friday"],
        "rules": base("Thursday, please.", "Three thirty.", "Susan Bennett.", "December 5th, 1966.",
                      "susan dot bennett at example dot com", ok="Yes, that's better. All correct.",
                      change="The day. I need Friday instead of Thursday.",
                      first=[{"hear": r"all correct", "once": True,
                              "say": "Oh no, wait, I have my granddaughter on Thursday. Can we do Friday instead?"},
                             *check(("Friday", "No, I need Friday."), ("four fifteen", "No, four fifteen, please.")),
                             *ask(r"friday[\s\S]*which one works|on friday i have", "Four fifteen."),
                             *ask(r"sorry, which weekday", "Thursday, please.", "Friday, please.")]),
    },
    "books_for_son": {
        "about": "A parent books for a child and mentions two names.",
        "want": want("Friday", "16:15", "Daniel Harris", "2015-09-03", "laura.harris@example.com"),
        "days": ["Friday"],
        "rules": base("It's for my son. Friday after school would be good.", "Four fifteen.",
                      "The patient is my son, Daniel Harris. I'm his mom, Laura.",
                      "His is September 3rd, 2015.", "You can use mine, laura dot harris at example dot com",
                      first=[*check(("Friday", "No, Friday, please."), ("four fifteen", "No, four fifteen, after school."),
                                    ("September 3, 2015", "No, my son was born September 3rd, 2015.")),
                             *ask(r"sorry, what is your first and last name", "Daniel Harris.")]),
    },
    "asks_about_cost": {
        "about": "Asks a question instead of choosing a time, then chooses.",
        "want": want("Thursday", "15:30", "George Turner", "1952-05-19", "george.turner@example.com"),
        "days": ["Thursday"],
        "rules": base("Thursday.", "All right. Three thirty, then.", "George Turner.", "May 19th, 1952.",
                      "george dot turner at example dot com",
                      first=[*check(time=("three thirty", "No, I said three thirty.")),
                             {"hear": TIME_Q, "once": True, "say": "Before I pick, do you know how much the visit costs?"}]),
    },
    "wants_a_person": {
        "about": "Only wants to talk to a human and hangs up without booking.",
        "want": None, "days": [],
        "rules": [{"hear": r"\w", "once": True, "say": "Can I speak to a real person, please?"},
                  {"hear": r"\w", "once": True, "say": "No, I don't want to book with a machine. I need a person."},
                  {"hear": r"\w", "say": "Never mind, I'll come by the desk. Goodbye.", "then_hangup": True}],
    },
    "backs_out": {
        "about": "Gives every detail, then decides at the read-back not to book.",
        "want": None, "days": ["Tuesday"],
        "rules": base("Tuesday.", "Two o'clock.", "Nancy Cooper.", "March 27th, 1985.",
                      "nancy dot cooper at example dot com",
                      first=[{"hear": r"all correct", "once": True,
                              "say": "It is, but you know what, please don't book it. I need to check with my husband first."},
                             {"hear": r"you.re booked|booking that now", "say": "No, I said don't book it. Please cancel that. Goodbye.", "then_hangup": True},
                             {"hear": r"what should i change|all correct", "say": "Nothing. I don't want to book today. Goodbye.",
                              "then_hangup": True}]),
    },
    "wrong_number": {
        "about": "Meant to call a pharmacy and has nothing to book.",
        "want": None, "days": [],
        "rules": [{"hear": r"\w", "once": True, "say": "Hi, is this the pharmacy on Main Street? I'm calling about a refill."},
                  {"hear": r"\w", "say": "Oh, I think I have the wrong number. Sorry about that. Bye.", "then_hangup": True}],
    },
    "only_monday": {
        "about": "Can only come on Monday, so leaves without booking.",
        "want": None, "days": ["Monday"],
        "rules": [*ask(r"other weekday|no openings",
                       "No, Monday is my only day off. Is there really nothing?",
                       {"say": "Then I'll leave it for now. Thank you, goodbye.", "then_hangup": True}),
                  {"hear": r"weekday", "once": True, "say": "It has to be Monday."},
                  {"hear": r"\w", "say": "Then I'll leave it for now. Thank you, goodbye.", "then_hangup": True}],
    },
    "interrupts_offer": {
        "about": "Cuts in with a choice as soon as the first time is offered.",
        "want": want("Tuesday", "09:30", "Brian Walker", "1994-07-21", "brian.walker@example.com"),
        "days": ["Tuesday"],
        "rules": base("Tuesday.", "Nine thirty.", "Brian Walker.", "July 21st, 1994.",
                      "brian dot walker at example dot com", ok="Yep, all good.",
                      first=[*check(time=("nine thirty", "No, nine thirty.")),
                             {"hear": r"i have nine thirty", "during": True, "once": True, "wait": 0.1,
                              "say": "Nine thirty's great."}]),
    },
    "coughs_first": {
        "about": "Has a coughing fit when asked for the birth date, then answers.",
        "want": want("Wednesday", "10:15", "Martha Reed", "1962-05-09", "martha.reed@example.com"),
        "days": ["Wednesday"],
        "rules": base("Wednesday morning, please.", "Ten fifteen, yes.", "Martha Reed.",
                      "Excuse me, sorry. May 9th, 1962.", "martha dot reed at example dot com",
                      first=[*check(born=("May 9, 1962", "No, I was born May 9th, 1962.")),
                             {"hear": r"date of birth", "once": True, "noise": 0.8},
                             {"hear": r"still there", "once": True, "say": "Yes, excuse me, sorry. May 9th, 1962."}]),
    },
    "finds_calendar": {
        "about": "Goes quiet to look at a calendar and answers only when prompted.",
        "want": want("Friday", "13:00", "Paul Morgan", "1974-03-11", "paul.morgan@example.com"),
        "days": ["Friday"],
        "rules": base("Friday, please.", "One works.", "Paul Morgan.", "March 11th, 1974.",
                      "paul dot morgan at example dot com",
                      first=[*check(("Friday", "No, Friday."), ("one", "No, one o'clock.")),
                             {"hear": r"still there", "once": True, "say": "Yes, sorry, I was getting my calendar. Friday, please."},
                             *ask(r"(sorry, which|other) weekday", "Friday, please."),
                             {"hear": r"which weekday would"}]),
    },
    "slow_system": {
        "about": "A patient caller on a day when the clinic's system is very slow.",
        "want": want("Thursday", "11:00", "Alice Murphy", "1981-09-28", "alice.murphy@example.com"),
        "days": ["Thursday"],
        "backend": {"find_s": 6.0, "book_s": 7.0},
        "rules": base("Thursday, please.", "Eleven.", "Alice Murphy.", "September 28th, 1981.",
                      "alice dot murphy at example dot com",
                      first=[*check(time=("eleven", "No, eleven o'clock.")),
                             {"hear": r"one moment please\W*$", "once": True, "say": "Okay, no rush."}]),
    },
    "no_thats_right": {
        "about": "Agrees at the read-back with a sentence that begins with no, and the first booking attempt fails.",
        "want": want("Friday", "16:15", "Steven Price", "1969-04-04", "steven.price@example.com"),
        "days": ["Friday"],
        "backend": {"find_s": 0.4, "book_s": 0.8, "fail_first": "book"},
        "rules": base("Friday.", "The last one of the day.", "Steven Price.", "April 4th, 1969.",
                      "steven dot price at example dot com",
                      ok={"say": "No, no, that's all fine. Go ahead."},
                      first=[*check(time=("four fifteen", "No, I wanted four fifteen, the later one.")),
                             *ask(r"sorry, i have", "Four fifteen.")]),
    },
    "pauses_in_email": {
        "about": "Stops halfway through the birth date and the email, and asks for the code again at the end.",
        "want": want("Tuesday", "14:00", "Diana Wells", "1990-03-15", "diana.wells@example.com"),
        "days": ["Tuesday"],
        "caller": {"stt_delay": 0.4},
        "rules": base("Tuesday afternoon.", "Two o'clock.", "Diana Wells.",
                      {"parts": [("March 15th,", 0.7), ("1990.", 0)]},
                      {"parts": [("It's diana dot wells", 0.9), ("at example dot com", 0)]},
                      first=[*check(time=("two", "No, two o'clock."), born=("March 15, 1990", "No, it's March 15th, 1990."),
                                    email=("diana.wells", "The email should be diana dot wells at example dot com.")),
                             {"hear": r"your code is[\s\S]*goodbye", "once": True, "wait": 0.3,
                              "say": "Sorry, what was that code again?"}]),
    },
    "married_name": {
        "about": "Gives a maiden name by habit and corrects it at the read-back.",
        "want": want("Wednesday", "10:15", "Emily Watson", "1993-08-06", "emily@example.com"),
        "days": ["Wednesday"],
        "rules": base("Wednesday.", "Ten fifteen works.", "Emily Jordan.", "August 6th, 1993.",
                      "emily at example dot com", ok="Yes, thank you.",
                      change="My last name. It's Emily Watson now.",
                      first=[{"hear": r"all correct", "once": True,
                              "say": "Almost. I gave you my maiden name. It should be Emily Watson, not Emily Jordan."},
                             *ask(r"sorry, what is your first and last name", "Emily Watson.")]),
    },
    "switches_midway": {
        "about": "Hears the times for one day and asks for a different day instead.",
        "want": want("Thursday", "15:30", "Frank Russell", "1987-12-19", "frank.russell@example.com"),
        "days": ["Tuesday", "Thursday"],
        "rules": base("Let's try Tuesday.", "Three thirty is good.", "Frank Russell.", "December 19th, 1987.",
                      "frank dot russell at example dot com", ok="That's correct.",
                      first=[*check(("Thursday", "No, I changed that to Thursday."), ("three thirty", "No, three thirty.")),
                             *ask(r"on tuesday i have|on tuesday\. which one",
                                  "Hmm, neither of those works. What do you have on Thursday?",
                                  "Not Tuesday. Thursday, please."),
                             *ask(r"(sorry, which|other) weekday", "Thursday.")]),
    },
    "wrong_year": {
        "about": "Says the wrong birth year and catches it when it is read back.",
        "want": want("Tuesday", "14:00", "Judy Palmer", "1958-10-26", "judy.palmer@example.com"),
        "days": ["Tuesday"],
        "rules": base("Tuesday, please.", "Two.", "Judy Palmer.", "October 26th, 1985.",
                      "judy dot palmer at example dot com", ok="Yes, now it's right.",
                      change="My birth year. It's 1958.",
                      first=[{"hear": r"all correct", "once": True,
                              "say": "No, the year is wrong. I mixed it up. I was born in 1958, not 1985."},
                             *check(born=("October 26, 1958", "My date of birth is October 26th, 1958.")),
                             *ask(r"sorry, what is your date of birth", "October 26th, 1958.")]),
    },
}
