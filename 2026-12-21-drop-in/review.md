# Review 1 (11:23 PM run, fresh sub-agent)
Verdict: would accept "Is it still a game?"; would not accept "the start barely matters" or the data file as first written.

| # | Severity | Finding | What was done |
| --- | --- | --- | --- |
| 1 | High | "The start barely matters" overreached | Heading now compares game choice with start choice; the page adds what an exact start would add (3 to 7% when watching to the finish) |
| 2 | High | list.json shipped ranks that gave away overtime (0.97 AUC) | Ranks removed; only one pick per team and setting from the last 7 days ships; test added |
| 3 | Medium | +24% grades picks with the score that made them | Said on the page, with clutch minutes beside it (+4% with an hour, +24% with 30 minutes) |
| 4 | Medium | Tests missed deliberately broken labels | Labels moved to dropin/still.py with 10 hand-made games; breaking the 3-point rule now fails |
| 5 | Medium | One final score wrong in the play-by-play | Finals checked against box scores; 1 corrected; the build stops if they disagree on the winner |
| 6 | Medium | Hardcoded claims would go stale | Computed on export |
| 7 | Medium | Sample count ignored who was ahead | Counts per group |
| 8 | Medium | Slider and button names for screen readers | Fixed; the wall points to the list |
| 9 | Low | Hovering moved the sliders | Press or drag only |
| 10 | Low | "Every game" | Says 2 are missing |
| 11 | Low | Favorite model looked off for small leads | Not confirmed: the review compared all favorites with the 7-point-favorite chart. By group, all 24 intervals include zero |
| 12 | Low | "1 points", faint bars | Fixed |

Confirmed by its own code: labels (320,727 rows), +24.0% and +2.4%, 17% at 14 up with 10 left, 3 of 211, and no leakage from this season. Letting average minutes vary widens the first interval from 21-28% to 19-30%.

# Review 2 (12:17 AM run, fresh sub-agent, new parts only)
| # | Severity | Finding | What was done |
| --- | --- | --- | --- |
| 1 | High | "It never got close again" was false for 30 of 172 games (close earlier, not late) | Says "It wasn't close at the end", adds "from behind" |
| 2 | High | The rule's line in the round kept nearly every game, so it looked like a win | Removed |
| 3 | High | Parser misread "3 minutes into the 4th", "left in the half", "was up 20, now 5" | 13 wrong readings fixed and tested |
| 4 | Medium | "Tilted toward closer calls" barely true (28% against 26%) | Reworded with both numbers |
| 5 | Medium | Playoff sentence read as a forecast | Now says the playoffs are part of the data, counted by game |
| 6 | Medium | The rule's cost was missing | Page says it misses 15% of close finishes |
| 7 | Low | 1 in 14 was double rounding | Raw counts: 1 in 15 |
| 8 | Low | James comparison mixed seasons | Same games for both, long-run count named separately |
| 9 | Low | Rule had no halftime limit in its big sentence | Added |
| 10 | Low | 26 minutes is a mean over games where it fires | Wording already says so |
| 11 | Medium | Screen reader flow | Buttons now describe the outcome and situation; the lead's path has a text version. Not tested with a real screen reader |
| 12 | Low | Odds comparison empty when all games are kept | Hidden then |
| 13 | Low | "About as much" about overtime | "Slightly more" |

Reproduced with its own code: every figure in rule.json, all 240 moments with no mismatches, 405 playoff games.

# Review 3 (12:17 AM run, fresh sub-agent, whole page as a first-time visitor)
| # | Severity | Finding | What was done |
| --- | --- | --- | --- |
| 1 | High | Dictation repair broke "down 12, 10 left" (456 of 1,140 typed cases) | Repair no longer joins a lead and a time; falls back to the plain reading; grid test added |
| 2 | High | It also broke "Q3 101-90, 4:12 left" | Same |
| 3 | High | "When it said about 6%" beside an 18% answer | One sentence for the whole chart, computed: within 2 points in every range |
| 4 | Medium | "2nd half", "3Q", "fav" misread | Fixed and tested |
| 5 | Medium | No verdict at the top | Verdict line added; the line on the map is labelled |
| 6, 7 | Medium | Dead controls when a data file fails | Disabled, with a message; every file checked |
| 8 | Medium | Broken saved values gave "NaN of NaN" | Values checked on load |
| 9 | Medium | Map moved while in use on desktop | Pinned to the top |
| 10 | Medium | Two meanings of underdog | Each is spelled out where used: about 7 points for the chart, 5 or more for the rule |
| 11 | Medium | Order, length, jargon | Reordered, trimmed, most suggested wordings used |
| 12 | Low | Playoffs "look the same" too strong | Now "about as often" |
| 13, 14 | Low | Label contrast on the map, chips off screen on phones | Halo behind labels; chips wrap |

