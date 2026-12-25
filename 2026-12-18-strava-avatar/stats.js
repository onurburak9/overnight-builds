// Avatar stat engine. Plain ES module: used by index.html and by node tests.
// Turns a list of activities into avatar traits on a 0-10 scale, anchored to the person's own best stretch.

export const HALF_LIFE_DAYS = 42;          // a trait loses half its weight after 6 weeks without that kind of work
export const TRAITS = ['upper', 'back', 'legs', 'core', 'engine', 'endurance', 'explorer', 'consistency'];
export const HOME_MONTHS = 3;            // a place logged in this many different months counts as home turf, not a trip
export const WARMUP_DAYS = 84;           // the timeline starts after 12 weeks of history, so decayed sums aren't starting from zero

const DAY = 86400000;

// Legs can count lifting only, or lifting plus riding, running and hiking (the default).
export const settings = { legsFromCardio: true, halfLifeDays: HALF_LIFE_DAYS };

// One CSV line -> cells. Handles double-quoted fields with commas and "" escapes.
export function csvCells(line) {
  const out = []; let cur = '', q = false;
  for (let i = 0; i < line.length; i++) {
    const ch = line[i];
    if (q) { if (ch === '"') { if (line[i + 1] === '"') { cur += '"'; i++; } else q = false; } else cur += ch; }
    else if (ch === '"') q = true;
    else if (ch === ',') { out.push(cur); cur = ''; }
    else cur += ch;
  }
  out.push(cur);
  return out;
}

export function parseCSV(text) {
  const lines = text.trim().split(/\r?\n/);
  const head = csvCells(lines.shift().replace(/^\uFEFF/, '')).map(h => h.trim());
  // A short row (trailing empty fields left off) is padded; a row with extra cells would shift columns: skip it.
  return lines.filter(Boolean).map(csvCells).filter(cells => cells.length <= head.length).map(cells => {
    const o = {};
    head.forEach((h, i) => { o[h] = (cells[i] ?? '').trim(); });
    for (const k of ['min', 'km', 'elev', 'kcal', 're', 'lb']) o[k] = o[k] === '' ? 0 : Number(o[k]);
    return o;
  });
}

// Local calendar date -> ms at noon UTC, so day maths never trips on time zones.
export function dayMs(date) {
  const [y, m, d] = String(date).slice(0, 10).split('-').map(Number);
  return Date.UTC(y, m - 1, d, 12);
}
export function isoDay(ms) { return new Date(ms).toISOString().slice(0, 10); }

const MUSCLE = {
  push: ['push', 'chest', 'shoulder', 'tricep', 'bench', 'press', 'fly', 'skullcrusher', 'lateral raise', 'crossover', 'rear delt'],
  pull: ['pull', 'back', 'bicep', 'row', 'pulldown', 'curl', 'shrug', 'pullover'],
  legs: ['lower body', 'leg', 'quadricep', 'hamstring', 'glute', 'calf', 'calves', 'squat', 'deadlift', 'abductor', 'adductor'],
  core: ['abs', 'russian twist', 'lower back', 'core'],
};

// Muscle mix of a strength session from its name. Returns weights that sum to 1.
// Whole exercise phrases first, so "leg curl" is a leg move and "lat pulldown" counts once.
const PHRASES = [
  ['leg curl', 'hamstring'], ['leg extension', 'quadricep'], ['side leg raises', 'abductor'], ['wrist curl', 'forearm'],
  ['lat pulldown', 'pulldown'], ['v-bar pulldown', 'pulldown'], ['shoulder press', 'press'], ['bench press', 'bench'],
  ['overhead press', 'press'], ['arnold press', 'press'], ['arnold dumbbell press', 'press'], ['romanian deadlift', 'deadlift'],
  ['calf raise', 'calf'], ['tricep extension', 'tricep'], ['rear delt raise', 'rear delt'], ['lateral raise', 'shoulder'],
  ['hammer curls', 'curl'], ['bicep curl', 'curl'], ['cable crossover', 'fly'], ['bent over row', 'row'],
];
export function muscleMix(name) {
  let n = ` ${String(name).toLowerCase().replace(/^fitbod - /, '')} `;
  n = n.replace(/\browing\b/g, 'erg');   // the rowing machine is cardio, not a row (pull) exercise
  for (const [ph, w] of PHRASES) n = n.split(ph).join(w);
  // A Fitbod exercise list ("A, B, C" or "A / B / C"): each exercise counts once, for the first group it matches.
  if (/[,/]/.test(n)) {
    const hits = { push: 0, pull: 0, legs: 0, core: 0 };
    for (const ex of n.split(/[,/]/)) {
      const g = ['legs', 'core', 'pull', 'push'].find(k => MUSCLE[k].some(w => ex.includes(w)));
      if (g) hits[g]++;
    }
    const total = hits.push + hits.pull + hits.legs + hits.core;
    if (total) return { push: hits.push / total, pull: hits.pull / total, legs: hits.legs / total, core: hits.core / total };
  }
  if (/upper body/.test(n)) return { push: 0.5, pull: 0.5, legs: 0, core: 0 };
  if (/full body/.test(n)) return { push: 0.3, pull: 0.3, legs: 0.3, core: 0.1 };
  const hits = { push: 0, pull: 0, legs: 0, core: 0 };
  for (const [g, words] of Object.entries(MUSCLE)) for (const w of words) if (n.includes(w)) hits[g]++;
  // "Pull Day" etc. are whole-session labels: let them win outright.
  if (/push day/.test(n)) return { push: 1, pull: 0, legs: 0, core: 0 };
  if (/pull day/.test(n)) return { push: 0, pull: 1, legs: 0, core: 0 };
  if (/lower body day/.test(n)) return { push: 0, pull: 0, legs: 1, core: 0 };
  if (/lower back/.test(n)) hits.pull = Math.max(0, hits.pull - 1); // "lower back" matched "back"
  // Fitbod tacks "Abs" onto many muscle lists as a finisher: count it at half weight.
  hits.core *= 0.5;
  const total = hits.push + hits.pull + hits.legs + hits.core;
  if (!total) return { push: 0.3, pull: 0.3, legs: 0.3, core: 0.1 };
  return { push: hits.push / total, pull: hits.pull / total, legs: hits.legs / total, core: hits.core / total };
}

export const CATEGORIES = ['push', 'pull', 'legs', 'upper', 'full', 'core', 'run', 'ride', 'hike', 'walk', 'swim', 'paddle', 'court', 'mobility', 'cardio', 'other'];

