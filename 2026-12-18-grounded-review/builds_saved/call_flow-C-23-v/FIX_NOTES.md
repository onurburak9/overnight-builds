# Fix notes: review of call_flow.py

Every fixed finding has a regression test in `tests/test_fixes.py`. The module docstring lists the
decisions as they now stand. Tests run: `python -m pytest -q` (23 pass: the 10 original tests,
unchanged, plus 13 new ones). I also ran a 20,000-log fuzz with valid but random events,
`max_retries` from 0 to 3 and PINs of 2, 4 and 5 digits. It had no crashes, action times stayed
in order, and every outcome was a valid one.

| # | Finding | Verdict | What changed / why |
|---|---|---|---|
| 1 | "Oh hello" / "hold on one second" count as wrong PINs | **Fixed** | An utterance is a PIN attempt only if its longest run of number words has a written digit or at least 2 spoken digits. "oh"/"o" counts as zero only next to another number. The brief says *wrong PINs* end the call, and remarks are not PINs, so they are now no match (a re-prompt). |
| 2 | "close my account" goes to hours | **Fixed** | "open" and "close" are weak hours words: they mean hours only when no other intent is named. close/closing/shut together with account/subscription/service/plan means cancel. "I can't open my bill" now goes to billing. |
| 3 | Wrong-PIN re-prompts don't count toward `max_retries` | **Fixed** | The brief says "after `max_retries` re-prompts, hand off". A `retry_verify` after a wrong PIN is a re-prompt, so it now counts toward the step's cap. Two wrong PINs followed by silence hand off. The third wrong PIN still ends as `verify_failed` (the more specific rule). Only with `max_retries` < 2 can `retries` go past the cap, and the docstring says so. |
| 4 | "uh huh", "mm hmm", "yeah", empty or punctuation-only transcripts barge in | **Fixed** | The filler set now has huh/mhmm/mmhmm (so "uh huh" as two words is a filler). A backchannel set (yeah, yep, right, sure…) never barges in but still means "yes" after the hours prompt. Empty text is treated as noise. |
| 5 | Low-confidence or filler speech during detection is ignored | **Fixed** | The brief says "if the person speaks first, they're human", and low confidence still means someone spoke. Any non-empty speech in detection is now human. An empty transcript is still ignored. Treating an AMD timeout as `unknown`, handled as a human, is kept (an assumption, documented). |
| 6 | Caller can't talk over `transfer_notice`, `goodbye`, `transfer_failed`, `voicemail` | **Rejected** | These prompts don't ask for anything. The agent has already decided (transfer, hang up, or a machine is listening), so the menu and PIN logic has no input to handle there. "The caller can talk over them" refers to the listening prompts. This is now stated in the docstring. |
| 7 | A failed `front_desk` transfer isn't retried | **Rejected** | "try `front_desk` once before giving up": when the failed leg was already `front_desk`, that one try has been made. Calling the same queue again isn't a fallback. |
| 8a | Hours, then the caller hangs up, ends as `abandoned` | **Fixed** | A caller who hung up after the `hours` prompt finished got what they asked for, so the outcome is `completed` (by caller). A hangup while the hours prompt is still playing stays `abandoned`. |
| 8b | Machine hangs up during the voicemail ends as `no_answer` | **Rejected** | The message was cut off. `voicemail_left` would claim a full message was left. Kept as before. |
| 9 | Spoken menu numbers don't select anything | **Fixed** | The brief lists keys 1/2/3/0 for the menu. A number said on its own ("one", "press 2", "option three") now works the same way. Any other word disables this, so "I need one thing" is not key 1. |
| 10 | Two intents / negation | **Fixed (partly)** | An intent word right after don't/not/never (skipping words like "want to") is dropped: "please don't cancel" is no match, and "don't cancel, I have a billing question" goes to billing. An agent plus one topic ("a person about my bill") goes to that topic's queue. Two real topics are still no match (a re-prompt), which is the safe reading. |
| 11 | Keyed PIN always cut at 4 keys | **Fixed** | The cut is now at `len(pin)` keys. |
| 12 | PIN edge cases | **Fixed** | "twelve thirty four" parses (teens and tens). Keys followed by silence submit the keys as an attempt. Keys followed by spoken digits that together make `len(pin)` digits are one attempt. |
| 13 | Huge numbers give `bad_json` | **Fixed** | `_num` converts the value to float and catches OverflowError. A huge `t` gives `bad_t`, and a huge `conf` or `digit` gives `bad_field`. |
| 14 | `run_call(5)` crashes | **Fixed** | Any iterable is accepted. A non-iterable is treated as an empty log (`no_answer`). |
| 15 | Events after the call is over leave no error | **Rejected** | The brief's error codes have none for "after hangup" (`after_end` is about the `end` event). Inventing a code would break the contract. The behaviour is unchanged. |
| 16 | Late transfer status counts for the current target | **Rejected** | The log doesn't say which leg answered, as the reviewer notes, so there is nothing to fix. |
| 17 | `end` at exactly a timeout fires the timeout | **Rejected** | This is deliberate and documented. An input event at the deadline is input that came in time. `end` is not input: the log covers time up to T, so the silence did reach its deadline. |
| 18a | `summary` misaligns at 100 s and over | **Fixed** | The time column is 6 wide as in the brief. When a time needs more, the column widens, header included. The brief's example output is unchanged (its test still passes byte for byte). |
| 18b | No `errors:` block when there are no errors | **Rejected** | The brief only shows the case with errors. Printing an empty header adds nothing. |

## Where the brief is unclear, and what I decided
- Whether a wrong-PIN re-prompt counts toward `max_retries` (#3): it does. "Three wrong PINs"
  still ends the call.
- Which prompts can be talked over (#6): only the prompts that ask for something.
- What counts as a PIN attempt in free speech (#1, #12): the rule is given in row 1 above.
