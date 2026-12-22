# Overnight 2026-12-21: Drop In

GitHub was read-only during the night, so this folder was committed afterwards from the night's working copy.

## Candidates
Drop In was picked from six candidates, scored 1 to 5 on value, fit with feedback, ambition and whether the result can be checked: 4, 5, 4, 5, total 18. It follows the brief's Walzr inspiration and FlowingData's Dec 2 post on Heatcheck. The other five are left out here.

## Pick
Existing sites (Heatcheck, worthwatch, inpredictable) rate whole games. In what I read, none says WHEN to start. An NBA replay is well over two hours. Drop In answers: "I have 30 minutes. Which game, and where do I press play?" without giving away the result.

## Spec
- **User:** someone who loves watching basketball and has less than a full game's time.
- **Data:** ESPN play-by-play from sportsdataverse releases, seasons 2021-22 to 2026-27 (this season through Dec 20). Each play has a wall clock, so positions are in real minutes since tip, not game clock.
- **Method:** our own win probability model; drama = how far win probability moves; a start point per game and time budget.

### Two modes (decided after the challenge)
- **Start here, watch to the end** (default): the latest start that still catches a set share of the game's drama, and the best start for a time budget. Never stops before the finish.
- **Best stretch:** any window of N minutes. Separate mode, says plainly that it may skip the ending.

### Acceptance criteria (revised)
1. Win probability model trained on 2021-22 to 2024-25 only, settings chosen on 2025-26, this season scored once. Brier and log loss against two baselines (margin/time; pre-game spread only). Calibration by decile with game-clustered intervals, and separately for the last 2 minutes.
2. Headline test: how much does a per-game start gain over "just watch the last N minutes", and in what share of games is it worth having? **Worth having = 10 or more points of the game's drama, in a game above that season's median drama.** Budgets 10/20/30/45/60 minutes, in real minutes and with breaks removed, share and absolute drama side by side, close games and others apart, bootstrap by game. If the gain is trivial the page leads with the exceptions.
3. Windows also graded on things the model never sees: lead changes, ties, clutch time within 5 points, late go-ahead baskets. A second, simpler win probability model must agree on the start (median gap reported).
4. Spoilers: (a) default page text and list data hold no score, winner, margin or overtime (test); (b) a classifier given everything visible before reveal may beat pre-game information by at most 0.05 AUC on winner and on overtime. Closeness leaks by design and the page says so; coarse tiers and date order limit it.
5. Wall clock go/no-go: coverage by season, plausible game lengths, halftime gaps, timestamps going backwards. Failing games left out and counted. The page gives the game clock first, minutes second.
6. Interactive page works at desktop and phone width, by keyboard, no console errors, with a blind 5-game rating card to check the drama score against your own taste.

### What the challenge changed
A sub-agent argued against the first draft. Taken: the hindsight window is the product, so the test is now its gain over "last N minutes" with a threshold set beforehand (1); model-free grading (2); a leak classifier with a pass mark (3); watch-to-the-end as default (4); absolute drama and close/other split (5); wall clock go/no-go first and breaks-removed minutes from the start (6); clustered calibration (7); compute criterion 2 before building the page, and the rating card (8). Not taken: Elo, since the data has a pre-game spread for every game; it is used only as a model input and never shown.

### Demo in the morning
Pick "30 min" and see this season's best drop-ins, start times and a season-wide strip of every game; reveal one.

### Out of scope
Video, accounts, live data, hosting, betting advice of any kind.

### Milestones
1. Load, clean, check wall clock. 2. Win probability model and calibration. 3. Drama, windows, rules, held-out numbers. 4. Page. 5. Spoiler tests and leak measure. 6. Robustness: second drama measure (KL), replay with breaks removed.

### Risks
- Replays cut or keep breaks, so wall-clock offsets drift: give the game clock as the main instruction and minutes as a guide.
- Drama as win probability movement is a definition, not a measurement of fun; no fan ratings available offline.
- A list of "good endings" tells you the game was close.
- "Watch the end" may win trivially. If so, say so: that is the finding.

## Changed by the numbers (11:23 PM run)
Criterion 2 was meant to be checked before the page was built. The first page was started off a +24% gain; the follow-up check showed about nine tenths of that comes from choosing WHICH game, and only +2% (range 1 to 4) from choosing WHERE to start. The page now says so in its heading, and leads with a question the data answers well and that also works live:

- **Is it still a game?** Given a lead and the time left, how often was the game within 3 points in the last 3 minutes or overtime (also: lead erased, comeback win). Fit on five seasons, checked on this one.
- Added criterion 7: that chart is off by at most 3 points in each fifth of its range on this season's games, by game-clustered interval, and beats a flat base rate.
- Criterion 4b fails on overtime: start labels lift overtime guessing from chance to 0.76 AUC (winner 0.74 to 0.77, passes at the point estimate; the interval of the lift reaches 0.066). In plain terms, 7% of recommended games went to overtime against 4% of all. An exact start minute is far worse (0.98 for the best-30-minute start), so the page names quarters only. Stated on the page.

## Added in the 1:17 AM run
Two questions the page raised but didn't answer: is any team an exception to the rule, and what brings you back after you switch off? Both are measured on the same split: choose on 2021-25, score on the seasons since.

## Added in the 2:17 AM run
The page said "this page can't ring your phone". ring.py is the answer: the same idea as a program to run on a laptop during a live game. Done means: it follows a real night's games through its own web requests, never shows a score, says so when it can't see the game, and its catch rate is measured on seasons its settings weren't chosen on.


## Added in the 3:17 AM run
Queue item 3 asked whether a ring should be a phone call. call.py is a working prototype so it can be judged rather than imagined. Done means: every ring ends with a person hearing it or a pop-up; no score is ever said; a call goes through a real LiveKit server end to end; what it mishears never silences the night by itself.
