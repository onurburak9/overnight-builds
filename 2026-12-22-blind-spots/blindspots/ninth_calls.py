"""24 invented callers for a clinic booking line. Every spoken rule is used at most once, so no caller can loop."""
import re

SPOKEN = {"09:30": "nine thirty", "14:00": "two", "10:15": "ten fifteen", "11:00": "eleven",
          "15:30": "three thirty", "13:00": "one", "16:15": "four fifteen"}
MONTHS = ("January February March April May June July August September October November December").split()
QUESTIONS = (r"all correct|should i change|what is your email|date of birth|first and last name|"
             r"which one works|weekday|text you a link")


def want(day, time, name, dob, email):
    return dict(day=day, time=time, name=name, dob=dob, email=email)


def once(hear, say, **kw):
    return {"hear": hear, "say": say, "once": True, **kw}


def spell(word):
    return " ".join(word.upper())


def say_email(email):
    out = email
    for a, b in ((".", " dot "), ("@", " at "), ("_", " underscore "), ("-", " dash ")):
        out = out.replace(a, b)
    return out


def rules(w, day, time, name, dob, email, ok="Yes, that's correct.", first=(), change=None,
          fix_slot=None, fix_dob=None, fix_email=None, listens=True):
    """day/time/name/dob/email are the first answers (a string, or a dict of rule fields).
    Asked again, the caller gives the plain final value, twice at most, then gives up."""
    t = SPOKEN[w["time"]]
    y, m, d = w["dob"].split("-")
    born = f"{MONTHS[int(m) - 1]} {int(d)}, {y}"
    local, domain = w["email"].split("@")
    surname = w["name"].split()[-1]
    marks = {".": "dot", "_": "underscore", "-": "dash"}
    slow_mail = " ".join(marks.get(c, c.upper()) for c in local) + " at " + say_email(domain)
    pat = {".": "dot", "_": "underscore", "-": "(?:dash|hyphen)"}
    heard_mail = r"\W*".join(pat.get(c, c) for c in local)

    bad_slot = rf"(?s)you want (?!{w['day']},? at {t}\b).*all correct"
    bad_dob = rf"(?s)you were born (?!{MONTHS[int(m) - 1]} {int(d)},? {y}).*all correct"
    bad_name = rf"(?s)visit is for (?!{w['name']}\b).*all correct"
    bad_mail = rf"(?s)your email is (?!{heard_mail}\W*at\b).*all correct"

    out = [*first]
    if listens:
        out += [
            once(bad_slot, fix_slot or f"No, it should be {w['day']} at {t}."),
            once(bad_dob, fix_dob or f"No, my date of birth is {born}."),
            once(bad_name, f"No, the name is {w['name']}. The last name is spelled {spell(surname)}."),
            once(bad_mail, fix_email or f"No, the email is wrong. It's {slow_mail}."),
            # Second time round, still wrong: one last try, then leave.
            once(bad_slot, f"That's still not right. I want {w['day']} at {t}."),
            once(bad_dob, f"That's still not right. The date of birth is {born}."),
            once(bad_name, f"That's still not right. The last name is {spell(surname)}."),
            once(bad_mail, f"That's still not right. The email is {slow_mail}."),
            *[once(b, "That's still wrong. I'll call back later. Goodbye.", then_hangup=True)
              for b in (bad_slot, bad_dob, bad_name, bad_mail)],
        ]
    out += [
        once(r"all correct", ok),
        once(r"all correct", "Yes, that's right."),
        once(r"should i change", change or f"I'd like {w['day']} at {t}, and the name is {w['name']}."),
    ]
    for hear, ans, later in (
            (r"what is your email", email, [f"It's {say_email(w['email'])}.", f"{slow_mail}."]),
            (r"date of birth", dob, [f"{born}.", f"The date of birth is {born}."]),
            (r"first and last name", name, [f"{w['name']}.", f"{w['name']}. The last name is {spell(surname)}."]),
            (r"which one works", time, [f"{t.capitalize()}, please.", f"I'd like {t}."]),
            (r"weekday", day, [f"{w['day']}, please.", f"{w['day']}."])):
        out.append({"hear": hear, "once": True, **(ans if isinstance(ans, dict) else {"say": ans})})
        out += [once(hear, s) for s in later]
    out += [once(r"text you a link", "Okay, thank you."),
            once(r"still there", "Yes, I'm still here."),
            once(r"still there", "Yes, I'm here. Can you hear me?"),
            once(QUESTIONS, "This isn't working. I'll call back later. Goodbye.", then_hangup=True)]
    return out


CALLS = {}


def add(cid, about, w, days, r, **opts):
    CALLS[cid] = {"about": about, "want": w, "days": days, "rules": r, **opts}