export function classify(a) {
  const s = String(a.sport);
  const n = String(a.name).toLowerCase();
  if (s === 'WeightTraining') {
    const m = muscleMix(a.name);
    const top = Object.entries(m).sort((x, y) => y[1] - x[1])[0];
    if (/upper body/.test(n)) return 'upper';
    // an even push/pull split ("Chest Back") is an upper-body day, not push by list order
    if (Math.abs(m.push - m.pull) < 0.05 && m.push + m.pull >= 0.75) return 'upper';
    // any other even split at the top (push/legs, pull/legs, pull/core) is a mixed session, not whichever key comes first
    const [a1, a2] = Object.entries(m).sort((x, y) => y[1] - x[1]);
    if (a1[1] - a2[1] < 0.05 && a1[1] >= 0.4) return 'full';
    if (top[1] >= 0.5) return top[0];
    if (m.push + m.pull >= 0.75) return 'upper';
    return 'full';
  }
  if (s === 'Run' || s === 'TrailRun' || s === 'VirtualRun') return 'run';
  if (s === 'Ride' || s === 'VirtualRide' || s === 'EBikeRide') return 'ride';
  if (s === 'Hike') return 'hike';
  if (s === 'Walk') return 'walk';
  if (s === 'Swim') return 'swim';
  if (s === 'Rowing' || s === 'Kayaking' || s === 'Canoeing') return 'paddle';
  if (s === 'Pickleball' || s === 'Soccer' || s === 'Basketball' || s === 'Tennis' || /volleyball|basketball|pickleball/.test(n)) return 'court';
  if (s === 'Yoga' || s === 'Pilates' || /stretch|yoga/.test(n)) return 'mobility';
  if (s === 'Workout' && /abs|core|plank/.test(n)) return 'core';
  if (s === 'StairStepper' || s === 'Elliptical' || s === 'Workout') return 'cardio';
  return 'other';
}

const CARDIO = new Set(['run', 'ride', 'hike', 'walk', 'swim', 'paddle', 'court', 'cardio']);

// Raw points each activity adds to each trait (before decay and scaling).
const contribCache = new WeakMap();
export function contribution(a) {
  // Cached per activity object and per legs setting (the only setting it reads); the timeline calls this a lot.
  const key = settings.legsFromCardio ? 1 : 0;
  let c = contribCache.get(a);
  if (c && c[key]) return c[key];
  const out = contributionUncached(a);
  if (!c) contribCache.set(a, (c = []));
  c[key] = out;
  return out;
}
function contributionUncached(a) {
  const c = classify(a);
  const out = Object.fromEntries(TRAITS.map(t => [t, 0]));
  const min = a.min || 0, km = a.km || 0, elev = a.elev || 0;
  if (a.sport === 'WeightTraining') {
    const m = muscleMix(a.name);
    // One 50-minute session = 1 point. Where Fitbod logged pounds lifted, a heavier session counts a bit more
    // (a plain session is taken as 6,000 lb; capped at 0.7x-1.3x so a missing or odd number can't dominate).
    const vol = a.lb ? Math.min(1.3, Math.max(0.7, a.lb / 6000)) : 1;
    const dose = (Math.min(min, 90) / 50) * vol;
    out.upper += dose * m.push;
    out.back += dose * m.pull;
    out.legs += dose * m.legs;
    out.core += dose * m.core;
  }
  if (c === 'core' && a.sport !== 'WeightTraining') out.core += Math.min(min, 60) / 30;   // a lifting session already counted its ab work above
  if (c === 'mobility') out.core += Math.min(min, 60) / 60;
  if (settings.legsFromCardio) {
    if (c === 'ride') out.legs += (km || min / 3) / 40 + elev / 1000;   // indoor rides have no km: assume 20 km/h
    if (c === 'run') out.legs += km / 10;
    if (c === 'hike') out.legs += elev / 600 + km / 20;
  }
  if (c === 'paddle') { out.back += km / 15; out.upper += km / 30; }
  if (c === 'swim') { out.upper += min / 90; out.back += min / 90; }
  if (CARDIO.has(c)) {
    // Relative effort when Strava has it, else a rough stand-in from minutes.
    const effort = a.re || min * 0.6;
    out.engine += effort / 100;
    if (c !== 'walk') out.endurance += Math.max(0, min - 60) / 60;   // hours past the first one; walks don't count
  }
  return out;
}

// One trip = one badge: places in Norway or Japan count once per region.
export function region(place) {
  const p = String(place || '').trim();
  const code = p.match(/\b(NO|JP)$/);   // the sample log's trips; add the country codes your own log uses
  return code ? { NO: 'Norway', JP: 'Japan' }[code[1]] : p;
}

// Home turf = places that show up often in the log (worked out from the data, nothing hard-coded).
const homeCache = new WeakMap();
export function homePlaces(acts) {
  if (homeCache.has(acts)) return homeCache.get(acts);
  // A place counts as home turf when it shows up in HOME_MONTHS or more different months; a week-long trip
  // with many activities (Norway) stays a trip.
  const months = {};
  for (const a of acts) if (a.place) (months[a.place] || (months[a.place] = new Set())).add(String(a.date).slice(0, 7));
  const set = new Set(Object.keys(months).filter(k => months[k].size >= HOME_MONTHS));
  homeCache.set(acts, set);
  return set;
}
function isAway(place, home) {
  return !!place && !home.has(place);
}

// Raw (unscaled) trait values on a given day, from activities on or before it.
export function rawTraits(acts, date) {
  const t = dayMs(date);
  const raw = Object.fromEntries(TRAITS.map(k => [k, 0]));
  const places = new Set();
  const weekMin = {}, weekN = {};
  const home = homePlaces(acts);
  for (const a of acts) {
    const d = dayMs(a.date);
    if (d > t) continue;
    const age = (t - d) / DAY;
    const w = Math.pow(0.5, age / settings.halfLifeDays);
    const c = contribution(a);
    for (const k of ['upper', 'back', 'legs', 'core', 'engine', 'endurance']) raw[k] += c[k] * w;
    if (age <= 365 && isAway(a.place, home)) places.add(region(a.place).toLowerCase());
    if (age < 84) { const k = Math.floor(age / 7); weekMin[k] = (weekMin[k] || 0) + (a.min || 0); weekN[k] = (weekN[k] || 0) + 1; }
  }
  raw.explorer = places.size;
  // An active week = 2+ sessions or 90+ minutes; one short walk doesn't keep the streak.
  raw.consistency = Object.keys(weekN).filter(k => weekN[k] >= 2 || weekMin[k] >= 90).length;
  return raw;
}

// Sundays (week ends) from the end of the warm-up to the given end day.
export function weekEnds(acts, end, warmup = true) {
  if (!acts.length) return [];
  const first = Math.min(...acts.map(a => dayMs(a.date))) + (warmup ? WARMUP_DAYS * DAY : 0);
  const out = [];
  let d = first + ((7 - new Date(first).getUTCDay()) % 7) * DAY; // first Sunday on or after the first activity
  const last = dayMs(end);
  for (; d <= last; d += 7 * DAY) out.push(isoDay(d));
  if (out[out.length - 1] !== isoDay(last)) out.push(isoDay(last));
  return out;
}

// The scale: 10 = the person's own best week in their history. Fixed scales for explorer and consistency.
export function anchors(acts, end) {
  const best = Object.fromEntries(TRAITS.map(k => [k, 0]));
  for (const day of weekEnds(acts, end)) {
    const r = rawTraits(acts, day);
    for (const k of TRAITS) best[k] = Math.max(best[k], r[k]);
  }
  best.explorer = 16;      // 16 places away from home in a year = 10
  best.consistency = 12;   // active every one of the last 12 weeks = 10
  for (const k of TRAITS) if (!best[k]) best[k] = 1;
  return best;
}

