"""20 callers a competent receptionist would handle, each aimed at one suspected fault in agent3.py."""
GIVE_UP = "I'll try again another time. Goodbye."


def ask(hear, *answers, **opts):
    """One rule per answer, each used once, then the caller gives up. An answer is text or parts."""
    rules = [{"hear": hear, "once": True, **opts, **({"say": a} if isinstance(a, str) else {"parts": a})}
             for a in answers]
    return rules + [{"hear": hear, "say": GIVE_UP, "then_hangup": True}]


def call(about, suspect, want, days, day, time, name, dob, email, ok=("Yes, that's correct.",) * 3,
         change=("Nothing, that's all correct.",) * 2, first=(), **options):
    """day..ok: a string (said up to three times) or a tuple of successive answers."""
    def many(a):
        return (a,) * 3 if isinstance(a, str) else a
    rules = [*first,
             *ask(r"what should I change", *many(change)),
             *ask(r"all correct", *many(ok)),
             *ask(r"what is your email|what is the email", *many(email)),
             *ask(r"date of birth", *many(dob)),
             *ask(r"first and last name", *many(name)),
             *ask(r"which one works", *many(time)),
             *ask(r"weekday", *many(day))]
    return {"about": about, "suspect": suspect, "want": want, "days": days, "rules": rules, **options}


def rec(day, time, name, dob, email):
    return dict(day=day, time=time, name=name, dob=dob, email=email)


