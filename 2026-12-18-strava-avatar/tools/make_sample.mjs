// Writes activities.csv: a made-up training log, so the page and the tests run without anyone's real data.
// Every row comes from this script and a fixed seed. Usage: node tools/make_sample.mjs > activities.csv
// The story, invented: long rides in autumn 2025, a quiet winter with a core block, a hiking week in Norway in
// April 2026, a few runs and swims over summer, and steady lifting from August to December 2026.
const DAY = 864e5, T0 = Date.UTC(2025, 3, 21, 12), END = '2026-12-18';
let s = 20261218;
const rnd = () => { s = (s + 0x6D2B79F5) | 0; let t = Math.imul(s ^ (s >>> 15), 1 | s); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
const pick = a => a[Math.floor(rnd() * a.length)], between = (a, b) => a + (b - a) * rnd(), int = (a, b) => Math.round(between(a, b));
const iso = ms => new Date(ms).toISOString().slice(0, 10);
const LIFTS = {
  push: ['Push Day', 'Bench Press / Dip / Lateral Raise', 'Chest Shoulders', 'Push Press / Fly / Tricep Extension'],
  pull: ['Pull Day', 'Pulldown / Face Pull / Curl', 'Back Biceps', 'Barbell Row / Shrug / Curl'],
  legs: ['Lower Body Day', 'Front Squat / Leg Press / Calf Raise', 'Glutes Quadriceps Calves'],
  mixed: ['Upper Body Day', 'Full Body', 'Goblet Squat / Push Press / Pulldown'],
};
const HOME = 'Riverton', NEAR = ['Cedar Lake', 'Pine Ridge', 'Stone Valley', 'Mill Harbor', 'Fox Hollow', 'Elm Bay', 'High Moor', 'Otter Creek'];
const rows = [];
const add = (ms, sport, name, min, km = 0, elev = 0, re = '', lb = '', place = '') => {
  const kcal = Math.round(min * { WeightTraining: 6, Ride: 9, Run: 11, Hike: 7, Walk: 4, Swim: 9, Workout: 5, Yoga: 3 }[sport]);
  if (iso(ms) <= END) rows.push([iso(ms), sport, name, min, km ? km.toFixed(2) : 0, elev, kcal, re, lb, place]);
};
const lift = (ms, kind) => { const min = int(35, 60); add(ms, 'WeightTraining', pick(LIFTS[kind]), min, 0, 0, '', rnd() < 0.5 ? int(4000, 9000) : ''); };
const ride = (ms, lo, hi, place = HOME) => { const km = between(lo, hi); add(ms, 'Ride', pick(['Morning Ride', 'Evening Ride']), Math.round(km * 2.7), km, Math.round(km * between(6, 12)), Math.round(km * between(1.4, 2)), '', place); };
const run = ms => { const km = between(4, 8); add(ms, 'Run', pick(['Morning Run', 'Evening Run']), Math.round(km * 6), km, int(10, 60), Math.round(km * between(9, 14)), '', HOME); };
for (let w = 0; T0 + w * 7 * DAY <= Date.parse(END + 'T12:00:00Z'); w++) {
  const mon = T0 + w * 7 * DAY, d = n => mon + n * DAY, m = iso(mon).slice(0, 7);
  const norway = iso(mon) === '2026-04-13', japan = iso(mon) === '2025-07-14';
  if (norway) { for (let i = 0; i < 6; i++) add(d(i), 'Hike', pick(['Morning Hike', 'Fjord Hike', 'Ridge Hike']), int(120, 260), between(7, 15), int(300, 900), int(60, 130), '', i < 3 ? 'Tromso NO' : 'Lofoten NO'); continue; }
  if (japan) { for (let i = 0; i < 4; i++) add(d(i), 'Walk', 'City Walk', int(60, 120), between(4, 9), int(10, 80), int(10, 25), '', 'Kyoto JP'); continue; }
  if (m <= '2025-08') { lift(d(0), 'push'); if (rnd() < 0.6) lift(d(3), 'mixed'); run(d(5)); }
  else if (m <= '2025-10') { ride(d(1), 20, 35); ride(d(5), 45, 90, rnd() < 0.4 ? pick(NEAR) : HOME); lift(d(3), pick(['legs', 'push', 'pull'])); }
  else if (m <= '2026-02') { if (rnd() < 0.8) lift(d(1), pick(['push', 'pull'])); if (m >= '2026-01') { add(d(2), 'Workout', 'Core Workout', int(12, 25)); if (rnd() < 0.5) add(d(6), 'Yoga', 'Morning Yoga', int(25, 45)); } if (rnd() < 0.4) add(d(5), 'Walk', 'Evening Walk', int(20, 45), between(1.5, 3.5), int(0, 40), int(3, 9), '', HOME); }
  else if (m <= '2026-07') { lift(d(1), pick(['push', 'legs', 'mixed'])); run(d(3)); if (rnd() < 0.5) add(d(5), 'Swim', 'Lunch Swim', int(25, 45), between(0.8, 1.6), 0, int(20, 40), '', HOME); if (rnd() < 0.35) add(d(6), 'Hike', 'Weekend Hike', int(90, 180), between(6, 12), int(150, 500), int(40, 90), '', pick(NEAR)); if (rnd() < 0.2) add(d(4), 'Workout', 'Evening Basketball', int(60, 90), 0, 0, int(50, 90), '', HOME); }
  else { lift(d(0), 'push'); lift(d(2), 'pull'); if (rnd() < 0.7) lift(d(4), pick(['pull', 'legs', 'mixed'])); if (rnd() < 0.15) run(d(6)); }
}
rows.sort((a, b) => b[0].localeCompare(a[0]));
console.log(['date,sport,name,min,km,elev,kcal,re,lb,place', ...rows.map(r => r.join(','))].join('\n'));