export function traits(acts, date, anc) {
  const r = rawTraits(acts, date);
  const out = {};
  for (const k of TRAITS) out[k] = Math.round(Math.min(10, (10 * r[k]) / anc[k]) * 10) / 10;
  return out;
}

const LABEL = { push: 'push', pull: 'pull', legs: 'leg', upper: 'upper-body', full: 'full-body', core: 'core' };

// Plain-words reason for a trait, from the 12 weeks up to the day.
export function explain(acts, date, trait) {
  // "1 cardio sessions" -> "1 cardio session"
  return explainRaw(acts, date, trait).replace(/\b1 ((?:[\w&-]+ )*?)sessions\b/g, '1 $1session').replace(/\b1 paddles and swims\b/, '1 paddle or swim');
}
function explainRaw(acts, date, trait) {
  const t = dayMs(date);
  const recent = acts.filter(a => { const d = dayMs(a.date); return d <= t && t - d < 84 * DAY; });
  const count = f => recent.filter(f).length;
  const cat = a => classify(a);
  const km = (f) => Math.round(recent.filter(f).reduce((s, a) => s + (a.km || 0), 0));
  switch (trait) {
    case 'upper': return `${count(a => a.sport === 'WeightTraining' && muscleMix(a.name).push >= 0.25)} of ${count(a => a.sport === 'WeightTraining')} strength sessions in the last 12 weeks had chest, shoulder or triceps work`;
    case 'back': return `${count(a => a.sport === 'WeightTraining' && muscleMix(a.name).pull >= 0.25)} of ${count(a => a.sport === 'WeightTraining')} strength sessions in the last 12 weeks had back or biceps work${count(a => ['paddle', 'swim'].includes(cat(a))) ? `, plus ${count(a => ['paddle', 'swim'].includes(cat(a)))} paddles and swims` : ''}`;
    case 'legs': return `${count(a => a.sport === 'WeightTraining' && muscleMix(a.name).legs >= 0.25)} strength sessions with leg work${settings.legsFromCardio ? ` and ${km(a => ['ride', 'run', 'hike'].includes(cat(a)))} km of riding, running and hiking` : ''} in the last 12 weeks`;
    case 'core': return `${count(a => a.sport === 'WeightTraining' && muscleMix(a.name).core > 0 || ['core', 'mobility'].includes(cat(a)))} sessions with core or mobility work in the last 12 weeks. When a log holds little core work, one short session can move this a lot`;
    case 'engine': { const est = count(a => CARDIO.has(cat(a)) && !a.re); return `${count(a => CARDIO.has(cat(a)))} cardio sessions in the last 12 weeks, weighted by Strava relative effort${est ? ` (${est} without it, estimated from minutes)` : ''}`; }
    case 'endurance': return `${count(a => CARDIO.has(cat(a)) && cat(a) !== 'walk' && a.min > 60)} cardio sessions over an hour in the last 12 weeks, counting the time past the first hour (walks not counted)`;
    case 'explorer': {
      const home = homePlaces(acts);
      const yr = acts.filter(a => { const d = dayMs(a.date); return d <= t && t - d <= 365 * DAY && isAway(a.place, home); });
      const places = [...new Set(yr.map(a => region(a.place)))];
      return `${places.length} places away from home in the last year${places.length ? ': ' + places.slice(0, 4).join(', ') + (places.length > 4 ? ' and more' : '') : ''}`;
    }
    case 'consistency': {
      const lift = recent.filter(a => a.sport === 'WeightTraining').length;
      return `${rawTraits(acts, date).consistency} of the last 12 weeks had 2+ sessions or 90+ minutes; ${(lift / 12).toFixed(1)} strength sessions a week on average (common health guidance is 2+ days a week)`;
    }
    default: return '';
  }
  void LABEL;
}

// The avatar's body plan: 0-10 traits -> proportions the renderer reads.
export function bodyPlan(tr) {
  const f = v => v / 10;
  return {
    shoulderWidth: 0.8 + 0.6 * f(Math.max(tr.upper, tr.back * 0.85)),
    chest: 0.75 + 0.6 * f(tr.upper),
    lats: 0.7 + 0.8 * f(tr.back),
    waist: 1,                           // fixed: ab work doesn't slim a waist, so the figure doesn't pretend it does
    thigh: 0.7 + 0.9 * f(tr.legs),
    calf: 0.75 + 0.6 * f(tr.legs),
    arm: 0.7 + 0.7 * f((tr.upper + tr.back) / 2),
    aura: f(tr.engine),                 // glow strength
    trail: f(tr.endurance),             // length of the light trail
    badges: Math.round(tr.explorer),    // pins on the backpack
    flame: f(tr.consistency),           // the flame over the head
  };
}

// The few biggest days in the log, for marks on the timeline: ranked by how much they moved the traits.
export function highlights(acts, weeks, n = 6) {
  if (!weeks.length) return [];
  const first = weeks[0], last = weeks[weeks.length - 1];
  // Days away from home in the same region and month form one trip (e.g. a week of hikes in Norway).
  const home = homePlaces(acts);
  const byDay = {};
  for (const a of acts) {
    if (a.date < first || a.date > last) continue;
    const c = contribution(a);
    const score = c.legs + c.engine + c.endurance + c.upper + c.back;
    const key = isAway(a.place, home) ? region(a.place) + a.date.slice(0, 7) : a.date;
    const d = byDay[key] || (byDay[key] = { date: a.date, score: 0, acts: [], trip: isAway(a.place, home) });
    if (a.date < d.date) d.date = a.date;
    d.score += score; d.acts.push(a);
  }
  const top = Object.values(byDay).sort((x, y) => y.score - x.score);
  const out = [];
  for (const d of top) {
    if (out.some(o => Math.abs(dayMs(o.date) - dayMs(d.date)) < 14 * DAY)) continue;   // marks at least 2 weeks apart
    const big = d.acts.slice().sort((x, y) => (y.min || 0) - (x.min || 0))[0];
    const where = big.place ? ` (${region(big.place)})` : '';
    const days = new Set(d.acts.map(a => a.date)).size;
    const label = d.trip && days > 1
      ? `${region(big.place)} trip, ${d.acts.length} activities`
      : `${big.km ? Math.round(big.km) + ' km ' : ''}${classify(big)}${where}`;
    const week = weeks.findIndex(w => w >= d.date);
    out.push({ date: d.date, label, week: week < 0 ? weeks.length - 1 : week });
    if (out.length >= n) break;
  }
  return out.sort((x, y) => x.date.localeCompare(y.date));
}

// The activities that moved a trait most in the 12 weeks up to a day (after decay), for the tap-to-explain panel.
export function topMovers(acts, date, trait, n = 3) {
  const t = dayMs(date);
  return acts
    .filter(a => { const d = dayMs(a.date); return d <= t && t - d < 84 * DAY; })
    .map(a => ({ a, v: (contribution(a)[trait] || 0) * Math.pow(0.5, (t - dayMs(a.date)) / DAY / settings.halfLifeDays) }))
    .filter(x => x.v > 0)
    .sort((x, y) => y.v - x.v)
    .slice(0, n)
    .map(x => x.a);
}

