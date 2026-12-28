# Outside review (12:35 AM, sub-agent that saw only the folder) and what was done

| Finding | Severity | Done |
| --- | --- | --- |
| Any yes-word confirmed the value, even "yes, it's P A B" | high | Only a plain yes confirms; anything else is a correction or is asked again. Tests |
| Digits said after the read-back started were thrown away | high | Joined on and read back again. Tests, also in a real session |
| Reading in parts re-cut the value after a fix, so some characters were confirmed unread (and a crash) | high | Parts are cut once. 4,000 random calls check it |
| A fix could break the known length; an empty keypad entry was "confirmed" | high | Asked again; keypad entries end as "typed" |
| "my phone number is" added zeros; talk was stored as a value; "the first one" became 1 | high | Fixed, tests |
| The wait for late digits ran while the caller was still talking | medium | The first fix did not work; a test with a slow second half showed it, and the second one does |
| A "yeah" before the read-back ended confirmed it | medium | "Let me finish", tested with a voice and speaker that take real time |
| Simulator: a letter lost between two parts could not be noticed | changes a conclusion | Fixed: parts are now slightly ahead of a full read-back |
| Caller answers came from voices the rules were tuned on | medium | Held-out runs now use new voices (50-53, 60-61) |
| Claims too strong (notice rate unstated, own words, P/T, word confidence) | medium | Page text rewritten |
| `length`, `lookup` never evaluated; directory size not swept | gap | `lookup` done at 12:50 AM (evals/directory.py, 100 to 10,000 records). `length` alone not evaluated: AN4 values have no fixed length |
| 36 of 129 held-out names also occur in development (19 PITTSBURGH) | note | Reviewer: conclusions survive dropping PITTSBURGH |

Held-out before and after: results/held_parakeet_before_review.txt, results/held_parakeet.txt. Names, wrong per 100: read-back 17.5 -> 17.6, parts 18.1 -> 15.8, questions 21.3 -> 20.9, all three together 10.5 -> 10.4.

# Second outside review (12:54 AM) and what was done

Fixed, with tests: "yes, one" and "right?" confirmed a value; a letter lost the first time never came back from a re-spelling; a refused record was offered again; "Yeah, A B 1 2" kept YEAH;
"second to last" changed the second digit; "uh-huh", "that's it" and "no, that's right" were misread; accents, +1 and empty rows in my_calls.py. Page: lookup's cost for unknown callers stated,
"one likely mishearing" corrected to one letter, parts no longer called better, confidence figure now has a script (evals/no_confidence.py), the later freezes named.
Limits kept in mind: 51 of 129 held-out values (places, streets) are not surnames, so stranger matches are probably understated; "10,000 records" means different surnames.

Held-out after it: read-back 17.4, parts 15.3, questions 20.9, all three with the list 10.2 (names, wrong per 100). results/held_parakeet_after_review_1.txt is the run before.

**Fresh answers to a read-back** (12:58 AM): a sub-agent that had not seen the rules wrote 90 (35 yes, 30 no, 25 unclear). First try: none of the 30 "no" answers was taken as a yes, 1 of 25 unclear ones was
("uh i think so"), 25 of 35 yes answers were taken straight away and the rest asked once more. After small wording additions the set is a regression test (tests/caller_answers.json), so it no longer measures anything new.

# Third outside review: the second recogniser (1:27 AM, sub-agent that saw only the folder)

| Finding | Severity | Done |
| --- | --- | --- |
| A number cut by a pause was saved as "agreed": both recognisers hear the same half | high | Agreement counts only for a complete value (expected length, or a name on the list) and only on the first try. Tests, also in a session |
| A second recogniser that raises stopped all audio to the main one | high | Any failure is caught; tests count the frames that reach the main one |
| A refused value could come back as "agreed" | medium | After a refusal it always reads back |
| "four B five" and "4 P 5" agreed on 45 | medium | A dropped letter means a read-back |
| Up to 1 s of silence that could not help | medium | Skipped on a wrong length; stops 0.3 s after the last piece |
| Waiting for the second one was not charged | changes a claim | 0.5 s charged on every turn with a value (assumed). "1 second less" on names became "about the same time" |
| "Numbers need no read-back" too strong | claim | Now: complete numbers of known length. 107 of 107 still allows about 3 wrong per 100, and only 8 had ten digits |
| Late text can leak into the next turn | low | Left: it leads to a read-back, not a wrong value, unless the old text matches exactly |

