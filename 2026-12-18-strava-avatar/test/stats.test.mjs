import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { topMovers, dayMs, highlights, settings, region, parseCSV, classify, traits, anchors, rawTraits, explain, bodyPlan, muscleMix, weekEnds, TRAITS } from '../stats.js';

const acts = parseCSV(readFileSync(new URL('../activities.csv', import.meta.url), 'utf8'));
const END = '2026-12-18';
const anc = anchors(acts, END);

test('loads the snapshot', () => {
  assert.ok(acts.length >= 150, `got ${acts.length}`);
  for (const a of acts) assert.match(a.date, /^\d{4}-\d{2}-\d{2}$/);
});

test('classifies at least 97% of activities into a real category', () => {
  const other = acts.filter(a => classify(a) === 'other');
  assert.ok(other.length / acts.length < 0.03, `other: ${other.map(a => a.name).join('; ')}`);
});

test('split labels win', () => {
  assert.equal(classify({ sport: 'WeightTraining', name: 'Push Day' }), 'push');
  assert.equal(classify({ sport: 'WeightTraining', name: 'Pull Day' }), 'pull');
  assert.equal(classify({ sport: 'WeightTraining', name: 'Lower Body Day' }), 'legs');
  assert.equal(classify({ sport: 'WeightTraining', name: 'Upper Body Day' }), 'upper');
  assert.equal(classify({ sport: 'WeightTraining', name: 'Biceps Back Glutes' }), 'pull');
  assert.equal(classify({ sport: 'Workout', name: 'Evening Basketball' }), 'court');
  assert.equal(classify({ sport: 'Workout', name: 'Lunch Core Workout' }), 'core');
});

test('"lower back" is not counted as a pull muscle', () => {
  const m = muscleMix('Chest Triceps Lower Back');
  assert.ok(m.push > m.pull);
});

test('traits are deterministic and in range', () => {
  const a = traits(acts, END, anc), b = traits(acts, END, anc);
  assert.deepEqual(a, b);
  for (const k of TRAITS) assert.ok(a[k] >= 0 && a[k] <= 10, `${k}=${a[k]}`);
});

test('traits fade with no training', () => {
  const now = traits(acts, END, anc);
  const later = traits(acts, '2027-04-01', anc);
  for (const k of ['upper', 'back', 'legs', 'engine']) assert.ok(later[k] < now[k], k);
  assert.equal(later.consistency, 0);
});

test('a new workout never lowers its own trait that day', () => {
  const day = '2026-12-19';
  const base = rawTraits(acts, day);
  const cases = [
    [{ date: day, sport: 'Ride', name: 'What-if ride', min: 150, km: 60, elev: 500, re: 120 }, ['legs', 'engine', 'endurance']],
    [{ date: day, sport: 'WeightTraining', name: 'Push Day', min: 50 }, ['upper']],
    [{ date: day, sport: 'WeightTraining', name: 'Pull Day', min: 50 }, ['back']],
  ];
  for (const [a, keys] of cases) {
    const after = rawTraits([...acts, a], day);
    for (const k of keys) assert.ok(after[k] > base[k], `${a.name} ${k}`);
    for (const k of TRAITS) assert.ok(after[k] >= base[k], `${a.name} lowered ${k}`);
  }
});

test('future activities do not count', () => {
  const r1 = rawTraits(acts, '2026-01-01');
  const r2 = rawTraits([...acts, { date: '2026-06-01', sport: 'Run', name: 'x', min: 30, km: 5, re: 50 }], '2026-01-01');
  assert.deepEqual(r1, r2);
});

test('empty and single-activity logs work', () => {
  assert.deepEqual(weekEnds([], END), []);
  assert.deepEqual(weekEnds([], END, false), []);
  const one = [{ date: '2026-12-01', sport: 'Run', name: 'Run', min: 30, km: 5, elev: 0, re: 60, place: '' }];
  const t = traits(one, '2026-12-01', { ...anchors(one, '2026-12-01'), legs: rawTraits(one, '2026-12-01').legs });
  assert.equal(t.legs, 10);
  assert.equal(t.upper, 0);
});

test('October 2025 and December 2026 avatars differ', () => {
  const a = bodyPlan(traits(acts, '2025-10-19', anc));
  const b = bodyPlan(traits(acts, END, anc));
  const diff = Object.keys(a).reduce((s, k) => s + Math.abs(a[k] - b[k]), 0);
  assert.ok(diff > 0.5, `diff ${diff}`);
});

test('every trait has a plain-words reason', () => {
  for (const k of TRAITS) assert.ok(explain(acts, END, k).length > 10, k);
});

test('one trip counts once for explorer', () => {
  assert.equal(region('Tromso NO'), 'Norway');
  assert.equal(region('Lofoten NO'), 'Norway');
  assert.equal(region('Kyoto JP'), 'Japan');
  const tr = traits(acts, END, anc);
  assert.ok(tr.explorer < 10, `explorer ${tr.explorer} should not saturate`);
});

