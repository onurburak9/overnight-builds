"""24 invented callers for a clinic booking line. Every rule is used at most once, so no caller can loop."""
import re

SPOKEN = {"09:30": "nine thirty", "14:00": "two", "10:15": "ten fifteen", "11:00": "eleven",
          "15:30": "three thirty", "13:00": "one", "16:15": "four fifteen"}
MONTHS = ("January February March April May June July August September October November December").split()
BYE = "I'm sorry, this isn't working. I'll call back later. Goodbye."
DAY_Q, TIME_Q = r"weekday", r"which one works|does that work"
NAME_Q, DOB_Q, EMAIL_Q = r"first and last name|your (first|last) name", r"date of birth", r"what is your email"
ALL = r"[\s\S]*all correct"


def _say(hear, texts, **opts):
    """One single-use rule per text; a text may also be a dict of rule options (parts, noise, ...)."""
    texts = [texts] if isinstance(texts, (str, dict)) else texts
    return [{"hear": hear, "once": True, **opts, **(t if isinstance(t, dict) else {"say": t})} for t in texts]


def _email_words(email):
    return email.replace("@", " at ").replace(".", " dot ").replace("_", " underscore ")


def _email_pattern(email):
    local, domain = email.split("@")
    digits = dict(zip("0123456789", "(0|zero|oh) (1|one) (2|two) (3|three) (4|four) (5|five) (6|six) (7|seven) (8|eight) (9|nine)".split()))
    marks = {".": "dot", "_": "underscore"}
    gap = r"[\s,\-]*"
    chars = gap.join(marks.get(c) or digits.get(c) or c for c in local)
    return chars + gap + "at" + gap + domain.replace(".", r"\s*(?:dot|\.)\s*")


def rules(want, day, time, name, dob, email, ok="Yes, that's correct.", first=(), fix=None, change=None, listens=True):
    """Ordinary caller. `fix` = the first words used when a read-back field differs from what they want."""
    fix = fix or {}
    y, m, d = want["dob"].split("-")
    date = f"{MONTHS[int(m) - 1]} {int(d)}"
    slot = f"{want['day']} at {SPOKEN[want['time']]}"
    full = {"slot": f"No, the appointment should be {slot}.",
            "dob": f"No, my date of birth is {date}, {y}.",
            "email": f"No, the email is {_email_words(want['email'])}."}
    wrong = {"slot": rf"You want (?!{want['day']}\W+at {SPOKEN[want['time']]}\b)" + ALL,
             "dob": rf"You were born (?!{MONTHS[int(m) - 1]}\W+{int(d)}(?:st|nd|rd|th)?\W+{y})" + ALL,
             "email": rf"Your email is (?!{_email_pattern(want['email'])})" + ALL}
    out = list(first)
    if listens:
        for k in wrong:
            out += _say(wrong[k], [fix.get(k, full[k]), full[k]])
            out.append({"hear": wrong[k], "say": "That's still not right. I'll call back later. Goodbye.", "then_hangup": True})
    out += _say(r"all correct", [ok, "Yes, that's all correct."])
    out += _say(r"should I change", [change or "Nothing, it's all correct. Please book it.",
                                     f"I want {slot}. I was born {date}, {y}, and my email is {_email_words(want['email'])}."])
    for hear, texts in ((EMAIL_Q, email), (DOB_Q, dob), (NAME_Q, name), (TIME_Q, time), (DAY_Q, day)):
        texts = [texts] if isinstance(texts, (str, dict)) else list(texts)
        while len(texts) < 3:
            texts.append(texts[-1] if isinstance(texts[-1], str) else f"{date}, {y}.")
        out += _say(hear, texts)
    out.append({"hear": r"all correct|should I change|" + "|".join((EMAIL_Q, DOB_Q, NAME_Q, TIME_Q, DAY_Q)),
                "say": BYE, "then_hangup": True})
    out += _say(r"still there", ["Yes, I'm here. Go ahead.", "Yes, still here."])
    out.append({"hear": r"still there", "say": BYE, "then_hangup": True})
    return out


CALLS = {}


def add(cid, about, want, days, backend=None, caller=None, **kw):
    if want:
        want = dict(zip(("day", "time", "name", "dob", "email"), want))
    call = {"about": about, "want": want, "days": days, "rules": kw.pop("raw", None) or rules(kw.pop("as_if", None) or want, **kw)}
    if backend:
        call["backend"] = backend
    if caller:
        call["caller"] = caller
    CALLS[cid] = call