Found while reading a held-out HD error: "once or twice?" was asked about a digit that was already there twice, so a right number became wrong. Such cases now get a read-back.
Held-out before and after: results/second_held_before_review.txt, results/second_held.txt. Names, second+ask: 12.2 -> 10.8 wrong per 100, 6.7 -> 8.5 s (waiting charged, uncommon names read back). Noisy line: results/second_held_poor.txt.

# Whole calls with sound (2:25 AM): what they found and what was done

evals/calls.py takes a call from the first answer to the result: real recordings, a synthetic agent and caller, both recognisers, a real AgentSession. The caller notices every mistake, so what fails is the agent's.

| Finding | Where seen | Done |
| --- | --- | --- |
| Speech-to-text wrote nothing for a "yes" and the agent waited for ever | development and held-out | Asks again (2 s after a sound, 7 s after none), gives up after two repeats. Tests |
| A re-spelling with the right length was mixed with a first hearing of the wrong length and refused | development | The right length wins. Test |
| "No, it's P" came back as "Noah's P is in Peter": 30 s lost on "yes or no?" and starting over | development | Asks about the likely letter. Test |
| After a wrong guess about where a letter goes, it walked through every letter that sounds alike | held-out (V in MEADOWGATEDRIVE, 90 s) | One guess, then the whole value again. Test |
| Both recognisers agreed on a wrong code (V heard as B or D, Z as V or D) | 2 development, 3 held-out | Such codes are always read back. Chosen after seeing held-out codes, so held-out no longer tests it |

A fourth outside review (2:59 AM) of this part found seven things. Fixed: a yes after "Let me finish" could confirm characters not yet heard; echoing a correction already made changed a second letter; the 2 s wait could talk over an answer whose turn wasn't over; an answer during a slow model reading crashed; two claims in the README. Left: "the first one" as a name on a retry wastes a turn. The 144 whole calls were run before these four fixes.

Not fixed: "seven, fifteen, nineteen seventy" is given up when the caller says it the same way twice; one PITTSBURGH was given up after four garbled corrections.
Held-out, simulated callers, before and after (results/second_held_before_calls.txt, results/second_held.txt), wrong per 100: names read-back 17.4 -> 16.8, second+ask 10.8 -> 10.4; codes second+ask 11.6 -> 10.2 and 6.4 -> 9.4 s.

# 3:17 AM run: callers who miss mistakes, with sound

| Finding | Where seen | Done |
| --- | --- | --- |
| The tenth freeze's fixes had not been run in whole calls | queue | 144 held-out calls again: 142 right (141 before), 2 given up, none wrong |
| The second recogniser missed its deadline on a busy machine and the gain vanished (13.2 against 14.7 wrong per 100) | held-out, 12 calls at once | Run again with 4 at once: 0 of 129 missed, 8.5 wrong. Both runs kept (results/calls_held_missed_loaded.json, _second.json). The task reports "heard" or "missed" |
| "Twice." written as "Why?" or "Wait." was taken as "once" and the wrong name kept (2 of 2) | held-out | "Single or double?", asked again when unclear. Measured on development voices (evals/once_twice.py). The simulator had assumed a perfect answer; it now uses measured ones. Simulated held-out numbers did not move by more than 0.2 |
| Wrong read-backs land in the calling agent's history | example/agent.py | keep_history=False. Test |
| The first run's crash on a caller answer under half a second was the harness, not the task | held-out | Short clips padded |

Read with care: the read-back calls were made with 12 at once and the final second+ask calls with 4 at once. The read-back uses no second recogniser, but its times may be a little long. The rerun was decided after seeing the first result; the reason is in results/FROZEN.txt.
Left: "B as in boy" written as "He isn't void." turned a right B into V once.

# 4:17 AM run