Confirmed by its own code: the dotted line separates exactly the right cells (1,364 checked, no mismatches), and every other number on the page matches its file.

# Review 4 (1:17 AM run, fresh sub-agent, team section only)
Rebuilt all 6,625 rows from the plays: team, minute, lead and spread match; every displayed count matches; a second kind of model gives the same story.
| # | Severity | Finding | What was done |
| --- | --- | --- | --- |
| 1 | High | "Differences of 4 points" would be read as a gap between two teams; one odd team is easy to miss (+15 every season found 36% of the time) | Reworded, limits stated, six-season average shown per team |
| 2 | High | "Come back" means close, not won; wins repeat slightly (next-season correlation 0.17, 0.02 to 0.32) | Defined on the page; the wins result is disclosed |
| 3 | Medium | Top five a year later is weaker evidence than it looks | Kept as the picture; the spread test (p 0.78) carries the claim |
| 4 | Medium | Better teams do come back more; the odds already hold that | Said on the page: 52% against 20% |
| 5 | Medium | Top five named only inside the picture | Named in the text |
| 6-9 | Low | Label overlap, partial season as the first step, "so far" missing, team cleared by the button | First three fixed (labels can still touch on a phone); the button still clears the team on purpose |
| 10 | Low | Odds run 5 points low when big favorites trail | Not changed; slightly flatters strong teams |

Caught before the review by this run: the first version averaged every 8+ point moment in a game, which favors short-lived leads and made every team look about 6 points better than its odds. Now one moment per game, the first.

# Review 5 (1:17 AM run, fresh sub-agent, call-back section)
Every count in the first version reproduced with its own code.
| # | Severity | Finding | What was done |
| --- | --- | --- | --- |
| 1 | High | Headline assumed instant scores; the 8 for late scores was picked on the test games with one lucky offset | Redone: late scores throughout, lead chosen on 2021-25, 8 offsets averaged |
| 2 | High | The watcher trusted every score, rang once only, lost its state on restart, missed overtime after a feed gap | All fixed, one test each |
| 3 | Medium | "2%" needs its comparison | Says "instead of 15%", with 73 of 88 beside it |
| 4, 5 | Medium | "5 minutes to spare" counted caught games only; many rings come late | Sentence removed; the ring's cost in minutes is given |
| 6 | Medium | Missing: comeback wins, how many rings, cost | All added |
| 7 | Medium | Garbled wording, "close" undefined | Rewritten |
| 8 | Low | Replays start far down on a phone | Link near the top; the exception paragraph is folded |
| 9 | Low | Two slightly different totals for close finishes (568 and 572) | One definition, 572 |

# Review 6 (1:17 AM run, fresh sub-agent: plan table and a cold read of the whole page)
Table reproduced with its own replay. "Add 7, ring at 8" against "add 9, no ring": 1.65 more free minutes a game (1.38 to 1.91), 3.0 points fewer close finishes missed (0.9 to 4.9); same direction in all six seasons, though two single seasons can't rule out no difference in misses.
| # | Severity | Finding | What was done |
| --- | --- | --- | --- |
| 1 | High | "Down 10 with 2:30 left" was rounded to 3 minutes and got the wrong verdict | The verdict uses the typed time; tests added |
| 2 | Medium | "Add 9, ring at 8" left out of the table | Added as the choice for people who hate missing one |
| 3 | Medium | 26 minutes and 20 minutes looked contradictory | Column says "averaged over all games"; stricter rule reworded |
| 4 | Medium | "Add 9" had two meanings | Table note says the same number every time, whoever leads |
| 5 | Medium | The cost of a ring is a median | Average added |
| 6 | Medium | Phone labels beside the wrong dots in the team chart | New placement, lines from dot to label |
| 7 | Low | Wording, a stale answer after an error, "Only 0 of them" | Fixed. "Back to" button after choosing a team left as is |