// "What would it take": the fewest sessions a week of one plain workout that bring a trait to a target
// within a number of weeks, on the same fixed scale (anchors don't move, so the answer can't game itself).
// Sessions are spread evenly over each week. Explorer and consistency aren't plannable this way.
export const ROUTE_TEMPLATES = {
  upper: { sport: 'WeightTraining', name: 'Push Day', min: 50, label: 'push day' },
  back: { sport: 'WeightTraining', name: 'Pull Day', min: 50, label: 'pull day' },
  legs: { sport: 'WeightTraining', name: 'Lower Body Day', min: 50, label: 'lower-body day' },
  core: { sport: 'Workout', name: 'Abs and core', min: 30, label: '30-minute core session' },
  engine: { sport: 'Run', name: 'Run', min: 30, km: 5, re: 40, label: '5 km run' },
  endurance: { sport: 'Ride', name: 'Ride', min: 120, km: 40, label: '2-hour ride' },
};
// Calibrate a template to this log: a "push day" here is sized like the mean session in the log that worked
// that trait, because logged sessions can be shorter or split between muscles.
// tools/backtest_route.mjs compares the two on whatever log is loaded.
const KIND = {
  upper: a => a.sport === 'WeightTraining' && muscleMix(a.name).push >= 0.5,
  back: a => a.sport === 'WeightTraining' && muscleMix(a.name).pull >= 0.5,
  legs: a => a.sport === 'WeightTraining' && muscleMix(a.name).legs >= 0.5,
  // core work can be a few ab moves inside a lifting session, so a "core session" is sized to the log's own
  core: a => (a.sport === 'WeightTraining' && muscleMix(a.name).core > 0) || ['core', 'mobility'].includes(classify(a)),
};
export function calibratedTemplate(acts, trait) {
  const tpl = ROUTE_TEMPLATES[trait];
  if (!tpl || !KIND[trait]) return tpl;
  const doses = acts.filter(a => KIND[trait](a) && !/^What-if:/.test(a.name)).map(a => contribution(a)[trait]).sort((x, y) => x - y);
  if (doses.length < 5) return tpl;
  const med = doses.reduce((x, y) => x + y, 0) / doses.length;   // mean dose (steadier than the median)
  const base = contribution({ ...tpl, date: '2000-01-01' })[trait];
  const lo = trait === 'core' ? 5 : 20;   // core: a few minutes of ab moves can be a whole session
  const min = Math.max(lo, Math.min(90, Math.round(tpl.min * med / base)));
  return trait === 'core' ? { ...tpl, min, label: `${min}-minute core session` } : { ...tpl, min };
}
export function routeTo(acts, date, anc, trait, target, weeks = 8, maxPerWeek = 6) {
  if (!ROUTE_TEMPLATES[trait]) return null;
  const start = dayMs(date);
  acts = acts.filter(a => dayMs(a.date) <= start);   // sessions up to that day only (the scale itself is the whole log's)
  const tpl = calibratedTemplate(acts, trait);
  const endDay = isoDay(start + weeks * 7 * DAY);
  const baseline = traits(acts, endDay, anc)[trait];
  const now = traits(acts, date, anc)[trait];
  for (let n = 1; n <= maxPerWeek; n++) {
    const add = [];
    for (let w = 0; w < weeks; w++) for (let i = 0; i < n; i++) {
      const day = start + (w * 7 + 1 + Math.floor((i * 7) / n)) * DAY;
      add.push({ ...tpl, date: isoDay(day), elev: 0, place: '' });
    }
    const v = traits(acts.concat(add), endDay, anc)[trait];
    if (v >= target) return { trait, target, weeks, perWeek: n, label: tpl.label, reached: v, now, baseline, endDay };
  }
  return { trait, target, weeks, perWeek: null, label: tpl.label, now, baseline, endDay };
}

// Hours a month by kind of training, for the "training mix" chart. Five groups, fixed order.
export const MIX_GROUPS = ['strength', 'ride', 'run', 'hike', 'other'];
export const MIX_LABELS = { strength: 'Strength', ride: 'Ride', run: 'Run', hike: 'Hike & walk', other: 'Other' };
export function mixGroup(a) {
  if (a.sport === 'WeightTraining') return 'strength';
  const c = classify(a);
  if (c === 'ride') return 'ride';
  if (c === 'run') return 'run';
  if (c === 'hike' || c === 'walk') return 'hike';
  return 'other';
}
export function monthlyMix(acts) {
  if (!acts.length) return [];
  const by = {};
  for (const a of acts) {
    const m = String(a.date).slice(0, 7);
    const row = by[m] || (by[m] = Object.fromEntries(MIX_GROUPS.map(g => [g, 0])));
    row[mixGroup(a)] += (a.min || 0) / 60;
  }
  const months = Object.keys(by).sort();
  const out = [];
  // fill empty months so gaps show as gaps
  let [y, mo] = months[0].split('-').map(Number);
  const [ly, lm] = months[months.length - 1].split('-').map(Number);
  while (y < ly || (y === ly && mo <= lm)) {
    const k = `${y}-${String(mo).padStart(2, '0')}`;
    const row = by[k] || Object.fromEntries(MIX_GROUPS.map(g => [g, 0]));
    out.push({ month: k, ...row, total: MIX_GROUPS.reduce((s, g) => s + row[g], 0) });
    if (++mo > 12) { mo = 1; y++; }
  }
  return out;
}

// The weekly nudge: the body trait that fell most over the last 4 weeks (ignoring small moves), with what it
// would take to win it back to where it was. Returns null when nothing fell by 1 point or more.
export function nudge(acts, date, anc, prefer = null) {
  const t = dayMs(date);
  const then = traits(acts, isoDay(t - 28 * DAY), anc), now = traits(acts, date, anc);
  const cands = Object.keys(ROUTE_TEMPLATES).map(k => ({ k, drop: then[k] - now[k] })).filter(c => c.drop >= 1);
  if (!cands.length) return null;
  cands.sort((a, b) => b.drop - a.drop);
  const { k, drop } = cands.find(c => c.k === prefer) || cands[0];   // prefer: the trait a cooldown rule picked
  const target = Math.min(10, Math.round(then[k] * 10) / 10);
  const route = routeTo(acts, date, anc, k, target, 4);
  return { trait: k, was: then[k], now: now[k], drop: Math.round(drop * 10) / 10, route };
}

// Which trait the weekly nudge would have named each week. With cooldown > 0, a trait named in one of the
// last `cooldown` weeks is skipped while another trait also fell 1+ point (so a weekly message doesn't
// repeat itself); if it is the only one that fell, it is still named.
export function nudgeHistory(acts, weeks, anc, cooldown = 0) {
  const out = [];
  for (const w of weeks) {
    const t = dayMs(w);
    const then = traits(acts, isoDay(t - 28 * DAY), anc), now = traits(acts, w, anc);
    const cands = Object.keys(ROUTE_TEMPLATES).map(k => ({ k, drop: then[k] - now[k] })).filter(c => c.drop >= 1);
    cands.sort((a, b) => b.drop - a.drop);
    const recent = new Set(out.slice(-cooldown).map(o => o.trait).filter(Boolean));
    const pick = cooldown > 0 ? (cands.find(c => !recent.has(c.k)) || cands[0]) : cands[0];
    out.push(pick ? { week: w, trait: pick.k, drop: Math.round(pick.drop * 10) / 10, skipped: pick !== cands[0] ? cands[0].k : null } : { week: w, trait: null, drop: 0, skipped: null });
  }
  return out;
}