# ---- how they say things ----
add("next_day_then", "Asks for Monday, and when it is full says 'the very next day'.",
    ("Tuesday", "14:00", "Harold Fenwick", "1951-02-17", "harold.fenwick@example.com"), ["Monday", "Tuesday"],
    first=_say(r"no openings on Monday", "Oh, okay. The very next day, then."),
    day=["Monday, if you can.", "Tuesday."], time="The afternoon one, please.", name="Harold Fenwick.",
    dob="February 17th, 1951.", email="harold dot fenwick at example dot com.")

add("not_wednesday", "Names the day they can't do before the day they want.",
    ("Thursday", "15:30", "Bianca Torres", "1993-09-08", "bianca.torres@example.com"), ["Thursday"],
    day=["Well, not Wednesday, I work Wednesdays. Thursday's good.", "Thursday."], time="3:30, please.",
    name="Bianca Torres.", dob="September 8th, 1993.", email="bianca dot torres at example dot com.")

add("all_up_front", "Gives name, day and time in the first sentence.",
    ("Friday", "13:00", "Marcus Bell", "1982-06-21", "marcus.bell@example.com"), ["Friday"],
    day=["Hi, this is Marcus Bell. I'd like to come in Friday at one, if that's open.", "Friday."],
    time="One o'clock, like I said.", name="Marcus Bell, like I said.", dob="June 21st, 1982.",
    email="marcus dot bell at example dot com.", ok="Yep, you got it.")

add("last_name_only", "Gives only a last name until asked again.",
    ("Wednesday", "10:15", "Ines Delgado", "1976-12-02", "ines.delgado@example.com"), ["Wednesday"],
    day="Wednesday, please.", time="Ten fifteen is fine.", name=["Delgado.", "Oh, sorry. Ines. Ines Delgado."],
    dob="December 2nd, 1976.", email="ines dot delgado at example dot com.")

add("year_missing", "Gives a birthday without the year, then only the year when asked.",
    ("Tuesday", "09:30", "Owen Pritchard", "1987-10-12", "owen.pritchard@example.com"), ["Tuesday"],
    day="Tuesday.", time="9:30.", name="Owen Pritchard.", dob=["October 12th.", "Oh, 1987.", "October 12th, 1987."],
    email="owen dot pritchard at example dot com.")

add("letters_and_digits", "Has an email made of single letters and a number.",
    ("Friday", "16:15", "Tasha Ward", "1988-01-30", "tward88@example.com"), ["Friday"],
    day="Do you have anything Friday?", time="Four fifteen.", name="Tasha Ward.", dob="January 30th, 1988.",
    email=["It's t w a r d eighty eight at example dot com, all one word.", "t w a r d 8 8 at example dot com."])

add("nope_means_yes", "Agrees with the read-back using the word 'nope', and the first booking try fails.",
    ("Thursday", "11:00", "Curtis Boyd", "1969-04-25", "curtis.boyd@example.com"), ["Thursday"],
    backend={"find_s": 0.4, "book_s": 0.8, "fail_first": "book"},
    day="Thursday works.", time="Eleven.", name="Curtis Boyd.", dob="April 25th, 1969.",
    email="curtis dot boyd at example dot com.", ok="Nope, nothing to change. That's perfect.", listens=False)

# ---- changing or correcting ----
add("old_email", "Gives an old email, then replaces it in the same breath.",
    ("Tuesday", "14:00", "Priya Shah", "1995-05-19", "priya.shah@example.org"), ["Tuesday"],
    day="Tuesday, please.", time="Two o'clock.", name="Priya Shah.", dob="May 19th, 1995.",
    email=["priya at example dot com. No, wait, that's my old one. It's priya dot shah at example dot org.",
           "priya dot shah at example dot org."])

add("other_time", "Picks the morning, then asks for the other time at the read-back.",
    ("Tuesday", "14:00", "Leonard Katz", "1947-08-03", "leonard.katz@example.com"), ["Tuesday"],
    first=_say(r"You want Tuesday\W+at nine thirty" + ALL, "Hmm, that's a bit early for me. Can I take the other time that day instead?"),
    day="Tuesday.", time=["Nine thirty, I guess.", "Two, please."], name="Leonard Katz.", dob="August 3rd, 1947.",
    email="leonard dot katz at example dot com.", change="The time. I'd like two o'clock instead.",
    ok="Yes, that's better. Thank you.")