test('hand-labelled strength sessions: at least 90% match', () => {
  const labels = [
    ['Push Day', 'push'], ['Pull Day', 'pull'], ['Lower Body Day', 'legs'], ['Upper Body Day', 'upper'],
    ['Fitbod - Leg Press, Cable Crossover, Push Press', 'push'], ['Fitbod - Hack Squat, Step Up, Calf Raise', 'legs'],
    ['Fitbod - Pullover, Barbell Row, Face Pull', 'pull'], ['Fitbod - Floor Press, Chest Fly, Skullcrusher', 'push'],
    ['Fitbod - Shoulder Press, Pulldown, Leg Press', 'full'], ['Fitbod - Preacher Curl, Shrug, Machine Row', 'pull'],
    ['Fitbod - Leg Curl, Glute Bridge, Lat Pulldown', 'legs'], ['Fitbod - Overhead Press, Lateral Raise, Hammer Curls', 'push'],
    ['Back Biceps', 'pull'], ['Chest Shoulders', 'push'], ['Glutes Quadriceps Calves', 'legs'], ['Shoulders Triceps Calves', 'push'],
    ['Back Biceps Glutes', 'pull'], ['Hamstrings Glutes Triceps', 'legs'], ['Chest Back', 'upper'], ['Calves', 'legs'],
  ];
  const ok = labels.filter(([n, c]) => classify({ sport: 'WeightTraining', name: n }) === c);
  const miss = labels.filter(x => !ok.includes(x)).map(([n, c]) => `${n} -> ${classify({ sport: 'WeightTraining', name: n })} (want ${c})`);
  assert.ok(ok.length / labels.length >= 0.9, miss.join('\n'));
});

test('"leg curl" is a leg move, not a pull move', () => {
  const m = muscleMix('Fitbod - Lying Leg Curl, Leg Extension');
  assert.equal(m.pull, 0);
  assert.equal(m.legs, 1);
});

test('indoor rides with no distance still count', () => {
  const day = '2026-12-19';
  const base = rawTraits(acts, day);
  const after = rawTraits([...acts, { date: day, sport: 'Ride', name: 'Indoor Ride', min: 45, km: 0, elev: 0, re: 50 }], day);
  assert.ok(after.legs > base.legs);
});

test('one short walk does not make an active week', () => {
  const one = [{ date: '2026-12-01', sport: 'Walk', name: 'Walk', min: 20, km: 1.5, elev: 0, re: 3, place: '' }];
  assert.equal(rawTraits(one, '2026-12-02').consistency, 0);
});

test('home turf comes from the data: frequent places are not trips', () => {
  const r = rawTraits(acts, END);
  const e = explain(acts, END, 'explorer');
  assert.ok(!/Riverton/.test(e), e);
  assert.ok(r.explorer >= 3);
});

test('body plan follows the sample log: legs big after the autumn rides, back big after the lifting block', () => {
  const oct = bodyPlan(traits(acts, '2025-10-19', anc));
  const feb = bodyPlan(traits(acts, '2026-02-15', anc));
  const dec = bodyPlan(traits(acts, END, anc));
  assert.ok(oct.thigh - feb.thigh >= 0.15, `thigh ${oct.thigh} -> ${feb.thigh}`);
  assert.ok(dec.lats - feb.lats >= 0.15, `lats ${feb.lats} -> ${dec.lats}`);
  assert.equal(dec.waist, 1);
});

test('the timeline starts after the warm-up', () => {
  const w = weekEnds(acts, END);
  const first = acts.map(a => a.date).sort()[0];
  assert.ok(dayMs(w[0]) - dayMs(first) >= 84 * 864e5, `${first} -> ${w[0]}`);
});

test('lifting-only legs: rides stop moving legs, lifting still does', () => {
  settings.legsFromCardio = false;
  try {
    const day = '2026-12-19';
    const base = rawTraits(acts, day);
    const ride = rawTraits([...acts, { date: day, sport: 'Ride', name: 'Ride', min: 180, km: 80, elev: 600, re: 150 }], day);
    assert.equal(ride.legs, base.legs);
    assert.ok(ride.engine > base.engine);
    const lift = rawTraits([...acts, { date: day, sport: 'WeightTraining', name: 'Lower Body Day', min: 50 }], day);
    assert.ok(lift.legs > base.legs);
  } finally { settings.legsFromCardio = true; }
});

test('a heavier logged session counts more, within limits', () => {
  const day = '2026-12-19';
  const base = rawTraits(acts, day).back;
  const light = rawTraits([...acts, { date: day, sport: 'WeightTraining', name: 'Pull Day', min: 50, lb: 3000 }], day).back - base;
  const heavy = rawTraits([...acts, { date: day, sport: 'WeightTraining', name: 'Pull Day', min: 50, lb: 12000 }], day).back - base;
  const huge = rawTraits([...acts, { date: day, sport: 'WeightTraining', name: 'Pull Day', min: 50, lb: 99999 }], day).back - base;
  assert.ok(heavy > light);
  assert.ok(Math.abs(huge - heavy) < 1e-9, 'capped');
});

test('core peaks after the winter core block, not from "Abs" tacked onto muscle lists', () => {
  let pk = 0, at = '';
  for (const w of weekEnds(acts, END)) { const t = traits(acts, w, anc); if (t.core > pk) { pk = t.core; at = w; } }
  assert.ok(at >= '2026-02-01' && at <= '2026-04-01', at);
});

test('timeline highlights: a few big days, spread out, inside the timeline', () => {
  const w = weekEnds(acts, END);
  const h = highlights(acts, w);
  assert.ok(h.length >= 4 && h.length <= 6);
  for (let i = 1; i < h.length; i++) assert.ok(dayMs(h[i].date) - dayMs(h[i - 1].date) >= 14 * 86400000);
  for (const x of h) { assert.ok(x.week >= 0 && x.week < w.length); assert.ok(x.label.length > 3); }
});

test('a week-long trip with many activities stays a trip', () => {
  const e = explain(acts, '2026-06-20', 'explorer');
  assert.ok(/Norway/.test(e), e);
  const h = highlights(acts, weekEnds(acts, END), 7).map(x => x.label).join('; ');
  assert.ok(/Norway trip/.test(h), h);
});

