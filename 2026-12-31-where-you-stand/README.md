# Where You Stand

A map-reading practice game on real California land. You get a drawn view from somewhere in a 5 km square and a contour map, and you put a pin where you think you are. Then the page shows which clues gave the place away.

## Try it
Serve the folder and open it: `python3 -m http.server 8123`, then http://localhost:8123.

- **Practise:** 108 places in 12 areas. In some you left a known spot a while ago, in some cloud has come in, and in some you start from nothing. Ask for a clue if you are stuck. Say how sure you are, then compare the real view with the view from your pin.
- **Walk:** 22 walks of four stops. You learn how close you were only at the end.
- **Warm up:** short questions on contour shapes.
- **Explore:** stand anywhere and see what is in view. Or plan a walk: pick a start and an end, and get the minutes, things to look for on the way, the view at each, and the sign that you have gone too far, where there is one. It goes by mapped trail where that is quicker, with every junction and which way to turn, or across country, and keeps off water and slopes over 35 degrees.
- **Notes:** how good map readers do it, an exercise to do outside, and what the experiments say.

## Findings
- The hills near the Bay are the hardest places to find yourself. A program with a person's blunt eye found itself at 20 to 34% of spots there, and at 59 to 95% in the other areas.
- Looking at every stop matters. Over 1,823 simulated walks it ended more than 500 m off 4.1% of the time. Looking only at the last stop gave 16.8%, and minutes and direction alone 31.3%.
- Without knowing which way it faced, the program missed by over 300 m in 8% of tries on the practice rounds, against 4% with the compass. In cloud it was 12% against 5%.
- Readers given only the pictures, with no compass: middle miss 185 m over 20 rounds, 15 of them within 500 m. A random pin on open ground would miss by about 1.3 km. All the misses over 1 km were rounds that start from nothing. These readers were AI models, not people.

Nobody has tested whether practising here makes a person better outside. Routes in the game keep off slopes over 35 degrees, but they are exercises, not routes to follow.

## Files
- `land.js` heights, skyline, view. `paint.js` the drawing. `clues.js` clues, walking times, routes. `trails.js` routes by trail, junctions and turns. `app.js` the page. `drill.js`, `warm.js` warm-up. `notes.js` notes page.
- `tools/` builds the data from USGS files and runs the experiments. `setup.sh` runs them all except the blind tests and the check with a keener and a poorer eye.
- `tests/` has browser checks for play, walks, planned walks, trail walks, phone use, look-alikes, keyboard and earlier faults, plus a Python check of the skyline against a separate calculation. `sh tests/all.sh` runs everything.
- `data/` land, water, trails and names. `results/` what the experiments measured. The older blind tests used earlier sets of rounds; `blind_bare_last.json` is the one for these.

Before running the tests: `npm i --no-save pngjs puppeteer@23`, and `pip install -r requirements.txt` for the Python check.

## Credits
Map services and data available from U.S. Geological Survey, National Geospatial Program. It is in the public domain: [terms](https://www.usgs.gov/faqs/what-are-terms-uselicensing-map-services-and-data-national-map). USGS gathers the trails from agencies and trail groups and doesn't correct them, so check with whoever looks after a trail. The page loads the National Park typeface from Google Fonts. Studies are listed in `research.md`.
