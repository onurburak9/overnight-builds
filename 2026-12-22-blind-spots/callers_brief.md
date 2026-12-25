# Write 24 callers for a clinic booking phone line
You are writing realistic test callers for an automated voice agent. You have NOT seen its code and must not look for it: read nothing outside this folder. Write one Python file: /tmp/author/new_calls.py with a dict CALLS (format below).

## What the agent does
It books one visit: weekday, time, name, date of birth, email; reads it all back; books on agreement; gives a code; says goodbye and hangs up.
What it says (its questions always contain these words):
- "Which weekday would you like?" / "Sorry, which weekday works for you?" / "I have no openings on Monday. Which other weekday works for you?"
- "On Tuesday I have nine thirty or two. Which one works?" / "Sorry, I have nine thirty or two on Tuesday. Which one works?"
- "Great. What is your first and last name?" / "Sorry, what is your first and last name?"
- "What is your date of birth?" / "Sorry, what is your date of birth, with the year?"
- "And what is your email?" / "Sorry, what is your email, one more time?"
- "Let me read that back. You want Tuesday, at nine thirty, with Dr. Win. You were born March 5, 1990. Your email is j o dot l e e at example dot com. Is that all correct?"
- "What should I change, ..." (when the caller doesn't agree)
- "Booking that now." then "You're booked for Tuesday, at nine thirty. Your code is K 4 1. Please bring your insurance card. Goodbye!"
- "Are you still there?" after about 8 s of silence. "I'm still working on that, one moment please." if its system is slow.
Open times (24h): Monday none; Tuesday 09:30, 14:00; Wednesday 10:15; Thursday 11:00, 15:30; Friday 13:00, 16:15. Times are spoken "nine thirty", "ten fifteen", "one", "two", "four fifteen"...

## Caller format
```python
def base(day, time, name, dob, email, ok="Yes, that's correct.", first=()):
    return [*first,
            {"hear": r"all correct", "say": ok},
            {"hear": r"what is your email", "say": email},
            {"hear": r"date of birth", "say": dob},
            {"hear": r"first and last name", "say": name},
            {"hear": r"which one works", "say": time},
            {"hear": r"weekday", "say": day}]
CALLS = {"short_id": {"about": "One plain sentence about the caller.",
  "want": dict(day="Tuesday", time="09:30", name="Jo Lee", dob="1990-03-05", email="jo.lee@example.com"),  # the record a competent human receptionist would make; None if nothing should be booked
  "days": ["Tuesday"],           # days a receptionist would look up, in order
  "rules": base(...)}}
```
A caller checks its rules in order against what it has heard since it last spoke (regex, case-insensitive); the first match answers. Options on a rule: "once": True (used once), "wait": s after the agent stops (default 0.7), "during": True (barge in as soon as it is heard), "noise": 0.8 (cough/noise, no words; instead of say), "parts": [("March 5th,", 0.6), ("90", 0)] (one answer with a pause), "then_hangup": True. A rule with no "say" just stays silent. Call options: "backend": {"find_s": 0.4, "book_s": 0.8, "fail_first": "book" or "find_slots"}, "caller": {"stt_delay": 0.25}.
Text is what a good speech recogniser would return: capitals, punctuation, numbers in dates as digits ("March 5th, 1990"), times as words ("nine thirty") in most calls and as digits ("9:30") in a few, emails as spoken words ("jo dot lee at example dot com").

## What makes a good set
- 24 different people you would really hear on a clinic line, each with one thing that makes them tricky: how they say a day, time, name, birth date or email; how they agree, refuse or correct something at the read-back; changing their mind; asking a question; not wanting to finish; timing (interrupting, pausing, noise, slow system).
- At least 3 calls where nothing should be booked (want None), at least 8 where the caller corrects or changes something, at least 4 about timing.
- Every caller must be fair: a competent human receptionist would get it right. The caller must react sensibly if the agent gets it wrong (notice at the read-back most of the time; some agree without listening).
- Make sure rules can't loop forever: use "once" and a final give-up rule (say something and "then_hangup") where needed.
- Invented people only.
Check it imports with python3 and that every call has about, want, days, rules. Reply with one line: how many calls, and nothing else.
