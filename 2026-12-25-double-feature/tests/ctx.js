// The same context the page builds, with a fixed clock (Sat Dec 26, 9:05 AM).
const fs = require('fs'), { Engine: E } = require('../src/engine.js'), { Ask } = require('../src/ask.js');
const J = f => JSON.parse(fs.readFileSync(__dirname + '/../out/' + f)), F = J('films.json'), ST = J('stations.json'); ST.labels = ST.stations.map((s, i) => `${s[0]} (${ST.lines[i]})`);
const NAME = { filmforum: 'Film Forum', quad: 'Quad Cinema', moma: 'MoMA', bam: 'BAM Rose Cinemas', momi: 'Museum of the Moving Image' }, today = '2026-12-26', now = 545, ds = [...new Set(F.shows.map(s => s.d))].sort();
const n = {}; for (const s of F.shows) { const k = E.film(F.films[s.f]); n[k] = (n[k] || 0) + 1; }
const days = ds.map(d => { const w = new Date(d + 'T12:00').getDay(); return { d, day: { ...J(`day-${d}.json`), stations: ST, kind: w === 6 ? 'sat' : w === 0 || d === '2027-01-01' ? 'sun' : 'wk' }, plans: [], list: F.shows.filter(s => s.d === d).map(s => ({ ...F.films[s.f], d, start: E.mins5(s.t), talk: s.talk, format: s.fmt, oc: s.oc, soldOut: s.x, note: s.note, once: n[E.film(F.films[s.f])] === 1 })).filter(s => d > today || s.start > now) }; });
const films = [...new Map(F.films.map(f => [E.film(f), { k: E.film(f), ...f, note: [...new Set(F.shows.filter(s => E.film(F.films[s.f]) === E.film(f) && s.note).map(s => s.note))].join('; ').slice(0, 160) }])).values()];
module.exports = { E, Ask, days, ctx: { days: ds, today, now, films, cinemas: NAME, stations: ST }, o: { ...E.DEF }, J };
