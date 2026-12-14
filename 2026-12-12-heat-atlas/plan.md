# Overnight 2026-12-12: Heat Atlas (plan)

GITHUB READ-ONLY night: no add_repo tool in this run, so the public clone of overnight-builds was read
(brief.md, AGENTS.md, README, ops feedback.md and log.md, past folders) and the work lives in this
private artifact. Night date: 2026-12-12 (first run 11:23 PM PST).

## Candidates (scored 1-5: value / fit with feedback / ambition / checkable)

| # | Candidate | Source | Value | Fit | Ambition | Check | Total |
|---|---|---|---|---|---|---|---|
| 1 | **Heat Atlas**: an interactive Scoville map of ~50 real chili peppers (log scale, species, origin, flavor) plus a sauce heat estimator that reads a Hot Sauce Tracker recipe or JSON file and places the sauce on the map next to well-known sauces | Hot Sauce Tracker (repo, merged PR #2), Walzr inspiration in brief.md, Dec 11 feedback ("interactive data ... good visualization") | 4 | 5 | 4 | 5 | 18 |
| 2 | New voice agent SDK compared with LiveKit Agents (e.g. Pipecat), same toy agent in both, latency/DX notes | Ideas Doc (Dec 11 feedback list), Onur's work | 5 | 5 | 4 | 2 (no API keys or audio in a scheduled run) | 16 |
| 3 | AI "software factory" simulator: planner/builder/tester agents as a visual pipeline with a replayable log | Ideas Doc | 3 | 4 | 5 | 2 (no model access here) | 14 |
| 4 | Clip factory: turn a long transcript into ranked short-clip candidates (heuristics, timestamps) | Ideas Doc (Dec 10 conversation) | 3 | 4 | 3 | 3 | 13 |
| 5 | Interview story bank to practice deck (flashcards with timer) | artifact "Interview story bank (drafts)" | 3 | 2 | 2 | 4 | 11 |
| 6 | Football (soccer) games data viz from the football-games repo | repo list | 3 | 3 | 3 | 3 | 12 |

Rotation: last two nights were voice agents (Dec 11) and basketball (Dec 10). Hot sauce was Dec 8
(a tracker, not a data project), so a data/visual piece on the same hobby is new ground and builds
on something Onur already uses (hotsauce domain in DEPLOY.md).

## Pick: Heat Atlas

Why: it is the most checkable idea that matches Onur's newest ask (curious, interactive, real data
with strong visuals, Walzr style), it extends a merged build instead of repeating it, and it needs
no keys, audio or model access, so the whole night goes into making it good. Candidate 2 stays the
best idea for a night when the run can reach GitHub and a model; noted for the morning report.

## Spec

**Problem.** Onur makes fermented hot sauce (3 batches so far) and plans recipes by feel; the
tracker stores a 1-5 "heat" guess. There is no way to see how hot a recipe will actually be, or how
it compares with peppers and sauces they know.

**Who.** Onur planning the next batch; anyone curious about chili heat.

**Done means (acceptance criteria):**
1. A dataset of at least 45 peppers, each with SHU low/high, species, origin and a flavor note, every
   row tied to a listed source; values checked against at least two sources.
2. An interactive log-scale "heat ladder" chart: hover/tap shows the pepper card; filters by species
   and search; works at 360 px and in dark mode.
3. A blend estimator: pick peppers and grams (plus non-pepper grams, salt, vinegar), get the
   estimated sauce SHU range with the formula shown; tested against hand-worked cases.
4. Import: paste or open a Hot Sauce Tracker JSON file (or use the seed recipe) and see each recipe
   placed on the ladder, with ingredient names matched to peppers (unmatched shown, never guessed
   silently).
5. A reference row of well-known sauces with published SHU (sourced), so a recipe can be read as
   "hotter than X, milder than Y".
6. Script tests (jsdom) pass for the data checks, the math and the page rendering.

**Morning demo.** Open the artifact, hover the ladder, load the seed "Red fresno and carrot" recipe,
swap 40 g habanero for 40 g ghost pepper and watch the sauce move up past known sauces.

**Out of scope.** Lab-grade capsaicin chemistry, buying links, any change to the tracker repo or its
server, publishing anything.

## Milestones (one run each)
1. 11:23 PM: pick, plan, challenge; start data research.
2. 12:17 AM: finish dataset (peppers + reference sauces) with sources; data tests.
3. 1:17 AM: ladder chart + pepper cards + filters (first working page by ~1:30).
4. 2:17 AM: blend estimator + tracker import + math tests.
5. 3:17-4:17 AM: REVIEW (outside-reviewer pass, jsdom render), FIX, deepen (better visuals,
   capsaicin dilution notes, fresh vs dried factor).
6. 5:17 AM: FINISH: README, summary-draft, final publish.

## Test plan
- Node + jsdom (install to /tmp). Tests: every pepper has low<=high and a source id that exists;
  blend math on 3 hand cases; import of the tracker seed JSON; page renders with no errors at load,
  ladder has one mark per pepper, estimator updates on input.

## Risks
- SHU numbers differ a lot between sources: show ranges, cite, and say the sauce number is an estimate.
- Heat of a fresh pod varies with growing conditions; the estimate is a band, not a point.
- No browser for screenshots in this container (seen on Night 6): rely on jsdom and careful CSS.
- Name matching for imported ingredients: use an alias table and show unmatched names.

## Challenge (staff engineer reread) and changes
- "A Scoville chart exists everywhere": true, so the value must be the estimator tied to Onur's own
  recipes and the "between sauce X and Y" read. Moved the estimator and import into the core criteria
  (3, 4) instead of extras.
- "Dilution math is naive": mass-weighted SHU of fresh peppers over total mash mass is the standard
  back-of-envelope; it ignores capsaicin variance and vinegar volume. Added: show the formula, include
  vinegar/water in total mass, show a low-high band, and say it is an estimate.
- "Criteria must be checkable": each criterion maps to a test or a visible element.
- Added risk on missing browser; kept scope to one page.

## Spec change (run 1, after review 1)
- The estimator's fresh-pod factor is now a visible control. Default 0.6, fitted to Huy Fong Sriracha's label (82.3%
  red jalapeño, published 2,200 SHU); the scale's dry-mass definition (0.1) is the other choice. Reason: at 0.1 the
  model reads Sriracha 3-11x low (research.md, back-test). Acceptance criterion 3 now includes "a back-test against at
  least one bottled sauce with a published pepper share, shown on the page".