test('top movers come from the window and the trait', () => {
  const m = topMovers(acts, END, 'back');
  assert.ok(m.length === 3);
  for (const a of m) assert.ok(a.date <= END && a.date >= '2026-09-25');
  assert.deepEqual(topMovers(acts, END, 'explorer'), []);
});

test('the sample log keeps the fixed columns: fixed columns, names are activity titles only', () => {
  const head = readFileSync(new URL('../activities.csv', import.meta.url), 'utf8').split('\n')[0];
  assert.equal(head, 'date,sport,name,min,km,elev,kcal,re,lb,place');
  for (const a of acts) {
    assert.ok(a.name.length <= 60, a.name);
    assert.ok(!/\bw\/|with |@/.test(a.name), `name looks like it tags someone: ${a.name}`);
  }
});

test('routeTo: more target needs at least as many sessions, and doing nothing decays', async () => {
  const S = await import('../stats.js');
  const fs = await import('node:fs');
  const acts = S.parseCSV(fs.readFileSync(new URL('../activities.csv', import.meta.url), 'utf8'));
  const end = '2026-12-18', anc = S.anchors(acts, end);
  const lo = S.routeTo(acts, end, anc, 'legs', 6, 8), hi = S.routeTo(acts, end, anc, 'legs', 9, 8);
  assert.ok(lo.perWeek >= 1 && lo.perWeek <= 6);
  assert.ok(hi.perWeek === null || hi.perWeek >= lo.perWeek);
  assert.ok(lo.baseline < lo.now, 'with no new work the trait fades');
  assert.ok(lo.reached >= 6);
  assert.equal(S.routeTo(acts, end, anc, 'explorer', 5), null);
  // the plan must not touch the input log
  assert.equal(acts.length, S.parseCSV(fs.readFileSync(new URL('../activities.csv', import.meta.url), 'utf8')).length);
});

test('routeTo: a core template classifies as core and an engine run as run', async () => {
  const S = await import('../stats.js');
  assert.equal(S.classify({ ...S.ROUTE_TEMPLATES.core, date: '2026-01-01' }), 'core');
  assert.equal(S.classify({ ...S.ROUTE_TEMPLATES.engine, date: '2026-01-01' }), 'run');
  assert.equal(S.classify({ ...S.ROUTE_TEMPLATES.endurance, date: '2026-01-01' }), 'ride');
});

test('fade time: a longer half-life is a different but reversible view', async () => {
  const S = await import('../stats.js');
  const fs = await import('node:fs');
  const acts = S.parseCSV(fs.readFileSync(new URL('../activities.csv', import.meta.url), 'utf8'));
  const end = '2026-12-18';
  const at = hl => { S.settings.halfLifeDays = hl; return S.traits(acts, end, S.anchors(acts, end)); };
  const a = at(42), b = at(84), c = at(42);
  assert.deepEqual(a, c);
  assert.ok(b.endurance > a.endurance, 'old cardio lingers longer with a 12-week fade');
  // after the lifting block, back is in the top three whatever the fade, and lifting stays above cardio
  const top3 = t => ['upper', 'back', 'legs', 'core', 'engine', 'endurance'].sort((x, y) => t[y] - t[x]).slice(0, 3);
  for (const t of [at(21), a, at(84)]) { assert.ok(top3(t).includes('back')); assert.ok(t.back > t.engine && t.upper > t.endurance); }
  S.settings.halfLifeDays = S.HALF_LIFE_DAYS;
});

test('monthlyMix: hours add up, months are contiguous, every activity lands in a group', async () => {
  const S = await import('../stats.js');
  const fs = await import('node:fs');
  const acts = S.parseCSV(fs.readFileSync(new URL('../activities.csv', import.meta.url), 'utf8'));
  const mix = S.monthlyMix(acts);
  const total = mix.reduce((s, r) => s + r.total, 0);
  const want = acts.reduce((s, a) => s + (a.min || 0), 0) / 60;
  assert.ok(Math.abs(total - want) < 1e-6);
  for (let i = 1; i < mix.length; i++) {
    const [y0, m0] = mix[i - 1].month.split('-').map(Number), [y1, m1] = mix[i].month.split('-').map(Number);
    assert.equal((y1 * 12 + m1) - (y0 * 12 + m0), 1);
  }
  for (const a of acts) assert.ok(S.MIX_GROUPS.includes(S.mixGroup(a)));
  assert.deepEqual(S.monthlyMix([]), []);
});

test('routeTo templates are calibrated to this log and stay within bounds', async () => {
  const S = await import('../stats.js');
  const fs = await import('node:fs');
  const acts = S.parseCSV(fs.readFileSync(new URL('../activities.csv', import.meta.url), 'utf8'));
  for (const k of ['upper', 'back', 'legs']) {
    const t = S.calibratedTemplate(acts, k);
    assert.ok(t.min >= 20 && t.min <= 90, `${k} ${t.min}`);
    assert.equal(t.name, S.ROUTE_TEMPLATES[k].name);
  }
  // with too little history the plain template is used
  assert.equal(S.calibratedTemplate(acts.slice(0, 2), 'legs').min, S.ROUTE_TEMPLATES.legs.min);
});