// Summary of a nudge history: how often each trait was named, quiet weeks, and the longest run of
// consecutive weeks naming the same trait.
export function nudgeStats(hist) {
  const counts = {}; let quiet = 0, longest = 0, run = 0, runTrait = null, repeats = 0;
  hist.forEach(h => {
    if (!h.trait) { quiet++; run = 0; runTrait = null; return; }
    counts[h.trait] = (counts[h.trait] || 0) + 1;
    if (h.trait === runTrait) { run++; repeats++; } else { run = 1; runTrait = h.trait; }
    longest = Math.max(longest, run);
  });
  return { counts, quiet, longest, repeats, weeks: hist.length };
}

// The week ending on `date`: sessions, minutes, and the body traits that moved most against 7 days earlier
// (moves under 0.3 are left out).
// Days back to the previous week end (Sunday). A full week is 7; the timeline's last, partial week
// (e.g. Mon Dec 14 - Fri Dec 18) is shorter, so it never repeats days the week before already showed.
export function weekSpan(date) {
  const dow = new Date(dayMs(date)).getUTCDay();
  return dow === 0 ? 7 : dow;
}

export function weekChange(acts, date, anc, n = 2) {
  const t = dayMs(date), span = weekSpan(date);
  const wk = acts.filter(a => { const d = dayMs(a.date); return d <= t && d > t - span * DAY; });
  const then = traits(acts, isoDay(t - span * DAY), anc), now = traits(acts, date, anc);
  const moves = Object.keys(ROUTE_TEMPLATES).map(k => ({ k, d: Math.round((now[k] - then[k]) * 10) / 10 }))
    .filter(m => Math.abs(m.d) >= 0.3).sort((a, b) => Math.abs(b.d) - Math.abs(a.d)).slice(0, n);
  return { sessions: wk.length, minutes: Math.round(wk.reduce((s, a) => s + (a.min || 0), 0)), moves };
}

