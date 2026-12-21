# Research (Heat Atlas)

Pages opened tonight and what each says (2026-12-12, first run).

- **W, Wikipedia "Scoville scale"** (en.wikipedia.org/wiki/Scoville, read through WebFetch): Scoville ratings are
  defined per unit of **dry mass**; fresh chili peppers are about 90% water and Tabasco sauce about 95%; a "D-value"
  (total mass / dry mass) is used to state water content. HPLC results in ppm capsaicin-equivalent convert to SHU by
  multiplying by 15 or 16. Pure capsaicin is implied at about 16 million SHU (resiniferatoxin "1,000 times as hot",
  16 billion). Pepper X listed at 2,693,000.
- **A, Chili Pepper Madness "The Scoville Scale"**: SHU ranges for about 45 peppers and sauces: e.g. jalapeño
  2,500-8,000, serrano 10,000-23,000, cayenne 30,000-50,000, habanero and scotch bonnet 100,000-350,000, ghost 1,000,000+,
  Moruga 2,009,231, Reaper 2.2M+, Pepper X 2,693,000+. Sauces: Texas Pete 747, Valentina 900 (black 2,200), Cholula
  500-1,000, Sriracha 2,200, Crystal 2,000-4,000, Tapatío 3,000, Tabasco 2,000-5,000, Tabasco Habanero 7,000+.
- **B, PepperScale "What is the Scoville Scale?"**: table of 14 peppers, e.g. poblano 1,000-1,500, ghost
  855,000-1,041,427, Moruga 1.2M-2.0M, Reaper 1.4M-2.2M.
- **C, Sandia Seed "List of peppers by heat"**: 105 cultivars, e.g. Fresno 5,000, Aji limo/lemon drop 15,000-30,000,
  Tabasco 30,000-50,000, Pequin 50,000-100,000, Malagueta 60,000-100,000, Fatalii 300,000, Chocolate habanero 425,000,
  Naga morich 1,300,000.
- **D, True Leaf Market "Scoville heat scale"**: long list, e.g. Fresno 2,500-10,000, Manzano 12,000-30,000, Fatalii
  125,000-325,000, Chocolate habanero 435,000-577,000, Bishop's crown 5,000-30,000.
- **L, Wikipedia "List of Capsicum cultivars"**: species groupings (annuum, baccatum, chinense, frutescens, pubescens)
  and origins for several cultivars (Fresno US, Rocoto Peru/Bolivia, Tabasco Mexico, Peri-peri Africa, Fatalii central
  and southern Africa, Bhut jolokia NE India, Aji charapita Peru, Espelette Basque Country, Aleppo Syria/Turkey).
  It lists Malagueta's origin as the Caribbean; the dataset keeps Brazil, where the name and the pepper are best known
  (flag for review).
- **NIST "How do you measure heat in a pepper?"**: HPLC measures capsaicin and is converted to SHU; growing temperature,
  soil and location change a pepper's heat (why the page shows ranges, not points).
- **Walzr.com**: Riley Walz's projects pair a quirky real dataset with a single sharp interactive view (Bop Spotter,
  Empty Screenings, Lunches.fyi). Style cue: one strong picture, real numbers, playful.

## Key finding for the estimator

Because SHU is per dry mass, a fresh pepper's heat "as eaten" is about a tenth of its listed SHU. So a sauce's as-eaten
heat is roughly `sum(grams x dry fraction x SHU) / total grams`, with dry fraction 0.10 for fresh pods and about 0.90
for dried ones. Sanity check: the tracker's seed recipe (280 g fresno, 40 g habanero, 180 g veg, 12.5 g salt, 60 ml
vinegar) comes out at about 820-2,930 SHU, in the same band as Valentina, Sriracha and Tabasco, which is what a
mostly-fresno sauce tastes like. Sellers' sauce numbers may be measured differently; the page says so.