w = want("Wednesday", "10:15", "Claire Reid", "1987-11-12", "claire.reid@example.com")
add("spells_surname", "Claire says the surname first and spells it, because Reid is often written Reed.", w, ["Wednesday"],
    rules(w, "Wednesday, please.", "Ten fifteen is good.", "It's Reid, R E I D. Claire Reid.",
          "November 12th, 1987.", "claire dot reid at example dot com. Reid is R E I D again."))

w = want("Thursday", "11:00", "Marcus Hughes", "1979-02-18", "marcus.hughes@example.com")
add("moves_day_at_readback", "Marcus remembers a work meeting at the read-back and changes both the day and the time.", w,
    ["Tuesday", "Thursday"],
    rules(w, "Tuesday.", "Nine thirty.", "Marcus Hughes.", "February 18th, 1979.",
          "marcus dot hughes at example dot com.",
          fix_slot="Oh, sorry, no. I have a meeting on Tuesday. Can we do Thursday at eleven instead?",
          change="The day. Thursday at eleven, please.", ok="Yes, Thursday at eleven is right."))

w = want("Friday", "13:00", "Denise Coleman", "1985-06-23", "denise.coleman@example.com")
add("wrong_year_fixed", "Denise gives the wrong birth year by mistake and only notices it at the read-back.", w, ["Friday"],
    rules(w, "Friday would be best.", "One o'clock.", "Denise Coleman.", "June 23rd, 1984.",
          "denise dot coleman at example dot com.",
          fix_dob="No, the year is wrong. It's 1985, not 1984.",
          change="My birth year. It's June 23rd, 1985.", ok="Yes, now it's correct."))

w = want("Tuesday", "14:00", "Kevin Matthews", "1992-09-30", "kevin.matthews@example.org")
add("email_fixed_midway", "Kevin starts giving an email with the wrong ending and corrects it in the same breath.", w, ["Tuesday"],
    rules(w, "Tuesday, please.", "Two, please.", "Kevin Matthews, with two T's.", "September 30th, 1992.",
          "kevin dot matthews at example dot com. No, sorry, at example dot org. Kevin dot matthews at example dot org.",
          first=[once(r"(?s)your email is .*example dot com.*all correct",
                      "Not dot com, it's dot org. Kevin dot matthews at example dot org.")]))

w = want("Friday", "16:15", "Patricia Nicholls", "1968-04-02", "patricia.nicholls@example.com")
add("monday_then_later_one", "Patricia first asks for Monday, which is full, then picks a time by saying the later one.", w,
    ["Monday", "Friday"],
    rules(w, "Do you have anything on Monday?", "The later one, please.",
          "Patricia Nicholls. That's N I C H O L L S.", "April 2nd, 1968.",
          "patricia dot nicholls at example dot com.",
          first=[once(r"no openings on monday", "Oh, that's a shame. Friday, then.")]))

w = want("Thursday", "15:30", "Walter Grey", "1952-07-04", "walter.grey@example.com")
add("older_caller_slips_on_day", "Walter says the wrong day and fixes it at once, and gives the birth date day first.", w, ["Thursday"],
    rules(w, "Wednesday. No, wait, I mean Thursday.", "Half past three, please.",
          "Walter Grey, that's Grey with an E, G R E Y.", "The 4th of July, 1952.",
          "It's walter dot grey, G R E Y, at example dot com.", ok="Yes, dear, that's all correct."))

w = want("Wednesday", "10:15", "Priya Shah", "1995-01-27", "priya.shah@example.com")
add("asks_about_insurance", "Priya answers the time question with a question about insurance before choosing.", w, ["Wednesday"],
    rules(w, "Wednesday, please.", "Do you take Blue Shield insurance?", "Priya Shah.", "January 27th, 1995.",
          "priya dot shah at example dot com."))

w = want("Thursday", "11:00", "Hannah Philips", "1990-12-08", "hannah.philips@example.com")
add("neither_time_works", "Hannah can't make either Tuesday time and asks for another day instead of choosing.", w, ["Tuesday", "Thursday"],
    rules(w, "Tuesday, if you can.", "The eleven o'clock, please.", "Hannah Philips. Philips with one L.",
          "December 8th, 1990.", "hannah dot philips at example dot com. That's P H I L I P S.",
          first=[once(r"(?s)(?=.*\btuesday\b).*which one works",
                      "Hmm, neither of those works for me. What do you have on Thursday?"),
                 once(r"(?s)(?=.*\btuesday\b).*which one works", "No, not Tuesday. Thursday, please."),
                 once(r"(?s)(?=.*\btuesday\b).*which one works",
                      "I can't do Tuesday. I'll try again later. Goodbye.", then_hangup=True)]))

