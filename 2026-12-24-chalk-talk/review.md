# Review log
## Dec 25, 12:35 AM: outside reviewer (sub-agent, read the project cold)
Eight findings, all reproduced or checked by the reviewer; all fixed the same run, each code fault with a test that failed before.
1. High: a late touch was given to the sentence just finished even when it belonged to the next one. Now it is held 0.5 s first.
2. High: answering again could run a tool twice. Now a reply that called a tool is never redone.
3. High: typed messages showed the same touches twice. `TouchAgent.text_input` added.
4. High: TouchSampler failed when the shared screen trailed the touch messages by 0.3 s (0 to 70% of turns). Now two extra frames that never push back the normal ones; results at 0.1 to 0.5 s in results/glow.txt.
5. Medium: picture answers were accurate to about a pixel; did the reader measure? Tool counts (80 pictures, 2 to 3 other calls) leave no room for measuring, but the pictures were sharp stills. Said in README.
6. Medium: "number the touches" wasn't supported by the 80 ordinary plays. Heading and text changed.
7. Medium: refusing a model that can't take touches was only a hidden task error, and an LLM set on the agent was refused by mistake. Fixed.
8. Medium: the live prompt described another layout than the text it came with. Fixed in lib/prompt.js and bench/turns.json.

## Dec 25, 12:52 AM: outside reviewer on live/ (sub-agent; 5 of 7 reproduced, all fixed the same run)
1. High: after a late touch, LiveKit's own note told the model not to draw again. Dropped when redo_tools is on, and the redo says to call the tool again (test added).
2. High: the session closed after 10 minutes but the browser stayed in the room with its microphone on. The room is now deleted.
3. High: a failing model left a silent page. Errors show on the page and end the session (test added).
4. Medium: touches before the coach had joined were lost. The page now waits for its "ready".
5. Medium: Start after an end kept the old board. It now resets. (read only)
6. Medium: touches expired after 30 s while someone typed. 5 minutes here.
7. Medium: a Start nobody finished kept a coach for 10 minutes. Now 20 seconds (test added).

## Dec 25, 1:31 AM: outside reviewer on agent/hold.py and bench/turn (sub-agent; faults reproduced, then a failing test before each fix)
1. High: a touch just after the turn ended went to the old turn, the agent answered twice, and "there" came with no touch. TouchAgent now waits as long as the hold before it treats a touch as late.
2. High: when the detector said "unfinished", touches after 0.8 s were ignored. Now watched until max_delay.
3. Medium: with a transcript slower than min_delay, a touch after min_delay didn't hold. Fixed at 1:52: it keeps looking while a final transcript is still to come.
4. High for the write-up: the simulated rates restate their assumptions. Taken off the page (sliders instead), labelled in results/pause.txt and README.
5. Medium: the average hid who pays (45% of finished turns by people who touch after the word). Printed now.
6. Medium: tests renamed and extended (early replies on; findings 1, 2, 8).
7. Low: closing during a hold waited it out. `release()` added, live/run.py uses it.

## Dec 25, 1:45 AM: outside reader on the page, README and summary (sub-agent, about 30 sentences of its own; every bug reproduced)
Fixed, with scripts/try.cjs as the check: "he passes to him" (2, 3) drew 1 passing; a new touch or a phone swipe wiped a finished play for good (Undo now brings it back); Undo then touch wiped everything; Run replayed the old play after the words changed; silent leftovers now get a note; ball choice while adding, Clear and Draw during a replay.
Wording fixed: the 1.1 s figure and its counter-evidence, exact times against order (80/77 clean, 140/146 messy), "level", what the LiveKit timing check covered, synthetic speech, labels.
(Fixed at 4:53: a swipe from the floor scrolls, one from a player draws.) Left at the time: on a phone a swipe that starts on the court is still a drag; the word diagram on a phone scrolls sideways without a sign.

## Dec 25, 2:29 AM: outside reviewer on the word tracking in hold.py and touches.py (sub-agent; all reproduced)
1. High: TouchAgent's own stt_node made LiveKit reopen the speech-to-text on every handoff. Removed: the words now come from LiveKit's own transcript.
2. High: words of a cleared or skipped turn counted for the next one, so it was cut. Same fix.
3. High: release() before a handoff switched the hold off for the rest of the call when the detector sat on the session. Fixed.
4. Medium: a stray "uh" after the last final delayed the answer by 2 s. Fixed.
5. Low: "I think that he" counted as pointing, "these two" as one touch. Fixed (`pointed()`).
agent/test_hold_turns.py covers them; 11 of its first 17 tests failed on the old code.

