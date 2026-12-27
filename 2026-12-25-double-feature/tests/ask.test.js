// Questions in plain words: checking Claude's constraints, and the answers against a plain search. Needs out/. node --test tests/ask.test.js
const test = require('node:test'), A = require('node:assert'), { E, Ask, days, ctx, o } = require('./ctx.js');
let seed = 5; const rnd = n => (seed = (seed * 48271) % 2147483647) % n, pick = L => L[rnd(L.length)], K = ctx.films.map(f => f.k), t = m => `${Math.floor(m / 60)}:${String(m % 60).padStart(2, '0')}`;
const S = a => Ask.clean(a, ctx), run = a => Ask.search(S(a), days, o);
// every ordered set of films in a day, judged one condition at a time from the raw answer, not from clean()'s output
function plain(a) {
  const s = S(a), out = new Set(), m = x => E.mins5(x);
  for (const D of days) { if (a.days && !a.days.includes(D.d)) continue;
    const L = [...D.list].sort((x, y) => x.start - y.start), go = (F, i) => {
      if (F.length === (a.count || 1)) {
        const pl = []; if (a.start) pl.push({ title: 's', station: s.start.station, start: m(a.start.at), end: m(a.start.at) }); if (a.end) pl.push({ title: 'e', station: s.end.station, start: m(a.end.at), end: m(a.end.at) }); for (const b of s.busy) pl.push(b);
        if (new Set(F.map(E.film)).size < F.length || F.some(f => f.soldOut)) return; if (a.start && F[0].start <= m(a.start.at)) return; if (a.end && E.out(F.at(-1), o) > m(a.end.at)) return;
        if (a.from && F[0].start < m(a.from)) return; if (a.to && E.out(F.at(-1), o) > m(a.to)) return; if (a.maxMin && F.some(f => f.runtime > a.maxMin)) return; if (a.totalMax && F.reduce((n, f) => n + f.runtime, 0) > a.totalMax) return;
        if (a.film35 && !F.some(f => /35 ?mm/i.test(f.format || ''))) return; if (a.twoCinemas && F.every(f => f.cinema === F[0].cinema)) return; if (a.cinemas && F.some(f => !a.cinemas.includes(f.cinema))) return; if (a.only && F.some(f => !a.only.includes(E.film(f)))) return;
        for (const b of s.busy) for (const f of F) { if (f.start < b.end && E.out(f, o) > b.start) return; if (a.around === 'before' && f.start >= b.start) return; if (a.around === 'after' && f.start < b.end) return; }
        const ev = E.evening(D.day, F, pl, o); if (ev.state !== 'ok' && !(a.tightOk && ev.state === 'tight')) return;
        if (!a.busy) for (const p of ev.parts) if (p.a.cinema && p.b.cinema && p.slack > o.gapMax) return;
        out.add(D.d + F.map(f => E.film(f) + f.start).join()); return; }
      for (let j = i; j < L.length; j++) go([...F, L[j]], j + 1); }; go([], 0); }
  return out;
}
const flat = R => new Set(R.flatMap(x => [x, ...x.more]).map(x => x.d + x.films.map(f => E.film(f) + f.start).join()));
// made-up constraints of every kind
function made(i) {
  const a = { days: [pick(ctx.days)], count: 1 + rnd(i % 8 ? 2 : 3) }, st = () => ctx.stations.labels[rnd(ctx.stations.labels.length)];
  if (rnd(3) === 0) a.from = t(720 + rnd(400)); if (rnd(3) === 0) a.to = t(1200 + rnd(240)); if (rnd(4) === 0) a.start = { near: st(), at: t(660 + rnd(420)) }; if (rnd(4) === 0) a.end = { near: st(), at: t(1230 + rnd(200)) };
  if (rnd(3) === 0) { const f = 1020 + rnd(180); a.busy = [{ what: 'dinner', near: st(), from: t(f), to: t(f + 60 + rnd(60)) }]; if (rnd(2)) a.around = pick(['before', 'after']); }
  if (rnd(6) === 0) a.maxMin = 100; if (rnd(6) === 0) a.totalMax = 200; if (rnd(6) === 0) a.film35 = true; if (rnd(6) === 0 && a.count > 1) a.twoCinemas = true; if (rnd(6) === 0) a.cinemas = ['filmforum', 'quad']; if (rnd(6) === 0) a.tightOk = true; if (rnd(6) === 0) a.only = K.filter(() => rnd(2));
  if (a.to && a.from && E.mins(a.to) <= E.mins(a.from)) delete a.to;
  return a;
}
test('answers match a plain search', () => {
  let some = 0, none = 0;
  for (let i = 0; i < 160; i++) {
    const a = made(i);
    const g = flat(run(a)), p = plain(a); A.deepEqual([...g].sort(), [...p].sort(), JSON.stringify(a)); g.size ? some++ : none++;
  }
  A.ok(some > 60 && none > 5, `${some} with answers, ${none} without`);
});
test('odd answers from the model never break it', () => {
  for (const a of [null, [], 'x', 3]) A.equal(S(a), null);
  const junk = [null, undefined, '', 'x', -1, 99, 1e9, [], {}, [null], [{}], true, '25:99', '7pm', '99:00', ['2026-12-27', 'x'], '<b>'], F = ['days', 'count', 'from', 'to', 'startBy', 'start', 'end', 'busy', 'around', 'with', 'withFirst', 'inOrder', 'missing', 'only', 'oneOf', 'not', 'cinemas', 'film35', 'captions', 'once', 'maxMin', 'gapMin', 'close', 'sort', 'cant'];
  for (let i = 0; i < 600; i++) { const a = {}; for (const f of F) if (rnd(3) === 0) a[f] = pick(junk); if (rnd(2)) a.start = { near: pick(junk), at: pick(junk) }; if (rnd(2)) a.busy = [{ what: pick(junk), near: pick(junk), from: pick(junk), to: pick(junk) }]; a.days ??= [pick(ctx.days)];
    const s = S(a), R = Ask.search(s, days, o); A.equal(typeof Ask.say(R, s, ctx, o), 'string'); A.ok(Ask.heard(s, ctx)); if (!R.length && i % 5 === 0) for (const r of Ask.relax(s, days, o)) A.equal(Ask.search(Ask.loosen(s, r.k), days, o).length, r.n, r.k); }
});
test('says what it dropped, and never swaps in something else quietly', () => {
  A.equal(run({ missing: ['Casablanca'], days: ['2026-12-26'] }).length, 0); A.match(Ask.say([], S({ missing: ['Casablanca'] }), ctx, o), /Casablanca isn’t in these/);
  A.equal(run({ days: ['2027-01-09'] }).length, 0); A.match(Ask.say([], S({ days: ['2027-01-09'] }), ctx, o), /January 3/); A.equal(run({ cinemas: ['nowhere'] }).length, 0); A.equal(run({ only: ['nothing'] }).length, 0);
  A.ok(S({ start: { near: 'Atlantis', at: '13:00' } }).bad.some(x => /Atlantis/.test(x))); A.ok(S({ end: { near: '30 Av' } }).bad.length); });