// A short spoken recap of the week ending on `date`, written for text-to-speech: whole words, no symbols,
// at most about 60 words. `names` maps trait keys to display names.
export function spokenRecap(acts, date, anc, names, prefer = null) {
  const wc = weekChange(acts, date, anc), nd = nudge(acts, date, anc, prefer);
  const num = x => { const r = Math.round(Math.abs(x) * 10) / 10; return Number.isInteger(r) ? String(r) : r.toFixed(1); };
  const n = k => names[k].toLowerCase().replace('&', 'and');
  const words = ['no', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine', 'ten'];
  const cnt = c => (c < words.length ? words[c] : String(c));
  const mins = wc.minutes >= 60 ? `${cnt(Math.floor(wc.minutes / 60))} hour${Math.floor(wc.minutes / 60) > 1 ? 's' : ''}${wc.minutes % 60 >= 10 ? ` and ${wc.minutes % 60} minutes` : ''}` : `${wc.minutes} minutes`;
  const out = [wc.sessions ? `This week you logged ${cnt(wc.sessions)} session${wc.sessions > 1 ? 's' : ''}, ${mins} in all.` : 'No sessions this week.'];
  if (wc.moves.length) out.push(wc.moves.map((m, i) => `${i ? '' : 'The biggest change: '}${n(m.k)} ${m.d > 0 ? 'up' : 'down'} ${num(m.d)}`).join(', and ') + '.');
  if (nd) {
    // Spoken workout names put the size after the count ("two runs of five kilometres"), because a count next
    // to another number ("two 10-minute") is heard as one number (TTS -> ASR round trip, voice-notes.md).
    const r = nd.route, many = r.perWeek > 1, m = parseInt(r.label, 10) || 0;
    const what = { upper: `push day${many ? 's' : ''}`, back: `pull day${many ? 's' : ''}`, legs: `lower body day${many ? 's' : ''}`,
      core: `core session${many ? "s" : ""} of around ${cnt(m)} minutes`, engine: `run${many ? 's' : ''} of five kilometres`, endurance: `ride${many ? 's' : ''} of two hours` }[nd.trait] || `${r.label}${many ? 's' : ''}`;
    const per = r.perWeek ? `about ${cnt(r.perWeek)} ${what} a week for four weeks would bring it back` : 'it would take more than six sessions a week to win it back in four weeks';
    out.push(`${names[nd.trait].replace('&', 'and')} is down by ${num(nd.drop)} over four weeks; ${per}.`);
  } else out.push('Nothing fell by a point or more in the last four weeks.');
  return out.join(' ');
}

// --- "Ask your avatar": a deterministic question router (no model) ---------------------------------------
// A voice-agent pattern: map a transcribed question to one of a few intents with plain rules, fill the
// slots (trait, target, how far back), then answer from the same numbers the page shows, in words a TTS
// voice can read. Anything it can't place goes to "unknown", which lists what it can answer.
const WORDNUM = { one: 1, two: 2, three: 3, four: 4, five: 5, six: 6, seven: 7, eight: 8, nine: 9, ten: 10, eleven: 11, twelve: 12,
  thirteen: 13, fourteen: 14, fifteen: 15, sixteen: 16, seventeen: 17, eighteen: 18, nineteen: 19, twenty: 20, a: 1, an: 1, couple: 2 };
const NUMW = '(?:\\d+(?:\\.\\d+)?|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty)(?: point (?:\\d|one|two|three|four|five|six|seven|eight|nine))?(?: and a half)?';
// "nine point five", "eight and a half", "7.5" -> number
function toNum(w) {
  const m = w.match(/^(\S+)(?: point (\S+))?( and a half)?$/); if (!m) return null;
  let v = WORDNUM[m[1]] ?? +m[1]; if (Number.isNaN(v)) return null;
  if (m[2]) v += (WORDNUM[m[2]] ?? +m[2]) / 10;
  if (m[3]) v += 0.5;
  return v;
}
const TRAIT_WORDS = [
  ['upper', /\b(chest|shoulders?|upper( body)?|pecs?|delts?|deltoids?|push (muscles|days?))\b(?! back)/],
  ['legs', /\b(legs?|lower body|quads|glutes?|hamstrings?|hams|calves|calf|leg days?)\b/],
  ['core', /\b(core|abs|obliques|(six|6) ?pack|court|corps)\b/],                       // "court", "corps": how ASR often hears "core"
  ['engine', /\b(engine|cardio|running|runs?)\b/],
  ['endurance', /\b(endurance|stamina|rides?|riding)\b/],
  ['explorer', /\b(explorer|explor\w*|adventur\w*|trips?|travel\w*)\b/],
  ['consistency', /\b(consisten\w*|streak|regular\w*)\b/],
  ['back', /\b(back|lats|traps|pull( days?)?)\b/],                     // last: "back" is also "get it back", "months back"
];
function numberIn(s) {
  const m = s.match(/\b(10|[0-9](?:\.[0-9])?|one|two|three|four|five|six|seven|eight|nine|ten)\b/);
  return m ? (WORDNUM[m[1]] ?? +m[1]) : null;
}
export function parseAsk(text) {
  let s = ' ' + String(text).toLowerCase().replace(/[’']/g, "'").replace(/[^a-z0-9.' ]+/g, ' ').replace(/\s+/g, ' ') + ' ';
  // common Whisper mishearings of this page's words (Piper -> Whisper round trip)
  s = s.replace(/\b(lakes|lake's|lake|lace)\b/g, 'legs').replace(/\bpeek\b/g, 'peak').replace(/\bbackup\b/g, 'back up').replace(/\bcourse score\b/g, 'core score');
  // spoken years ("twenty twenty five", "two thousand twenty six") -> digits; "back on track" isn't the back trait
  s = s.replace(/\b(?:twenty|two thousand(?: and)?) twenty[ -]?(one|two|three|four|five|six|seven|eight|nine)\b/g, (m, d) => '202' + WORDNUM[d]).replace(/\btwenty twenty\b/g, '2020');
  s = s.replace(/\b(get|got|getting|be|stay) back (on track|into it|in shape|to it|in the groove)\b/g, '$1 going $2');
  s = s.replace(/\bmarch madness\b/g, 'tournament').replace(/\bupper back\b/g, 'back').replace(/\b(a )?couple( of)?\b/g, 'couple');
  // "court" is ASR for "core" only when nothing says basketball
  if (/\b(play\w*|game|games|basketball|pickup|hoops|shoot\w*)\b/.test(s)) s = s.replace(/\bcourt\b/g, 'hardwood');
  // metrics this page doesn't track: say so rather than answer a trait question that wasn't asked
  if (/\b(heart ?rate|bpm|calories?|sleep\w*|pace|weight|weigh|vo2\w*|steps|hrv|weather|rain\w*|music|song|hurts?|pain|injur\w*|sore|recipe\w*|eat|call me|remind\w*|timer|shoes?|protein|grams|temperature|diet|supplements?|book|buy|order|schedule|sign me up|class(es)?|oil|tires?|motorcycle)\b/.test(s)) return { intent: 'unknown', trait: null };
  // questions this page can't answer from its numbers, which used to get a confident trait answer:
  // how long a plan takes (it answers sessions a week for a fixed span), what a break would do, and raw totals
  if (/\bhow (many|much) (weeks?|months?|days?|time)\b(?! (back|ago))|\bhow long (will|would|does|do|till|until|to|before)\b/.test(s)) return { intent: 'unknown', trait: null, why: 'span' };
  if (/\bif i (stop\w*|quit|skip\w*|took|take|didn't|don't|miss\w*)\b|\b(stopped|quit) for\b/.test(s)) return { intent: 'unknown', trait: null, why: 'break' };
  const found = TRAIT_WORDS.filter(([, re]) => re.test(s)).map(([k]) => k);
  // the bare word "back" is often not the trait ("get it back"); "lats", "traps", "pull day" always are
  const named = found.length > 1 ? found.filter(k => k !== 'back' || /\b(my back|lats|traps|pull( days?)?)\b/.test(s)) : found;
  // two different traits in one question ("is my core better than my legs"): say so instead of answering one
  if (named.length > 1) return { intent: 'two', trait: null, traits: named.slice(0, 2) };
  const trait = named[0] || null;
  // arms aren't a trait of their own: say where arm work counts instead of "I didn't catch that"
  if (!trait && /\b(arms?|biceps?|triceps?|forearms?|guns)\b/.test(s)) return { intent: 'unknown', trait: null, why: 'arms' };
  // a month ("in june", "august 2025") asks about a past week: answer for that month's last week on the timeline
  const mo = s.match(/\b(?:in|during|back in|from|for|between|last|this past) (january|february|march|april|may|june|july|august|september|october|november|december)(?: (20\d\d))?\b|\b(january|february|march|april|june|july|august|september|october|november|december) (20\d\d)\b/);
  const compare = /\b(compare\w*|versus|vs|than|then it was|since|ago|or before|last (summer|winter|spring|fall|year)|before (christmas|the holidays)|(months?|weeks?) back|last month|last \w+ weeks|gone (up|down))\b/.test(s);
  const take = /\b(would it take|does it take|i need for|need to (do|get)|would get|what do i need|how (do|can|would|should) i (get|raise|bring|reach|improve|boost|bump)|how (many|often)\b.*\b(to|for)\b|a week to|(per|a) week would|gotta do|have to do|if i wanted|to get my .* to|(need|have|got) to \w+ to get|(get|raise|bring|push) my .* to|to (reach|raise|boost|bump|improve))\b/.test(s);
  const best = /\b(best|peak\w*|highest|strongest|record|all time high|at its top|top(ped)? out|most .* ever|the most|most consistent)\b/.test(s);
  const week = /\b(week|weekly|seven days|7 days|recap|sum up|summary)\b/.test(s);
  const slip = /\b(slipping|dropping|fell|falling|fall\w*|work on|needs? (work|attention)|weakest|neglect\w*|slacking|most attention|going down|focus next|train next|focus on)\b/.test(s);
  if (week && /\b(overall|in general|whole week|week go)\b/.test(s)) return { intent: 'week', trait: null };
  // raw totals ("how far did i ride", "how many push days did i do") aren't traits; a plan question can still say "how many"
  // only questions about what was done ("how far did i ride", "how many push days have i done", "longest ride"), not "how much has my back changed"
  const totals = /\bhow (many|much|far|long)\b.*\b(did|have|has) i\b|\bhow (many|far) (km|kms|kilometres|kilometers|miles|minutes|hours|sessions|workouts|rides|runs|hikes|push days|pull days|lower body days|times)\b|\b(longest|farthest|furthest|total) (ride|run|hike|swim|distance|session|workout)\b/;
  if (totals.test(s) && !take && !compare && trait !== 'explorer') return { intent: 'unknown', trait: null, why: 'totals' };
  const yr = !mo && s.match(/\b(?:in|during|back in|from|for) (20\d\d)\b/);
  if (trait && yr && !take && !best) return { intent: compare ? 'compare' : 'levelAt', trait, month: 11, year: +yr[1], yearOnly: true };
  if (trait && mo && !take && !best) {
    const name = mo[1] || mo[3], year = mo[2] || mo[4];
    const q = { intent: compare ? 'compare' : 'levelAt', trait, month: MONTHS.findIndex(m => m.toLowerCase() === name), year: year ? +year : null };
    // "from june to august", "between may and july": a second month after the first
    const m2 = s.slice(mo.index + mo[0].length).match(/^ (?:to|and|through|until|till) (january|february|march|april|may|june|july|august|september|october|november|december)(?: (20\d\d))?\b/);
    if (m2) { q.month2 = MONTHS.findIndex(m => m.toLowerCase() === m2[1]); q.year2 = m2[2] ? +m2[2] : null; }
    return q;
  }
  if (trait && best && /\b(peak\w*|highest|best)\b/.test(s) && /\b(when|which week|weeks back)\b/.test(s)) return { intent: 'best', trait };
  if (trait && compare && !take) {
    let weeks = null;
    const n = s.match(new RegExp(`\\b(${NUMW}|couple|a|an) (months?|weeks?|years?)\\b`));
    if (n) { const v = n[1] === 'couple' ? 2 : toNum(n[1]); weeks = v == null ? null : Math.round(v * ({ m: 4.345, w: 1, y: 52 })[n[2][0]]); }
    else if (/\blast week\b/.test(s)) weeks = 1;
    else if (/\b(last month|a month)\b/.test(s)) weeks = 4;
    else if (/\b(last year|a year)\b/.test(s)) weeks = 52;
    else if (/\blast (summer|winter|spring|fall)\b/.test(s)) weeks = 26;   // a season ago, roughly
    else if (/\b(last \w+ weeks)\b/.test(s)) weeks = 4;
    if (weeks == null) return { intent: 'compare', trait, weeks: 4, assumed: true };
    return { intent: 'compare', trait, weeks: Math.max(1, Math.min(104, weeks)) };
  }
  if (trait && take) {
    // target: the number right after the last "to" (not "to 8" in "from 4 to 8"... that one IS last; not "in 2 weeks")
    const tos = [...s.matchAll(new RegExp(`\\b(?:to|at) (?:a |an )?(${NUMW})\\b(?! (?:weeks?|months?|days?|minutes?|points?))`, 'g'))];
    const t = tos.length ? toNum(tos[tos.length - 1][1]) : null;
    const span = s.match(new RegExp(`\\bin (${NUMW}|a|couple) (weeks?|months?)\\b`));
    const weeks = span ? Math.max(1, Math.min(26, Math.round((span[1] === 'couple' ? 2 : toNum(span[1])) * (span[2][0] === 'm' ? 4.345 : 1)))) : 8;
    return { intent: 'take', trait, target: t, weeks };
  }
  if (trait && best) return { intent: 'best', trait };
  // a trait word alone isn't a question about it: "level" needs a question cue, or a bare trait name
  const cue = /\b(how|hows|what|whats|where|rate|score|number|doing|at|tell me|strong|good|looking|like|am i|is my|are my)\b/.test(s);
  if (trait && (cue || s.trim().split(' ').length <= 3)) return { intent: 'level', trait };
  if (slip) return { intent: 'nudge', trait: null };
  if (week) return { intent: 'week', trait: null };
  return { intent: 'unknown', trait: null };
}

// The muscle word a question used for its trait, when it isn't the trait's own name ("glutes" for legs), so the
// "Heard as" line can show the mapping. Returns null when the question names the trait itself.
const OWN_WORDS = { upper: /\b(chest|shoulders?|upper( body)?)\b/, legs: /\b(legs?|lower body)\b/, core: /\bcore\b/, back: /\bback\b/ };
const MUSCLE_WORDS = { upper: /\b(pecs?|delts?|deltoids?)\b/, legs: /\b(quads|glutes?|hamstrings?|hams|calves|calf)\b/, core: /\b(abs|obliques|(?:six|6) ?pack)\b/, back: /\b(lats|traps)\b/ };
export function askWord(text, trait) {
  const s = ' ' + String(text).toLowerCase().replace(/[^a-z0-9 ]+/g, ' ') + ' ';
  if (!MUSCLE_WORDS[trait] || OWN_WORDS[trait].test(s)) return null;
  const m = s.match(MUSCLE_WORDS[trait]); return m ? m[1] : null;
}

const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
function spokenDate(iso) { const d = new Date(dayMs(iso)); return `${MONTHS[d.getUTCMonth()]} ${d.getUTCDate()}, ${d.getUTCFullYear()}`; }
function n1(x) { const r = Math.round(Math.abs(x) * 10) / 10; return Number.isInteger(r) ? String(r) : r.toFixed(1); }
const SPOKEN_WORDS = ['no', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine', 'ten'];
function spokenWorkout(trait, label, many) {
  const m = parseInt(label, 10) || 0;
  return { upper: `push day${many ? 's' : ''}`, back: `pull day${many ? 's' : ''}`, legs: `lower body day${many ? 's' : ''}`,
    core: `core session${many ? 's' : ''} of around ${SPOKEN_WORDS[m] || m} minutes`, engine: `run${many ? 's' : ''} of five kilometres`,
    endurance: `ride${many ? 's' : ''} of two hours` }[trait] || label;
}

// Answer a parsed question for the week ending on `date`. `weeks` is the timeline (week ends) for "best".
// `series`, if given, is traits() for each of `weeks` (the page already has it), so "best" needn't recompute every week.
export function answerAsk(acts, date, anc, names, q, weeks = null, prefer = null, series = null) {
  const nm = k => names[k].toLowerCase().replace('&', 'and');
  const plural = k => ['legs', 'upper'].includes(k);   // "your legs are", "your chest and shoulders are"
  const be = k => (plural(k) ? 'are' : 'is');
  // with nothing logged there are no scores to talk about (and no dates to say)
  if (!acts.length && q.intent !== 'unknown') return "There's nothing in the log yet. Once workouts are logged, ask me again.";
  const now = traits(acts, date, anc);
  const t = dayMs(date);
  if (q.intent === 'levelAt' || (q.intent === 'compare' && q.month != null)) {
    // the last week end on the timeline in that month (the most recent such month if no year was said)
    const all = weeks || weekEnds(acts, date), ws = all.filter(w => dayMs(w) <= t);
    const inMonth = w => { const d = new Date(dayMs(w)); return (q.yearOnly || d.getUTCMonth() === q.month) && (q.year == null || d.getUTCFullYear() === q.year); };
    const firsts = ws.filter(inMonth);
    let hit = firsts[firsts.length - 1];
    if (q.month2 != null) {   // a range: the latest first-month week that still has a second-month week after it
      const in2 = w => { const d = new Date(dayMs(w)); return d.getUTCMonth() === q.month2 && (q.year2 == null || d.getUTCFullYear() === q.year2); };
      hit = [...firsts].reverse().find(f => ws.some(w => dayMs(w) > dayMs(f) && in2(w))) || hit;
    }
    const label = q.yearOnly ? String(q.year) : `${MONTHS[q.month]}${q.year ? ' ' + q.year : ''}`;
    if (!hit && all.some(inMonth)) return `${label} comes after the week you're looking at; move the timeline forward to see it.`;
    if (!hit) return `${label} isn't on the timeline; the scores start ${spokenDate(all[0] || date)}.`;
    const v = traits(acts, hit, anc)[q.trait];
    if (q.month2 != null) {
      const in2 = w => { const d = new Date(dayMs(w)); return d.getUTCMonth() === q.month2 && (q.year2 == null || d.getUTCFullYear() === q.year2); };
      // the second month's last week after the first hit (so "november to february" crosses the new year)
      const hit2 = ws.filter(w => dayMs(w) > dayMs(hit) && in2(w)).pop() || ws.filter(in2).pop();
      if (hit2 && hit2 !== hit) {
        const [w1, w2] = dayMs(hit2) > dayMs(hit) ? [hit, hit2] : [hit2, hit];
        const v1 = traits(acts, w1, anc)[q.trait], v2 = traits(acts, w2, anc)[q.trait], d = v2 - v1;
        return `Your ${nm(q.trait)} went from ${n1(v1)} on ${spokenDate(w1)} to ${n1(v2)} on ${spokenDate(w2)}, ${Math.abs(d) < 0.05 ? 'no change' : `${d > 0 ? 'up' : 'down'} by ${n1(d)}`}.`;
      }
    }
    return `On ${spokenDate(hit)}, your ${nm(q.trait)} ${plural(q.trait) ? 'were' : 'was'} at ${n1(v)} out of 10. As of ${spokenDate(date)}, ${plural(q.trait) ? 'they are' : 'it is'} at ${n1(now[q.trait])}.`;
  }
  if (q.intent === 'unknown' && q.why === 'span') return "I can't say how many weeks a plan takes yet. Ask what it would take to reach a number, and I'll give sessions a week over eight weeks, or say in how many weeks.";
  if (q.intent === 'unknown' && q.why === 'break') return "I can't project a break yet. Traits fade by half after six weeks without that kind of work; the fade setting under the traits changes that.";
  if (q.intent === 'unknown' && q.why === 'arms') return "Arms aren't a trait of their own here. Push days count toward chest and shoulders, and pull days toward back; ask about either of those.";
  if (q.intent === 'unknown' && q.why === 'totals') return "I don't keep totals like distance or session counts here. The week line under the date lists each week's sessions, and the mix chart shows hours by month.";
  if (q.intent === 'level') {
    const span = weekSpan(date), wk = traits(acts, isoDay(t - span * DAY), anc)[q.trait], d = now[q.trait] - wk;
    const ref = span === 7 ? 'last week' : 'last Sunday';   // the partial last week compares with the previous week end, as the week line does
    const move = Math.abs(d) < 0.05 ? `the same as ${ref}` : `${d > 0 ? 'up' : 'down'} ${n1(d)} on ${ref}`;
    return `Your ${nm(q.trait)} ${be(q.trait)} at ${n1(now[q.trait])} out of 10, ${move}.`;
  }
  if (q.intent === 'best') {
    const ws = (weeks || weekEnds(acts, date)).filter(w => dayMs(w) <= t);
    let bw = ws[0], bv = -1;
    const at = series && weeks && series.length === weeks.length ? w => series[weeks.indexOf(w)] : w => traits(acts, w, anc);
    for (const w of ws) { const v = at(w)[q.trait]; if (v >= bv - 1e-9) { bv = v; bw = w; } }   // ties: the latest week
    return `Your ${nm(q.trait)} peaked at ${n1(bv)} in the week that ended on ${spokenDate(bw)}. Today ${plural(q.trait) ? 'they are' : 'it is'} at ${n1(now[q.trait])}.`;
  }
  if (q.intent === 'take') {
    if (!ROUTE_TEMPLATES[q.trait]) return `${names[q.trait].replace('&', 'and')} comes from ${q.trait === 'explorer' ? 'logging sessions in new places' : 'being active most weeks'}, so there's no single workout plan for it. It is at ${n1(now[q.trait])} now.`;
    if (q.target != null && (q.target > 10 || q.target <= 0)) return `The scale runs from 0 to 10, where 10 is your own best stretch. Your ${nm(q.trait)} ${be(q.trait)} at ${n1(now[q.trait])} now.`;
    const target = q.target ?? Math.min(10, Math.max(7, Math.ceil(now[q.trait] + 1)));
    if (now[q.trait] >= target) return `Your ${nm(q.trait)} ${be(q.trait)} already at ${n1(now[q.trait])}, at or above ${n1(target)}.`;
    const wk = q.weeks || 8, span = `${SPOKEN_WORDS[wk] || wk} week${wk > 1 ? 's' : ''}`;
    const r = routeTo(acts, date, anc, q.trait, target, wk);
    return r.perWeek
      ? `About ${SPOKEN_WORDS[r.perWeek]} ${spokenWorkout(q.trait, r.label, r.perWeek > 1)} a week for ${span} would take your ${nm(q.trait)} from ${n1(now[q.trait])} to ${n1(target)}.`
      : `Getting your ${nm(q.trait)} from ${n1(now[q.trait])} to ${n1(target)} in ${span} would take more than six sessions a week.`;
  }
  if (q.intent === 'compare') {
    const tThen = t - q.weeks * 7 * DAY, first = Math.min(...acts.map(a => dayMs(a.date)));
    if (tThen < first + WARMUP_DAYS * DAY) { const f = new Date(first + WARMUP_DAYS * DAY); return `Your log isn't long enough to compare that far back; the scores start in ${MONTHS[f.getUTCMonth()]} ${f.getUTCFullYear()}. Your ${nm(q.trait)} ${be(q.trait)} at ${n1(now[q.trait])} now.`; }
    const then = traits(acts, isoDay(tThen), anc)[q.trait], d = now[q.trait] - then;
    const mo = Math.round(q.weeks / 4.345);
    const ago = q.weeks >= 52 && q.weeks % 52 === 0 ? (q.weeks === 52 ? 'a year ago' : `${SPOKEN_WORDS[q.weeks / 52]} years ago`)
      : q.weeks >= 8 ? `${q.assumed ? 'about ' : ''}${SPOKEN_WORDS[mo] || mo} months ago` : `${SPOKEN_WORDS[q.weeks] || q.weeks} week${q.weeks > 1 ? 's' : ''} ago`;
    const lead = q.assumed ? 'I took that as four weeks back. ' : '';
    // the time goes before the old value: "6.5 two weeks ago" can be heard as "6.52 weeks ago" (round trip)
    const move = Math.abs(d) < 0.05 ? 'the same as' : `${d > 0 ? 'up' : 'down'} by ${n1(d)} since`;
    return `${lead}Your ${nm(q.trait)} ${be(q.trait)} at ${n1(now[q.trait])}, ${move} ${ago}, when ${plural(q.trait) ? 'they were' : 'it was'} at ${n1(then)}.`;
  }
  if (q.intent === 'nudge') {
    const nd = nudge(acts, date, anc, prefer);
    if (nd) {
      const r = nd.route;
      const per = r.perWeek ? `about ${SPOKEN_WORDS[r.perWeek]} ${spokenWorkout(nd.trait, r.label, r.perWeek > 1)} a week for four weeks would bring it back` : 'it would take more than six sessions a week to win it back in four weeks';
      return `${names[nd.trait].replace('&', 'and')} fell the most, by ${n1(nd.drop)} over four weeks; ${per}.`;
    }
    const low = Object.keys(ROUTE_TEMPLATES).sort((a, b) => now[a] - now[b])[0];
    return `Nothing fell by a point or more in the last four weeks. Your lowest body trait is ${nm(low)}, at ${n1(now[low])}.`;
  }
  if (q.intent === 'week') return spokenRecap(acts, date, anc, names, prefer);
  if (q.intent === 'two') return `I heard two traits, ${nm(q.traits[0])} and ${nm(q.traits[1])}. Ask about one at a time: your ${nm(q.traits[0])} ${be(q.traits[0])} at ${n1(now[q.traits[0]])} and your ${nm(q.traits[1])} ${be(q.traits[1])} at ${n1(now[q.traits[1]])}.`;
  return "I can tell you how a trait is doing, when it peaked, how it compares with a few weeks ago, what it would take to raise it, how your week went, or what's slipping.";
}
