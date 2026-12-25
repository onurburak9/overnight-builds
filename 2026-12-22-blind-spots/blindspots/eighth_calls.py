"""Twenty callers a competent receptionist gets right and agent3.py probably doesn't."""


def base(day, time, name, dob, email, ok="Yes, that's correct.", first=()):
    return [*first,
            {"hear": r"all correct", "say": ok},
            {"hear": r"what is (your|the) email", "say": email},
            {"hear": r"date of birth", "say": dob},
            {"hear": r"first and last name", "say": name},
            {"hear": r"which one works", "say": time},
            {"hear": r"weekday", "say": day},
            {"hear": r"what should i change", "say": "Nothing, it's all correct.", "once": True},
            {"hear": r"still there", "say": "Yes, I'm still here.", "once": True},
            {"hear": r"what should i change", "say": "This isn't working, I'll try the front desk.", "then_hangup": True}]


def rec(day, time, name, dob, email):
    return dict(day=day, time=time, name=name, dob=dob, email=email)


def once(hear, say, **more):
    return {"hear": hear, "say": say, "once": True, **more}


CALLS = {
    "backup_day": {
        "about": "Names a preferred day and a backup day in one breath.",
        "want": rec("Tuesday", "14:00", "Helen Brandt", "1967-08-21", "helen.brandt@example.com"),
        "days": ["Tuesday"],
        "rules": base("Tuesday ideally, with Thursday as a backup.", "Two o'clock, please.", "Helen Brandt.",
                      "August 21st, 1967.", "helen dot brandt at example dot com",
                      first=[once(r"on thursday i have", "Is Tuesday full, then? I'd prefer Tuesday."),
                             once(r"want thursday.*all correct", "No, Tuesday was my first choice.")])},
    "school_run": {
        "about": "Says why the first time is no good before picking the second.",
        "want": rec("Tuesday", "14:00", "Monica Reyes", "1986-11-02", "monica.reyes@example.com"),
        "days": ["Tuesday"],
        "rules": base("Tuesday, please.", "Nine thirty is right when I drop my daughter at school, so two, please.",
                      "Monica Reyes.", "November 2nd, 1986.", "monica dot reyes at example dot com",
                      first=[once(r"at nine thirty.*all correct", "No, I asked for two o'clock, not nine thirty.")])},
    "mum_books_for_son": {
        "about": "A mother gives her own name first, then the name of the son who is the patient.",
        "want": rec("Thursday", "15:30", "Tyler Holt", "2014-05-19", "karen.holt@example.com"),
        "days": ["Thursday"],
        "rules": base("Thursday, please.", "Three thirty, after school.",
                      "My name's Karen Holt, but the appointment is for my son, Tyler Holt.",
                      "His is May 19th, 2014.", "karen dot holt at example dot com", ok="Yes, that's right.")},
    "surname_first": {
        "about": "Gives the last name before the first name, and labels both.",
        "want": rec("Wednesday", "10:15", "Daniel Park", "1979-01-30", "daniel.park@example.com"),
        "days": ["Wednesday"],
        "rules": base("Wednesday.", "Ten fifteen is fine.", "Last name Park, first name Daniel.",
                      "January 30th, 1979.", "daniel dot park at example dot com")},
    "smyth_with_a_y": {
        "about": "Spells an unusual surname that sounds like a common one.",
        "want": rec("Friday", "13:00", "Laura Smyth", "1992-09-14", "laura.s@example.com"),
        "days": ["Friday"],
        "rules": base("Friday, please.", "One o'clock.", "Laura Smith, but Smith is spelled S-M-Y-T-H.",
                      "September 14th, 1992.", "laura dot s at example dot com")},
    "two_birthdays": {
        "about": "A parent gives the child's birth date and then offers their own, and agrees without listening.",
        "want": rec("Friday", "16:15", "Zoe Lindqvist", "2016-04-09", "lindqvist@example.com"),
        "days": ["Friday"],
        "rules": base("Friday.", "Four fifteen, please.", "It's for my daughter, Zoe Lindqvist.",
                      "Hers is April 9th, 2016. Mine is June 2nd, 1985, if you need that too.",
                      "lindqvist at example dot com", ok="Yes, thank you.")},
    "day_before_month": {
        "about": "Gives the birth date day first and says the two are swapped at the read-back.",
        "want": rec("Tuesday", "09:30", "Oliver Grant", "1988-07-04", "oliver.grant@example.com"),
        "days": ["Tuesday"],
        "rules": base("Tuesday, please.", "9:30.", "Oliver Grant.", "4/7/1988, so the 4th of July.",
                      "oliver dot grant at example dot com",
                      first=[once(r"april 7.*all correct", "Not quite, you've got the day and the month of my birthday the wrong way round."),
                             once(r"april 7.*all correct", "No, my date of birth is July 4th, 1988.")])},
    "triple_seven": {
        "about": "Has repeated digits in the email and says them the way people say phone numbers.",
        "want": rec("Thursday", "11:00", "Leo Marchetti", "1995-12-11", "leo777@example.com"),
        "days": ["Thursday"],
        "rules": base("Thursday.", "Eleven works.", "Leo Marchetti.", "December 11th, 1995.",
                      "leo triple seven at example dot com",
                      first=[once(r"t r i p l e.*all correct", "No, the email is leo, then three sevens, at example dot com."),
                             once(r"born december 11, 1995\. your email is (?!l e o 7 7 7 at|l e o seven).*all correct",
                                  "No, it's leo seven seven seven at example dot com.")])},
    "double_o": {
        "about": "Spells the email with a double letter and corrects it at the read-back.",
        "want": rec("Wednesday", "10:15", "Frances Moore", "1958-02-17", "moore@example.com"),
        "days": ["Wednesday"],
        "rules": base("Wednesday, please.", "Yes, ten fifteen.", "Frances Moore.", "February 17th, 1958.",
                      "It's m double o r e at example dot com",
                      first=[once(r"email is (?!m o o r e at).*all correct", "No, the email is just my last name, m double o r e, at example dot com."),
                             once(r"email is (?!m o o r e at).*all correct", "No, it's moore at example dot com.")])},
    "okay_but_early": {
        "about": "Opens with a polite okay at the read-back and then asks for a later time.",
        "want": rec("Tuesday", "14:00", "Samir Haddad", "1983-06-25", "samir.haddad@example.com"),
        "days": ["Tuesday"],
        "rules": base("Tuesday.", "Nine thirty, I guess.", "Samir Haddad.", "June 25th, 1983.",
                      "samir dot haddad at example dot com",
                      first=[once(r"at nine thirty.*all correct", "Okay, nine thirty is a bit early for me. Do you have anything after lunch?"),
                             once(r"what should i change", "The time. I'd like the two o'clock."),
                             once(r"sure\. on tuesday i have", "Two o'clock, please."),
                             once(r"at nine thirty.*all correct", "No, two o'clock, please."),
                             once(r"booked for tuesday, at nine thirty", "Oh, I was asking for something after lunch.")])},
    "work_schedule_first": {
        "about": "Hears the read-back and decides to check a work schedule before booking.",
        "want": None, "days": ["Thursday"],
        "rules": base("Thursday, please.", "Eleven, probably.", "Denise Walker.", "October 8th, 1974.",
                      "denise dot walker at example dot com",
                      first=[{"hear": r"all correct", "say": "Okay, let me look at my work schedule and get back to you.", "then_hangup": True}])},
    "ask_wife_first": {
        "about": "Wants to leave it for now because his wife may need the car.",
        "want": None, "days": ["Friday"],
        "rules": base("Friday.", "The one o'clock.", "Peter Novak.", "March 22nd, 1969.",
                      "peter dot novak at example dot com",
                      first=[{"hear": r"all correct", "say": "Okay. Can we leave it for now? I need to ask my wife if she's using the car.", "then_hangup": True}])},
    "wrong_doctor": {
        "about": "Learns at the read-back that the visit is with a doctor other than their own.",
        "want": None, "days": ["Wednesday"],
        "rules": base("Wednesday, please.", "Ten fifteen is good.", "Ruth Adeyemi.", "July 12th, 1951.",
                      "ruth dot adeyemi at example dot com",
                      first=[{"hear": r"all correct", "say": "Oh, Dr. Win? I only see Dr. Patel. Okay, I'll ring the front desk about that.", "then_hangup": True}])},
    "flying_wednesday": {
        "about": "Agrees at the read-back and mentions a trip on another day.",
        "want": rec("Tuesday", "09:30", "Ingrid Solberg", "1972-04-03", "ingrid.solberg@example.com"),
        "days": ["Tuesday"],
        "rules": base("Tuesday, please.", "Nine thirty.", "Ingrid Solberg.", "April 3rd, 1972.",
                      "ingrid dot solberg at example dot com",
                      first=[once(r"want tuesday.*all correct", "Yes, that's all correct. That's a relief, I'm flying out on Wednesday."),
                             once(r"on wednesday i have", "No, keep the Tuesday one, please. Nine thirty."),
                             once(r"want wednesday.*all correct", "No, Tuesday at nine thirty.")])},
    "train_at_one": {
        "about": "Mentions when a train arrives and needs a time after that.",
        "want": rec("Friday", "16:15", "Caleb Turner", "1999-10-27", "caleb.turner@example.com"),
        "days": ["Friday"],
        "rules": base("Friday, please. My train gets in at one, so something after that.", "Four fifteen, please.",
                      "Caleb Turner.", "October 27th, 1999.", "caleb dot turner at example dot com",
                      first=[once(r"i have one on friday", "One is too soon, my train only gets in then. Is there anything later?"),
                             once(r"at one, with.*all correct", "No, one o'clock is when my train gets in. I need a later time."),
                             once(r"at one, with.*all correct", "No, four fifteen, please.")])},
    "email_in_two_parts": {
        "about": "Pauses before the end of a long email address, then says which part is missing.",
        "want": rec("Thursday", "15:30", "Priya Shah", "1990-08-06", "priya.shah@mail.example.org"),
        "days": ["Thursday"],
        "rules": base("Thursday.", "3:30, please.", "Priya Shah.", "August 6th, 1990.",
                      "priya dot shah at mail dot example dot org",
                      first=[{"hear": r"what is your email", "parts": [("It's priya dot shah at mail dot example", 1.3), ("dot org.", 0)], "once": True},
                             once(r"at mail dot example\. is that all correct", "No, you missed the dot org on the end of the email."),
                             once(r"at mail dot org.*all correct", "No, it's priya dot shah at mail dot example dot org.")])},
    "van_dyke_pause": {
        "about": "An older man pauses between his first name and a two-word last name.",
        "want": rec("Tuesday", "14:00", "Robert Van Dyke", "1948-03-16", "rvandyke@example.com"),
        "days": ["Tuesday"],
        "rules": base("Tuesday, please.", "Two o'clock.", "Robert Van Dyke.", "March 16th, 1948.",
                      "rvandyke at example dot com",
                      first=[{"hear": r"first and last name", "parts": [("Robert.", 1.4), ("Van Dyke.", 0)], "once": True}])},
    "turned_a_hundred": {
        "about": "A hundred-year-old gives a two-digit birth year.",
        "want": rec("Wednesday", "10:15", "Edith Calloway", "1926-12-08", "edith.calloway@example.com"),
        "days": ["Wednesday"],
        "rules": base("Wednesday, dear.", "Ten fifteen will do nicely.", "Edith Calloway.", "December 8th, 1926.",
                      "edith dot calloway at example dot com",
                      first=[once(r"date of birth", "December 8th, '26. I've just turned a hundred."),
                             once(r"2026.*all correct", "Oh no, dear, 1926."),
                             once(r"what should i change", "The year I was born. It's 1926."),
                             once(r"2026.*all correct", "No, I was born December 8th, 1926.")])},
    "new_day_while_waiting": {
        "about": "Changes the day while a slow system is still looking up the first one.",
        "want": rec("Friday", "13:00", "Marcus Bell", "1981-05-05", "marcus.bell@example.com"),
        "days": ["Tuesday", "Friday"],
        "backend": {"find_s": 4.0, "book_s": 0.8},
        "rules": base("Tuesday.", "One o'clock.", "Marcus Bell.", "May 5th, 1981.", "marcus dot bell at example dot com",
                      first=[once(r"still working on that", "Actually, sorry, can you check Friday instead?"),
                             once(r"on tuesday i have", "No, I asked for Friday instead."),
                             once(r"want tuesday.*all correct", "No, it should be Friday.")])},
    "year_in_two_parts": {
        "about": "Pauses in the middle of the birth year and corrects the year at the read-back.",
        "want": rec("Thursday", "11:00", "Joanna Pike", "1984-03-05", "joanna.pike@example.com"),
        "days": ["Thursday"],
        "rules": base("Thursday, please.", "Eleven.", "Joanna Pike.", "March 5th, 1984.", "joanna dot pike at example dot com",
                      first=[{"hear": r"date of birth", "parts": [("March 5th, 19", 1.2), ("84.", 0)], "once": True},
                             once(r"2019.*all correct", "No, 1984, not 2019."),
                             once(r"what should i change", "The year of my birth. It's 1984."),
                             once(r"2019.*all correct", "No, my date of birth is March 5th, 1984.")])},
}
