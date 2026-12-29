# Review 1 (11:23 PM run, a fresh reader with only the folder and the data)
Verdict: no leak between training and test, Messi's place holds, but some claims were too wide.

| Finding | Done |
| --- | --- |
| 63% covers only completed passes with a clear receiver; every completed pass gives 59.5%; long passes far worse | Page says both. Rechecked by our own run (choice.txt) |
| "Only sees positions" was false: the carry, the ball's origin and time on the ball are inputs too (positions alone 58%) | Wording fixed, time on the ball now shown to the player |
| The view was cut to include where the pass ended, which hinted at the answer in about 50 of 390 moments | View now uses only what the player can see |
| Exact ranks too precise | Ranges shown (Messi 3rd to 19th, Kroos 1st to 28th) |
| Could be pass length or teammates off camera | Checked: length no; camera partly for Messi. Said on the page |
| "More than luck" retested every round | Cut-off 0.01, direction from the same count |
| Enter mid-drag crashed; gallery from the summary lost the summary; replay over move mode; zoom could stick; arrow keys taken page-wide | Fixed; first two have browser tests |
| StatsBomb logo missing | Open. Needed before anything is public |

Found while fixing: export.py overwrote the cross-checked reader table with an older single-split one, which dropped Messi. Fixed, with a test.

# Review 2 (12:17 AM run, a fresh sceptic with the code, the data and the new claims)
Verdict: the three new claims (forward surplus, arrival, dartboards) survive. No leak, no mirrored directions, no bug beyond the first row.

| Finding | Done |
| --- | --- |
| Chart zero was off: the expectation comes from completed passes and cut-out ones are mostly forward, so the average player sat +3.0 right and +2.8 up | Both axes now measured from the average player. Kroos +10.1 and +6.1 (was +13.1 and +8.8) |
| "Widest margin" is a point estimate: first in 75 to 80% of redraws, second to Daley Blind on a narrower idea of forward | Page names Blind as close |
| Euro 2024 does much of the work: +16.2 there, +8.0 in the other matches | Said on the page |
| "When the picture says don't" too strong: the chosen passes had 88% odds on average | Reworded |
| Part of the extra arrival would go to anyone passing at that length and place | Chart uses the average player as zero; the page doesn't claim Kroos is first on arrival |
| About one numbered dartboard cell in eight would be luck | Said under the board |
| Kroos also drops with most teammates in view, 3rd to 6th | Said next to Messi's drop |

Failed attacks: camera view, dropped receivers, score, role, team, calibration.

# Review 3 (1:17 AM run, a first-time player at 1440 and 1280 px, 12 findings)
Fixed: the summary could show a rearranged pitch; a second guess hidden under the machine's ring; the gallery's square had no sentence; the machine's reason named something no longer drawn; surnames cut wrong (De Paul, Di Maria); too many rings and arrows (second guesses are rings only, the rest of the attack fades); a defender is named only when taking them away changes the machine's pick; buttons moved when text arrived; moving players now rings whom the machine would pick; keepers' colours explained; players run with the ball in the replay, with names; the summary leads with your best read and puts it on the pitch.
Not done: a reward before 40 moments (too few to say anything true).

# Review 4 (same run, a sceptic on the team claim)
Verdict: code and numbers right (all 417 matches rebuilt from raw events, 0 mismatches), wording too strong.
| Finding | Done |
| --- | --- |
| Only about a fifth of the surprise gap in half a match is real, so "coin toss" overclaims | "No sign that", with the noise said under the chart; our own run gives the same share |
| Counting cut-out passes too, surprise looks worse (44%), explained by losing the ball | Page says "completed passes" |
| "Adds nothing to plain completion" can't be shown, the two move together (0.81) | Reworded |
| Allowing for ball share may take away part of boldness's own cost | Said on the page |
| The interval was described wrongly | Reworded |
| Completion's 65% is about 60% in tournaments alone | Said on the page |
| Teams repeat; no single club drives it (47 to 49% leaving each out) | Noted here |

# Review 5 (same run, a first-time player on a phone; won 11 to 8)
Fixed: runners' names landed on other players' numbers and the same player stood on the pitch twice (the frozen picture now fades while the ball moves on); after a guess only attacks that end in a shot play on, in about three seconds; a moment opened from the summary goes back to it; a new round starts at the top; "the thin pink line"; numbers keep out of the marked square; summary cut from seven sentences to about four; the team section leads with bars against a coin flip.
Not done: another colour for "what put it off". Pink is everything about the machine.