## Dec 25, 2:38 AM: second outside reviewer, on those fixes, `quick` and bench/turn/calls.py (sub-agent; all reproduced)
1. High: a release() just before the detector was asked got lost, so closing hung for 2 s. Fixed.
2. Medium: `quick` judged old words while a final was still due. Fixed when interims arrive; without interims it needs a quick transcript (README).
3. Medium: building a second agent with the shared log took the log from the one talking. Fixed.
4. Medium: the phone call comparison dropped "yeah" on one side only: 11% became 15%. Fixed everywhere, exclusions stated.

## Dec 25, 3:33 AM: outside reviewer on the first agent/settle.py (sub-agent; all five reproduced with LiveKit's own voice detector)
1. High: booked half a sentence when the agent said "one moment" first: LiveKit feeds the speech-to-text silence in the agent's first 3 s of speech, so the rest had a voice but no words. Any new voice now counts.
2. High: words said while the model was still thinking weren't seen (min_words, interruptions off). Now compared with when the reply was made.
3. High: a transcript 1.7 s late let it through. Same fix as 1.
4. Medium: held, then silence, when the reply wasn't interrupted. The model now gets the new words and speaks.
5. Medium: endless noise kept the tool waiting. Ends after 10 s in a question.
My own find before it: StopResponse is recorded as an empty result without an error, so a model could take it for a booking.

## Dec 25, 3:45 AM: second outside reviewer on agent/settle.py and its write-up (sub-agent; all reproduced)
1. High: a pause of 0.25 s, too short for the voice detector, with a transcript 1 s late still booked half. New final words now count too.
2. High: a noise could stop the reply with no turn after it: silence. The model now tries again after 2.5 s.
3. Medium: in endless noise even a "yes" couldn't get through. Fixed.
4. Low, left and written down: with early replies a cough can cost one needless question; very late words can reach the model twice.
Wording: "a step nobody wanted" became "wrong or incomplete", the page now says a longer pause gets through and that each answer redrew the board.

## Dec 25, 3:53 AM: outside reader on the greeting claim, summary and README (sub-agent, own scripts)
Claim holds (inbound too, a handoff doesn't restart it). Corrected: my min_words tip leaves a lone "yes" unanswered; text-only output and simulations are exempt too; a sentence crossing 3 s loses its beginning. Summary: greeting finding first, three sentences rewritten.

## Dec 25, 4:29 AM: outside reviewer on the first agent/greeting.py and echo_check.py (sub-agent, own scripts; 7 of 8 reproduced)
1. High: a noise across the greeting's end left the caller without an answer. greet() now waits for LiveKit to be idle, 10 s at most.
2. High: the echo filter missed the likeliest echo (the last sentence), and 4. dropped a caller who picked a choice named in the greeting. Filter removed, limit written down.
3. High: hanging up during the greeting started a new reply and held the close for 5 s. Fixed.
5. Medium: a slow transcript of a second turn gave two replies. Fixed (waits 1.5 s for it).
6. Medium: the answer skips on_user_turn_completed. Written down. 7. Medium: speech-to-speech models ignore "uninterruptible". Refused now.
8. Low: "hello?" just before the greeting is answered after it; a voice that just stopped counts as talking over. The second is written down, the first left.
Echo claim narrowed: one voice, very quiet, "cut in" (a real room pauses first), no threshold. Tests added for 1, 3, 4, 5, 7; the reviewer's own script rerun: one answer in every case but the "hello?" one, where an early reply was thrown away.

## Dec 25, 4:37 AM: outside checker of all numbers and of the rewritten greet() (sub-agent, own scripts)
greet(): 1. up to 1.3 s of dead air after the greeting (fixed, test added); 2. a speech-to-speech model set on the agent slipped through (fixed, test); 3. a reply asked for by code during the greeting is answered twice (written down); 4. TalkOver without a voice detector reports 0 (now warns, test); 5. a handoff during the greeting raised (now logged, test).
Numbers: phone call range 23 to 39, 62 tests on 1.8.13 (rerun), "asked every time" for pictures without numbers, warm-up times now counted from the start of the greeting, second setting named on the page. Everything else matched results/.
My own check after that (4:46 AM, bench/echo_words.py): faint echo is still words to Whisper, so greet() now comes with the condition that echo is removed first.
