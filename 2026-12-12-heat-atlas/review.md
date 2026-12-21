# Review 1 (outside-reviewer sub-agent, 2026-12-12 ~11:40 PM, given plan.md + code only)

Verdict: not yet acceptable to a demanding expert. UI solid, formula applied correctly; three things undercut the core
claims. Tests at review time: calc 11/11, page 19/19.

## High
- H1 Matcher: plurals fail ("jalapeños", "habaneros", "serranos", "Fresnos"), "bird's-eye", "7pot", "chile pequín" fail;
  false hits "Thai basil", "carolina gold rice", "limon juice". Fix: optional s/es, NFD accent strip, hyphen to space,
  no bare one-word aliases (thai, carolina, limon, naga, scorpion) unless next to a chili word; show "matched as X".
- H2 Form from the name: "ghost pepper flakes", "dried cayenne" counted fresh (9x low); "chipotle in adobo" counted dried
  (too high). Fix: dried/flakes/powder/ground -> dried; adobo/canned/pickled -> fresh.
- H3 Never back-tested against sauces: Sriracha (~60% red jalapeño, reviewer's assumption) comes out ~150-480 SHU vs a
  published 2,200. Fix: back-test Sriracha, Tabasco, Frank's from rough ingredient shares, show the error, calibrate or
  widen the band, and word the comparison accordingly.

## Medium
- M1 Species chip: clicking a pressed chip solos it (fights aria-pressed). Plain toggle + "All" chip.
- M2 Renaming an auto-matched row keeps the old pepper. Track auto-set and re-match on rename.
- M3 Brine salt: use produce x salt% for brine (salt water is poured off).
- M4 between() compares the band's middle; say "around X to Y" when the band spans several sauces.
- M5 Data: Rocoto 12-30k (often 30-100k); Mirasol 5-10k (often 2.5-5k; Peru's aji mirasol is C. baccatum); Pequin 50-100k
  (often 30-60k); Sugar Rush Peach bred in the UK from Peruvian seed; Tabasco sauce McIlhenny 2,500-5,000; Valentina black
  often 2,100. Each needs a source opened before changing.
- M6 File import: input not reset (same file can't reload), old list stays after a failed load, top-level array rejected.

## Low
- L1 54 tab stops, 24 px rows: roving tabindex, taller rows on touch. L2 light-dark() fallback colours.
- L3 360 px track unverified. L4 slice imported names to 80 chars. L5 heat 0 shows "1 of 5". L6 Google Fonts external.
- L7 Label "listed SHU is dry basis" as the assumption it is in the method section.
- Criteria gaps: no hover on ladder rows (click/keys only); no paste box for tracker JSON; calc test name says
  "Valentina and Tabasco" but asserts neither.

## Review 2 (Dec 13, ~12:30 AM, fresh sub-agent on run 2's additions)
Verdict before fixes: not acceptable (H1 crash). Fixed in run 2:
- H1 DONE: stale "All recipes" list after loading a one-recipe file, and a crash on clicking its old entry. drawBatches runs on every load and every estimate; the click handler checks the recipe exists. Test added.
- M2 DONE: seed clears the file select (selectedIndex -1); any edit clears the "current" mark. Test added.
- M3 DONE: focus stays on the list button after a tap redraws the list. Test added.
- M4 DONE: strain box reads its own state at load and has autocomplete="off".
- M5 DONE: a sauce past 200,000 SHU shows "Off the scale, past 200,000 →" on the strip; list bars clamp inside. Test added.
- M6 DONE: straining text now says 0.75 is a rough guess, not a measured fit.
- L7 DONE: "aji mirasol" reads as dried. Test added.
- L10 DONE: ladder row labels give as-eaten numbers in As eaten mode.
- L11 DONE: pepper card no longer aria-live (hover announced it every time).
- L8 DONE (gramsToTarget bisects on the real geometric middle; calc test with peppers already in), L9 DONE (Tabasco prose numbers filled from data, test), needless drawBack redraw removed.
- Was open (low): L8 "Aim for a bottle" lands about 1% above target (geometric middle vs linear solve; text says "land near"); L9 prose figures "3,420–5,700" and "×0.48" typed into page.html, not drawn from data; drawBack redraws on factor change needlessly.

## Review 3 (Dec 13, ~12:40 AM, fresh sub-agent on pin A, shares, teaspoon line, Frank's row, bisection)
Verdict: acceptable as a rough-band tool once M1-M4 fixed. All fixed in run 2:
- M1 DONE: pin ratio with a no-heat recipe now says so instead of "112,250 times". Test.
- M2 DONE: share when the summed low is 0 (padrón alone showed 50%). Test.
- M3 DONE: gramsToTarget returns NaN with nothing in the jar; Add button hidden. Tests.
- M4 DONE (partly): pin name resets when every row is deleted.
- L5 DONE: mg shows "under 0.01". L6 DONE: prose says "15 to 20 times", "about 0.5 and 0.65", "overlapped". L7 DONE: sources note names Frank's. L8 DONE: grams capped at 1e6 in estimate. L10 DONE: milder reads "N% as hot as A".
- L9 DONE (bisection now decides reachability when peppers are already in; test): gramsToTarget could return Infinity in a narrow gap where the geometric middle of a mix exceeds the added pepper's own middle (rare).

## Review 4 (1:17 AM run 3, fresh sub-agent, tonight's dilute / cut / 1-5 level only)

High: H1 '0 times what's in the jar' for small dilutions (now a percent under 1x); H2 zero-gram rows said a pepper 'can't get a sauce that hot' (now 'Add ingredients with some grams first').
Medium: M3 level compared against the guess at x0.1 although the bands fit x0.6 (no level at x0.1 now, method text says so); M4 'the tracker's own guess' read as if the app guessed (now 'the heat you gave it'); M5 cut depended on row order with a pepper on two rows (every row now cut by the same share; % less shown); M6 food safety: dilution now says to re-check salt and pH (no pH number given, since none is sourced on the page).
Low: L7 dilute wasn't exact when the summed low is under 1 (bisects now; Infinity when target <= 1); L8 base button could add 0 g (0.1 g rounding); L9 'use about 0 g' (now 'leave out the P'), clearer Infinity wording; L10 0 SHU recipes got a level (no longer); L11 band edges reworded '1,000 to under 3,300' etc. Test gaps all filled (percent wording, zero grams, x0.1, no-heat recipe, copy summary level, mixed-form cut, band edges, pinned Valentina branch).
All fixed in the same run. Tests: calc 30/30, page 52/52.

## Review 5 (1:17 AM run 3, fresh sub-agent, the swap feature only)

High: H1 a swap under 0.1 g rounded to 0 g and the button then took the heat out (now 'too little to weigh at home', no button).
Medium: M2 the jar's weight change was noted only when it grows (now also 'gets about N g lighter'); M3 a swapped-out pepper whose range starts at 0 (padron, banana) now says the match is rough; M4 fresh and dried rows of one pepper are listed by form, and a note says the match holds at the factor picked now; M5 after the swap the result line (role=status, focused) says 'Swapped in X g of T for H g of F' and the 'for' select turns to the old pepper, so swapping back is one tap.
Low: zero-gram rows of the old pepper now go too; method heading retitled 'Diluting, cutting and swapping' with a line that a swap keeps the heat of the jar it makes. Tests added for each.
Tests: calc 32/32, page 55/55.

## Review 6 (run 4, ~2:30 AM Dec 13, fresh sub-agent, on run 4's habanero fit, leave-one-out and new bottles)
- H1 swaps skewed with the box on (only id habanero scaled; scotch bonnet same range). FIXED: box scales habanero-type peppers (habanero, scotchbonnet, datil, fatalii, devilstongue); swap line says it "leans on that choice" when only one side is habanero-type.
- H2 "Frank's misses by about 19 times either way" was one column's figure. FIXED: names each column's figure (18, 14, 19).
- M3 Copy summary hid the box and the caveat. FIXED (box line + habNote in summary).
- M4 dried habanero scaled too. FIXED: opt.scale applies to fresh pods only (calc test).
- M5 one-factor column didn't test the page's x0.6. FIXED: added a fixed x0.6 column (4 of 10 within 1.5x).
- M6 overclaiming (three El Yucateco bottles share one source; one floor; habanero-apart mostly fits El Yucateco on El Yucateco; jalapeño control is one bottle). FIXED: wording softened in hero, method, loosum, README, summary.
- M7 stale "other habanero bottle". FIXED.
- L9 box disabled at x0.1, aria-describedby, line break. FIXED. L10 caption and scope. FIXED; floor wording "may be right". L13 sources 39. FIXED. L14 dead guard removed.
- L8 FIXED later in run 4 (card line and As-eaten ladder use fac() with the box's scale; page test). L12 FIXED (BACK row base: 11.5% original Tabasco, ~407 SHU, taken off before the fit; model columns add it back). L11 open by design: with the box on the starter reads 3,296 middle, a 2 of 5 just under the 3 edge; said in README and summary decisions.

## Review 7 (run 4, ~2:40 AM Dec 13, fresh sub-agent, on bottles 8-12, chinense column, fit plot, lab note)
- H1 "overlapped four bottles" was five (Tabasco Sriracha too) and omitted El Yucateco jalapeño reading 2x low. FIXED.
- H2 HortScience sentence misread the paper: values are reported per gram fresh weight and mostly 405k-893k, above the published range. FIXED: sentence now says the study doesn't settle it and the cause stays open (page, README, research note kept).
- M3 ordinals off after adding Tabasco Sriracha. FIXED (sixth..twelfth). M4 loosum cause: now 'half the bottles (habanero sauces, Scorpion, Frank's) fit low'; 'none' not '0'. FIXED. M5 fit-plot axis labels overlap on 375 px: habanero label right-anchored, page label left-anchored. FIXED (not seen in a real browser). M6 Tabasco Sriracha wording. FIXED. M7 'green' dropped (colour may be dye).
- L8 Butch T reading (~9x) added. L9 near-1.5 counting now uses the shown 1-decimal value (Tabasco Sriracha 1.508 counts: x0.6 column now 5 of 12). L10 axis and ref lines aria-hidden, dot labels 'fits xN', legend 'other sauces'. L11 'near 0.14'. L12 ok. L13 (Tabasco sauce inside Sriracha/Scorpion unmodelled) open, minor.

## Review 8 (3:17 AM run 5, fresh sub-agent, whole page)
Verdict: not yet acceptable as is; acceptable once H1, H2, M1 and M3 are fixed. Tests at review time: calc 35/35, page 66/66.
- H1 dried pods only 1.5x fresh, and the habanero box made it 6.4x (scale skipped dried pods). FIXED in part: the box now scales dried habanero-type pods too (ratio stays 1.5x). The dried factor 0.9 itself is KEPT: the reviewer's 9-10x argument assumes the listed SHU is per fresh gram, but the fresh factor is fitted to bottles, and the dried evidence points the other way (Cholula would read high if dried at 0.9; El Yucateco chipotle reads ~5x above its bottle at 0.9). Method text now says this.
- H2 no superhot warning on the estimate line. FIXED: superNote() for C. chinense peppers with a published low of 400,000+ giving most of the heat: a second reading at the Tabasco Scorpion fit, 'rests on one bottle'; shows with the habanero box on too; also in Copy summary.
- M1 pin crash on a numeric tracker name. FIXED: name is String()'d in fromTrackerRecipe.
- M2 Red Savina and chocolate habanero not in the box. ADDRESSED: they are above 400,000 and now count as superhots (note covers them); box label says so.
- M3 In short first line overstated; lnote ignored the box. FIXED both.
- M4 brief's numbers out of date (0/10, 8/10). Noted: page, README and summary use 5/12, none, 9/12, 9/12.
- L1 negative water/vinegar/salt shown. FIXED (clamped in fromTrackerRecipe).
- L2 box looked applied at x0.1; double space. FIXED: '(off at ×0.1)' shows; empty level no longer leaves two spaces.
- L3 recipe list squeezed names on phones. FIXED: value text gets its own row and wraps under 520 px.
- L4 'page ×0.6' label overhang at 320-360 px. FIXED: centred.
- L5 fit-plot dots didn't name the bottle. FIXED.
- Open (a) habanero box default: reviewer leans ON after H1, with the x0.6 reading kept as a second line and worded '4 bottles, 2 makers, 1 floor'. Kept OFF (Onur's call, in summary-draft); box label now says '4 bottles from two makers, one only a floor'.
- Open (b) superhots: reviewer says handle apart from the habanero box, as a note, not a silent factor. Done (H2).
Tests after fixes: calc 36/36, page 68/68.

## Review 9 (3:17 AM run 5, fresh sub-agent, run 5's changes)
No high findings; maths of superNote, boxNote and the dried scaling checked against direct estimates in every caller.
- M1 two notes, two contradictory readings with the box off. FIXED: when both groups give 25%+ the superhot note adds one combined reading (matches the box-on superhot reading within 5%, tested); each note now says 'with only those peppers read lower'.
- M2 superhot share wording changed with the box. FIXED: share words come from the plain x0.6 estimate ('at the plain ×0.6' when the box is on).
- L3 'rather than ×0.6' wrong for dried pods. FIXED ('rather than the page's factor').
- L4 cryptic ladder note ratio. FIXED (×0.14 in place of ×0.6, dried pods scaled alike).
- L5 Copy summary line omitted dried pods. FIXED.
- L6 README index bullet said 'fresh'. FIXED.
- L7 shareWords edge. FIXED ('most' above 55%).
- L8 import: grams and water now capped at 1e6 in fromTrackerRecipe. Name fallback 'Recipe' vs 'Recipe N' and '40g' strings read as 0 left open (minor).
Tests after fixes: calc 36/36, page 72/72.
- Run 5 later: dried evidence found mixed (Tabasco chipotle reads >= ~4x low by spec-sheet solids); method text no longer says dried estimates are 'more likely high'.

## Review 10 (3:17 AM run 5, fresh sub-agent, numbers in README/summary/page prose)
Everything checked matched the rendered page except: README 'to Dawson's' (hottest is Da Bomb) FIXED; level-4 example now names Tabasco Scorpion FIXED; static is6 span ×0.64 FIXED; summary 'two reviews leaned on' now 'one (review 8)' FIXED; README Scorpion row wording FIXED. DRAFT header lines left for the FINISH run.

## Review 11 (4:17 AM run 6, fresh sub-agent on run 6's changes: Salsa Picante, puya, Valentina note)
Tests calc 37/37, page 74/74; every README/summary number matched the page; Valentina arithmetic right.
- H1 FIXED: closing paragraph said 'four of the seven non-chinense bottles' and left Picante out; now eight, Picante listed (x0.86).
- H2 FIXED: 'overlapped five bottles' ranges' is six with Picante.
- M3 FIXED: bottle ordinals shifted (Picante is the seventh; Tabasco Habanero eighth, El Yucateco red ninth, El Yucateco jalapeño twelfth, Scorpion thirteenth).
- M4 FIXED: Tabasco Sriracha sentence notes Salsa Picante also sits above the 0.48-0.64 cluster.
- L5 FIXED: El Yucateco jalapeño 'about twice' now '1.4 to 2 times the other jalapeño bottles'.
- L6 FIXED: recipe band, A band and second-reading band were 315 px tall and stopped above the last rows; now 350 px, strip 388 px so A's label (bottom -18) sits clear of the tick labels at the bottom. Not seen in a real browser.
- L7 FIXED: README '43 sources' now 49. L8 FIXED: missing comma in summary-draft.


## Review 12 (5:17 AM run, first real-browser look)
Puppeteer's headless Chrome installed (npm i puppeteer@23; the Playwright download still fails). Full-page screenshots at 1280 and 390 px, plus dark mode.
- Medium, fixed: the two Assumptions checkboxes took the global 44 px input height, so each label's text dropped below its box. Checkboxes are now 18 px, inline, red accent.
- Medium, fixed: on the sauce strip, your-sauce band, the hatched second reading and the bottle lines ran through the bottle names. Names now sit on a light pill of the page background above the lines (works in dark mode too).
- Low, fixed: on phones the hero's jump links ran off the right edge ("Sou..."); the row now wraps.
- Checked, fine: no console errors, no sideways scroll at either width, ladder, card, tables, dot plot and sources read cleanly; phone strip labels are tight but legible.
Tests after fixes: calc 38/38, page 74/74.
