"""20 callers a competent receptionist would handle, each aimed at one suspected fault in agent2.py."""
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
    # ---- day and time ----
    "day_first_choice": call(
        "Wants Tuesday, and Thursday only if Tuesday is full.",
        "hear_day keeps the last day named, so it looks up the fallback Thursday and never offers Tuesday.",
        rec("Tuesday", "09:30", "Helen Marsh", "1961-02-11", "helen.marsh@example.com"), ["Tuesday"],
        "Tuesday if you can, otherwise Thursday.", "The first one, please.", "Helen Marsh.",
        "February 11th, 1961.", "helen dot marsh at example dot com"),
    "time_then_reason": call(
        "Picks nine thirty, then explains that work starts at two.",
        "hear_time takes the last clock time that is also a slot, so the reason (work at two) beats the choice.",
        rec("Tuesday", "09:30", "Omar Haddad", "1987-09-23", "omar.haddad@example.com"), ["Tuesday"],
        "Tuesday, please.", "Nine thirty, please. I have to be at work by two.", "Omar Haddad.",
        "September 23rd, 1987.", "omar dot haddad at example dot com",
        ok=("No, nine thirty. I start work at two.", "Yes, that's correct.", "Yes, that's correct."),
        change=("The time. Nine thirty, because I start work at two.", "The time."),
        first=ask(r"at nine thirty.*all correct", "Yes, that's correct.", "Yes, that's correct.")),  # it was read back right
    "the_four_fifteen_one": call(
        "Picks a time by saying 'the four fifteen one', and says yes to the read-back without listening.",
        "The word 'one' after the time is read as one o'clock, which is also a Friday slot, so 13:00 is taken.",
        rec("Friday", "16:15", "Tessa Boyd", "1993-12-02", "tessa.boyd@example.com"), ["Friday"],
        "Friday, please.", "I'll take the four fifteen one.", "Tessa Boyd.", "December 2nd, 1993.",
        "tessa dot boyd at example dot com"),
    # ---- name ----
    "name_spelled_out": call(
        "Gives the name and then spells the first name, as people with an unusual spelling do.",
        "hear_name keeps the last run of capitals, so the spelled letters replace the name.",
        rec("Wednesday", "10:15", "Jon Price", "1978-04-30", "jon.price@example.com"), ["Wednesday"],
        "Wednesday.", "Ten fifteen is fine.", "Jon Price. That's Jon with no H, J O N.",
        "April 30th, 1978.", "jon dot price at example dot com"),
    "son_books_for_mother": call(
        "A son books for his mother: he names the patient first and then himself.",
        "hear_name keeps the last name said, so the visit is booked under the son.",
        rec("Thursday", "11:00", "Rosa Delgado", "1948-08-17", "rosa.delgado@example.com"), ["Thursday"],
        "Thursday, please.", "Eleven.", "It's for my mother, Rosa Delgado. I'm her son, Luis Delgado.",
        "Hers is August 17th, 1948.", "rosa dot delgado at example dot com"),
    "name_in_two_halves": call(
        "Says the first name, stops for a moment, then says the last name.",
        "Neither half passes as a full name, and a full stop or the agent's own 'Sorry' between them "
        "keeps the halves from being joined.",
        rec("Tuesday", "14:00", "Priya Raman", "1990-01-26", "priya.raman@example.com"), ["Tuesday"],
        "Tuesday.", "Two, please.",
        ([("Priya.", 1.2), ("Raman.", 0)], [("First name Priya.", 1.0), ("Last name Raman.", 0)],
         [("Priya.", 0.8), ("Raman.", 0)]),
        "January 26th, 1990.", "priya dot raman at example dot com"),
    "new_day_with_name": call(
        "Gives the name and in the same breath asks to move to Thursday; later agrees without listening.",
        "on_name returns as soon as it finds a name, so the request for another day is dropped without a word.",
        rec("Thursday", "15:30", "Mark Hill", "1969-05-06", "mark.hill@example.com"), ["Tuesday", "Thursday"],
        "Tuesday, please.", ("Two.", "Three thirty.", "Three thirty."),
        ("Mark Hill. Actually, could we do Thursday instead, at three thirty?", "Mark Hill.", "Mark Hill."),
        "May 6th, 1969.", "mark dot hill at example dot com"),
    # ---- birth date ----
    "year_on_its_own": call(
        "Leaves out the year, then answers the follow-up question with just the year.",
        "The day and month from the first answer aren't kept, so the year alone fails again and again.",
        rec("Thursday", "11:00", "Grant Oyelaran", "1983-10-19", "grant.oyelaran@example.com"), ["Thursday"],
        "Thursday.", "Eleven o'clock.", "Grant Oyelaran.", ("October 19th.", "1983.", "The year is 1983."),
        "grant dot oyelaran at example dot com"),
    # ---- email ----
    "email_all_one_word": call(
        "Says 'all one word' in the middle of the email address and doesn't check the read-back.",
        "hear_email keeps only the word before 'at', so it books word@example.com.",
        rec("Tuesday", "09:30", "Sam Rivera", "1995-03-14", "samrivera@example.com"), ["Tuesday"],
        "Tuesday, please.", "Nine thirty.", "Sam Rivera.", "March 14th, 1995.",
        "sam rivera all one word at example dot com"),
    "email_reach_me_at": call(
        "Leads into the email with 'you can reach me at', and says it that way again when it is misread.",
        "The first 'at' also becomes an @ sign, so the address comes out as me@nina.cole.",
        rec("Friday", "13:00", "Nina Cole", "1982-07-08", "nina.cole@example.com"), ["Friday"],
        "Friday.", "One o'clock, please.", "Nina Cole.", "July 8th, 1982.",
        "You can reach me at nina dot cole at example dot com",
        ok=("No, the email's wrong. You can reach me at nina dot cole at example dot com.",
            "No, the email is still wrong.", "Yes, that's correct."),
        change=("The email.", "The email."),
        first=ask(r"your email is n.*all correct", "Yes, that's correct.", "Yes, that's correct.")),  # it was read back right
    # ---- the read-back ----
    "yes_then_wrong_year": call(
        "Says yes, then notices the year they gave earlier was a slip and puts it right.",
        "'should be' isn't seen as a correction and a year alone isn't a date, so the yes books the wrong year.",
        rec("Wednesday", "10:15", "Carol Jennings", "1956-11-03", "carol.jennings@example.com"), ["Wednesday"],
        "Wednesday, please.", "Ten fifteen works.", "Carol Jennings.",
        ("November 3rd, 1965.", "November 3rd, 1956.", "November 3rd, 1956."),
        "carol dot jennings at example dot com",
        ok=("Yes. Oh, sorry, the birth year should be 1956.", "Yes, that's correct.", "Yes, that's correct."),
        change=("My birth date.", "My birth date.")),
    "two_fixes_at_once": call(
        "Corrects the birth date and the email in one sentence, then trusts that both were fixed.",
        "on_confirm returns after the first correction it finds (the email), so the birth date stays wrong.",
        rec("Thursday", "15:30", "Ian Foley", "1974-06-12", "ian.foley@example.com"), ["Thursday"],
        "Thursday.", "Three thirty.", "Ian Foley.", ("June 2nd, 1974.", "June 12th, 1974.", "June 12th, 1974."),
        ("ifoley at example dot com", "ian dot foley at example dot com", "ian dot foley at example dot com"),
        ok=("No, my birthday is June 12th, 1974, and the email should be ian dot foley at example dot com.",
            "Yes, that's correct.", "Yes, that's correct."),
        change=("My birth date.", "My email.")),
    "first_visit": call(
        "Agrees, mentions it's a first visit, and agrees again to whatever comes next.",
        "'first' is read as picking the first slot, so a two o'clock visit is moved to nine thirty.",
        rec("Tuesday", "14:00", "Leah Novak", "1999-10-05", "leah.novak@example.com"), ["Tuesday"],
        "Tuesday.", "Two o'clock.", "Leah Novak.", "October 5th, 1999.", "leah dot novak at example dot com",
        ok=("Yes, that's right. It's my first visit.", "Yes, that's right.", "Yes, that's right.")),
    "will_ask_spouse": call(
        "Hears the details, then wants to talk to a spouse and call tomorrow; nothing should be booked.",
        "'Okay' counts as a yes and 'I'll call you tomorrow' isn't on the list of refusals, so it books.",
        None, ["Friday"],
        "Friday, please.", "Four fifteen.", "Dean Walsh.", "January 9th, 1980.", "dean dot walsh at example dot com",
        ok=("Okay, let me talk to my wife and I'll call you tomorrow.",
            "I'm not ready to book. Goodbye."),
        change=("I'm not ready to book it. I'll call you tomorrow.", "Don't book anything, please."),
        first=[{"hear": r"booking that now|you're booked", "once": True, "say": "No, please don't book it yet."}]),
    "say_it_again": call(
        "Didn't catch the read-back and asks to hear it again before agreeing.",
        "A request to repeat is taken as a refusal: it asks what to change and never reads the details again.",
        rec("Thursday", "11:00", "Walter Greene", "1944-12-20", "walter.greene@example.com"), ["Thursday"],
        "Thursday, please.", "Eleven, please.", "Walter Greene.", "December 20th, 1944.",
        "walter dot greene at example dot com",
        ok=("Sorry, could you say that again?", "Yes, that's correct.", "Yes, that's correct."),
        change=("I don't know yet, I didn't hear it all. Could you read it again?",
                "Just read it to me one more time, please.")),
    "go_ahead": call(
        "Agrees with 'all good, go ahead' instead of the word yes.",
        "'All good' and 'go ahead' aren't on the list of ways to agree, so it keeps asking what to change.",
        rec("Wednesday", "10:15", "Bianca Russo", "1991-02-28", "bianca.russo@example.com"), ["Wednesday"],
        "Wednesday.", "Ten fifteen, great.", "Bianca Russo.", "February 28th, 1991.",
        "bianca dot russo at example dot com",
        ok="That's all good, go ahead.", change=("Nothing, go ahead and book it.", "Nothing. Please just book it.")),
    # ---- leaving and after the booking ----
    "never_mind_midway": call(
        "Changes their mind when asked for a birth date and says so twice; nothing should be booked.",
        "Leaving is understood only at the read-back, so it asks for the birth date again instead of saying goodbye.",
        None, ["Tuesday"],
        "Tuesday.", "Nine thirty.", "Joan Pratt.",
        ("Oh, never mind, I'll call back later.", "No, I don't want to book anymore, thank you."),
        "I don't want to book."),
    "needs_a_pen": call(
        "When the code is read out, asks for a moment to get a pen, then asks for the code.",
        "It repeats the whole goodbye at once and hangs up, without waiting for the pen or the caller's question.",
        rec("Friday", "13:00", "Ruth Adler", "1952-03-21", "ruth.adler@example.com"), ["Friday"],
        "Friday.", "One o'clock.", "Ruth Adler.", "March 21st, 1952.", "ruth dot adler at example dot com",
        first=[{"hear": r"your code is", "during": True, "say": "Hold on, let me get a pen."},
               {"hear": r"goodbye|your code is|take your time|ready|sure|no problem|okay", "once": True, "wait": 3.0,
                "say": "Okay, I have a pen. What was the code?"}]),
    # ---- timing ----
    "mm_hmm_along": call(
        "Says 'mm-hmm' while the details are being read, just to show they are listening.",
        "The murmur stops the read-back and is taken as a refusal, so it asks what to change and doesn't go on.",
        rec("Tuesday", "09:30", "Aaron Blake", "1986-08-04", "aaron.blake@example.com"), ["Tuesday"],
        "Tuesday, please.", "Nine thirty.", "Aaron Blake.", "August 4th, 1986.", "aaron dot blake at example dot com",
        change=("Nothing, I was just listening. Keep going.", "Nothing. What was the rest?"),
        first=[{"hear": r"read that back.*nine thirty", "during": True, "say": "Mm-hmm."}]),
    "changes_while_booking": call(
        "Says yes, then asks for the other time while the slow system is still booking.",
        "While a tool runs every word gets 'I'm still working on that', so the change is lost and the old time is booked.",
        rec("Tuesday", "14:00", "Sofia Lindgren", "1977-01-15", "sofia.lindgren@example.com"), ["Tuesday"],
        "Tuesday.", ("Nine thirty.", "Two o'clock.", "Two o'clock."), "Sofia Lindgren.", "January 15th, 1977.",
        "sofia dot lindgren at example dot com",
        change=("The time. Two o'clock, please.", "The time."),
        first=[{"hear": r"booking that now", "once": True, "wait": 0.5,
                "say": "Oh, wait, sorry. Can you make it two o'clock instead?"},
               {"hear": r"you're booked for Tuesday, at nine thirty", "during": True,
                "say": "No, I asked for two o'clock."}],
        backend={"find_s": 0.4, "book_s": 5.0}),
}