test('routeTo and nudge only look at sessions up to the chosen day', async () => {
  const S = await import('../stats.js');
  const fs = await import('node:fs');
  const acts = S.parseCSV(fs.readFileSync(new URL('../activities.csv', import.meta.url), 'utf8'));
  const anc = S.anchors(acts, '2026-12-18'), d = '2026-08-30';
  const past = acts.filter(a => S.dayMs(a.date) <= S.dayMs(d));
  const r1 = S.routeTo(acts, d, anc, 'endurance', 9, 4), r2 = S.routeTo(past, d, anc, 'endurance', 9, 4);
  assert.deepEqual(r1, r2);
  assert.ok(r1.baseline <= r1.now, 'with no new work a trait can only fade');
  const n = S.nudge(acts, '2026-12-18', anc);
  assert.ok(n === null || (n.drop >= 1 && n.route.target <= 10));
});

test('contribution cache follows the legs setting', async () => {
  const S = await import('../stats.js');
  const ride = { sport: 'Ride', name: 'Ride', date: '2026-01-01', min: 120, km: 40, elev: 300 };
  const on = S.contribution(ride).legs;
  S.settings.legsFromCardio = false; const off = S.contribution(ride).legs;
  S.settings.legsFromCardio = true; const again = S.contribution(ride).legs;
  assert.ok(on > 0); assert.equal(off, 0); assert.equal(again, on);
});

test('nudge is deterministic and names a plannable trait', async () => {
  const S = await import('../stats.js');
  const fs = await import('node:fs');
  const acts = S.parseCSV(fs.readFileSync(new URL('../activities.csv', import.meta.url), 'utf8'));
  const anc = S.anchors(acts, '2026-12-18');
  for (const w of S.weekEnds(acts, '2026-12-18').filter((_, i) => i % 9 === 0)) {
    const a = S.nudge(acts, w, anc), b = S.nudge(acts, w, anc);
    assert.deepEqual(a, b);
    if (a) assert.ok(Object.keys(S.ROUTE_TEMPLATES).includes(a.trait));
  }
});

test('endurance explanation counts the same sessions the trait does (cardio over an hour)', async () => {
  const S = await import('../stats.js');
  const acts = [{ sport: 'Ride', name: 'Ride', date: '2026-12-01', min: 75, km: 25, elev: 0 }, { sport: 'Run', name: 'Run', date: '2026-12-02', min: 40, km: 6, elev: 0 }];
  assert.ok(S.contribution(acts[0]).endurance > 0);
  assert.match(S.explain(acts, '2026-12-10', 'endurance'), /^1 cardio session over an hour/);
});

test('nudgeHistory with no cooldown matches nudge() every week', async () => {
  const S = await import('../stats.js');
  const end = '2026-12-18', ws = S.weekEnds(acts, end), anc = S.anchors(acts, end);
  const h = S.nudgeHistory(acts, ws, anc, 0);
  assert.equal(h.length, ws.length);
  ws.forEach((w, i) => { const n = S.nudge(acts, w, anc); assert.equal(h[i].trait, n ? n.trait : null, w); });
});

test('a 1-week cooldown never names the same trait twice in a row while another trait fell', async () => {
  const S = await import('../stats.js');
  const end = '2026-12-18', ws = S.weekEnds(acts, end), anc = S.anchors(acts, end);
  const off = S.nudgeHistory(acts, ws, anc, 0), on = S.nudgeHistory(acts, ws, anc, 1);
  // quiet weeks are the same either way: the rule only changes which trait is named
  assert.deepEqual(on.map(h => !h.trait), off.map(h => !h.trait));
  for (let i = 1; i < on.length; i++) {
    if (on[i].trait && on[i].trait === on[i - 1].trait) {
      // a repeat is allowed only when no other trait fell 1+ point that week
      const t = S.dayMs(ws[i]), then = S.traits(acts, S.isoDay(t - 28 * 864e5), anc), now = S.traits(acts, ws[i], anc);
      const others = Object.keys(S.ROUTE_TEMPLATES).filter(k => k !== on[i].trait && then[k] - now[k] >= 1);
      assert.equal(others.length, 0, ws[i]);
    }
  }
  const a = S.nudgeStats(off), b = S.nudgeStats(on);
  assert.ok(b.repeats < a.repeats && b.longest <= a.longest);
  assert.equal(a.quiet + Object.values(a.counts).reduce((s, n) => s + n, 0), ws.length);
});

test('nudgeStats counts runs and quiet weeks', async () => {
  const S = await import('../stats.js');
  const h = ['a', 'a', null, 'b', 'b', 'b', 'a'].map((trait, i) => ({ week: String(i), trait }));
  assert.deepEqual(S.nudgeStats(h), { counts: { a: 3, b: 3 }, quiet: 1, longest: 3, repeats: 3, weeks: 7 });
});

test('nudge(prefer) names the preferred trait only when it also fell', async () => {
  const S = await import('../stats.js');
  const end = '2026-12-18', ws = S.weekEnds(acts, end), anc = S.anchors(acts, end);
  const on = S.nudgeHistory(acts, ws, anc, 1);
  ws.forEach((w, i) => { const n = S.nudge(acts, w, anc, on[i].trait); assert.equal(n ? n.trait : null, on[i].trait, w); });
  const w0 = ws.filter(w => S.nudge(acts, w, anc)).at(-1);
  const plain = S.nudge(acts, w0, anc), odd = S.nudge(acts, w0, anc, 'no-such-trait');
  assert.equal(odd.trait, plain.trait);
});