# Reviews 7, 8 and 9 (2:17 AM run, three fresh sub-agents, ring.py)
| # | Severity | Finding | What was done |
| --- | --- | --- | --- |
| 1 | High | Turned off before tip-off or in the first half: rang within a minute, then often stayed silent for the finish | Rewritten. Leaving before halftime gives one call for the last 6 minutes; the lead re-arms at 13 |
| 2 | High | A cut-off reply from the server crashed it mid-game | Counted as a failed look |
| 3 | High | "nets" matched Hornets, "GSW" and "NYK" found nothing | Whole words, a table of other abbreviations |
| 4 | High | Started late in a close game: silent to the end | It says so at once |
| 5 | High | Overtime call blocked by a recent ring, then came mid-overtime | At the first look at overtime, or not at all if it rang in the last 3 minutes |
| 6 | High | Slept through the finish and the first look after waking failed: nothing said | The sleep is remembered until a good look |
| 7 | Medium | Wrong clock text at quarter edges; off and on alternating at a lead of 8 | Fixed |
| 8 | Medium | Frozen feed noticed too late; one false "final" ended it | 12 looks in play, 35 at breaks; the end must be said twice |
| 9 | Medium | Around midnight it could follow the wrong day's game | Checks the other day's page, says so if it couldn't |
| 10 | Medium | Review 9: "new york" could follow New Orleans, "la clippers" the Lakers | A fixed table of the 30 teams; anything else is refused with a question |
| 11 | Medium | Review 9: a live game could be on today's page when the first page shows tomorrow's | Both days are searched for a live game |
| 12 | Low | Review 9: recovery before tip-off not announced; a missing team abbreviation crashed it | Fixed |
| 13 | Low | A wrong score at the very first look can still ring | Left as is: a second look would delay the "says so at once" start |
Review 9 simulated 66,904 random games (outages, sleeps, typos, false finals): no missed finish, no leak of a score or leader, no crash, always ended.
Found by this run: the replay ignored a ring at the moment of leaving, so the rule-of-7 row read 71 of 88; it is 76.
Not verified: the live ESPN feed (blocked from here; field names and a live reading were checked against a public capture), a real Mac pop-up, when ESPN's page turns to the next day.
The second reviewer reproduced 562 of 568 and 55% with its own code, on the version just before the last fixes; the replay gives the same after them.


## Review 10 (3:17 AM run): call.py, by a fresh sub-agent reading LiveKit's source
12 findings, all acted on: (1) call-backs died because the room closes 20 s after the phone leaves; reproduced on the local server (45 s wait: no second call), fixed with create_room and departure_timeout, then passed with the same wait. (2) failures after dispatch were silent: now a pop-up unless a person heard the alert. (3) "let me mute the TV" silenced the night. (4) a second ring could dial after "stop". (5) "I can't take this call" was treated as voicemail. (6) a slow hello skipped the alert. (7) no hard limit on call length: max_call_duration 90 s added. (8) a third call-back was promised and not made. (9) misheard waiting times and call-backs nobody asked for. (10) stale lock file: now flock. (11) server defaults that refuse calls at 70% CPU. (12) exit codes and clean-up.
Found by running it: the turn hook's argument name; no interruptions in the first 3 seconds (aec_warmup_duration); a call that ended fast made the sender think nobody took it, giving two pop-ups.
Not fixed: a call declined on many phones goes to voicemail and so brings one more call. No Windows (flock).

## Review 11 (3:17 AM run): call.py again, second fresh sub-agent
7 findings. Six fixed: (1) on LiveKit Cloud the client re-sends a timed-out dial up to 3 times, so failover is off for dialling; (2) "stop calling" said while hanging up was lost, now caught and tested on the server; (3) a failed voice service counted as told, now needs real sound; (4) "can't talk" before the alert counted as told; (5) a network error at hang-up could drop the mute; (6) clean-up could outlast ring.py's 30 seconds. (7) Ctrl+C while a call-back waits is slow: written in the help, not changed.
Found while re-running it for real: the server never offers a job to an agent that reports load 1.0 and asks only once (measured 0 of 8 against 8 of 8), so call.py reports 0. A room that had already closed read as "nobody took it" and gave a second pop-up: fixed, then 5 rings gave 5 pop-ups.

## Review 12 (4:17 AM run): --save, replay_saved.py, room_closes.py, by a fresh sub-agent
8 findings, all fixed: (1) room_closes.py on a real project wakes any agent without an agent_name: said at the top. (2) Ctrl+C left rooms behind: they are now deleted, checked on the server. (3) an unreachable server gave a traceback: now a line per case and exit 1. (4) to (6) the replay ignored --at, --watch, sleeps, failed first looks, the midnight page change and second runs: the file now starts each run with its settings and holds one line per look, and the replay runs ring.py's own loop on it. (7) the odd shapes most worth keeping weren't kept. (8) saving to a pipe could hang the ring: only ordinary files are accepted, and a look is saved after it has been acted on. Older bug found on the way: a period of Infinity crashed ring.py.
Ten awkward nights (sleep, midnight, outages, --watch, --at 5 and 12) now replay word for word in the tests. A stalled network drive could still delay a ring.

## Review 13 (4:17 AM run): the burst finding, by a second fresh sub-agent with its own script
Confirmed: 2, 5, 2, 2, 2 of 5 calls, each 2 with exactly 3 "not available" answers. It added the two-agent numbers. Fixed: the warm-process advice was too strong, the load estimate was described wrongly, the "2, 2, 2" looked more certain than it is, burst.py ran on a mistyped option and didn't check that its agent was there.

## Final check (5:17 AM run), by the run itself
Three small faults, all fixed: one number rounded two ways (15% and 16%), "by 0" for a team that never led, and a spoiler check that tripped on harmless text such as "won't" and season names. The burst finding was repeated on another machine and the warm-process advice made exact. No known faults left; the untested parts are listed in the README under Limits.