| Finding | Where seen | Done |
| --- | --- | --- |
| The simulator's gain for codes (20 to 10 wrong per 100) did not show with sound: 13.6 against 11.4, interval 9.8 fewer to 4.9 more | held-out, all 44 codes, both ways | README, page and advice now say so. Of the 5 wrong codes, 3 had a letter both recognisers misheard alike and 2 had a misheard answer to the question |
| Claims wider than the evidence: HD gain on names, ten-digit people partly from development, "most of the lost ones", codes rule chosen on these speakers | outside read by a sub-agent | Corrected on the page and in the README; 10 points of advice became 8; the page now says no commercial engine was tested |
| Read-back with a word for blurred letters | new, off by default | Set picked on development speakers, then held-out once in the simulator and once with sound. Rests on an assumption about callers |

Left: "Z as in zebra" came back as "Vibra", "Hebrew" and "Deborah" in the synthetic callers' voices, and "B as in boy" as "He is in boy". Tested at 4:50 AM (evals/better_words.py): of 48 words on six voices, Boston beat boy 11 to 8 and zipper and zebra were 6 and 4; on ten new voices boy and Boston tied 15 to 15, and zipper lost to zebra 8 to 10. So the words stay as they are.

# 5:17 AM run: every README command tried in a fresh copy

| Finding | Severity | Done |
| --- | --- | --- |
| `evals.calls report held` and `evals.sound_vs_sim held` printed nothing: the kept calls are in results/calls_held*.json, not where they looked | medium | They read the kept calls when there are no new ones. A test compares the output with the saved reports |
| my_calls.py said "no truth given" when two recognisers never agreed | low | Says "they never agreed". Test |
| README: 20 wrong per 100 for callers not in the records; the result file and the page say 19 | low | Corrected |

Recomputed and identical: all grids, HD, first hearing, results/held_parakeet.txt, the phone part of results/second_held.txt, data.json and the clips.

# Last outside review (5:35 AM, sub-agent driving the code with everyday phrasings)

| Finding | Severity | Done |
| --- | --- | --- |
| "555-0134, area code 415" saved as 5550134415, and "415-555-0523, sorry, area code 510" as 4155550510, both `agreed` with no read-back: two recognisers share one parser, so they agree on its mistake | high | Read back whenever digits come before "area code" or a correction word is heard. Tests |
| A name said but not spelled ("It's Reed", "Hey", "Okay") was `agreed` when it is in the surname list | high | Agreement on a name needs spelling. Tests |
| With look-up, "no" or "What?" to "B or F?" gave the first record as `matched` | high | An unclear answer leads to a read-back. Tests |
| "Single, not double" was taken as double; "five, not nine" as nine | medium | Fixed, tests |
| "Call me at 415 ..." counted ordinary words as digits: cut the caller off, and skipped the second recogniser without a sign | medium | Only digits count. Tests in a session |
| `policy="keypad"` could never finish in the LiveKit task | medium | Refused with a clear error; README corrected |
| Capital letters needed in `known`; "1-415-..." refused | low | Both accepted now |
| (own check) this run's first fix to evals/calls.py broke `calls run` for ten minutes | high | Renamed, tested |

Held-out before and after: results/second_held_before_last_review.txt, results/second_held.txt. Phone-line figures for names, codes and numbers are identical. Unknown callers at 10,000 records matched to a stranger: 2.2 -> 1.2 per 100.
Left: "555-0134, area code 415" is read back in the wrong order, so the caller has to correct it. AN4 has no such phrasing, which is why no measurement showed these bugs.

The 129 names with sound were run again on the fixed code, both ways, 4 calls at a time (results/calls_held_twelfth.json). Two recognisers first: 12 wrong, against 11 before; set beside the OLD read-back run (19) that gap was 5.4 [-0.8 to 11.6], no longer clear. The old read-back had been run on a busier machine, so it was run again too, with the decision to report it either way made first: 20 wrong. Gap 6.2 [1.5 to 11.5], as in the first run. About ten names change sides from one run to the next, because the caller's noticing is drawn by chance. Twenty numbers: 19 taken without a read-back and right, 1 given up.