test('weekChange counts the days since the previous Sunday (no overlap with the week before) and orders moves by size', async () => {
  const S = await import('../stats.js');
  const end = '2026-12-18', anc = S.anchors(acts, end);
  assert.equal(S.weekSpan(end), 5); assert.equal(S.weekSpan('2026-12-13'), 7);
  const wc = S.weekChange(acts, end, anc);
  const t = S.dayMs(end), wk = acts.filter(a => S.dayMs(a.date) <= t && S.dayMs(a.date) > t - 5 * 864e5);
  assert.equal(wc.sessions, wk.length);
  const ws = S.weekEnds(acts, end), prevEnd = ws[ws.length - 2];
  assert.equal(prevEnd, '2026-12-13');
  const full = S.weekChange(acts, prevEnd, anc), tp = S.dayMs(prevEnd);
  assert.equal(full.sessions, acts.filter(a => S.dayMs(a.date) <= tp && S.dayMs(a.date) > tp - 7 * 864e5).length);
  assert.equal(wc.sessions + full.sessions, acts.filter(a => S.dayMs(a.date) <= t && S.dayMs(a.date) > tp - 7 * 864e5).length);
  assert.ok(wc.moves.length <= 2);
  wc.moves.forEach(m => assert.ok(Math.abs(m.d) >= 0.3));
  for (let i = 1; i < wc.moves.length; i++) assert.ok(Math.abs(wc.moves[i - 1].d) >= Math.abs(wc.moves[i].d));
  assert.deepEqual(S.weekChange([], end, anc), { sessions: 0, minutes: 0, moves: [] });
});

test('spokenRecap is short, symbol-free and agrees with weekChange and nudge', async () => {
  const S = await import('../stats.js');
  const N = { upper: 'Chest & shoulders', back: 'Back', legs: 'Legs', core: 'Core', engine: 'Engine', endurance: 'Endurance', explorer: 'Explorer', consistency: 'Consistency' };
  const end = '2026-12-18', ws = S.weekEnds(acts, end), anc = S.anchors(acts, end);
  for (const w of ws) {
    const t = S.spokenRecap(acts, w, anc, N);
    assert.ok(t.split(/\s+/).length <= 65, `${w}: ${t}`);
    assert.doesNotMatch(t, /[&+%\/·]|undefined|NaN|-\d/, w);
    const nd = S.nudge(acts, w, anc);
    if (nd) assert.match(t, new RegExp(N[nd.trait].replace('&', 'and')));
    else assert.match(t, /Nothing fell/);
  }
  assert.match(S.spokenRecap([], end, anc, N), /^No sessions this week\./);
});

test('edge weeks: first timeline week, last partial week, and a one-activity log', async () => {
  const S = await import('../stats.js');
  const N = { upper: 'Chest & shoulders', back: 'Back', legs: 'Legs', core: 'Core', engine: 'Engine', endurance: 'Endurance', explorer: 'Explorer', consistency: 'Consistency' };
  const end = '2026-12-18', ws = S.weekEnds(acts, end), anc = S.anchors(acts, end);
  // the last entry is the end day itself (a partial week), the one before is a Sunday
  assert.equal(ws.at(-1), end);
  assert.equal(new Date(S.dayMs(ws.at(-2))).getUTCDay(), 0);
  // the first timeline week still has 4 weeks of history behind it, so the nudge compares real numbers
  const first = S.nudgeHistory(acts, ws.slice(0, 1), anc, 1)[0];
  assert.equal(first.week, ws[0]);
  assert.ok(S.dayMs(ws[0]) - 28 * 864e5 >= Math.min(...acts.map(a => S.dayMs(a.date))));
  // a cooldown on a one-week history can't skip anything
  assert.equal(first.skipped, null);
  // a log with one activity: everything still runs and reads sensibly
  const one = [acts.find(a => a.sport === 'Ride')];
  const w1 = S.weekEnds(one, one[0].date, false), a1 = S.anchors(one, one[0].date);
  const h1 = S.nudgeHistory(one, w1, a1, 1);
  assert.equal(h1.length, w1.length);
  const t = S.spokenRecap(one, one[0].date, a1, N);
  assert.match(t, /^This week you logged one session/);
  assert.doesNotMatch(t, /NaN|undefined/);
});

test('parseAsk routes every labelled question in the tuned sets', async () => {
  const S = await import('../stats.js');
  for (const f of ['ask_dev', 'ask_heldout', 'ask_blind', 'ask_blind2', 'ask_blind3']) {
    for (const [q, i, t] of JSON.parse(readFileSync(new URL(`./${f}.json`, import.meta.url), 'utf8'))) {
      const p = S.parseAsk(q);
      assert.deepEqual([p.intent, p.trait], [i, t], `${f}: ${q}`);
    }
  }
});

test('parseAsk on the frozen blind set (never tuned on): at least 62 of 80 right, at most 7 wrong answers', async () => {
  const S = await import('../stats.js');
  const rows = JSON.parse(readFileSync(new URL('./ask_blind4.json', import.meta.url), 'utf8'));
  let ok = 0, wrong = 0;
  for (const [q, i, t] of rows) { const p = S.parseAsk(q); if (p.intent === i && p.trait === t) ok++; else if (!['unknown', 'two'].includes(p.intent)) wrong++; }
  assert.ok(ok >= 62 && wrong <= 7, `${ok} right, ${wrong} wrong`);
});

test('parseAsk on frozen blind set 5 (written after the review, never tuned on): at least 72 of 80 right, at most 2 wrong', async () => {
  const S = await import('../stats.js');
  const rows = JSON.parse(readFileSync(new URL('./ask_blind5.json', import.meta.url), 'utf8'));
  let ok = 0, wrong = 0;
  for (const [q, i, t] of rows) { const p = S.parseAsk(q); if (p.intent === i && p.trait === t) ok++; else if (!['unknown', 'two'].includes(p.intent)) wrong++; }
  assert.ok(ok >= 72 && wrong <= 2, `${ok} right, ${wrong} wrong`);
});

