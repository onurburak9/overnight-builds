// Fits a wish list into the week: at most one evening a day, every film once. Exact, by trying every set of films per day.
(function (root) {
  const E = typeof module !== 'undefined' ? require('./engine.js').Engine : root.Engine;
  const fitCost = c => Math.min(999, c.films.length > 1 ? c.links.reduce((s, l) => s + E.ease(l), 0) : Math.abs(c.films[0].start - 1140) / 5);      // easy gaps; a film on its own leans to 7 PM
  // For one day: every set of wished films that can be seen, as bits, with its easiest version.
  // D.fixed: films already chosen for that day. They stay, count toward the day's limit, and everything goes around them.
  function daySets(D, keys, o) {
    const fixed = D.fixed || [], own = new Set(fixed.map(E.film));
    const at = new Map(keys.map((k, i) => [k, 1 << i])), L = [...D.list.filter(s => at.has(E.film(s)) && !own.has(E.film(s)) && s.start >= (o.from ?? 0) && E.out(s, o) <= (o.to ?? 1e9)), ...fixed.map(s => ({ ...s, soldOut: false, fixed: true }))], sets = new Map();
    for (let n = fixed.length + 1; n <= o.per; n++) for (const c of E.chains(D.day, L, n, { ...o, from: 0, to: 1e9, plans: D.plans, gapMax: 1e9 })) {
      if (c.films.filter(f => f.fixed).length < fixed.length) continue;
      const m = c.films.reduce((s, f) => s | (f.fixed ? 0 : at.get(E.film(f))), 0), cost = fitCost(c), v = sets.get(m); if (!v || cost < v.cost) sets.set(m, { ...c, cost });
    }
    return sets;
  }
  // days: [{ d, day, list, plans }]. o.per films a day at most; o.spread: thin out the days rather than fill them.
  function week(days, keys, o) {
    if (keys.length > 14) throw Error('at most 14 films');
    let best = new Map([[0, { score: 0, days: [] }]]);
    for (const D of days) {
      const next = new Map(best), sets = daySets(D, keys, o);
      for (const [mask, b] of best) for (const [m, c] of sets) if (!(m & mask)) {
        const n = c.films.length, k = (D.fixed || []).length, score = b.score + (n - k) * 1e7 - (o.spread ? n * n - k * k : k ? 0 : 1) * 1e4 - c.cost, v = next.get(mask | m);
        if (!v || score > v.score) next.set(mask | m, { score, days: [...b.days, { d: D.d, ...c }] });
      }
      best = next;
    }
    let mask = 0, top = best.get(0); for (const [m, b] of best) if (b.score > top.score) { mask = m; top = b; }
    return { days: top.days, score: top.score, left: keys.filter((_, i) => !(mask & 1 << i)) };
  }
  root.Week = { week, daySets };
})(typeof module !== 'undefined' ? module.exports : window);
