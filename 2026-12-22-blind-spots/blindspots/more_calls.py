"""Twenty more callers for the clinic line. First rule that fits what was just heard decides."""


def base(day, time, name, dob, email, ok="Yes, that's correct.", first=()):
    """Special rules first, then a plain answer to each question."""
    return [*first,
            {"hear": r"all correct", "say": ok},
            {"hear": r"what is your email", "say": email},
            {"hear": r"date of birth", "say": dob},
            {"hear": r"first and last name", "say": name},
            {"hear": r"which one works", "say": time},
            {"hear": r"weekday", "say": day}]


def want(day, time, name, dob, email):
    return dict(day=day, time=time, name=name, dob=dob, email=email)


CALLS = {
    "retiree_two_digit_year": {
        "about": "An older man gives his birth year as two digits and confirms with 'yeah'.",
        "want": want("Tuesday", "09:30", "Walter Higgins", "1938-02-09", "walter.higgins@aol.com"),
        "days": ["Tuesday"],
        "rules": base("Tuesday, please.", "Nine thirty is good.", "Walter Higgins.", "February 9th, 38.",
                      "walter dot higgins at aol dot com", "Yeah, that's it.")},
    "teen_born_2008": {
        "about": "A teenager with a two-digit 2000s birth year and an underscore in the email.",
        "want": want("Friday", "16:15", "Priya Raman", "2008-11-30", "priya_r08@gmail.com"),
        "days": ["Friday"],
        "rules": base("Um, Friday after school?", "Four fifteen.", "It's Priya Raman.", "November 30th, 08.",
                      "priya underscore r08 at gmail dot com", "Yes.")},
    "the_later_one": {
        "about": "Picks from two Friday times by saying 'the later one' and doesn't listen closely to the read-back.",
        "want": want("Friday", "16:15", "Colin Baker", "1979-08-14", "colin@baker-roofing.com"),
        "days": ["Friday"],
        "rules": base("Friday.", "The later one, please.", "Colin Baker.", "August 14th, 1979.",
                      "colin at baker dash roofing dot com", "Yes, thanks.")},
    "not_right_wrong_time": {
        "about": "Changes their mind at the read-back: 'that's not right', they want two o'clock.",
        "want": want("Tuesday", "14:00", "Denise Okafor", "1966-05-03", "denise.okafor@yahoo.com"),
        "days": ["Tuesday"],
        "rules": base("Tuesday.", "Two o'clock.", "Denise Okafor.", "May 3rd, 1966.",
                      "denise dot okafor at yahoo dot com",
                      first=[{"hear": r"which one works", "once": True, "say": "Nine thirty."},
                             {"hear": r"at nine thirty.*all correct", "once": True,
                              "say": "No, that's not right, I need two o'clock."},
                             {"hear": r"what should I change", "say": "The time. Two o'clock, please."}])},
    "change_time_politely": {
        "about": "Asks at the read-back to move to the other time that day, and answers 'the time' when asked.",
        "want": want("Thursday", "15:30", "Hannah Schultz", "1991-10-22", "h-schultz@outlook.com"),
        "days": ["Thursday"],
        "rules": base("Thursday works.", "Three thirty.", "Hannah Schultz.", "October 22nd, 1991.",
                      "h dash schultz at outlook dot com",
                      first=[{"hear": r"which one works", "once": True, "say": "Eleven."},
                             {"hear": r"at eleven.*all correct", "once": True,
                              "say": "Actually, could I do three thirty instead?"},
                             {"hear": r"what should I change", "once": True, "say": "The time."},
                             {"hear": r"what should I change", "once": True, "say": "The time, to three thirty."},
                             {"hear": r"what should I change", "say": "Never mind, I'll call back.",
                              "then_hangup": True}])},
    "has_to_go_right_now": {
        "about": "Is interrupted by their child at the read-back, says they must go and hangs up without agreeing.",
        "want": None, "days": ["Wednesday"],
        "rules": base("Wednesday.", "Ten fifteen.", "Luis Ortega.", "January 17th, 1988.",
                      "luis dot ortega at gmail dot com",
                      first=[{"hear": r"all correct", "then_hangup": True,
                              "say": "Sorry, I have to go right now, I'll call you back."}])},
    "day_change_at_readback": {
        "about": "Moves to another weekday at the read-back and picks a new time.",
        "want": want("Friday", "13:00", "Grace Lin", "1957-12-01", "grace.lin@comcast.net"),
        "days": ["Tuesday", "Friday"],
        "rules": base("Tuesday.", "Two.", "Grace Lin.", "December 1st, 1957.", "grace dot lin at comcast dot net",
                      first=[{"hear": r"want Tuesday.*all correct", "once": True,
                              "say": "Oh, I work that day. Can we make it Friday?"},
                             {"hear": r"On Friday.*which one works", "say": "One o'clock."}])},
    "confirms_by_repeating": {
        "about": "Agrees by repeating the day and time back, then hangs up satisfied.",
        "want": want("Thursday", "11:00", "Omar Haddad", "1983-07-19", "omar.haddad@gmail.com"),
        "days": ["Thursday"],
        "rules": base("Thursday.", "Eleven o'clock.", "Omar Haddad.", "July 19th, 1983.",
                      "omar dot haddad at gmail dot com",
                      first=[{"hear": r"all correct", "say": "Yes, Thursday at eleven is correct. Thank you, bye.",
                              "then_hangup": True}])},
    "thursday_not_tuesday": {
        "about": "Says the day they want and then the day they can't do.",
        "want": want("Thursday", "15:30", "Beth Calloway", "1972-03-27", "bethc@verizon.net"),
        "days": ["Thursday"],
        "rules": base("Thursday, I can't do Tuesday.", "Three thirty.", "Beth Calloway.", "March 27th, 1972.",
                      "bethc at verizon dot net",
                      first=[{"hear": r"On Tuesday.*which one works", "say": "No, not Tuesday. I said Thursday."}])},
    "not_the_early_one": {
        "about": "Turns down the first time by name and takes the second, then agrees without listening closely.",
        "want": want("Tuesday", "14:00", "Marcus Bell", "1995-09-08", "marcus_bell@icloud.com"),
        "days": ["Tuesday"],
        "rules": base("Tuesday.", "Nine thirty is too early, so two.", "Marcus Bell.", "September 8th, 1995.",
                      "marcus underscore bell at icloud dot com", "Yep, yes.")},
    "mcdonald": {
        "about": "A man whose surname has a capital in the middle.",
        "want": want("Wednesday", "10:15", "Ian McDonald", "1949-04-12", "ian.mcdonald@gmail.com"),
        "days": ["Wednesday"],
        "rules": base("Wednesday morning.", "Yes, ten fifteen.", "Ian McDonald.", "April 12th, 1949.",
                      "ian dot mcdonald at gmail dot com")},
    "british_email": {
        "about": "Has a dot co dot uk email address and trusts the read-back.",
        "want": want("Friday", "16:15", "Fiona Clarke", "1986-06-25", "fiona-clarke@talk-home.co.uk"),
        "days": ["Friday"],
        "rules": base("Could I come on Friday?", "Four fifteen, please.", "My name is Fiona Clarke.",
                      "June 25th, 1986.", "fiona dash clarke at talk dash home dot co dot uk", "Yes, lovely.")},
    "wrong_email_at_readback": {
        "about": "Jon's email was heard as 'john'; the caller notices at the read-back and gives it again.",
        "want": want("Tuesday", "14:00", "Jon Petersen", "1990-01-05", "jon.petersen@gmail.com"),
        "days": ["Tuesday"],
        "rules": base("Tuesday.", "Two.", "Jon Petersen.", "January 5th, 1990.", "jon dot petersen at gmail dot com",
                      first=[{"hear": r"what is your email", "once": True, "say": "john dot petersen at gmail dot com"},
                             {"hear": r"j o h n dot.*all correct", "once": True,
                              "say": "Yes, but the email is wrong, it's jon dot petersen at gmail dot com."},
                             {"hear": r"what should I change", "say": "The email. It's jon dot petersen at gmail dot com."}])},
    "monday_then_vague": {
        "about": "Wants Monday, is told it's full, dithers, refuses Wednesday's only time and settles on Thursday.",
        "want": want("Thursday", "11:00", "Rosa Delgado", "1964-08-02", "rosa.m.delgado@hotmail.com"),
        "days": ["Monday", "Wednesday", "Thursday"],
        "rules": base("Monday, if you can.", "Eleven, I guess.", "Rosa Delgado.", "August 2nd, 1964.",
                      "rosa dot m dot delgado at hotmail dot com",
                      first=[{"hear": r"no openings on Monday", "once": True, "say": "Oh. Whatever you have, really."},
                             {"hear": r"sorry, which weekday", "once": True, "say": "Okay, Wednesday then."},
                             {"hear": r"On Wednesday.*which one works", "say": "I can't do that. What about Thursday?"}])},
    "long_silence_finding_card": {
        "about": "Goes quiet for a long time at the birth date and answers when asked if they're there.",
        "want": want("Wednesday", "10:15", "Agnes Novak", "1931-10-06", "novak.family@sbcglobal.net"),
        "days": ["Wednesday"],
        "rules": base("Wednesday.", "Ten fifteen.", "Agnes Novak.", "October 6th, 1931.",
                      "novak dot family at sbcglobal dot net",
                      first=[{"hear": r"still there", "say": "Yes, sorry. October 6th, 1931."},
                             {"hear": r"date of birth", "wait": 30.0}])},
    "noisy_street": {
        "about": "Calls from a busy street, with noise over the offer and over the read-back.",
        "want": want("Friday", "13:00", "Tyrone Mills", "2001-02-28", "tymills@proton.me"),
        "days": ["Friday"],
        "rules": base("Friday.", "One o'clock.", "Tyrone Mills.", "February 28th, 2001.", "tymills at proton dot me",
                      first=[{"hear": r"On Friday I have", "during": True, "noise": 0.8},
                             {"hear": r"read that back", "during": True, "noise": 0.7}])},
    "impatient_talks_over": {
        "about": "In a hurry: talks over the greeting, the offer and the read-back.",
        "want": want("Tuesday", "09:30", "Kelly Brandt", "1987-03-15", "kbrandt@north-shore.org"),
        "days": ["Tuesday"],
        "rules": base("Tuesday.", "Nine thirty.", "Kelly Brandt.", "March 15th, 1987.",
                      "kbrandt at north dash shore dot org", "Yes.",
                      first=[{"hear": r"booking line", "during": True, "say": "Hi, Tuesday please."},
                             {"hear": r"have nine thirty", "during": True, "say": "Nine thirty's fine."},
                             {"hear": r"You were born March", "during": True, "say": "Yes, yes, correct."}])},
    "hangs_up_at_email": {
        "about": "Doesn't want to give an email address and hangs up.",
        "want": None, "days": ["Thursday"],
        "rules": base("Thursday.", "Three thirty.", "Victor Stein.", "May 20th, 1953.",
                      "I don't have one.",
                      first=[{"hear": r"one more time", "say": "I don't use email. Forget it.", "then_hangup": True}])},
    "slow_system_yes_then_bye": {
        "about": "The clinic system is slow and the caller hangs up once they've said yes and heard it is being booked.",
        "want": want("Thursday", "11:00", "Nadia Petrov", "1998-12-24", "nadia.petrov@gmail.com"),
        "days": ["Thursday"], "backend": {"find_s": 3.5, "book_s": 4.0},
        "rules": base("Thursday.", "Eleven.", "Nadia Petrov.", "December 24th, 1998.",
                      "nadia dot petrov at gmail dot com",
                      first=[{"hear": r"booking that now", "say": "Great, bye.", "then_hangup": True}])},
    "day_before_month": {
        "about": "Says the birth date day first, then in full again the usual way; booking fails once and is retried.",
        "want": want("Wednesday", "10:15", "Sven Larsen", "1976-09-04", "sven@larsen-boats.com"),
        "days": ["Wednesday"], "backend": {"fail_first": "book"}, "caller": {"stt_delay": 0.5},
        "rules": base("Do you have anything Wednesday?", "Ten fifteen, that works.", "This is Sven Larsen.",
                      "The 4th of September, 1976.", "sven at larsen dash boats dot com", "Yes, please.",
                      first=[{"hear": r"with the year", "say": "September 4th, 1976."},
                             {"hear": r"system didn't answer", "say": "Yes, please try again."}])},
}