test('Ask after the review: months, totals, breaks, plan length, actions', async () => {
  const S = await import('../stats.js');
  const N = { upper: 'Chest & shoulders', back: 'Back', legs: 'Legs', core: 'Core', engine: 'Engine', endurance: 'Endurance', explorer: 'Explorer', consistency: 'Consistency' };
  const end = '2026-12-18', anc = S.anchors(acts, end), ws = S.weekEnds(acts, end);
  const p = S.parseAsk('how were my legs in june');
  assert.deepEqual([p.intent, p.trait, p.month, p.year], ['levelAt', 'legs', 5, null]);
  const a = S.answerAsk(acts, end, anc, N, p, ws);
  const june = ws.filter(w => w.slice(0, 7) === '2026-06').pop();
  assert.ok(a.includes('June 28, 2026') || a.includes(june.slice(8).replace(/^0/, '')), a);
  assert.ok(a.includes(String(Math.round(S.traits(acts, june, anc).legs * 10) / 10).replace(/\.0$/, '')), a);
  const p2 = S.parseAsk('what were my legs in august 2025');
  assert.equal(p2.year, 2025);
  assert.match(S.answerAsk(acts, end, anc, N, p2, ws), /August \d+, 2025/);
  assert.match(S.answerAsk(acts, end, anc, N, S.parseAsk('how was my core in january 2025'), ws), /isn't on the timeline/);
  for (const q of ['how far did i ride this month', 'how many km did i run', 'how much would my legs drop if i stopped for a month', 'how many weeks to get my legs to 8', 'book me a core class'])
    assert.equal(S.parseAsk(q).intent, 'unknown', q);
  assert.equal(S.parseAsk('how many push days a week would it take to get my chest to 8').intent, 'take');
  assert.match(S.answerAsk(acts, end, anc, N, S.parseAsk('how far did i ride this month'), ws), /don't keep totals/);
  assert.equal(S.parseAsk('how do my legs compare to back in january').intent, 'compare');
  assert.match(S.answerAsk(acts, end, anc, N, S.parseAsk('how do my legs compare to back in january'), ws), /^On January/);
});

test('parseAsk slots: target, weeks back, and "back" as a plain word', async () => {
  const S = await import('../stats.js');
  assert.equal(S.parseAsk('what would it take to get my legs to seven').target, 7);
  assert.equal(S.parseAsk('what would it take to raise my core').target, null);
  assert.equal(S.parseAsk('how do my legs compare to three months ago').weeks, 13);
  assert.equal(S.parseAsk('compare my core to six weeks ago').weeks, 6);
  assert.equal(S.parseAsk('how can i get my engine back up').trait, 'engine');
  assert.equal(S.parseAsk('call me back in ten minutes').intent, 'unknown');
});

test('answerAsk: every intent and trait, every week, gives a short spoken answer with real numbers', async () => {
  const S = await import('../stats.js');
  const N = { upper: 'Chest & shoulders', back: 'Back', legs: 'Legs', core: 'Core', engine: 'Engine', endurance: 'Endurance', explorer: 'Explorer', consistency: 'Consistency' };
  const ws = weekEnds(acts, END);
  const qs = [];
  for (const k of TRAITS) qs.push({ intent: 'level', trait: k }, { intent: 'best', trait: k }, { intent: 'take', trait: k, target: null }, { intent: 'take', trait: k, target: 9 }, { intent: 'compare', trait: k, weeks: 4 }, { intent: 'compare', trait: k, weeks: 12 });
  qs.push({ intent: 'nudge' }, { intent: 'week' }, { intent: 'unknown' });
  for (const w of ws.filter((_, i) => i % 6 === 0 || i === ws.length - 1)) for (const q of qs) {
    const a = S.answerAsk(acts, w, anc, N, q, ws);
    assert.doesNotMatch(a, /NaN|undefined|null|&|[<>%]/, `${w} ${JSON.stringify(q)}: ${a}`);
    assert.ok(a.split(/\s+/).length <= 65, `${w} ${q.intent}: too long`);
  }
  const t = traits(acts, END, anc);
  assert.match(S.answerAsk(acts, END, anc, N, { intent: 'level', trait: 'legs' }, ws), new RegExp(`at ${String(t.legs)} out of 10`));
  // best: the week it names really holds the peak value it names
  const b = S.answerAsk(acts, END, anc, N, { intent: 'best', trait: 'endurance' }, ws);
  const peak = Math.max(...ws.map(w => traits(acts, w, anc).endurance));
  assert.match(b, new RegExp(`peaked at ${Number.isInteger(peak) ? peak : peak.toFixed(1)} in the week that ended`));
});

test('parseAsk on Whisper transcripts (Piper voice -> Whisper base.en): misses stay mostly safe', async () => {
  const S = await import('../stats.js');
  const rows = JSON.parse(readFileSync(new URL('./ask_voice_base_en.json', import.meta.url), 'utf8'));
  let ok = 0, wrong = 0, okB4 = 0;
  for (const [, heard, i, t, set] of rows) {
    const p = S.parseAsk(heard), good = p.intent === i && p.trait === t;
    if (set === 'ask_blind4.json') { okB4 += good; continue; }
    ok += good; if (!good && !['unknown', 'two'].includes(p.intent)) wrong++;
  }
  assert.ok(ok >= 255 && wrong <= 2, `tuned sets heard: ${ok}/270, ${wrong} wrong`);
  assert.ok(okB4 >= 53, `blind 4 heard: ${okB4}/80`);
});

test('parseAsk/answerAsk review fixes: last "to" target, fractions, spans, two traits, ranges, court', async () => {
  const S = await import('../stats.js');
  const N = { upper: 'Chest & shoulders', back: 'Back', legs: 'Legs', core: 'Core', engine: 'Engine', endurance: 'Endurance', explorer: 'Explorer', consistency: 'Consistency' };
  const P = q => S.parseAsk(q);
  assert.equal(P('what would it take to get my legs from 4 to 8').target, 8);
  assert.deepEqual([P('what do i need to do in 2 weeks to get my legs to 8').target, P('what do i need to do in 2 weeks to get my legs to 8').weeks], [8, 2]);
  assert.equal(P('what would it take to get my legs to nine point five').target, 9.5);
  assert.equal(P('get my core to eight and a half').target, 8.5);
  assert.equal(P('compare my legs to twelve weeks ago').weeks, 12);
  assert.equal(P('how does my core compare to a year ago').weeks, 52);
  assert.equal(P('how are my legs compared to last week').weeks, 1);
  assert.equal(P('is my core better than my legs').intent, 'two');
  assert.equal(P('how is my upper back').trait, 'back');
  assert.notEqual(P('how much did i play on the court this week').trait, 'core');
  assert.equal(P('hows my court').trait, 'core');
  const ws = weekEnds(acts, END);
  assert.match(S.answerAsk(acts, END, anc, N, P('raise my legs to 12'), ws), /^The scale runs from 0 to 10/);
  assert.match(S.answerAsk(acts, END, anc, N, P('what would it take to get my core to 9 in two weeks'), ws), /two weeks/);
  assert.match(S.answerAsk(acts, ws[2], anc, N, P('how do my legs compare to a year ago'), ws), /isn't long enough/);
  assert.match(S.answerAsk(acts, END, anc, N, P('is my back better than it was before'), ws), /^I took that as four weeks back/);
  assert.match(S.answerAsk(acts, END, anc, N, P('is my core better than my legs'), ws), /^I heard two traits/);
});

test('answerAsk "best" gives the same answer with the page\'s precomputed series', async () => {
  const S = await import('../stats.js');
  const N = { upper: 'Chest & shoulders', back: 'Back', legs: 'Legs', core: 'Core', engine: 'Engine', endurance: 'Endurance', explorer: 'Explorer', consistency: 'Consistency' };
  const ws = weekEnds(acts, END), series = ws.map(w => traits(acts, w, anc));
  for (const k of TRAITS) for (const d of [ws[20], END]) {
    const q = { intent: 'best', trait: k };
    assert.equal(S.answerAsk(acts, d, anc, N, q, ws, null, series), S.answerAsk(acts, d, anc, N, q, ws));
  }
});

test('parseCSV handles quoted commas and skips rows with the wrong cell count', async () => {
  const S = await import('../stats.js');
  const csv = ['date,sport,name,min,km,elev,kcal,re,lb,place',
    '2026-01-02,Ride,"Ride, easy",60,20,100,0,,,"Riverton, East"',
    '2026-01-03,Run,Bad,row,1,2,3,4,5,6,7,8',
    '2026-01-04,Run,"Say ""hi""",30,5,0,0,,,'].join('\n');
  const rows = S.parseCSV(csv);
  assert.equal(rows.length, 2);
  assert.equal(S.parseCSV('date,sport,name,min,km\n2026-01-05,Run,Short,30').length, 1, 'short rows are padded');
  assert.equal(rows[0].name, 'Ride, easy'); assert.equal(rows[0].min, 60); assert.equal(rows[0].place, 'Riverton, East');
  assert.equal(rows[1].name, 'Say "hi"'); assert.equal(rows[1].km, 5);
});

test('a lifting session classified as core is not counted twice', async () => {
  const S = await import('../stats.js');
  const lift = { date: '2026-01-05', sport: 'WeightTraining', name: 'Abs', min: 10, km: 0, elev: 0, lb: 0 };
  assert.equal(S.classify(lift), 'core');
  assert.ok(S.contribution(lift).core <= 10 / 50 + 1e-9, 'lifting dose only, no core-workout bonus');
  const work = { date: '2026-01-05', sport: 'Workout', name: 'Core', min: 10, km: 0, elev: 0, lb: 0 };
  assert.ok(S.contribution(work).core > 0.3);
});

test('answerAsk with an empty log says so, with no undefined or NaN', async () => {
  const S = await import('../stats.js');
  const N = { upper: 'Chest & shoulders', back: 'Back', legs: 'Legs', core: 'Core', engine: 'Engine', endurance: 'Endurance', explorer: 'Explorer', consistency: 'Consistency' };
  const anc = S.anchors([], '2026-12-18');
  for (const q of ['how are my legs', 'when did my legs peak', 'how do my legs compare to 3 weeks ago', 'what would it take to get my legs to 8', 'how was my week', 'whats slipping', 'how were my legs in june', 'foo']) {
    const a = S.answerAsk([], '2026-12-18', anc, N, S.parseAsk(q), []);
    assert.ok(!/undefined|NaN/.test(a), `${q}: ${a}`);
  }
});

test('multi-exercise names split on " / " and an even push/pull split is upper', async () => {
  const S = await import('../stats.js');
  const W = name => S.classify({ sport: 'WeightTraining', name });
  assert.equal(W('Leg Press / Pulldown / Calf Raise'), 'legs');
  assert.equal(W('Row / Pulldown / Push Press'), 'pull');
  assert.equal(W('Chest Back'), 'upper');
  assert.equal(W('Back Chest Triceps Biceps'), 'upper');
  assert.equal(W('Push Day'), 'push');
  assert.equal(W('Chest Shoulders Glutes Calves'), 'full');
  assert.equal(W('Back Biceps Glutes Calves'), 'full');
});

test('Ask after the second review: level on the partial week matches the week line; Heard-as fields exist', async () => {
  const S = await import('../stats.js');
  const N = { upper: 'Chest & shoulders', back: 'Back', legs: 'Legs', core: 'Core', engine: 'Engine', endurance: 'Endurance', explorer: 'Explorer', consistency: 'Consistency' };
  const end = '2026-12-18', anc = S.anchors(acts, end), ws = S.weekEnds(acts, end);
  const wc = S.weekChange(acts, end, anc, 8), back = wc.moves.find(m => m.k === 'back');
  const a = S.answerAsk(acts, end, anc, N, S.parseAsk('how is my back'), ws);
  if (back) assert.ok(a.includes(`${back.d > 0 ? 'up' : 'down'} ${Math.abs(back.d)}`), a);
  assert.match(a, /last Sunday/);
  assert.match(S.answerAsk(acts, '2026-12-13', anc, N, S.parseAsk('how is my back'), ws), /last week/);
  const mar = ws.find(w => w.startsWith('2026-03'));
  assert.match(S.answerAsk(acts, mar, anc, N, S.parseAsk('how were my legs in may'), ws), /comes after the week/);
  const y = S.parseAsk('how were my legs in 2025');
  assert.deepEqual([y.intent, y.year, y.yearOnly], ['levelAt', 2025, true]);
  assert.match(S.answerAsk(acts, end, anc, N, y, ws), /December 28, 2025/);
  for (const q of ['how much stronger is my back', 'how much has my core changed since last month']) assert.notEqual(S.parseAsk(q).intent, 'unknown', q);
});

test('Ask month ranges: from june to august, and november to february across the new year', async () => {
  const S = await import('../stats.js');
  const N = { upper: 'Chest & shoulders', back: 'Back', legs: 'Legs', core: 'Core', engine: 'Engine', endurance: 'Endurance', explorer: 'Explorer', consistency: 'Consistency' };
  const end = '2026-12-18', anc = S.anchors(acts, end), ws = S.weekEnds(acts, end);
  assert.match(S.answerAsk(acts, end, anc, N, S.parseAsk('how did my legs change from june to august'), ws), /from [\d.]+ on June 28, 2026 to [\d.]+ on August 30, 2026/);
  assert.match(S.answerAsk(acts, end, anc, N, S.parseAsk('back from november to february'), ws), /November 30, 2025 to [\d.]+ on February 22, 2026/);
  assert.equal(S.parseAsk('my endurance between may and july').month2, 6);
});

test('Ask muscle words map to traits; two traits by synonym; arms get an honest answer', async () => {
  const S = await import('../stats.js');
  const N = { upper: 'Chest & shoulders', back: 'Back', legs: 'Legs', core: 'Core', engine: 'Engine', endurance: 'Endurance', explorer: 'Explorer', consistency: 'Consistency' };
  const cases = { 'how are my glutes': 'legs', 'how are my hamstrings': 'legs', 'how are my calves': 'legs', 'how are my delts': 'upper', 'how is my six pack': 'core', 'how are my obliques': 'core', 'how are my traps': 'back' };
  for (const [q, k] of Object.entries(cases)) assert.deepEqual([S.parseAsk(q).intent, S.parseAsk(q).trait], ['level', k], q);
  assert.deepEqual(S.parseAsk('how are my abs and lats').traits.sort(), ['back', 'core']);
  assert.equal(S.parseAsk('get my legs back to 8').intent, 'take');          // bare "back" still isn't the trait
  for (const q of ['how are my arms', 'are my biceps growing']) assert.equal(S.parseAsk(q).why, 'arms', q);
  const end = '2026-12-18', anc = S.anchors(acts, end);
  assert.match(S.answerAsk(acts, end, anc, N, S.parseAsk('how are my arms')), /Push days count toward chest and shoulders/);
});

test('Ask spoken years, "last january", "back on track", "most consistent"', async () => {
  const S = await import('../stats.js');
  const y = S.parseAsk('legs in twenty twenty five');
  assert.deepEqual([y.intent, y.trait, y.year], ['levelAt', 'legs', 2025]);
  assert.equal(S.parseAsk('core in two thousand twenty six').year, 2026);
  assert.equal(S.parseAsk('how were my legs in june twenty twenty six').year, 2026);
  assert.deepEqual([S.parseAsk('how were my traps last january').intent, S.parseAsk('how were my traps last january').month], ['levelAt', 0]);
  assert.equal(S.parseAsk('what should i work on to get back on track').intent, 'nudge');
  assert.equal(S.parseAsk('how is my back').trait, 'back');
  assert.deepEqual([S.parseAsk('when was i most consistent').intent, S.parseAsk('when was i most consistent').trait], ['best', 'consistency']);
});

test('askWord names the muscle word behind a trait, and nothing when the trait itself is named', async () => {
  const S = await import('../stats.js');
  assert.equal(S.askWord('how are my glutes', 'legs'), 'glutes');
  assert.equal(S.askWord('whats my six pack at', 'core'), 'six pack');
  assert.equal(S.askWord('how are my lats', 'back'), 'lats');
  assert.equal(S.askWord('how are my legs', 'legs'), null);
  assert.equal(S.askWord('my chest and delts', 'upper'), null);
  assert.equal(S.askWord('how is my endurance', 'endurance'), null);
});