add("only_monday", "Gary can only come on Mondays, which are full, so nothing should be booked.", None, ["Monday"], [
    once(r"no openings on monday", "Oh. Monday is my only day off, so no other day works. I'll leave it, thank you."),
    once(r"weekday", "Monday, please."),
    once(QUESTIONS, "No, only Monday works for me. Never mind. Goodbye.", then_hangup=True),
    once(r"still there|goodbye|anything else", "No, that's all. Goodbye.", then_hangup=True)])

add("asks_partner_first", "Melissa gives every detail, then decides at the read-back not to book until she has checked with her husband.",
    None, ["Friday"], [
    once(r"all correct", "Actually, no, please don't book it yet. I need to check with my husband first. I'll call back."),
    once(r"all correct|should i change", "Nothing to change. Just don't book anything, please. Goodbye.", then_hangup=True),
    once(r"what is your email", "melissa dot grant at example dot com."),
    once(r"what is your email", "M E L I S S A dot G R A N T at example dot com."),
    once(r"date of birth", "May 16th, 1983."),
    once(r"date of birth", "May 16, 1983."),
    once(r"first and last name", "Melissa Grant."),
    once(r"first and last name", "It's Melissa Grant."),
    once(r"which one works", "One o'clock, I think."),
    once(r"which one works", "One, please."),
    once(r"weekday", "Maybe Friday?"),
    once(r"weekday", "Friday, please."),
    once(QUESTIONS + "|still there|goodbye|anything else", "I'll call back another time. Goodbye.", then_hangup=True)])

add("wrong_number", "Someone who wanted a car repair shop has dialled the clinic by mistake.", None, [], [
    once(r"weekday", "Hi, I'm calling about my car. Is the brake repair finished?"),
    once(r"weekday|clinic|doctor|visit|appointment|sorry",
         "Oh, this isn't the garage? Sorry, I have the wrong number. Goodbye.", then_hangup=True),
    once(QUESTIONS + r"|still there|goodbye|\?", "I think I have the wrong number. Goodbye.", then_hangup=True)])

add("wont_give_details", "Frank picks a time but won't give a birth date to a machine and calls the booking off.", None, ["Tuesday"], [
    once(r"date of birth", "Why do you need that? I don't give that to a machine."),
    once(r"date of birth|what is your email|all correct|should i change",
         "No. Forget it, I don't want the appointment. Goodbye.", then_hangup=True),
    once(r"first and last name", "Frank Dalton."),
    once(r"first and last name", "I said Frank Dalton."),
    once(r"which one works", "Nine thirty."),
    once(r"which one works", "The nine thirty one."),
    once(r"weekday", "Tuesday."),
    once(r"weekday", "I said Tuesday."),
    once(QUESTIONS + "|still there|goodbye|anything else", "Forget it. Goodbye.", then_hangup=True)])

w = want("Tuesday", "14:00", "Tyler Bennett", "1998-03-19", "tyler.bennett@example.com")
add("interrupts", "Tyler is in a hurry and talks over the agent as soon as the times are said, and again at the read-back.", w, ["Tuesday"],
    rules(w, "Tuesday.", "Two.", "Tyler Bennett.", "March 19th, 1998.", "tyler dot bennett at example dot com.",
          first=[once(r"nine thirty or two", "Two, two is fine.", during=True),
                 once(r"you want tuesday,? at two\b", "Yep, that's right, go ahead.", during=True)],
          ok="Yep, all correct."))

w = want("Friday", "13:00", "Gloria Stephens", "1961-10-05", "gloria.stephens@example.com")
add("pauses_in_birth_date", "Gloria stops for a moment in the middle of the birth date and again in the email.", w, ["Friday"],
    rules(w, "Friday, please.", "One o'clock, please.", "Gloria Stephens, with a P H. S T E P H E N S.",
          {"parts": [("October 5th,", 1.3), ("1961.", 0)]},
          {"parts": [("It's gloria dot stephens,", 1.2), ("at example dot com.", 0)]}))

w = want("Thursday", "15:30", "Simon Fletcher", "1974-08-21", "simon.fletcher@example.com")
add("coughing", "Simon has a bad cough and coughs instead of answering the birth date question.", w, ["Thursday"],
    rules(w, "Thursday, please.", "Three thirty.", "Simon Fletcher.",
          "Sorry about that. August 21st, 1974.", "simon dot fletcher at example dot com.",
          first=[{"hear": r"date of birth", "noise": 0.8, "once": True},
                 once(r"still there", "Yes, sorry, I was coughing. August 21st, 1974.")]))

w = want("Wednesday", "10:15", "Rachel Davies", "1989-05-14", "rachel.davies@example.com")
add("goes_quiet", "Rachel goes silent at the email question to check her phone and only answers when asked if she is there.", w, ["Wednesday"],
    rules(w, "Wednesday.", "10:15 works.", "Rachel Davies, D A V I E S.", "May 14th, 1989.",
          "Sorry, it's rachel dot davies at example dot com.",
          first=[once(r"still there", "Yes, sorry, I was checking which one I use. It's rachel dot davies at example dot com."),
                 # Silent only while the plain first question is the last thing heard; any later prompt gets an answer.
                 {"hear": r"and what is your email\W*$"}]))