add("ride_fell_through", "Books Wednesday, then needs Friday when the details are read back.",
    ("Friday", "13:00", "Gloria Mensah", "1958-11-14", "gloria.mensah@example.com"), ["Wednesday", "Friday"],
    first=_say(r"You want Wednesday" + ALL, "Oh, actually, my ride can't do Wednesday. Could I come Friday instead?")
    + _say(r"Friday[\s\S]*which one works", ["One o'clock, please.", "One."]),
    day=["Wednesday, please.", "Friday."], time="Ten fifteen is good.", name="Gloria Mensah.",
    dob="November 14th, 1958.", email="gloria dot mensah at example dot com.", change="The day. I need Friday at one.")

add("swapped_year", "Two digits of the birth year come out swapped, and they fix only the year.",
    ("Thursday", "15:30", "Dale Hutchins", "1979-03-22", "dale.hutchins@example.com"), ["Thursday"],
    day="Thursday.", time="Three thirty.", name="Dale Hutchins.", dob=["March 22nd, 1997.", "March 22nd, 1979."],
    email="dale dot hutchins at example dot com.",
    fix={"dob": "Everything's right except the year. It should be 1979, not 1997."},
    change="My birth year. It's 1979.")

add("stephen_with_ph", "Their first name is heard with a v and they fix the spelling in the email.",
    ("Wednesday", "10:15", "Stephen Cole", "1990-07-07", "stephen.cole@example.com"), ["Wednesday"],
    day="How about Wednesday?", time="10:15 works.", name=["Stephen Cole, Stephen with a p h.", "Stephen Cole."],
    dob="July 7th, 1990.",
    email=["steven dot cole at example dot com.", "s t e p h e n dot cole at example dot com."],
    fix={"email": "The email's not right. It's Stephen with a p h, not a v."},
    change="The email. It's s t e p h e n dot cole at example dot com.")

add("neither_time", "Turns down both Tuesday times and asks about another day.",
    ("Wednesday", "10:15", "Amara Osei", "2001-02-11", "amara.osei@example.com"), ["Tuesday", "Wednesday"],
    first=_say(r"on Tuesday[\s\S]*which one works", ["Hmm, neither of those works for me. What do you have Wednesday?", "Can we do Wednesday instead?"])
    + _say(r"nine thirty or two[\s\S]*which one works", "Neither, sorry. Wednesday, please."),
    day=["Tuesday?", "Wednesday."], time="Ten fifteen, yes, that works.", name="Amara Osei.",
    dob="February 11th, 2001.", email="amara dot osei at example dot com.")

add("two_fixes", "Corrects the time and the birthday in one sentence.",
    ("Thursday", "15:30", "Rosalind Price", "1984-04-13", "rosalind.price@example.com"), ["Thursday"],
    first=_say(r"You want Thursday\W+at eleven[\s\S]*born April 30" + ALL,
               "Two things. Make it three thirty, not eleven, and my birthday's the 13th, not the 30th."),
    day="Thursday, please.", time=["Eleven.", "Three thirty."], name="Rosalind Price.",
    dob=["April 30th, 1984.", "April 13th, 1984."], email="rosalind dot price at example dot com.",
    change="The time should be three thirty, and I was born April 13th.")

add("yes_oh_wait", "Says yes, then notices the email ending is wrong.",
    ("Friday", "16:15", "Victor Lindgren", "1973-10-28", "victor.lindgren@example.org"), ["Friday"],
    day="Friday.", time="The later one.", name="Victor Lindgren.", dob="October 28th, 1973.",
    email=["victor dot lindgren at example dot com.", "victor dot lindgren at example dot org."],
    fix={"email": "Yes. Oh, wait, no. The email ends in dot org, not dot com."},
    change="The email. It ends in dot org.")

# ---- asking, and not wanting to finish ----
add("what_to_bring", "Answers the email question with a question of their own.",
    ("Tuesday", "09:30", "Noreen Gallagher", "1964-01-05", "noreen.gallagher@example.com"), ["Tuesday"],
    first=_say(EMAIL_Q, "Before I give you that, do I need to bring anything with me?")
    + _say(r"still there", "Yes. My email is noreen dot gallagher at example dot com."),
    day="Tuesday would be good.", time="Nine thirty.", name="Noreen Gallagher.", dob="January 5th, 1964.",
    email="Okay. It's noreen dot gallagher at example dot com.")