# Review 6 (same run, a bug hunt on interruptions, reloads and the keyboard)
Six reproduced, six fixed, each with a check in tests/edges.js: the summary stayed faded after leaving a replay; two gallery passes in a row lost the summary; Enter on a link also played the game; the keyboard lost its place when buttons were redrawn; "best round yet" on a worse go at the same eight; a reload lost the round (it is now kept in this browser, and today's eight only on its own day).
Fine: next, move, gallery and set changes in mid-replay; rotating; blocked storage; reduced motion; the team chart.

# Review 7 (2:17 AM run, a sceptic on the new two-player mode, plus one round played from pictures)
The first pick never leaks: every possible first pick gave the same picture and text for the second player.
Fixed, each checked in tests/pair.js or by eye: answers learned with a friend could be cashed in alone (best 16 at today's eight); the close-up glided out from where the first player had tapped; a double tap on the guess pressed the button that replaced it (alone too); switching modes threw the round away (each mode now keeps its own); pink never explained in some rounds; a reload lost the way back to the summary; keyboard focus lost after locking in; a stale spoken label. Also: names in their colour, "Lock it in, show the pass", a white "Goal!", rounds won over a sitting.
Own mistake caught: the first search for a rule of thumb counted level teammates as right, so "clearest lane" looked like 50%. Tied teammates now share the credit, it is 40%, and another rule won.
Not done: a separate hand-over screen. Nothing shows between the turns, so it would only add a tap.

# Review 8 (same run, a sceptic on the rule of thumb)
Verdict: 50% holds (49.4 to 50.8 by match), no leak, same for men and women, and across ball speeds of 10 to 24 and running speeds of 5 to 9 yards a second.
| Finding | Done |
| --- | --- |
| "Don't look for the free player" was wrong: raw space fails mostly on distance. Within 25 yards it gets 41%, and space for the distance, nobody behind the run, does as well as the rule | Heading and text changed, a bar added, our own run gives the same |
| 47% with 0.3 s of error is a simulation, and optimistic if long passes are harder to judge | Said on the page |
| The run adds only 1.7 points | Noted here |

# Review 9 (same run, a first look at everything, by a soccer fan and engineer; a model reading screenshots)
Fixed: the hint read slowly and hid that a faded teammate can still be right (reworded, highest number in yellow); "You beat it to 2" above three won rows (now counts what the list shows); "You expect safety more often" from eight moments (now needs 24); "never saw coming" for passes at 3 to 5% (now "barely"); the Kroos heading; the rule's lower score on the game's moments now beside the claim; headings no longer stick to the top edge; the simulation sentence moved to the README.
Not done: moving "Play from" and "Play with a friend" to the end of the round, since they'd be hard to find there; dropping the match chart.

# Review 10 (3:17 AM run, a bug hunt on racing the clock; 15 findings, all but two reproduced)
Fixed, most with a check in tests/clock.js: after a reload the summary's clock button did the opposite of what it said; an open help panel stopped the clock for the whole round (it now closes with each guess); Enter right after a guess skipped the answer; starting from the keyboard left focus on the button; picks being played when time runs out was never said; today's eight could be raced after seeing the answers; a gallery pass refilled the clock; a double click turned it off again; the next moment on a phone could start scrolled off; the clock was lost through a two-player round; "too" when only one guess was made.
Also fixed later in the run: a phone held sideways now gets the pitch beside the words, with the button always in view (tests/sideways.js).
Not done: the clock runs while the desktop picker is open; a reload refills it (it's your own game).
Own finds: a tap in the instant the replay changed the text could be lost, because the buttons were redrawn (they now stay).

# Review 11 (same run, a sceptic on time on the ball)
Verdict: the drop after two seconds survives every control tried (position, score, play pattern, sex, player, match, equal training weight). The first version's "first time" bucket was wrong, and it had been saved to the page for some minutes.
| Finding | Done |
| --- | --- |
| "Seconds held" was 0 whenever no carry was logged: loose balls won, headers, and a second spent standing still. True first-time passes are easy to read (68%), not hard (56%) | Time now counted from the ball's arrival in the raw events (on_ball in data.py); balls won and headers left out of the chart |
| The same number made the game say "Playing it first time" when it wasn't, in 56 of 583 moments | Fixed, those now say how long, or that the ball has only just come loose |
| "The longer, the harder": flat after about five seconds, and easy passes may just go sooner | Reworded |
| The mislabelled clock was also a control in the hardest-to-read ranking | Redone with the right one (held_players.py): the two rankings agree at 0.999, Kroos stays 2nd and Messi 5th, no player moves more than 4 places. Page unchanged |

# Review 12 (same run, an editor reading the whole page against the results files)
Every number traced matched. Fixed: the rule's heading named a weaker rule; the rule in two plain steps; 65% is a share of passes, not a count; the bold chart's upright axis is against the average player; why Kroos has two forward numbers; the 9 points aren't matched like for like, now said; 7.5 points now next to the most possible and to always choosing the nearest; a label off the yellow arrow.
The two hardest-to-read pictures now share a scale on a phone, and names in the bold chart no longer cross an axis line.

# Review 13 (4:17 AM run, a bug hunt on the run into the freeze; 8 reproduced)
Fixed, each with a check in tests/runup.js unless noted: Enter to skip a replay locked in the guess; replaying during the zoom left the view stuck part-way; replaying while zoomed in could hide the ball (it now goes back to the whole pitch); only arrows skipped, now Enter, Space and Escape too; a run played off screen or behind an open panel was lost (it now waits). By eye or by the data: teammates we couldn't trace stood still and faded, and the receiver was among them a little more often than chance (6.9% against 4.8%), so moments with one get no run-up (325 of 583 keep it); the ball reached the passer's spot before the passer did.
Not done: with the hint on, its numbers vanish during a replay while the text stays.