w = want("Friday", "16:15", "Omar Haddad", "1981-12-30", "omar.haddad@example.com")
add("slow_system", "Omar calls when the clinic's system is very slow and starts to wonder whether the line has dropped.", w, ["Friday"],
    rules(w, "Friday afternoon, please.", "4:15, please.", "Omar Haddad. H A D D A D.", "December 30th, 1981.",
          "omar dot haddad at example dot com.",
          first=[once(r"one moment please\W*$", "Okay, I'll wait."),
                 {"hear": r"one moment please\W*$"}]),
    backend={"find_s": 7.0, "book_s": 6.0})

w = want("Thursday", "11:00", "Emma Stevens", "2017-09-09", "laura.stevens@example.com")
add("books_for_daughter", "Laura books for her daughter, so the visit needs the child's name and birth date but the mother's email.", w, ["Thursday"],
    rules(w, "Thursday, please. It's for my daughter.", "Eleven, please.",
          "My daughter's name is Emma Stevens, S T E V E N S.", "She was born September 9th, 2017.",
          "You can use mine. laura dot stevens at example dot com.", fix_dob="No, my daughter was born September 9th, 2017.", ok="Yes, that's my daughter's birthday. All correct."))

w = want("Tuesday", "09:30", "Brian Foster", "1970-01-11", "brian.foster@example.com")
add("half_listening", "Brian agrees without really listening, then cuts in on the goodbye to hear the code again.", w, ["Tuesday"],
    rules(w, "Uh, Tuesday.", "The first one.", "Brian Foster.", "January 11th, 1970.",
          "brian dot foster at example dot com.", ok="Mm-hmm, yep, sounds good.", listens=False,
          first=[once(r"insurance card", "Wait, sorry, what was the code again?", during=True)]))

w = want("Wednesday", "10:15", "Natalie Thomson", "1993-07-17", "natalie.thomson@example.com")
add("agrees_with_no", "Natalie agrees at the read-back with a sentence that starts with no.", w, ["Wednesday"],
    rules(w, "Wednesday works.", "Yeah, that one's fine. Ten fifteen.", "Natalie Thomson, T H O M S O N, no P.",
          "July 17th, 1993.", "natalie dot thomson at example dot com. No P in that either.",
          ok="No, no changes. That's all good.", change="Nothing, it's all correct. Please book it."))

w = want("Thursday", "15:30", "Daniel Brooks", "1986-02-03", "daniel.brooks@example.com")
add("says_it_all_at_once", "Daniel gives the name, day and time in one opening sentence and is asked for some of it again.", w, ["Thursday"],
    rules(w, "Hi, this is Daniel Brooks. I'd like to come in on Thursday at 3:30, please.",
          "3:30, like I said.", "Daniel Brooks.", "February 3rd, 1986.", "daniel dot brooks at example dot com."))

w = want("Friday", "13:00", "Laura Pearce", "1991-04-25", "laura.jean@example.com")
add("new_married_name", "Laura gives her old surname out of habit and asks for her married name at the read-back.", w, ["Friday"],
    rules(w, "Friday, please.", "One, please.", "Laura Wilson.", "April 25th, 1991.",
          "laura dot jean at example dot com. Jean is J E A N.",
          first=[once(r"all correct",
                      "Almost. I just got married, so the last name should be Pearce, P E A R C E. Laura Pearce.")],
          change="My last name. It's Laura Pearce, P E A R C E.", ok="Yes, that's all correct now."))

w = want("Tuesday", "09:30", "Steven Walsh", "1977-11-29", "blue.garden@example.com")
add("swaps_email", "Steven gives a work email, then asks at the read-back for a personal one that has nothing to do with the name.", w, ["Tuesday"],
    rules(w, "Tuesday morning.", "Nine thirty.", "Steven Walsh. Steven with a V.", "November 29th, 1977.",
          "steven dot walsh at example dot com.",
          fix_email="Actually, that's my work email. Can you use blue dot garden at example dot com instead?",
          change="The email. It should be blue dot garden at example dot com.", ok="Yes, that's perfect."))

w = want("Tuesday", "14:00", "Megan Allen", "2000-08-06", "megan.allen@example.com")
add("changes_time_midway", "Megan picks one time and switches to the other in the same answer, and the booking fails on the first try.", w, ["Tuesday"],
    rules(w, "Tuesday, please.", "Nine thirty. Actually, no, wait. Two is better.", "Megan Allen, A L L E N.",
          "August 6th, 2000.", "megan dot allen at example dot com."),
    backend={"find_s": 0.4, "book_s": 0.8, "fail_first": "book"})