add("get_a_pen", "Stops the goodbye to hear the code again.",
    ("Wednesday", "10:15", "Walter Simms", "1958-07-23", "walter.simms@example.com"), ["Wednesday"],
    first=_say(r"your code is", "Hang on, let me get a pen. What was that code again?", during=True)
    + [{"hear": r"code is|goodbye", "say": "Got it. Thank you so much. Bye now.", "once": True, "then_hangup": True}],
    day="Wednesday, dear.", time="Ten fifteen will do nicely.", name="Walter Simms.",
    dob=["The 23rd of July, 1958.", "July 23rd, 1958."], email="walter dot simms at example dot com.")

# ---- nothing should be booked ----
add("ask_my_wife", "Gives every detail, then decides not to book.", None, ["Thursday"],
    as_if=dict(day="Thursday", time="11:00", name="Greg Novak", dob="1980-09-16", email="greg.novak@example.com"),
    first=_say(r"all correct", "It is, but actually, don't book it yet. I need to check with my wife first.")
    + [{"hear": r"should I change|all correct", "say": "Nothing. Please just don't book it. I'll call back. Bye.", "then_hangup": True}],
    day="Thursday.", time="Eleven.", name="Greg Novak.", dob="September 16th, 1980.",
    email="greg dot novak at example dot com.")

add("wanted_pharmacy", "Meant to call the pharmacy and doesn't want a visit.", None, [],
    raw=_say(DAY_Q, "Oh, is this the pharmacy? I'm just calling to see if my refill is ready.")
    + [{"hear": r"weekday|still there|goodbye|visit|appointment|book", "say": "No, I don't need a visit. I must have the wrong number. Sorry, bye.", "then_hangup": True}])

add("only_mondays", "Can only come on Mondays, so gives up when Monday is full.", None, ["Monday"],
    raw=[{"hear": r"no openings on Monday", "say": "Oh. Monday's the only day I'm off. Never mind, then. Thanks anyway, bye.", "then_hangup": True}]
    + _say(DAY_Q, ["Monday, please. It has to be a Monday.", "Monday."])
    + [{"hear": r"weekday|which one works|still there", "say": "I can only do Mondays, so never mind. Bye.", "then_hangup": True}])

# ---- timing ----
add("jumps_in", "Interrupts as soon as they hear a time they like, and agrees without really listening.",
    ("Thursday", "11:00", "Kelsey Brandt", "1998-12-19", "kelsey.brandt@example.com"), ["Thursday"],
    first=_say(r"I have eleven", "Eleven's perfect.", during=True),
    day="Thursday!", time="Eleven.", name="Kelsey Brandt.", dob="December 19th, 1998.",
    email="kelsey dot brandt at example dot com.", ok="Yep, yep, all good.", listens=False)

add("slow_birthday", "Pauses in the middle of the birth date.",
    ("Friday", "13:00", "Eugene Whitlock", "1949-08-09", "eugene.whitlock@example.com"), ["Friday"],
    day="Friday, please.", time="One o'clock.", name="Eugene Whitlock.",
    dob=[{"parts": [("It's, um, August 9th,", 1.2), ("1949.", 0)]}, "August 9th, 1949."],
    email="eugene dot whitlock at example dot com.", caller={"stt_delay": 0.4})

add("coughing_fit", "Coughs instead of answering the birth date question, then answers.",
    ("Tuesday", "14:00", "Lucia Marchetti", "1991-06-04", "lucia.marchetti@example.com"), ["Tuesday"],
    first=_say(DOB_Q, {"noise": 0.8})
    + _say(r"still there", "Yes, sorry, I had a cough. June 4th, 1991.", wait=1.0),
    day="Tuesday.", time="Two.", name="Lucia Marchetti.", dob="Sorry about that. June 4th, 1991.",
    email="lucia dot marchetti at example dot com.")

add("slow_system", "Speaks up while a slow system is still booking.",
    ("Friday", "16:15", "Andre Fontaine", "1986-03-31", "andre.fontaine@example.com"), ["Friday"],
    backend={"find_s": 3.0, "book_s": 9.0},
    first=_say(r"still working on that", ["Okay, no problem. I'll hold.", "Sure, take your time."]),
    day="Friday afternoon, if possible.", time="4:15.", name="Andre Fontaine.", dob="March 31st, 1986.",
    email="andre dot fontaine at example dot com.")
