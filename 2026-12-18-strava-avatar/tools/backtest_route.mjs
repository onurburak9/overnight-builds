// Backtest for "what would it take": swap the real sessions of one kind in 8-week windows for the template at the same rate; compare.
// Usage: node tools/backtest_route.mjs (uncalibrated) or CAL=1 node tools/backtest_route.mjs (calibrated, what the page uses)
import { readFileSync } from 'node:fs';
const S = await import('../stats.js');
const acts = S.parseCSV(readFileSync(new URL('../activities.csv', import.meta.url), 'utf8'));
const END = '2026-12-18', anc = S.anchors(acts, END);
const DAY = 864e5;
// Backtest: for 8-week windows, replace the real sessions of one trait's kind with the template at the same
// weekly rate, and compare the trait at the window's end (real vs templated).
const kinds = { upper: a => a.sport === 'WeightTraining' && S.muscleMix(a.name).push >= 0.5,
  back: a => a.sport === 'WeightTraining' && S.muscleMix(a.name).pull >= 0.5,
  legs: a => a.sport === 'WeightTraining' && S.muscleMix(a.name).legs >= 0.5 };
const rows = [];
for (const start of ['2025-09-01','2025-11-01','2026-01-05','2026-03-02','2026-09-07','2026-10-19']) {
  const s0 = S.dayMs(start), e0 = s0 + 56 * DAY, end = S.isoDay(e0);
  for (const [k, isK] of Object.entries(kinds)) {
    const inWin = a => { const d = S.dayMs(a.date); return d > s0 && d <= e0; };
    const real = acts.filter(a => inWin(a) && isK(a));
    const perWeek = real.length / 8;
    const kept = acts.filter(a => !(inWin(a) && isK(a)));
    const tpl = (process.env.CAL ? S.calibratedTemplate(acts, k) : S.ROUTE_TEMPLATES[k]), add = [];
    const n = real.length;
    for (let i = 0; i < n; i++) add.push({ ...tpl, date: S.isoDay(s0 + Math.round((i + 0.5) * 56 / n) * DAY), elev: 0, place: '' });
    const vReal = S.traits(acts, end, anc)[k], vTpl = S.traits(kept.concat(add), end, anc)[k];
    rows.push({ start, k, perWeek: +perWeek.toFixed(2), real: vReal, templated: vTpl, diff: +(vTpl - vReal).toFixed(1) });
  }
}
console.table(rows);
const d = rows.map(r => Math.abs(r.diff)); console.log('mean |diff|', (d.reduce((a,b)=>a+b,0)/d.length).toFixed(2), 'max', Math.max(...d));
