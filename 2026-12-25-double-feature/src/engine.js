// Which screenings can be seen one after another. Minutes after midnight throughout; no DOM here.
(function (root) {
  const DEF = { trailers: { bam: 12, quad: 10, filmforum: 5, moma: 2, momi: 5, metrograph: 5, flc: 10, ifc: 10, roxy: 5, paris: 10 },
    exit: 3, tight: 10, tightMove: 20, same: 5, maxWalk: 30, gapMax: 240, extra: 0 };
  const mins = t => { const [h, m] = t.split(':'); return h * 60 + +m; };
  const mins5 = t => { const m = mins(t); return m < 300 ? m + 1440 : m; };      // a 12:15 AM show belongs to the night before
  const film = s => s.title.toLowerCase().normalize('NFD').replace(/[^a-z0-9]+/g, '');
  const out = (s, o) => s.station != null ? s.end : s.start + (o.trailers[s.cinema] ?? 5) + s.runtime + (s.talk || 0) + o.exit;      // back on the street or in the lobby

  // To or from a plan at a station: the slowest of six departures in that hour, so it errs on the safe side.
  function stationTrip(day, a, b, leave) {
    const S = day.stations, h = Math.min(25, Math.max(9, Math.floor(leave / 60)));
    const m = a.station != null ? S.to[day.kind][h][a.station][S.cinemas.indexOf(b.cinema)] : S.from[day.kind][h][b.station][S.cinemas.indexOf(a.cinema)];
    return m >= 255 ? null : { arr: leave + m, kind: 'about' };
  }
  // First useful departure at or after `leave`; walking wins if it gets there sooner.
  function trip(day, from, to, leave, o) {
    if (from === to) return { arr: leave + o.same, kind: 'same' };
    const k = from + '|' + to, w = day.walk[k], P = day.pairs[k];
    let lo = 0, hi = P.length;
    while (lo < hi) { const m = (lo + hi) >> 1; P[m][0] < leave ? lo = m + 1 : hi = m; }
    const r = P[lo], walk = w <= o.maxWalk ? leave + w : Infinity;
    if (walk <= (r ? r[1] : Infinity)) return walk < Infinity ? { arr: walk, kind: 'walk', walk: w } : null;
    return { arr: r[1], kind: 'train', leaveBy: r[0], board: r[3], legs: day.pats[r[2]] };
  }
  // Can you see b after a?
  function link(day, a, b, o) {
    const end = out(a, o), t0 = end + (a.cinema && a.cinema === b.cinema ? 0 : o.extra), t = a.station != null || b.station != null ? stationTrip(day, a, b, t0) : trip(day, a.cinema, b.cinema, t0, o);
    if (!t) return { end, t, slack: -Infinity, state: 'no' };
    const slack = b.start - t.arr, late = b.station != null ? 0 : o.trailers[b.cinema] ?? 5;
    return { end, t, slack, state: slack >= (a.cinema && b.cinema && a.cinema !== b.cinema ? o.tightMove : o.tight) ? 'ok' : slack >= 0 ? 'tight' : -slack <= late ? 'late' : 'no' };
  }
  const RANK = ['ok', 'tight', 'late', 'no'], worse = (a, b) => RANK[Math.max(RANK.indexOf(a), RANK.indexOf(b))];
  const both = (a, b) => (a.station != null && b.station != null) || b.here;      // two plans of your own, or how you got where you are: not for us to judge
  // a to b with any fixed plans that fall between them; `parts` are the single journeys.
  function step(day, a, b, plans, o) {
    const mid = plans.filter(p => p.start > (a ? a.start : -1) && p.start <= (b ? b.start : 1e9)).sort((x, y) => x.start - y.start);
    const seq = [a, ...mid, b].filter(Boolean), parts = [];
    for (let i = 1; i < seq.length; i++) if (!both(seq[i - 1], seq[i])) parts.push({ a: seq[i - 1], b: seq[i], ...link(day, seq[i - 1], seq[i], o) });
    return { parts, plans: mid.length, state: parts.reduce((s, p) => worse(s, p.state), 'ok'), slack: parts.reduce((s, p) => Math.min(s, p.slack), 1e9) };
  }
  // A whole evening: films in order plus plans. Worst change decides.
  function evening(day, films, plans, o) {
    const L = [...films, ...plans].sort((a, b) => a.start - b.start), parts = [];
    for (let i = 1; i < L.length; i++) if (!both(L[i - 1], L[i])) parts.push({ a: L[i - 1], b: L[i], ...link(day, L[i - 1], L[i], o) });
    for (const p of plans) for (const f of films) if ((p.edge === 'first' && f.start <= p.start) || (p.edge === 'last' && out(f, o) > p.start)) parts.push({ a: f, b: p, end: out(f, o), t: null, slack: -Infinity, state: 'no', edge: p.edge });      // nothing before you set out, nothing after you have to be back
    for (const p of plans) if (p.end > p.start) for (const f of films) if (f.start + (o.trailers[f.cinema] ?? 5) < p.end && out(f, o) > p.start && !parts.some(x => x.state === 'no' && [x.a, x.b].includes(f) && [x.a, x.b].includes(p))) parts.push({ a: f, b: p, end: out(f, o), t: null, slack: -Infinity, state: 'no', edge: 'during' });      // also when another plan sits between them
    return { items: L, parts, state: parts.reduce((s, p) => worse(s, p.state), 'ok') };
  }
  const usable = (s, o) => !s.soldOut && s.runtime > 0 && (!o.only || o.only.includes(s.cinema)) &&
    s.start >= (o.from ?? 0) && out(s, o) <= (o.to ?? 1e9) && (!o.film35 || /35 ?mm/i.test(s.format || ''));

  // Every chain of n different films in one day, tight changes left out unless o.allowTight.
  function chains(day, list, n, o) {
    const plans = o.plans || [], good = st => st === 'ok' || (o.allowTight && st === 'tight');
    const L = list.filter(s => usable(s, o)).sort((a, b) => a.start - b.start), res = [];
    const next = L.map((a, i) => L.map((b, j) => j > i && film(a) !== film(b) ? { j, l: step(day, a, b, plans, o) } : null)
      .filter(x => x && good(x.l.state) && (x.l.plans || x.l.slack <= o.gapMax)));
    const go = (path, links) => {
      if (path.length === n) { const f = path.map(i => L[i]); if (plans.length && !good(evening(day, f, plans, o).state)) return; res.push({ films: f, links: links.slice(), idle: links.reduce((s, l) => s + l.slack, 0) }); return; }
      for (const { j, l } of next[path.at(-1)]) if (!path.some(i => film(L[i]) === film(L[j]))) go([...path, j], [...links, l]);
    };
    L.forEach((_, i) => go([i], []));
    return res;
  }
  // How far a gap is from an easy one: every wait counts, so an afternoon idle before dinner is seen too.
  const ease = (l, want = 25) => (l.parts?.length ? l.parts : [l]).reduce((s, p) => s + Math.abs(p.slack - want), 0);
  // One entry per set of films: the version with the easiest gaps (nearest 25 minutes to spare each); a train ride counts like 8 minutes of bad gap.
  function best(cs, want = 25) {
    const m = new Map(), rides = l => (l.parts || []).reduce((n, p) => n + (p.t?.legs?.length || 0), 0), cost = c => c.links.reduce((s, l) => s + ease(l, want) + 8 * rides(l), 0);
    for (const c of cs) { const k = c.films.map(film).sort().join('+'), v = m.get(k); c.cost = cost(c); if (!v || c.cost < v.cost) m.set(k, c); }
    return [...m.values()].sort((a, b) => a.cost - b.cost);
  }
  root.Engine = { DEF, mins, mins5, film, out, trip, link, step, evening, worse, usable, chains, best, ease };
})(typeof module !== 'undefined' ? module.exports : window);