- **Kádár et al., "Dynamics of Bioactive Compounds during Spontaneous Fermentation of Paste Obtained from Capsicum
  ssp.", Plants 11(8) 1080, 2022** (abstract read via agris.fao.org record): 21-day spontaneous anaerobic ferment at
  20 C; capsaicinoids were very stable, no notable difference between unfermented and fermented samples. So the
  estimator applies no ferment correction. Straining effect on heat: no source found yet (page says it isn't modelled).
- **Visual check**: the artifact-emulator skill needs a tool (emulator_caller_answers) not listed in scheduled runs, and
  `playwright install chromium` fails (ECONNREFUSED 127.0.0.1:1). Layout checked by jsdom tests and CSS reading only.
- **G, Pepper Geek "Hot sauces on the Scoville scale"**: Frank's RedHot 450, Tabasco 2,500 (body: claimed 2,500-5,000),
  Cholula 3,600 (disagrees with A's 500-1,000, so the page spans 500-3,600), Da Bomb Beyond Insanity 135,000 and other
  extract sauces (left off the strip, which covers 50-50,000 SHU).
- **T, Tabasco "Original Red Sauce"** (tabasco.com): "Scoville Rating: 2500 - 5000"; made from aged red peppers, Avery
  Island salt and distilled vinegar (no amounts). Data now uses 2,500-5,000 (was A's 2,000-5,000).
- **Wikipedia "Tabasco sauce"**: mash of peppers and salt aged up to three years in white oak barrels, then **strained to
  remove skins and seeds**, mixed with distilled vinegar, stirred for a month, bottled; rated 2,500-5,000. No mash:vinegar
  ratio given.

## Back-test notes (H3, in progress)
- Tabasco is close to a one-pepper sauce (tabasco pepper 30,000-50,000 listed SHU). On the page's model the as-eaten
  heat is about 0.10 x 30,000-50,000 x pepper share. To reach the published 2,500-5,000 the pepper share would have to be
  about 50-170%, which can't be, since vinegar is a large part. So the model reads Tabasco low by roughly 2x or more.
- Possible reasons, none checked yet: (a) published sauce numbers may be on the sauce's dry mass, like pepper numbers
  (W says SHU is per dry mass and Tabasco sauce is ~95% water), which would put them about 20x above an as-eaten figure;
  (b) listed pepper ranges may mix fresh-weight and dry-weight tests; (c) marketing figures. Next run: find a source on how
  sauce makers report SHU (per dry or as sold), then decide whether to show a second "dry basis" number for the sauce,
  which would make it directly comparable with bottle labels.
- Quick check of (a), with assumed shares (assumptions, not sourced): Tabasco at 40% pepper, 2% salt, rest vinegar.
  As-eaten model: 0.40 x 0.10 x 40,000 = 1,600 SHU (published 2,500-5,000: model about 1.5-3x low). Dry-basis model:
  1,600 / (0.04 pepper solids + 0.02 salt) = about 26,700 SHU (5-10x high). So bottle numbers behave like as-eaten
  figures, and (a) looks unlikely. Working conclusion: keep the as-eaten basis, and say the estimate may read 1.5-3x
  low against bottle labels. Still to do: the same check for Sriracha and Frank's, then put a small table on the page.
- **N, Chile Pepper Institute (NMSU) "Chile heat"**: its own tests: Moruga ~2M, Chocolate 7 Pot ~1.8M, Trinidad Scorpion
  ~1.5M, Bhut jolokia ~1M, Red 7 Pot ~780,000, Chocolate habanero ~700,000, Red Savina ~500,000, Scotch bonnet ~350,000,
  Orange habanero ~250,000, Rocoto ~175,000. No word on dried vs fresh samples. Used as a second source and to widen
  Rocoto (now 30,000-175,000), Chocolate habanero (to 700,000) and 7 Pot (from 780,000).
- **R, Chili Pepper Madness "Rocoto"**: 30,000-100,000 SHU, native to Peru (fixes review item M5's low 12-30k, which
  was D's "Manzano" row).
- **Q, PepperScale "Pequin pepper"**: 40,000-60,000 SHU (median 50,000), Mexico and US. With C (50-100k) and D (50-70k) the row now spans 40,000-100,000.
- **Irish Times, "What's really in Sriracha or hot chilli sauce?"**: Huy Fong sriracha label: **chilli 82.30%**, then sugar
  (~10 g/100 g), salt, garlic, distilled vinegar, preservatives, xanthan. Typical Thai sriracha ~60% chilli. (Huy Fong
  uses red jalapeños; confirm on its Wikipedia page next run.)

## Back-test result so far (key finding, decide next run)
| Sauce | Pepper share | Model, dry basis (x0.10) | Model, fresh basis (x1.0) | Published |
|---|---|---|---|---|
| Huy Fong Sriracha | 82.3% red jalapeño (label) | 206-658 | 2,058-6,584 | 2,200 |
| Tabasco | ~40% tabasco pepper (ASSUMED), strained | ~1,200-2,000 | ~12,000-20,000 | 2,500-5,000 |
- Sriracha (unstrained, share from the label) fits the fresh basis and reads 3-11x low on the dry basis.
- Tabasco (strained of skins and seeds, share assumed) sits between the two bases.
- So in practice published pepper ranges behave more like as-eaten fresh-weight numbers than the scale's dry-mass
  definition suggests, at least for jalapeño. Options for the next run:
  1. Default to a calibrated factor fitted to Sriracha (fresh ~1.0, or a middle value such as 0.3), keep the dry-basis
     number as a second line, and show this table on the page under "How well does it work?".
  2. Keep 0.10 and say plainly the estimate reads 3-10x low against bottle labels.
  Leaning to 1 with a visible "calibration" control and the table, since Onur will compare against bottles.
- **S, Wikipedia "Sriracha sauce (Huy Fong Foods)"**: made from fresh red jalapeños (formerly serranos); rated 2,200-2,500 SHU. Confirms the back-test's pepper; Sriracha row now 2,200-2,500 (A, S).

- Chipotle second source (Dec 12, 11:55 PM): PepperScale chipotle page says "2,500 to 8,000 Scoville heat units"; Wikipedia Chipotle infobox gives 2,500–8,000 SHU. Added B to chipotle.
- Valentina (Dec 12, 11:53 PM): Mexico News Daily article on Salsa Valentina: yellow label "900 Scoville Heat Units", black label "2,200". Matches data.js (900 and 2,200); the 2,100 figure in the queue is not used.
- Takanotsume: search found only True Leaf Market (D, already cited). Still single-source.

## Run 2 (Dec 13, 12:17 AM)
- Morrisons (UK grocer) product page for Tabasco Original Red Pepper Sauce: ingredients "Distilled Vinegar, Red Pepper (19%) and Salt". https://groceries.morrisons.com/products/tabasco-original-red-pepper-sauce/100376937
- PepperScale, Tabasco ingredients: tabasco pepper 30,000-50,000 SHU; the sauce 2,500-5,000 SHU from dilution in vinegar; no ratios given. https://pepperscale.com/tabasco-ingredients/
- Back-test: 0.19 x f x tabasco pepper = sauce. Middles: 3,536 / (0.19 x 38,730) = f 0.48 (lo/lo 0.44, hi/hi 0.53). Sriracha fit is 0.64. Two bottles: factor about 0.5-0.6; default 0.6 kept (Tabasco is strained, so reads lower).
- Open Food Facts, Cholula Original (150 ml, Nordic import): "peppers 5.0%" in its table but other rows are marked estimates and arbol/piquin shows 5.5% (estimate); not used as a back-test. https://world.openfoodfacts.org/product/0049733091015/hot-sauce-original-150ml-cholula-oluf-lorentzen-as
- Santaka: Chili Pepper Madness santaka page, 40,000-50,000 SHU, from Japan (source K, now D K).
- Charleston Hot: PepperScale, 70,000-100,000 SHU, "Bred by the United States Department of Agriculture", South Carolina, early 1990s (source H, now D H).
- UF IFAS Gardening Solutions, Peppers ranked by heat: tabasco 30,000-50,000, datil 100,000-300,000 (typo on page), habanero and scotch bonnet 100,000-350,000 (source U added to tabasco and datil).
- Mirasol: Chili Pepper Madness mirasol page, 2,500-5,000 SHU, C. annuum, Mexican; "When dried, they are known as guajillo peppers." Wikipedia Guajillo chili: 2,500-5,000, "Mirasol is used to refer to the fresh pepper". Row fixed from 5,000-10,000 'Mexico, Peru' to 2,500-5,000 Mexico (V X); "aji mirasol" now matches aji amarillo (Peruvian dried aji amarillo).
- Sugar Rush Peach: Pepper Geek page: C. baccatum, "originally cultivated by Chris Fowler of Welsh Dragon Chilli", estimated 10,000-20,000, no lab test, other sources say higher. Row widened to 10,000-100,000 with that note (C L Y).
- Takanotsume: still only True Leaf Market (D); a search turned up no second page with a number.
- Wikipedia El Yucateco: red habanero 7,600-9,500; green 7,700-8,800; XXXtra Hot 10,000-12,500; ghost habanero 14,165 SHU (source E). HotSauce.com XXXtra Hot page: spec 10,000-50,000, description "about 11,000" (source Z). Ingredients there: habanero, vinegar, tomato, salt, spices.
- Pepper Geek sauce page (G): Dawson's Original 82,000; Da Bomb Beyond Insanity 135,000 (an extract sauce). Added both so ghost recipes (about 37,000-47,000 at x0.6) read "hotter than El Yucateco ghost habanero, milder than Dawson's".
- Hot Sauce Tracker (overnight-builds 2026-12-08 folder, index.html): export is {app, version, recipes:[{id,name,method,saltPct,waterG,vinegarMl,fermentDays,heat,ingredients:[{name,grams,note}],notes}], batches:[...]}, the same shape fromTrackerRecipe reads; its SEED matches the atlas's SEED. Its notes say "strain if you like".
- NMSU CPI heat page (N): its "10 hottest tested" list includes Red Savina Habanero 500,000 SHU (and Chocolate 7 pot 1.8M, Red 7 Pot 780,000, Trinidad Scorpion 1.5M). Chili Pepper Madness Scoville page (A): Red Savina "up to 580,000". Added Red Savina 500,000-580,000 (N A); "red savina" outranks "habanero" in name matching.
- Jalapeño pod weight: two pages checked (UH Hospitals nutrition facts, Colorado State FSI) give no gram weight, so the teaspoon line stays in grams.
- Wikipedia Scoville scale: ppm to SHU 'multiplying the parts-per-million by 16' and elsewhere 'a factor of 15'; used both ends for the mg range. Also: fresh chilies ~90% water, Tabasco sauce ~95%.
- Morrisons, Frank's RedHot Original Cayenne Pepper Sauce: "Aged Cayenne Red Peppers (35%), Distilled Vinegar, Water, Salt, and Garlic Powder" (source F). With cayenne 30,000-50,000 and Frank's 450 SHU (G), the fitted factor is 450 / (0.35 x 38,730) = x0.033, about 20x below Sriracha (x0.64) and Tabasco (x0.48). Possible reasons: "aged" peppers are a salted mash, so the pepper share is lower than 35% of pod weight; the cayenne grown for Frank's may be milder than 30,000; 450 is an often-repeated figure, not a lab result we found. Kept 0.6; added Frank's as a third back-test row that doesn't fit, and said so on the page.
- Encona West Indian Hot Pepper Sauce (Ocado UK label): 'Habanero Mash (64%)' of habanero, scotch bonnet, salt, acid. No published SHU found in one search, so not a back-test. PepperScale Frank's page: 'roughly 450 SHU', no source or lab test given.
- Cubanelle: Chili Pepper Madness cubanelle page 0-1,000 SHU, C. annuum, Caribbean cooking; Wikipedia Cubanelle 100-1,000; UF IFAS about 1,000. Added 100-1,000 (CU CW U).
- Hatch: Chili Pepper Madness Hatch page "1,000 - 8,000 SHU (or hotter)", Hatch Valley NM, from Fabián Garcia's NMSU cultivars; PepperScale Hatch 1,000-8,000. Added (HA HP). Now 57 peppers.
- Lemon drop: Wikipedia 30,000-50,000 (C. baccatum, Peru, 'qillu uchu'); PepperScale 15,000-30,000 (sellers say up to 50,000). The atlas already had it as 'Aji limo / Lemon drop' (C D); widened to 15,000-50,000 and added LW LP. Added a test that no two peppers share an alias.
- Wikipedia Frank's RedHot: Original '450 SHUs', XTRA Hot '2,000 SHUs', made from 'a variety of cayenne peppers', aged with vinegar, garlic and spices; no proportions. Added as second source FW for 450.
- Run 2, 00:49: Morrisons Nando's Hot Peri-Peri page (groceries.morrisons.com/products/nando-s-peri-peri-sauce-hot-405036011): only lemon and onion purée carry percentages (6% each), chilli is in a spice mix with no share, no Scoville figure. Not usable as a 4th calibration bottle.
- Run 2, 00:55: Morrisons Cholula Original 150ml page (groceries.morrisons.com/products/cholula-hot-sauce-original-150ml/100419669): 'Chilli Peppers (5%) (Arbol, Piquin)', no split, no SHU (says medium heat). Used as 4th back-test bottle with the existing 500-3,600 SHU range (A G).

## Run 3 (1:17 AM): looking for lab-measured capsaicin in named bottles
- Waters application note "Modular HPLC system, routine analysis of capsaicin in hot sauces" (https://www.waters.com/nextgen/my/en/library/application-notes/2008/modular-hplc-system-routine-analysis-capsaicin-hot-sauces.html): six supermarket sauces (red pepper, habanero, jalapeño, cayenne based), unnamed; says calculated SHU fell inside the ranges printed on the bottles; per-sauce numbers only in an image table. Not usable for a named back-test.
- LCGC "Simple and fast quantification of capsaicinoids in hot sauces using monolithic silica capillaries and LC-MS" (https://chromatographyonline.com/view/simple-and-fast-quantification-capsaicinoids-hot-sauces-using-monolithic-silica-capillaries-and-lc-m): ten sauces A-J, unnamed, 17,000-2,700,000 SHU, 16 SHU per mg/kg. Not usable.
- Truman State lab handout "How hot is your sauce" (https://chemlab.truman.edu/files/2015/07/How-Hot-is-Your-Sauce.pdf): method only, pure-compound SHU (capsaicin 16.1M/g). No sauce results.
Outcome: still no lab figure for Frank's RedHot or any named bottle; the back-test stays on published SHU.
- Tabasco Green Jalapeño: UK label (Morrisons, https://groceries.morrisons.com/products/tabasco-mild-green-jalapeno-pepper-hot-sauce-57ml/114229461; Ocado and Caterite PDF give the same) lists jalapeño pepper 30%; tabasco.com (https://www.tabasco.com/product/green-jalapeno-sauce/) gives 600-1,200 SHU. With jalapeño at 2,500-8,000 the fitting factor is x0.63, beside Sriracha x0.64 and Cholula x0.63. Added as the fifth back-test bottle (sources TG, MG). Caveat: the sauce likely uses green (unripe) jalapeños, which may run milder than ripe red ones.
- Tabasco Habanero: UK label (Ocado https://www.ocado.com/products/tabasco-extra-hot-habanero-pepper-sauce-37088011, Waitrose gives the same) lists habanero pepper 28%, Tabasco sauce 11.5%, pepper mash 0.5%; tabasco.com (https://www.tabasco.com/hot-sauces/habanero-sauce/) gives 'Scoville Rating: >7000'. Fit at 7,000: x0.13 (a floor, so the true fit is higher by however much it passes 7,000). Added as the sixth back-test row (sources TH, OH). This is the one bottle built on habanero, the starter recipe's main heat, so it is the most relevant caution: a habanero recipe may read a few times high at x0.6.
- El Yucateco habanero (Tesco Ireland, https://www.tesco.ie/groceries/en-IE/products/317284633): label lists habanero peppers 40%, but the product is the black (roasted) variety, which has no published SHU in the page's sources. Not used. A red El Yucateco EU label with a share would be a good seventh bottle.

## Run 4 (2:17 AM, Dec 13)
- Marie Sharp's Hot Habanero: pepperworldhotshop.com (German label) lists red habanero 40%, carrots 28%; no SHU stated; heatsupply.nl no %; PepperScale (?p=90870) says Marie Sharp's doesn't list SHU and calls a third-party 50k-250k claim off the mark. Not usable.
- El Yucateco Habanero Red: Ocado (656075011), Tesco IE (317543235) and Sous Chef UK labels all list "habanero peppers (30%)", water first, tomato, salt. SHU 7,600-9,500 from Wikipedia (source E, already in data). Used as back-test bottle 7 (source YO): fit x0.15.
- El Yucateco Green: Ocado 656073011 and Sous Chef: habanero chilli 30%. Caribbean: Tesco IE 317410404: habanero peppers 28%. Jalapeño: Ocado 656074011 jalapeño chilli 30%, Sous Chef green jalapeño 30%. SHU for all from Wikipedia El Yucateco (green 7,700-8,800, Caribbean 6,300-7,700, jalapeño 1,500-1,900, Black Label Reserve 4,500-5,500, chipotle 1,900-2,300).
- El Yucateco "Habanero Hot Sauce" on Tesco IE 317284633 is described as "Black Habanero" (habanero 40%); whether it is the Black Label Reserve that Wikipedia rates 4,500-5,500 isn't clear from the page (no "Black Label Reserve" or "roasted" wording). Not used. If it were, fit would be about x0.07 (roasted).
- El Yucateco Chipotle (Ocado 656072011): chipotle chilli 10%, water and cane sugar first; Wikipedia 1,900-2,300. Chipotle is a dried pepper (2,500-8,000), so this bottle reads about 5 times hotter than the model at the dried factor 0.9 (2,091 / (0.10 x 4,472) = x4.7). Not added: the back-test table assumes fresh pods, and spices may add heat. A note for a later run: dried-pepper bottles may need their own check.
- Tabasco Habanero: PepperScale review also says "7,000 SHU" (no range). Stays a floor.
- Habanero lab data: HortScience 43(5):1344 (DOI 10.21273/HORTSCI.43.5.1344; authors not shown on the page, so not named), "Capsaicinoids Content in Habanero Pepper: Hottest Known Cultivars" (journals.ashs.org/view/journals/hortsci/43/5/article-p1344.xml): Yucatán accessions, whole fruit 145,950 (Cuza) to 892,719 SHU; methods mention lyophilized samples (basis stated ambiguously as "1 g (fresh weight) lyophilized"). If habanero's published range is a dry-basis figure, fresh pods carry ~10%, matching the habanero bottles' ~x0.14. Added to the page as a hedged possible reason.
- Tabasco Scorpion: tabasco.com 'Scoville Rating: 23,000-33,000'; Kärkkäinen (Finnish retailer, EU label) 'Trinidad Scorpion chili pepper (40%)', ingredients also list 'TABASCO Chili sauce'. Read as Moruga (1.2M-2.0M): fit x0.04. ICA (Sweden) page redirected; not read.
- Tabasco Sriracha: Ocado 508505011 'Red Jalapeno Pepper (42.8%)', garlic 8.0%, contains Tabasco pepper sauce; tabasco.com 'Scoville Rating: 1000 - 3000' (its chart also shows a 1,200-2,400 'Sriracha Sauce' entry labelled Buffalo Style, conflicting; product page used). Fit x0.90.

## Run 5 (3:17 AM): more bottles
- Morrisons, Tropical Sun Scotch Bonnet sauce: scotch bonnet 50% on the label, no SHU for the sauce anywhere on the page (https://groceries.morrisons.com/products/tropical-sun-scotch-bonnet-sauce-142ml/114698355). Not usable.
- Morrisons, Tropical Sun Carolina Reaper sauce: Carolina Reaper 60%; the page lists pepper SHU only (reaper >2.2 million), no sauce SHU (https://groceries.morrisons.com/products/tropical-sun-carolina-reaper-sauce-148ml/116142713). Not usable.
- Sous Chef Walkerswood scotch bonnet page: no ingredients or SHU served. Not usable.
- Ocado, Tabasco Sriracha label (https://www.ocado.com/products/tabasco-sriracha-hot-chilli-sauce/508505011): red jalapeño 42.8%, garlic 8.0%, Tabasco pepper sauce listed last after xanthan gum with no share. Ingredients run by weight, so it is the smallest; even at 1% it would add ~37 SHU to a ~1,700 middle (about 2%). Review 7's L13 closed as negligible for this bottle; Tabasco Scorpion's Tabasco share still unknown.
- tabasco.com habanero sauce page still gives ">7000" only.
- Kärkkäinen Tabasco Scorpion label: Tabasco chili sauce listed last of nine, no share; negligible beside scorpion at 40%. L13 closed.
- Thomas Ridley spec sheet for TABASCO Chipotle Sauce (https://media.thomasridley.co.uk/Products/SPECS/14963.pdf): chipotle peppers first, no shares; salt 5.50-6.50%, total solids 16.00-20.00%. tabasco.com/hot-sauces/chipotle-sauce: 1,500-2,500 SHU. Dry chipotle at most ~20% - 5.5% salt - sugar/powders, call it <= ~12.5%: at 0.9 x 2,500-8,000 (geo 4,472) that is <= ~500 SHU middle vs 1,936 published: model reads >= ~4x low. Opposite of El Yucateco chipotle (~5x high). Dried evidence mixed; page text changed from 'more likely high' to 'uncertain both ways'. Not added as a back-test row (share is a bound, not a label figure).
- Ocado, MAHI Green Savina Habanero: green habanero 16%, no SHU (site 'chilli rating 2'). Not usable.
- McGrocer, Stokes habanero hot sauce: fermented red habanero purée 11%, no SHU. Not usable.

## Run 6 (Dec 13, 4:17 AM): more label bottles (sub-agent search, pages opened)
- Used: Tabasco Salsa Picante. ICA Sweden label (https://www.ica.se/produkt/salsa-picante-270g-tabasco-2165795/): red jalapeño 35%, plus a chili sauce (vinegar, red chili 19%, salt) of unstated share. Knuspr DE English listing agrees on 35%. tabasco.com (https://www.tabasco.com/products/hot-sauces/salsa-picante/): Scoville 1,000-1,800. Fit x0.86.
- Lead, not used: Tabasco Chipotle. A Dutch foodservice data sheet (psinfoodservice.com, product 493756) lists chipotle 32%; retail EU labels give no %. tabasco.com 1,500-2,500. Conflicts with the run 5 spec-sheet reading (dry chipotle capped near 1/8 of the bottle), so the 32% may be rehydrated or mash weight. Left out.
- Lead, not used: Valentina red. Albert Heijn NL label: dried peppers 15% ("Chili, Puya"); Wikipedia 900 SHU (citing Thrillist). Would be dried-pepper evidence: at the dried factor 0.9 and a puya range near 5,000-8,000 it would read 675-1,080, on its 900. Needs a sourced puya row (two sources) first; puya isn't in the data.
- Not usable (one number missing): Valentina black, Tapatío, Tamazula, Louisiana, Crystal, Texas Pete, Tabasco Sweet & Spicy, Grace, Dunn's River, Eaten Alive scotch bonnet, Hot Mamas No. 14, Yellowbird habanero (maker SHU 15,580-54,530 but no EU %), Melinda's, Secret Aardvark, Dave's Insanity, Kaitaia Fire, Baron, Pain Is Good, Don Enrico.
- Puya (run 6): PepperScale (https://pepperscale.com/?p=7524) '5,000 to 8,000 Scoville heat units', C. annuum, Mexico, sweet/fruity/bitter, cherry and anise; Chili Pepper Madness (puya page) '5,000-8,000 SHU', sold dried. Added as a dried row. Valentina now cites A and Wikipedia (900, citing Thrillist).
- Lead (run 6), not used: Tabasco Garlic. psinfoodservice.com product 160293 (Dutch foodservice data sheet, not a retail label): "Red pepper (40,3%), distilled vinegar, water, salt, garlic (1%)". tabasco.com garlic page: Scoville 1,200-2,400, "a zesty blend of cayenne pepper and aged red pepper mash" (split not given). Read as cayenne or tabasco (both 30,000-50,000 here) at x0.6 it would read ~4,900-12,100, about 5x high; fit ~x0.11. With Frank's (aged cayenne, x0.03) that would make a second cayenne bottle fitting low, which hints cayenne sauces may read high like habanero. Left out: a foodservice sheet (the same site's Tabasco Chipotle 32% conflicts with a spec sheet) and an unknown cayenne/tabasco split. A retail EU label with the % would make it usable.