CALLS = {
    # ---- day
    "day_then_reason": call(
        "Names the day they want, then says why another day is out.",
        "hear_day takes the last weekday said, and \"I'm away on Friday\" isn't seen as turning Friday down, so it looks up Friday.",
        rec("Thursday", "11:00", "Nadia Frost", "1984-02-11", "nadia.frost@example.com"), ["Thursday"],
        day=("Thursday, please. I'm away on Friday.", "Thursday."),
        time=("Eleven, please.", "No, I said Thursday. Eleven on Thursday, please.", "Eleven."),
        name="Nadia Frost.", dob="February 11th, 1984.", email="nadia dot frost at example dot com."),
    "talk_to_my_doctor": call(
        "Opens with why they're calling: they need to talk to their doctor about a knee.",
        "The goodbye pattern matches \"talk to my\", so it says nothing was booked and hangs up on the first sentence.",
        rec("Tuesday", "14:00", "Owen Pratt", "1972-10-03", "owen.pratt@example.com"), ["Tuesday"],
        day=("Hi, I need to talk to my doctor about my knee. Tuesday, if you can.", "Tuesday, please."),
        time="Two, please.", name="Owen Pratt.", dob="October 3rd, 1972.",
        email="owen dot pratt at example dot com."),
    # ---- time
    "time_then_reason": call(
        "Picks two and explains what they do at nine thirty; doesn't listen closely to the read-back.",
        "\"Actually\" makes hear_time take the last time in the sentence, which is the one given as a reason, so it picks nine thirty.",
        rec("Tuesday", "14:00", "Bianca Holt", "1988-06-19", "bianca.holt@example.com"), ["Tuesday"],
        day="Tuesday, please.",
        time=("Actually, let's do two. Nine thirty is when I drop the kids off.", "Two, please."),
        name="Bianca Holt.", dob="June 19th, 1988.", email="bianca dot holt at example dot com."),
    "asks_before_choosing": call(
        "Asks whether nine thirty is the earliest before choosing two.",
        "A question that mentions a time is taken as the choice, and \"I'll take two\" said with the name is then ignored.",
        rec("Tuesday", "14:00", "Rosa Lind", "1959-12-01", "rosa.lind@example.com"), ["Tuesday"],
        day="Tuesday.",
        time=("Is nine thirty the earliest you have?", "Then I'll take two, please.", "Two."),
        name=("I'll take two o'clock, please. And it's Rosa Lind.", "Rosa Lind."),
        dob="December 1st, 1959.", email="rosa dot lind at example dot com."),
    # ---- name
    "new_day_at_name": call(
        "Changes their mind about the day just when asked for their name.",
        "\"Actually Thursday\" is stored as the caller's name, and the read-back never says the name, so nobody can catch it.",
        rec("Thursday", "15:30", "Caleb Stone", "1993-04-22", "caleb.stone@example.com"), ["Tuesday", "Thursday"],
        day=("Tuesday, please.", "Thursday, please.", "Thursday."),
        time=("Two, please.", "Three thirty, please.", "Three thirty."),
        name=("Actually Thursday works better for me.", "Caleb Stone.", "Caleb Stone."),
        dob="April 22nd, 1993.", email="caleb dot stone at example dot com.",
        first=[{"hear": r"want tuesday.*all correct", "once": True, "say": "No, Thursday at three thirty, please."}]),
    "calling_for_mother": call(
        "Gives their own name first, then the name of the parent the visit is for.",
        "hear_name keeps the first full name said, so the visit goes under the caller instead of the patient.",
        rec("Wednesday", "10:15", "Ruth Keller", "1946-09-14", "karen.keller@example.com"), ["Wednesday"],
        day="Wednesday, please.", time="Ten fifteen is fine.",
        name=("This is Karen Keller, I'm calling for my mother, Ruth Keller.", "The patient is Ruth Keller."),
        dob="Hers is September 14th, 1946.", email="karen dot keller at example dot com."),
    "spelled_surname": call(
        "Spells a surname that is written differently from how it sounds.",
        "Spelled-out letters are thrown away, so it keeps the recogniser's guess \"Reed\" and never reads the name back.",
        rec("Friday", "13:00", "Jon Reid", "1980-01-27", "jon.reid@example.com"), ["Friday"],
        day="Friday, please.", time="One o'clock, please.",
        name="Jon Reed. That's J-O-N, R-E-I-D.", dob="January 27th, 1980.",
        email="jon dot reid at example dot com."),
    "name_fixed_at_birth_date": call(
        "Remembers their married name while giving their date of birth.",
        "Only a new day or time is picked up alongside another answer, so the corrected name is silently dropped.",
        rec("Thursday", "11:00", "Ellen Park", "1991-08-09", "ellen.park@example.com"), ["Thursday"],
        day="Thursday, please.", time="Eleven, please.", name="Ellen Moss.",
        dob=("August 9th, 1991. Oh, and sorry, my name should be Ellen Park, I just got married.", "August 9th, 1991."),
        email="ellen dot park at example dot com."),
    # ---- birth date
    "year_slip": call(
        "Says the wrong year and corrects only the year; agrees at the read-back without really listening.",
        "hear_birth reads only the full date, so \"Sorry, 1965\" is ignored and 1955 is stored.",
        rec("Friday", "16:15", "Gus Marino", "1965-07-04", "gus.marino@example.com"), ["Friday"],
        day="Friday.", time="Four fifteen, please.", name="Gus Marino.",
        dob=("July 4th, 1955. Sorry, 1965.", "July 4th, 1965."),
        email="gus dot marino at example dot com."),
    "birth_day_misheard": call(
        "Was misheard on the day of their birth date and corrects just that at the read-back.",
        "A partial date is only taken when the words birth, born or year are said, so \"March 15th, not March 5th\" gets \"What should I change\" again and again.",
        rec("Tuesday", "09:30", "Tessa Quinn", "1990-03-15", "tessa.quinn@example.com"), ["Tuesday"],
        day="Tuesday, please.", time="Nine thirty.", name="Tessa Quinn.",
        dob=("March 5th, 1990.", "March 15th, 1990."), email="tessa dot quinn at example dot com.",
        ok=("No, it's March 15th, not March 5th.", "Yes, that's correct.", "Yes, that's correct."),
        change=("It should be March 15th.", "March 15th, not the 5th.")),
    # ---- email
    "email_initial": call(
        "Has an address that starts with an initial, and says the letter on its own.",
        "A single space in the first half drops everything before it, so \"k moss\" becomes moss@example.com, also when corrected.",
        rec("Thursday", "15:30", "Kim Moss", "1977-11-30", "kmoss@example.com"), ["Thursday"],
        day="Thursday, please.", time="Three thirty, please.", name="Kim Moss.", dob="November 30th, 1977.",
        email=("k moss at example dot com.", "It's k moss at example dot com."),
        first=ask(r"email is m .*all correct", "No, you missed the K. It's k moss at example dot com.",
                  "Not quite. The email is k moss, K for kite, at example dot com."),
        change=("The email. It's k moss at example dot com.",)),
    "gmail_without_dot_com": call(
        "Says \"at Gmail\" and leaves out the dot com, as many people do.",
        "hear_email needs a spoken \"dot com\", so it keeps asking for the email without saying what is missing.",
        rec("Wednesday", "10:15", "Pilar Ortega", "1969-05-08", "pilar.ortega.pottery@gmail.com"), ["Wednesday"],
        day="Wednesday.", time="Yes, that works.", name="Pilar Ortega.", dob="May 8th, 1969.",
        email=("pilar dot ortega dot pottery at Gmail.", "It's pilar dot ortega dot pottery at Gmail.",
               "pilar dot ortega dot pottery, at Gmail.")),
    "email_with_pause": call(
        "Pauses in the middle of the email, so the recogniser returns it as two sentences.",
        "The full stop between the two pieces stays in the address: dana.cole.@example.com.",
        rec("Friday", "13:00", "Dana Cole", "1986-10-12", "dana.cole@example.com"), ["Friday"],
        day="Friday, please.", time="One, please.", name="Dana Cole.", dob="October 12th, 1986.",
        email=([("Dana dot cole.", 0.8), ("At example dot com.", 0)], "dana dot cole at example dot com.")),
    # ---- the read-back
    "hang_on_a_second": call(
        "Asks for a second to look at their calendar, then agrees.",
        "\"Second\" is taken as the second slot, so the time moves from nine thirty to two unasked.",
        rec("Tuesday", "09:30", "Lena Fischer", "1995-02-17", "lena.fischer@example.com"), ["Tuesday"],
        day="Tuesday, please.", time="Nine thirty, please.", name="Lena Fischer.", dob="February 17th, 1995.",
        email="lena dot fischer at example dot com.",
        first=[{"hear": r"take your time|no rush|still there", "once": True, "wait": 3.0, "say": "Okay, yes, that works."}],
        ok=("Hang on a second, let me look at my calendar.", "Okay, yes, that works.", "Yes, that's correct."),
        change=("Nothing. That all works for me.", "Nothing, it's all correct.")),
    "one_question": call(
        "Agrees at the read-back and adds that they have one question about parking.",
        "The \"one\" in \"one question\" is taken as one o'clock, so the visit moves from four fifteen to one.",
        rec("Friday", "16:15", "Hugo Lang", "1963-03-29", "hugo.lang@example.com"), ["Friday"],
        day="Friday, please.", time="Four fifteen.", name="Hugo Lang.", dob="March 29th, 1963.",
        email="hugo dot lang at example dot com.",
        ok=("Yes, that's right. One question, is there parking?", "Yes, that's all correct.", "Yes.")),
    "cancel_at_read_back": call(
        "Decides at the read-back that they don't need the visit after all.",
        "\"Cancel\" isn't understood at the read-back, and \"Nothing, just cancel it\" then counts as a yes and books.",
        None, ["Thursday"],
        day="Thursday, please.", time="Eleven.", name="Arlo Bennett.", dob="May 21st, 1982.",
        email="arlo dot bennett at example dot com.",
        ok=("Oh, you know what, please cancel that. My back is feeling better.", "No, please cancel it."),
        change=("Nothing, just cancel it, please.", "I want to cancel the whole thing."),
        first=[{"hear": r"you're booked for", "during": True, "say": "No, I said cancel it, please."}]),
    "yes_got_to_go": call(
        "Agrees clearly, and mentions that they're in a hurry.",
        "\"Got to go\" is checked before the yes, so it says nothing was booked and hangs up.",
        rec("Tuesday", "14:00", "Marcus Bell", "1990-09-02", "marcus.bell@example.com"), ["Tuesday"],
        day="Tuesday.", time="Two.", name="Marcus Bell.", dob="September 2nd, 1990.",
        email="marcus dot bell at example dot com.",
        ok=("Yes, that's all correct. I've got to go, thank you.", "Yes, that's correct.")),
    # ---- timing
    "still_here_not_yes": call(
        "Goes quiet at the read-back to check their calendar, says they're still there, then finds a clash.",
        "The \"yes\" that answers \"Are you still there?\" is taken as agreeing to the read-back, so it books.",
        None, ["Wednesday"],
        day="Wednesday, please.", time="Ten fifteen.", name="Ines Duarte.", dob="April 6th, 1979.",
        email="ines dot duarte at example dot com.",
        first=[{"hear": r"you're booked for", "during": True,
                "say": "Oh no, I hadn't agreed yet. I can't make that day, please cancel it."},
               {"hear": r"still there", "once": True, "say": "Yes, I'm still here. I'm just looking at my calendar."},
               {"hear": r"still there|take your time|no rush", "once": True, "wait": 3.0,
                "say": "I'm working that day after all. I'll call you back another time."},
               {"hear": r"all correct", "once": True}],
        ok=("No, I'm working that day after all. I'll call you back another time.",),
        change=("I can't make that day after all. I'll call you back another time.",)),
    "email_fix_while_booking": call(
        "Notices a mistake in the email just after agreeing, while the slow system is still booking.",
        "While the booking runs only a change of day or time is noted; an email fix just gets \"one moment\" and is never mentioned again.",
        rec("Thursday", "11:00", "Yusuf Demir", "1987-12-18", "yusuf.demir@example.org"), ["Thursday"],
        day="Thursday, please.", time="Eleven, please.", name="Yusuf Demir.", dob="December 18th, 1987.",
        email=("yusuf dot demir at example dot com.", "yusuf dot demir at example dot org."),
        first=[{"hear": r"booking that now", "once": True, "wait": 0.5,
                "say": "Oh, sorry, the email should end in dot org, not dot com."}],
        backend={"find_s": 0.4, "book_s": 4.0}),
    # ---- after the booking
    "morning_or_afternoon": call(
        "Hears the booking and breaks in to check that nine thirty means the morning.",
        "\"Wait\" is taken as a request to hold, so the question gets \"Sure, take your time\" and then silence.",
        rec("Tuesday", "09:30", "Opal Greer", "1951-06-25", "opal.greer@example.com"), ["Tuesday"],
        day="Tuesday, please.", time="Nine thirty.", name="Opal Greer.", dob="June 25th, 1951.",
        email="opal dot greer at example dot com.",
        first=[{"hear": r"your code is", "during": True, "say": "Wait, is that nine thirty in the morning?"},
               {"hear": r"take your time", "once": True, "wait": 5.0, "say": "Hello? I asked if that's in the morning."}]),
}