test('on foot, and a named film with its own hour', () => { for (const x of run({ days: ['2026-12-29'], onFoot: true, busy: [{ what: 'dinner', near: '14 St-Union Sq', from: '20:00', films: 'before' }] })) A.ok(['quad', 'filmforum'].includes(x.films[0].cinema)); const D = days[1], k = D.list.map(E.film).find(k => D.list.some(f => E.film(f) === k && f.start < 1020) && run({ days: [D.d], with: [k], withFirst: false, withFrom: '17:00' }).length), R = run({ days: [D.d], with: [k], withFirst: false, withFrom: '17:00' }); A.ok(R.length); for (const x of R) A.ok(x.films[1].start >= 1020); });
test('nothing before you set out', () => { for (const x of run({ days: ['2026-12-27'], start: { near: '34 St-Penn Station', at: '13:15' } })) A.ok(x.films[0].start > 795 + 10); });
test('one of each kind, last chances, and going on when a film is missing', () => {
  const G = [K.slice(0, 20), K.slice(20, 45)]; for (const x of run({ days: ['2026-12-27'], oneOf: G }).slice(0, 300)) A.ok(x.films.length === 2 && G.every(g => x.films.some(f => g.includes(E.film(f)))));
  const L = run({ lastBy: '2026-12-27' }), after = new Set(days.filter(D => D.d > '2026-12-27').flatMap(D => D.list.map(E.film))); A.ok(L.length > 3); for (const x of L) A.ok(!after.has(E.film(x.films[0])));
  const s = S({ missing: ['Wicked'], days: ['2026-12-27'] }), r = Ask.relax(s, days, o); A.deepEqual(r.map(x => x.k), ['none']); A.equal(Ask.search(Ask.loosen(s, 'none'), days, o).length, r[0].n);
});
test('stations: the name first, then the line', () => {
  const N = v => Ask.findStation(ctx.stations, v).map(i => ctx.stations.labels[i]); A.match(N('2 Av').join(), /^2 Av \(/); A.equal(N('2 Av').length, 1); A.equal(N('86 St 6').length, 1); A.ok(N('7 Av').every(x => /^7 Av \(/.test(x))); A.ok(N('86 St').length > 3); A.equal(N('nowhere').length, 0); A.equal(N('14 St-Union Sq').length, 1); A.equal(N('Avenue J').length, 1); A.equal(N('zzz 6').length, 0); });
test('plans on the board: no film inside one, a new start replaces an asked one, and a way out', () => {
  const st = Ask.findStation(ctx.stations, '14 St-Union Sq')[0], D = p => days.map(x => ({ ...x, plans: x.d === '2026-12-28' ? p : [] })), dinner = { title: 'Dinner', station: st, start: 1020, end: 1260 };
  for (const x of Ask.search(S({ days: ['2026-12-28'], start: { near: '14 St-Union Sq', at: '18:00' } }), D([dinner]), o)) A.ok(x.films[0].start + 15 >= 1260);
  const old = { title: 'Set out', station: st, start: 780, end: 780, here: true, edge: 'first', asked: true }, a = { days: ['2026-12-28'], to: '14:30' }; A.equal(Ask.search(S(a), D([old]), o).length, 0); A.ok(Ask.relax(S(a), D([old]), o).some(r => r.k === 'ignore' && r.n > 0)); A.ok(Ask.search(S({ ...a, start: { near: '14 St-Union Sq', at: '11:00' } }), D([old]), o).length > 0);
});
test('near a place with no time, and nothing dropped in silence', () => {
  const R = run({ days: ['2026-12-27'], start: { near: 'Atlantic Av-Barclays Ctr' }, close: true }); A.equal(R[0].films[0].cinema, 'bam'); A.ok(S({ close: true }).bad.length && !S({ close: true }).close);
  for (const a of [{ days: ['2027-01-03', '2027-01-04'] }, { cinemas: ['quad', 'x'] }, { with: [K[0], 'nope'] }, { busy: [1, 2, 3, 4].map(i => ({ what: 'x', from: `1${i}:00`, to: `1${i}:30`, films: 'both' })) }]) A.ok(S(a).bad.length, JSON.stringify(a));
  A.match(Ask.prompt('q', { ...ctx, today: '2026-12-27', days: ctx.days.slice(1) }), /"This weekend" is 2026-12-27\./); A.match(Ask.prompt('q', ctx), /"This weekend" is 2026-12-26 and 2026-12-27/); });
test('picks: only plans that exist, no invented times', () => { const R = run({ days: ['2026-12-27'] }); A.deepEqual(Ask.picked({ picks: [{ n: 1, why: 'Funny.' }, { n: 1 }, { n: 999 }, { n: 'a' }, { n: 2, why: 'At 7:30 it is fun' }] }, R), [{ i: 0, why: 'Funny.' }, { i: 1, why: '' }]); A.deepEqual(Ask.picked(null, R), []); });
test('a button and the constraints behind it agree, so a follow-up builds on what is on screen', () => {
  let n = 0;
  for (let i = 0; i < 240; i++) { const a = made(i), s = S(a); for (const r of Ask.relax(s, days, o)) { if (r.k === 'ignore') continue; const x = Ask.search(Ask.loosen(s, r.k), days, o), y = Ask.search(S(Ask.follow(a, r.k, ctx)), days, o); A.deepEqual(flat(y), flat(x), r.k + ' ' + JSON.stringify(a)); n++; } } A.ok(n > 60, String(n)); });
test('a follow-up moves only what it names', () => {
  const [P, Q] = K, NM = k => { const x = ctx.films.find(f => f.k === k).title; return x[0].toUpperCase() + x.slice(1); };
  const a = { days: ['2026-12-28'], count: 2, from: '14:00', busy: [{ what: 'dinner', near: '14 St-Union Sq', from: '19:00', films: 'before' }], not: [P], cant: ['price'] };
  const m = Ask.merge(a, { new: false, set: { days: ['2026-12-29'], not: [Q] }, clear: ['from'] }); A.deepEqual(m, { days: ['2026-12-29'], count: 2, busy: a.busy, not: [P, Q] }); A.equal(a.from, '14:00');
  A.deepEqual(Ask.merge(a, { new: true, set: { count: 1 } }), { count: 1 }); for (const x of [null, [], {}, { set: {} }, { set: [], clear: 'x' }, { set: { nonsense: 1 } }, { new: true, set: {} }]) A.equal(Ask.merge(a, x), null);
  A.deepEqual(Ask.merge({ with: [P], withFirst: true, count: 2 }, { set: { not: [P] } }), { count: 2, not: [P] }); A.deepEqual(Ask.merge({ not: [P] }, { set: { with: [P] } }), { with: [P] });
  A.deepEqual(Ask.lost(a, m, {}), { from: '14:00' }); A.deepEqual(Ask.lost(m, { ...m, from: '15:00' }, { from: '14:00' }), {});
  const d = Ask.changed(S(a), S(m), ctx); A.match(d, /^Now Tuesday 29\. No longer from 2:00 PM\. Leaving out /); A.ok(d.endsWith(` ${NM(Q)}.`));
  const C = (x, y) => Ask.changed(S(x), S(y), ctx); A.equal(C({ days: ['2026-12-26', '2026-12-27'] }, { days: ['2026-12-27'] }), 'Now Sunday 27.'); A.equal(C({ not: [P, Q] }, { not: [P] }), `${NM(Q)} can come back in.`); A.match(C({ only: K.slice(0, 10) }, { only: K.slice(9, 22) }), /different choice/); A.equal(C(a, a), 'Nothing changed.');
  const X = (x, set) => S(Ask.merge(x, { set })); A.equal(X({ with: [P, Q], count: 2 }, { count: 1 }).with.length, 1); A.equal(X({ oneOf: [[P], [Q]], count: 2 }, { count: 1 }).count, 1); A.equal(X({ with: [P], withFirst: true, count: 2 }, { count: 1 }).count, 1); A.equal(X({ with: [P], withFirst: true, count: 2 }, { with: [P, Q] }).count, 2);
  A.equal(X({ from: '14:00', startBy: '15:00' }, { from: '16:30' }).startBy, undefined); A.equal(X({ from: '14:00', to: '18:00' }, { from: '20:00' }).to, undefined);
  const two = { oneOf: [K.slice(0, 20), K.slice(20, 45)] }; A.equal(S(Ask.follow(two, 'kinds', ctx)).count, Ask.loosen(S(two), 'kinds').count);
});
test('dinner in between, a gap with a meal in it, and where you come from', () => {
  const D = ctx.days[3], din = f => [{ what: 'dinner', near: '14 St-Union Sq', from: '18:00', to: '19:30', films: f }]; let R = run({ days: [D], busy: din('between') }); A.ok(R.length > 3);
  for (const x of R.flatMap(r => [r, ...r.more])) A.ok(x.films.length === 2 && E.out(x.films[0], o) <= 1080 && x.films[1].start >= 1170); A.match(Ask.heard(S({ busy: din('between') }), ctx), /films before and after dinner/);
  A.deepEqual(flat(run({ days: [D], count: 2, gapMin: 90, busy: din('between') })), flat(R)); A.equal(S(Ask.merge({ count: 2, busy: din('between') }, { set: { count: 1 } })).count, 1);
  const s = S({ days: [D], start: { near: 'Bedford Av' } }); A.ok(s.leaveFrom && !s.start && !s.bad.length); A.match(Ask.heard(s, ctx), /coming from Bedford Av/);
  const day = days[3].day; for (const f of days[3].list.slice(0, 30)) { const t = Ask.leaveBy(day, s.leaveFrom.station, f); A.ok(t < f.start - 10 && t > f.start - 120); const at = x => E.link(day, { station: s.leaveFrom.station, start: x, end: x }, f, o); A.ok(at(t).slack >= 10); A.ok(at(t + 5).slack < 10 || at(t + 5).slack < at(t).slack + 5 && at(t + 5).slack - 10 < 5); }
});
test('how plans compare comes from the page', () => {
  const R = run({ days: [ctx.days[3]] }).slice(0, 3), T = (r) => Ask.tell(r, R, o), m = R.map(x => x.films[0].runtime); A.match(T({ tell: 'length', of: [1, 2] }), new RegExp(`^Shortest first: .*${Math.min(m[0], m[1])} min; .*${Math.max(m[0], m[1])} min\\.$`)); A.match(T({ tell: 'end', of: [2] }), /^Out about: .*M\.$/); A.match(T({ tell: 'length', of: [3] }), new RegExp(` is ${m[2]} min\\.$`));
  for (const r of [null, {}, { tell: 'price' }]) A.equal(T(r), ''); A.ok(T({ tell: 'start', of: [99, 'x', null] })); A.ok(T({ tell: 'start' })); });
