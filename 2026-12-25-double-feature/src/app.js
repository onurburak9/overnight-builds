{
const E = Engine, $ = id => document.getElementById(id), esc = s => String(s ?? '').replace(/[&<>"']/g, c => `&#${c.charCodeAt()};`);
const HOUSES = { filmforum: ['Film Forum', 'https://filmforum.org/now_playing'], quad: ['Quad Cinema', 'https://quadcinema.com/'], moma: ['MoMA', 'https://www.moma.org/calendar/film'], bam: ['BAM Rose Cinemas', 'https://www.bam.org/film'], momi: ['Museum of the Moving Image', 'https://movingimage.org/'],
  metrograph: ['Metrograph', 'https://metrograph.com/nyc/', 'Lower East Side'], ifc: ['IFC Center', 'https://www.ifccenter.com/', 'Greenwich Village'], flc: ['Film at Lincoln Center', 'https://www.filmlinc.org/calendar/', 'Upper West Side'], roxy: ['Roxy Cinema', 'https://www.roxycinemanewyork.com/', 'Tribeca'], paris: ['Paris Theater', 'https://www.paristheaternyc.com/', 'Midtown'] };
const EXT = ['metrograph', 'ifc', 'flc', 'roxy', 'paris'], KEY = 'double-feature-1';
let save = {}; try { save = JSON.parse(localStorage.getItem(KEY)) || {}; } catch {}
const arr = x => Array.isArray(x) ? x : [], num = (v, d) => Number.isFinite(v) && v >= 0 && v <= 60 ? v : d;
const num2 = (v, d) => Number.isFinite(v) && v >= 600 && v <= 1560 ? v : d;
const S = { day: save.day, picks: save.picks || {}, plans: arr(save.plans).filter(p => p && p.end >= p.start && typeof p.title === 'string'), own: arr(save.own).filter(s => s && HOUSES[s.cinema] && s.title && /^\d\d:\d\d$/.test(s.t) && s.runtime > 0),
  o: { trailers: Object.fromEntries(Object.entries(E.DEF.trailers).map(([k, v]) => [k, num(save.trailers?.[k], v)])), tight: num(save.tight, E.DEF.tight), tightMove: num(save.tightMove, E.DEF.tightMove), exit: num(save.exit, E.DEF.exit), extra: num(save.extra, 0) }, ask: null, want: arr(save.want).filter(x => typeof x === 'string').slice(0, 14), per: [1, 2, 3].includes(save.per) ? save.per : 2, spread: !!save.spread, risky: !!save.risky, near: save.near && save.near.d && save.near.station >= 0 ? save.near : null, find: '', wfrom: num2(save.wfrom, 600), wto: num2(save.wto, 1560), plan: null, fitted: !!save.fitted, placed: arr(save.placed), films: 'once', fshown: 6, view: save.view || (innerWidth < 700 ? 'list' : 'board'), hide: true, n: 2, from: 600, to: 1560, film35: false, move: false, fresh: false, around: true, shown: 3, ...(save.f || {}) };
const BILLS = 3; S.late = 0;      // the day list starts at S.late; the bills keep their own hours
const shown = (L, P) => L.filter(s => s.start >= S.late || P.some(p => p.id === s.id) || s.id === S.ask);
 S.shown = BILLS;
const store = () => { try { localStorage.setItem(KEY, JSON.stringify({ day: S.day, picks: S.picks, plans: S.plans, own: S.own, want: S.want, per: S.per, spread: S.spread, risky: S.risky, near: S.near, wfrom: S.wfrom, wto: S.wto, fitted: S.fitted, placed: S.placed, trailers: S.o.trailers, tight: S.o.tight, tightMove: S.o.tightMove, exit: S.o.exit, extra: S.o.extra, view: S.view, f: { n: S.n, from: S.from, to: S.to, around: S.around, film35: S.film35, move: S.move, fresh: S.fresh } })); } catch {} };
const opt = () => ({ ...E.DEF, ...S.o });
const hm = m => { m = Math.round(m); const h = Math.floor(m / 60) % 24; return `${h % 12 || 12}:${String(m % 60).padStart(2, '0')} ${h < 12 ? 'AM' : 'PM'}`; };
const date = d => { const [y, m, n] = d.split('-').map(Number); return new Date(y, m - 1, n); };
const key = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`, DAYS = Array.from({ length: 9 }, (_, i) => key(new Date(2026, 11, 26 + i)));
let data, stations, day, cache = {};
const all = () => [...data.shows.map(s => ({ ...data.films[s.f], id: [data.films[s.f].cinema, s.d, s.t, E.film(data.films[s.f])].join('_'), d: s.d, start: E.mins5(s.t), format: s.fmt, oc: s.oc, soldOut: s.x, note: s.note, talk: s.talk })),
  ...S.own.map(s => ({ ...s, start: E.mins5(s.t), format: s.fmt, own: true }))].sort((a, b) => a.start - b.start);
const over = () => { const n = nowIn(), L = today().filter(s => !past(s)); return L.length ? '' : n.d > DAYS.at(-1) ? 'This week’s listings are over.' : S.day < n.d ? 'This day is over.' : !today().length ? 'No screenings listed for this day yet.' : `Nothing left tonight${S.day < DAYS.at(-1) ? ', so try tomorrow' : ''}.`; };
const today = () => { const A = all(), n = {}; for (const s of A) { const k = E.film(s); n[k] = (n[k] || 0) + 1; } return A.filter(s => s.d === S.day).map(s => ({ ...s, once: !s.own && n[E.film(s)] === 1 })); };
const at = new URLSearchParams(location.search).get('now') || '', CLOCK = /^\d{4}-\d\d-\d\dT\d\d:\d\d$/.test(at) ? Date.parse(at + ':00-05:00') - Date.now() || 0 : 0;      // ?now=2026-12-26T10:00 (New York) opens the page at that moment, so the sample week still works once it is over
const nowIn = () => { const p = Object.fromEntries(new Intl.DateTimeFormat('en-CA', { timeZone: 'America/New_York', hourCycle: 'h23', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' }).formatToParts(new Date(Date.now() + CLOCK)).map(x => [x.type, x.value])); let d = `${p.year}-${p.month}-${p.day}`, m = +p.hour * 60 + +p.minute;
  if (m < 300) { const y = date(d); y.setDate(y.getDate() - 1); d = key(y); m += 1440; } return { d, m }; };      // before 5 AM it is still last night
const past = s => { const n = nowIn(), d = s.d || S.day; return d < n.d || (d === n.d && s.start <= n.m); };
const plansOn = d => S.plans.filter(p => p.d === d), here = (d, F) => { const n = nowIn(); return S.near?.d === n.d && d === n.d && !F.some(s => s.d === d && s.start <= n.m && E.out(s, opt()) > n.m) && !plansOn(d).some(p => p.start <= n.m && p.end > n.m) ? [{ title: 'Where you are', station: S.near.station, d, start: n.m, end: n.m, here: true }] : []; };      // in a film or at dinner? then that is where you are
const plans = () => plansOn(S.day), around = () => [...here(S.day, picks(today())), ...plans()];
const picks = L => arr(S.picks[S.day]).map(id => L.find(s => s.id === id)).filter(Boolean);

const AT = Ask.AT;
function foot({ a, b }) {                                    // minutes on foot between a plan and a cinema, if that is a short walk
  const s = stations.stations[(a.station != null ? a : b).station], c = AT[(a.station != null ? b : a).cinema]; if (!s || !c) return 0;
  const m = Ask.footMin(s, c); return m <= 30 ? Math.max(1, m) : 0;
}
function how(p) {                                            // one journey in words
  const t = p.t, name = p.b.title === 'Be there' && p.b.station != null ? stations.stations[p.b.station][0] : p.b.station != null ? p.b.title : HOUSES[p.b.cinema][0], spare = p.slack >= 0 ? `${p.slack} min to spare` : p.state === 'late' ? `${-p.slack} min late, during the trailers` : `${-p.slack} min too late`;
  if (!t) return `No way there in time.`;
  if (p.a.here && t.kind === 'about' && p.slack > 60) { const w = foot(p); return w && w <= t.arr - p.end ? `About ${w} min on foot to ${name}, so no rush.` : `Allow ${t.arr - p.end} min to get to ${name}, so no rush.`; }
  const out = p.a.title === 'Where you are' ? 'Leave now.' : p.a.station != null ? `Leave at ${hm(p.end)}.` : `Out about ${hm(p.end)}${S.o.extra && t.kind !== 'same' ? `, plus your ${S.o.extra} min extra` : ''}.`;
  if (t.kind === 'same') return `${out} Same building, ${spare}.`;
  if (t.kind === 'walk') return `${out} Walk ${t.walk} min to ${name}, there ${hm(t.arr)}, ${spare}.`;
  if (t.kind === 'about') { const w = foot(p); const a = t.arr - p.end; if (w && w <= a) return `${out} Walk about ${w} min to ${name}${a > w ? ` (allow ${a})` : ''}, there by ${hm(t.arr)}, ${spare}.`; }
  if (t.kind === 'about') return `${out} Allow ${t.arr - p.end} min to get to ${name}, there by ${hm(t.arr)}, ${spare}.`;
  const legs = t.legs.map(([l, a, b, h], i) => (i ? `change at ${a} to the ${l} toward ${h}` : `${l} from ${a} at ${hm(t.board)} toward ${h}`) + `, off at ${b}`).join(', ');
  return `${out} ${legs}. There ${hm(t.arr)}, ${spare}.`;
}
function verdict(s, P, L) {                                  // how s fits with everything already chosen
  if (P.some(p => p.id === s.id)) return 'pick';
  if (past(s)) return 'past';
  if (!P.length && !around().length) return s.soldOut ? 'no' : '';
  if (!s.runtime || s.soldOut || P.some(p => E.film(p) === E.film(s))) return 'no';
  return E.evening(day, [...P, s], around(), opt()).state;
}
const WORD = { pick: 'your pick', ok: 'you can make it', tight: 'tight', late: 'arrive during trailers', no: 'does not fit', past: 'already started', '': '' };
function why(s, P) {                                         // the reason a film doesn't fit, in a sentence
  if (past(s)) return 'It has already started.'; if (s.soldOut) return 'It is marked sold out.';
  if (P.some(p => E.film(p) === E.film(s))) return 'You already have this film at another time.';
  const bad = E.evening(day, [...P, s], around(), opt()).parts.find(p => p.state === 'no'); if (!bad) return ''; if (bad.edge) return bad.edge === 'during' ? `It runs into ${esc(bad.b.title)}, ${hm(bad.b.start)} to ${hm(bad.b.end)}.` : bad.edge === 'first' ? `It starts before you set out at ${hm(bad.b.start)}.` : `It ends about ${hm(bad.end)}, after you have to be back at ${hm(bad.b.start)}.`;
  return bad.slack === -Infinity || !bad.t ? `There is no way from ${esc(bad.a.title)} to ${esc(bad.b.title)} in time.` : `${esc(bad.a.title)} ends about ${hm(bad.end)}${bad.end > bad.b.start ? `, after ${esc(bad.b.title)} starts at ${hm(bad.b.start)}` : `, and you’d reach ${esc(bad.b.title)} ${-bad.slack} min late`}.`;
}
function drops(s, P) {                                       // the fewest earlier picks to give up so s fits
  for (const Q of [...P.map(p => P.filter(x => x !== p)), []]) if (!Q.some(p => E.film(p) === E.film(s)) && E.evening(day, [...Q, s], around(), opt()).state !== 'no') return P.filter(p => !Q.includes(p));
  return null;
}
function board() {
  const L = today(), P = picks(L), A = Math.min(600, ...L.map(s => s.start), ...plans().map(p => p.start)), a0 = Math.floor(A / 60) * 60, z = Math.ceil(Math.max(1440, ...L.map(s => E.out(s, opt())), ...plans().map(p => p.end)) / 60) * 60, pc = m => (m - a0) / (z - a0) * 100;
  let h = ''; for (let m = a0; m < z; m += 60) h += `<span class="hour" style="left:${pc(m)}%">${(m / 60 % 12) || 12}${m % 1440 < 720 ? ' AM' : ' PM'}</span>`;
  const rows = plans().length ? [['Your plans', plans().map(p => ({ ...p, v: 'plan' }))]] : [];
  for (const c in HOUSES) { const R = shown(L, P).filter(s => s.cinema === c); if (R.length) rows.push([HOUSES[c][0], R]); }
  for (const [name, R] of rows) {
    const lanes = []; for (const s of R) { const e = s.v ? s.end : s.start + (s.runtime || 100); let l = lanes.find(x => x.at(-1).e + 6 <= s.start); if (!l) lanes.push(l = []); l.push({ s, e }); }
    h += `<div class="row"><b>${esc(name)}</b>` + lanes.map(l => `<div class="lane">` + l.map(({ s, e }) => {
      const v = s.v || verdict(s, P, L), st = `style="left:${pc(s.start)}%;width:${pc(e) - pc(s.start)}%"`;
      return s.v ? `<span class="s i-plan" ${st}><span style="line-height:28px">${esc(s.title)}</span></span>` : `<button type="button" class="s ${v ? 'i-' + (v === 'past' ? 'no' : v) : ''}" data-id="${s.id}" aria-pressed="${v === 'pick'}" ${st} title="${esc([s.title, hm(s.start), s.runtime + ' min', s.once && 'only showing this week', s.about].filter(Boolean).join(', '))}" aria-label="${esc(label(s, v))}"><small>${hm(s.start).replace(/ .M/, '')}</small> ${esc(s.title.replace(/^The /, ''))}</button>`;
    }).join('') + '</div>').join('') + '</div>';
  }
  const N = nowIn(); if (N.d === S.day && N.m > a0 && N.m < z) h += `<span class="now" style="left:${pc(N.m)}%">Now</span>`;
  const b = $('board'), x = b.scrollLeft, moved = b.dataset.d !== S.day, f = document.activeElement?.dataset?.id; b.dataset.d = S.day;
  if (S.view === 'list') { list(b, shown(L, P), P); if (f) b.querySelector(`[data-id="${f}"]`)?.focus({ preventScroll: true }); return; }
  b.innerHTML = `<div class="grid">${h}</div>` + (shown(L, P).length ? '' : `<p>${L.length ? `Nothing from ${hm(S.late)} on.` : 'No screenings listed for this day yet.'}</p>`); { const g = b.firstChild.offsetWidth; b.scrollLeft = !moved ? x : pc(Math.max(S.late, N.d === S.day ? N.m : 0, 720)) / 100 * g - 60; }
  if (f) b.querySelector(`[data-id="${f}"]`)?.focus({ preventScroll: true });
}
function list(b, L, P) {
  const R = L.map(s => ({ s, v: verdict(s, P, L) })).sort((x, y) => (x.v === 'past') - (y.v === 'past')), fit = R.filter(x => !S.hide || !['no', 'past'].includes(x.v)), n = R.length - fit.length, CAP = 14, show = S.all || fit.length <= CAP + 4 ? fit : fit.filter((x, i) => i < CAP || x.v === 'pick'), cut = fit.length - show.length;
  const by = s => [s.director && s.director + (s.year ? `, ${s.year}` : ''), s.genre].filter(Boolean).join(' · ');
  b.innerHTML = `<ul class="times">${show.map(({ s, v }) => `<li><button type="button" data-id="${s.id}" aria-pressed="${v === 'pick'}" aria-label="${esc(label(s, v))}"><i class="i-${v === 'past' ? 'no' : v || 'none'}"></i><b>${hm(s.start)}</b><span>${esc(s.title)}<small>${esc([HOUSES[s.cinema][0], s.runtime + ' min', s.format, s.oc && 'open captions', s.once && 'only showing this week', s.home && `${s.home} had it lately`, v && v !== 'ok' && WORD[v]].filter(Boolean).join(', '))}</small>${by(s) ? `<small>${esc(by(s))}</small>` : ''}${s.note ? `<small>${esc(s.note)}.</small>` : ''}</span></button></li>`).join('')}</ul>` +
    (cut ? `<button type="button" class="btn" data-all>Show ${cut} later ones</button> ` : '') + (show.length ? '' : `<p>Nothing left that fits this day${S.late ? ` from ${hm(S.late)} on` : ''}.</p>`) + (n || !S.hide ? `<button type="button" class="btn" data-hide>${S.hide ? `Show ${n} that started or don’t fit` : 'Hide films that don’t fit'}</button>` : '');
}
const label = (s, v) => `${s.title}, ${HOUSES[s.cinema][0]}, ${hm(s.start)}${s.soldOut ? ', sold out' : ''}${s.runtime ? `, ${s.runtime} minutes` : ''}${s.once ? ', only showing this week' : ''}${s.note ? `, ${s.note}` : ''}${v ? ', ' + WORD[v] : ''}`;
const meta = s => [hm(s.start), HOUSES[s.cinema][0], s.runtime ? s.runtime + ' min' : 'running time unknown', s.format, s.oc && 'open captions', s.soldOut && 'sold out', s.once && 'only showing this week'].filter(Boolean).join(', ');
function side() {
  const L = today(), P = picks(L), VA = L.map(s => verdict(s, P, L)), fits = v => ['ok', 'tight', 'late'].includes(v), V = shown(L, P).map(s => verdict(s, P, L)), ok = V.filter(v => v === 'ok').length, soft = V.some(v => v === 'tight' || v === 'late'), left = V.filter(v => v !== 'past').length, A = S.ask && L.find(s => s.id === S.ask);
  $('key').hidden = !P.length && !around().length;
  const LB = S.listBar && S.want.length; $('bar').hidden = !P.length && !A && !LB; $('barGo').textContent = LB ? 'Fit them in' : 'See plan'; $('barText').textContent = LB ? `${S.want.length} film${S.want.length > 1 ? 's' : ''} on your list` : A ? `${A.title} doesn’t fit` : `${dayName(S.day, { weekday: 'short' })} ${P.map(s => `${hm(s.start)} ${s.title}`).join(', then ')}`;
  $('vb').setAttribute('aria-pressed', S.view === 'board'); $('vl').setAttribute('aria-pressed', S.view === 'list');
  const softN = V.filter(v => v === 'tight' || v === 'late').length, DN = dayName(S.day), some = (n, t) => `${n} more screening${n === 1 ? '' : 's'} ${t}`;
  const F = S.late ? ` from ${hm(S.late)}` : '', live = S.day === nowIn().d;      // counts are for the hours the list shows, and say so
  $('h').textContent = `${DN}: ` + (P.length > 1 && !VA.some(fits) ? 'your day is full' : P.length ? (ok || !softN ? some(ok, ok === 1 ? 'fits' : 'fit') : some(softN, 'would be tight')) + F : live && around().length ? `${ok} you can still reach${F}` : left || !L.length ? 'pick a film' : S.late ? `nothing${F}` : live ? 'nothing left tonight' : 'this day is over');
  $('side').classList.toggle('idle', !P.length && !A && !plans().length && !S.said); let ask = '';
  if (A) { const D = drops(A, P); ask = `<div class="ask"><h3>${esc(A.title)}, ${hm(A.start)}</h3>${A.about ? `<p class="meta">${esc(A.about)}</p>` : ''}<p>${why(A, P)}</p>${D && !past(A) && !A.soldOut ? `<button class="btn main" type="button" data-swap>${D.length ? `Swap it in for ${D.map(p => esc(p.title)).join(' and ')}` : 'Add it'}</button> ` : ''}<button class="btn" type="button" data-keep>Leave it</button></div>`; }
  if (!P.length) { $('side').innerHTML = ask + `<h3>${plans().length ? 'No film picked yet' : 'Nothing picked yet'}</h3>${plans().map(p => `<p><b>${esc(p.title)}</b>, ${hm(p.start)} to ${hm(p.end)}, near ${esc(stations.stations[p.station][0])}</p>`).join('')}${S.said ? `<p class="meta">${esc(S.said)}</p>` : ''}<p>Choose any film. What you can still reach after it, or before it, turns yellow.</p><p class="meta" style="margin-top:12px">${plans().length ? 'Colours already account for your plans.' : 'Times come from the subway timetable for this exact day.'}</p>`; return; }
  const ev = E.evening(day, P, around(), opt()); let h = '';
  ev.items.forEach((s, i) => {
    const j = ev.parts.find(p => p.a === ev.items[i - 1] && p.b === s); if (j) h += `<li class="go ${j.state === 'ok' ? '' : 'warn'}">${esc(how(j))}</li>`;
    h += s.station != null ? `<li><div class="film"><span>${esc(s.title)}<small>${s.here ? 'Now' : s.end > s.start ? `${hm(s.start)} to ${hm(s.end)}` : hm(s.start)}, near ${esc(stations.stations[s.station][0])}</small></span>${s.here ? '' : `<button class="x" type="button" data-plan="${S.plans.indexOf(s)}" aria-label="Remove ${esc(s.title)}">×</button>`}</div></li>`
      : `<li><div class="film"><span>${s.url ? `<a href="${esc(s.url)}" target="_blank" rel="noopener">${esc(s.title)}</a>` : esc(s.title)}<small>${esc(meta(s))}</small>${s.director ? `<small>${esc(s.director)}${s.year ? ', ' + s.year : ''}</small>` : ''}${s.about && P.length < 2 ? `<small>${esc(s.about)}</small>` : ''}${s.home ? `<small>${s.home} had this one in the last few weeks.</small>` : ''}${s.note ? `<small>${esc(s.note)}</small>` : ''}</span><button class="x" type="button" data-off="${s.id}" aria-label="Remove ${esc(s.title)}">×</button></div></li>`;
  });
  if (ev.items.at(-1).station == null) h += `<li class="go">Out about ${hm(E.out(P.at(-1), opt()))}.</li>`;
  $('side').innerHTML = ask + `<h3>Your ${dayName(S.day, { weekday: 'long' })}</h3>${S.said ? `<p class="meta">${esc(S.said)}</p>` : ''}<ol class="trip">${h}</ol><button class="btn" type="button" data-copy>Copy as text</button> <button class="btn" type="button" data-clear>Start over</button>${said?.put?.d === S.day ? ' <button class="btn" type="button" data-rethink>Change it in words</button>' : ''}<p class="meta" id="copied" role="status"></p>`;
}
function bills() {
  let L = today().filter(s => !past(s) && !(S.fresh && s.home)); const o = { ...opt(), from: S.from, to: S.to, plans: plans() };
  const live = S.day === nowIn().d, at = here(S.day, picks(today())), soon = live && !at.length;      // no idea where you are: nothing that starts in the next 15 minutes
  if (soon) L = L.filter(s => s.start >= nowIn().m + 15); o.plans = [...at, ...plans()];
  let B = L.length ? E.best(E.chains(day, L, S.n, o)) : [];
  $('aroundL').hidden = !plans().length; let note = soon && nowIn().m > 660 ? ' Films starting in the next 15 minutes are left out. Say where you are, above the list, to see what you can really reach.' : at.length ? ` All can be reached from ${stations.stations[S.near.station][0]} if you leave now.` : '';
  if (S.film35 || S.move) B = E.best(E.chains(day, L, S.n, o).filter(c => (!S.film35 || c.films.some(f => /35 ?mm/i.test(f.format || ''))) && (!S.move || new Set(c.films.map(f => f.cinema)).size > 1)));
  if (plans().length && S.around) {
    const go = o => E.best(E.chains(day, L, S.n, o).filter(c => plans().some(p => c.films[0].start < p.start && c.films.at(-1).start >= p.start) && (!S.film35 || c.films.some(f => /35 ?mm/i.test(f.format || ''))) && (!S.move || new Set(c.films.map(f => f.cinema)).size > 1)));
    const C = go(o), D = C.length ? [] : go({ ...o, allowTight: true }); if (C.length) B = C; else if (D.length) { B = D; note = ` Going around ${plans().length > 1 ? 'your plans' : plans()[0].title} takes a tight change, so watch the minutes to spare.${note}`; } else if (B.length) note = ` None go around your plans, so these sit before or after.${note}`;
  }
  $('count').textContent = over() ? over() : B.length ? `${B.length} different ${S.n == 2 ? 'double' : 'triple'} bill${B.length > 1 ? 's' : ''} fit${B.length > 1 ? '' : 's'}.${note}` : nowIn().d === S.day && S.n == 2 && !S.film35 && !S.move && !S.fresh && S.to >= 1560 ? 'No two films left today fit together. One still might' + (S.day < DAYS.at(-1) ? ', or try tomorrow.' : '.') : `Nothing fits. Try a later “Out by”, two films, or fewer filters.`;
  $('list').innerHTML = B.slice(0, S.shown).map(c => `<li>${c.films.map((f, i) => `<strong>${esc(f.title)}</strong><span class="meta">${esc(meta(f))}${f.note ? `. ${esc(f.note)}.` : ''}</span>` + (i < S.n - 1 ? c.links[i].parts.map(p => `<span class="meta">${esc(how(p))}${p.b.station != null ? ' ' + esc(p.b.title) + '.' : ''}</span>`).join('') : '')).join('')}<button class="btn" type="button" data-use="${esc(c.films.map(f => f.id).join())}" aria-label="Put on the board: ${esc(c.films.map(f => f.title).join(' and '))}">Put on the board</button></li>`).join('');
  $('more').hidden = B.length <= S.shown;
}
function rest() {
  $('plans').innerHTML = S.plans.map((p, i) => `<li>${esc(p.title)}, ${date(p.d).toLocaleDateString('en-US', { weekday: 'long' })} ${hm(p.start)}${p.end > p.start ? ` to ${hm(p.end)}` : ''}, near ${esc(stations.labels[p.station])} <button class="x" type="button" data-plan="${i}" aria-label="Remove ${esc(p.title)}">×</button></li>`).join('');
}
// Every film once, with all its showings still to come.
const dayName = (d, o) => o ? date(d).toLocaleDateString('en-US', o) : `${date(d).toLocaleDateString('en-US', { weekday: 'short' })} ${+d.slice(8)}`;
function catalogue() {
  const m = new Map(); for (const s of all()) if (!past(s) && !s.soldOut) { const k = E.film(s); m.has(k) ? m.get(k).push(s) : m.set(k, [s]); }
  return [...m].map(([k, L]) => ({ k, L: L.sort((a, b) => a.d < b.d ? -1 : a.d > b.d ? 1 : a.start - b.start), f: L.find(s => s.about) || L[0] })).sort((a, b) => a.L.length - b.L.length || (a.L[0].d + String(a.L[0].start).padStart(4, 0)).localeCompare(b.L[0].d + String(b.L[0].start).padStart(4, 0)));
}
function films() {
  const C = catalogue(), once = C.filter(x => x.L.length === 1), box = $('films'); S.want = S.want.filter(k => C.some(x => x.k === k));      // nothing left to see: off the list
  const mine = C.filter(x => S.want.includes(x.k)), R = S.films === 'once' ? once : S.films === 'mine' ? mine : S.films === 'all' ? [...C].sort((a, b) => a.f.title.localeCompare(b.f.title)) : C.filter(x => x.L.some(s => /35 ?mm/i.test(s.format || '')));
  const q = E.film({ title: S.find }), Q = q ? C.filter(x => E.film({ title: x.f.title + (x.f.director || '') }).includes(q)) : R;
  $('fcount').textContent = C.length ? `${once.length} of ${C.length} films have a single showing left, going by what these cinemas had ${data.sample ? 'listed' : 'posted when the listings were read'}. Tap a time to put it on that day, or make a list and let the page find the days.` : 'This week’s listings are over.';
  const open = new Set([...box.querySelectorAll('details[open]')].map(x => x.dataset.k));
  const html = Q.slice(0, S.fshown).map(({ k, L, f }) => {
    const on = S.want.includes(k), where = [...new Set(L.map(s => HOUSES[s.cinema][0]))].join(' and '), btn = (s, t) => `<button type="button" class="tm" data-go="${esc(s.id)}" data-day="${s.d}" aria-pressed="${arr(S.picks[s.d]).includes(s.id)}" aria-label="${esc(`${s.title}, ${dayName(s.d, { weekday: 'long', month: 'long', day: 'numeric' })}, ${hm(s.start)}, ${HOUSES[s.cinema][0]}`)}">${t}</button>`;
    const by = [...new Set(L.map(s => s.d))].map(d => `<div class="dy"><span>${dayName(d)}</span>${L.filter(s => s.d === d).map(s => btn(s, hm(s.start))).join('')}</div>`).join('');
    const want = `<button type="button" class="btn want" data-want="${esc(k)}" aria-pressed="${on}">${on ? 'On my list' : 'Add to my list'}</button>`;
    return `<li><strong>${esc(f.title)}</strong><span class="meta">${esc([f.director && f.director + (f.year ? ', ' + f.year : ''), f.runtime && f.runtime + ' min', L[0].format, where, f.home && `${f.home} had it lately`].filter(Boolean).join(' · '))}</span>${f.about ? `<span>${esc(f.about)}</span>` : ''}${L.find(s => s.note) ? `<span class="meta">${esc(L.find(s => s.note).note)}.</span>` : ''}${L.length <= 4 ? `<div class="tms">${L.map(s => btn(s, `${dayName(s.d)}, ${hm(s.start)}`)).join('')}${want}</div>` : `<details data-k="${esc(k)}" ${open.has(k) ? 'open' : ''}><summary>${L.length} showings</summary>${by}</details>${want}`}</li>`; }).join('') || `<li>${q ? 'No film or director like that in these listings.' : S.films === 'mine' ? 'Your list is empty. Add films from the other views.' : 'None left.'}</li>`;
  if (html !== box.was) {                                  // keep the keyboard's place through a redraw
    const a = document.activeElement, li = a?.closest?.('#films > li'), n = li ? [...box.children].indexOf(li) : -1, sel = a?.dataset?.want ? `[data-want="${CSS.escape(a.dataset.want)}"]` : a?.dataset?.go ? `[data-go="${CSS.escape(a.dataset.go)}"]` : a?.tagName === 'SUMMARY' ? `details[data-k="${CSS.escape(a.parentNode.dataset.k)}"] summary` : null;
    box.innerHTML = box.was = html; if (n >= 0) (sel && box.querySelector(sel) || box.children[Math.min(n, box.children.length - 1)]?.querySelector('[data-want]') || $('fseg').querySelector(`[data-f=${S.films}]`)).focus({ preventScroll: true });
  }
  $('fmore').hidden = Q.length <= S.fshown; for (const b of $('fseg').children) b.setAttribute('aria-pressed', !q && b.dataset.f === S.films);
  $('fseg').lastElementChild.textContent = mine.length ? `My list (${mine.length})` : 'My list';
  if (!mine.length) S.plan = null; $('week').hidden = !mine.length; $('wgo').hidden = !mine.length; $('wh').textContent = mine.length ? `Fit my ${mine.length === 1 ? 'film' : mine.length + ' films'} into the week` : 'Your week'; weekOut();
}
const fixedOn = (d, A) => arr(S.picks[d]).filter(id => !S.placed.includes(id)).map(id => A.find(s => s.id === id)).filter(Boolean);      // picked by hand, so not ours to move
const weekSig = () => JSON.stringify([S.near,S.want, S.per, S.spread, S.risky, S.wfrom, S.wto, S.plans, S.own.length, S.o, DAYS.filter(d => d >= nowIn().d).map(d => arr(S.picks[d]).filter(id => !S.placed.includes(id)))]);
const stalePlan = () => S.plan.sig !== weekSig() || S.plan.days.some(x => x.films.some(f => !f.fixed && past(f)));
const legsText = (x, f, j) => j < x.films.length - 1 ? x.links[j].parts.map(p => how(p) + (p.b.station != null ? ` ${p.b.title}.` : '')) : [];
function weekOut() {
  const W = S.plan; if (!W) { if (!S.fitting) $('wout').innerHTML = ''; return; }
  if (W.msg) { $('wout').innerHTML = `<p class="warn">${esc(W.msg)}</p>`; return; }
  const n = W.days.length, on = W.days.map(x => dayName(x.d, { weekday: 'long' })), tot = W.n + W.left.length, stale = stalePlan();
  const html = `<p><strong>${tot === 1 ? (W.n ? `It fits, on ${on[0]}.` : 'It doesn’t fit.') : W.left.length ? `${W.n} of ${tot} fit${n ? `, on ${n} day${n > 1 ? 's' : ''}` : ''}.` : `All ${W.n} fit, on ${n} day${n > 1 ? 's' : ''}.`}</strong>${W.on.length ? ` ${esc(W.on.join(' and '))} ${W.on.length > 1 ? 'are' : 'is'} already on your board.` : ''}</p>` + (stale ? '<p class="warn">Something has changed since, so fit them again.</p>' :
    `<ul class="bills">${W.days.map(x => `<li><h3>${dayName(x.d, { weekday: 'long', month: 'short', day: 'numeric' })}</h3>${x.films.map((f, j) => `<strong>${esc(f.title)}</strong><span class="meta">${esc(meta(f))}${f.fixed ? ', already picked' : ''}${f.note ? `. ${esc(f.note)}.` : ''}</span>${legsText(x, f, j).map(t => `<span class="meta">${esc(t)}</span>`).join('')}`).join('')}</li>`).join('')}</ul>` +
    (W.left.length ? `<h3>Left out</h3><ul class="links">${W.left.map(x => `<li><strong>${esc(x.title)}</strong> <span class="meta">${esc(x.why)}</span></li>`).join('')}</ul>` : '') + (n ? '<button type="button" class="btn main" data-putweek>Put the week on the board</button> <button type="button" class="btn" data-copyweek>Copy as text</button><div id="wcopied" role="status"></div><p class="meta">Films you picked yourself stay. Films from an earlier plan make way.</p>' : ''));
  if (html !== $('wout').was || !$('wout').firstChild || S.fitting) { $('wout').innerHTML = $('wout').was = html; }
}
function leftWhy(k, W, days, A) {                            // said once, when the week is made, from the same rules that made it
  const o = opt(), L = A.filter(s => E.film(s) === k && !past(s)), open = L.filter(s => !s.soldOut), ok = open.filter(s => s.start >= S.wfrom && E.out(s, o) <= S.wto);
  if (!open.length) return L.length ? 'What is left is marked sold out.' : 'No showings left.';
  if (!ok.length) return `Outside your hours: ${open.slice(0, 3).map(s => `${dayName(s.d)} at ${hm(s.start)}`).join(', ')}${open.length > 3 ? ` and ${open.length - 3} more` : ''}.`;
  const why = s => {
    const D = days.find(x => x.d === s.d), F = W.days.find(x => x.d === s.d)?.films || D.fixed, ev = E.evening(D.day, [...F, s], D.plans, o), bad = ev.parts.filter(p => p.state === ev.state && ev.state !== 'ok').sort((a, b) => a.slack - b.slack)[0];
    if (F.length >= S.per && (ev.state === 'ok' || (S.risky && ev.state === 'tight'))) return `you already have ${F.length === 1 ? F[0].title : F.length + ' films'} that day, and ${S.per === 1 ? 'one a day' : S.per + ' a day'} is your limit`;
    if (!bad || (S.risky && ev.state === 'tight')) return 'it takes the place of another film on your list'; const q = bad, other = q.a === s ? q.b : q.b === s ? q.a : null, name = other ? other.title : `${q.a.title} and ${q.b.title}`;
    return ev.state === 'no' ? `it clashes with ${name}` : ev.state === 'late' ? `next to ${name} you would miss ${-q.slack} min of trailers` : `it is tight with ${name}, ${q.slack} min to spare`;
  };
  return ok.slice(0, 3).map(s => `${dayName(s.d)} at ${hm(s.start)}: ${why(s)}.`).join(' ') + (ok.length > 3 ? ` ${ok.length - 3} more showings don’t fit either.` : '');
}
async function fitWeek(quiet) {
  if (S.fitting) return; if (S.wfrom >= S.wto) { S.plan = { msg: '“Not before” is later than “Out by”. Swap them and try again.' }; $('week').querySelector('details').open = true; return weekOut(); }
  S.fitting = true; S.plan = null; $('wout').innerHTML = '<p>Checking every day’s trains.</p>'; $('wout').was = '';
  try {
    const sig = weekSig(), A = all(), days = await Promise.all(DAYS.filter(d => d >= nowIn().d).map(async d => ({ d, day: await load(d), plans: [...here(d, fixedOn(d, A)), ...plansOn(d)], fixed: fixedOn(d, A), list: A.filter(s => s.d === d && !past(s)) })));
    const board = new Set(days.flatMap(x => x.fixed.map(E.film))), have = S.want.filter(k => !board.has(k)), T = k => A.find(s => E.film(s) === k)?.title || k;
    const W = Week.week(days, have, { ...opt(), per: S.per, spread: S.spread, allowTight: S.risky, from: S.wfrom, to: S.wto });
    S.plan = have.length ? { days: W.days, n: have.length - W.left.length, left: W.left.map(k => ({ title: T(k), why: leftWhy(k, W, days, A) })), on: S.want.filter(k => board.has(k)).map(T), sig } : { msg: 'Everything on your list is already on your board.' }; S.fitted = true; if (S.plan.left?.some(x => /^Outside your hours/.test(x.why))) $('week').querySelector('details').open = true;
  } catch (e) { S.plan = { msg: `The timetables didn’t all load (${e.message}). Try again.` }; }
  S.fitting = false; $('wout').was = ''; films(); store();
}
const dayText = (d, F, P) => { const ev = E.evening(cache[d], F, P, opt()); return [dayName(d, { weekday: 'long', month: 'long', day: 'numeric' }), ...ev.items.flatMap((s, i) => { const j = ev.parts.find(p => p.a === ev.items[i - 1] && p.b === s);
  return [...(j ? [`  ${how(j)}${j.state === 'ok' ? '' : ' (tight)'}`] : []), s.station != null ? `${hm(s.start)} ${s.title}, near ${stations.stations[s.station][0]}${s.end > s.start ? `, until ${hm(s.end)}` : ''}` : `${hm(s.start)} ${s.title}, ${HOUSES[s.cinema][0]}, ${s.runtime} min${i === ev.items.length - 1 ? `, out about ${hm(E.out(s, opt()))}` : ''}${s.note && !s.own ? `. ${s.note}.` : ''}`]; })].join('\n'); };
const asText = () => dayText(S.day, picks(today()), plans());
const nearBox = () => { const on = S.day === nowIn().d; const next = today().find(s => !past(s)); $('nearL').hidden = !on || !(S.near?.d === S.day || $('near').value || next && next.start - nowIn().m <= 120); $('near').value = S.near?.d === S.day ? stations.labels[S.near.station] : $('near').value; $('nearX').hidden = S.near?.d !== S.day; };
async function copy(t = asText(), at = 'copied') {
  try { await navigator.clipboard.writeText(t); $(at).textContent = 'Copied.'; } catch { $(at).innerHTML = `<textarea readonly aria-label="Text to copy">${esc(t)}</textarea>`; const x = $(at).firstChild; x.focus(); x.select(); }
}
async function show() {
  $('days').innerHTML = DAYS.map(d => `<button type="button" data-d="${d}" aria-pressed="${d === S.day}">${date(d).toLocaleDateString('en-US', { weekday: 'short' })}<small>${date(d).toLocaleDateString('en-US', { month: 'short', day: 'numeric' })}</small><small class="np"></small></button>`).join(''); counts();
  $('pd').innerHTML = DAYS.filter(d => d >= nowIn().d || d === S.day).map(d => `<option value="${d}" ${d === S.day ? 'selected' : ''}>${dayName(d)}</option>`).join('');
  const d = S.day, hold = x => { for (const id of ['board', 'side', 'bills']) $(id).inert = x; }; hold(true);      // the old day is still on screen: not for tapping
  const j = await load(d); if (d !== S.day) return; hold(false);
  S.plans = S.plans.filter(p => stations.stations[p.station]);
  day = j; draw();
}
async function load(d) {
  if (!cache[d]) { const r = await fetch(`day-${d}.json`); if (!r.ok) throw Error(`timetable ${r.status}`); const j = await r.json(); j.stations = stations; const w = date(d).getDay(); j.kind = w === 6 ? 'sat' : w === 0 || d === '2027-01-01' ? 'sun' : 'wk'; cache[d] = j; }
  return cache[d];
}
const counts = () => { for (const b of $('days').children) { const n = arr(S.picks[b.dataset.d]).length; b.lastChild.textContent = n ? `${n} picked` : ''; } };
const unposted = d => {                                            // houses that hadn't posted this day, or only a few of their shows
  const n = {}, top = {}; if (data.sample) return []; for (const x of data.shows) { const c = data.films[x.f].cinema; (n[c] ??= {})[x.d] = (n[c][x.d] || 0) + 1; } for (const c in n) top[c] = Math.max(...Object.values(n[c]));
  return Object.keys(n).filter(c => top[c] >= 10 && !((n[c][d] || 0) >= top[c] / 3)); };
function thin() {
  const L = unposted(S.day).map(c => HOUSES[c][0]);
  $('thin').textContent = L.length && !data.sample ? `${L.join(' and ')} had posted few or no times for this day when the listings were read, so there is probably more on.` : '';
}
const draw = () => { thin(); nearBox(); counts(); board(); side(); bills(); rest(); films(); store(); };
const guard = f => (...a) => Promise.resolve(f(...a)).catch(e => { $('sub').textContent = `Something didn’t load (${e.message}). Reload the page to try again.`; });

$('days').onclick = guard(e => { const b = e.target.closest('[data-d]'); if (b) { $('perr').textContent = ''; S.day = b.dataset.d; S.shown = BILLS; S.ask = null; S.all = false; return show().then(() => $('days').querySelector('[aria-pressed=true]').focus()); } });
const b14 = () => $('board').querySelectorAll('[data-id]')[14]?.focus();
const setPicks = (ids, L = today(), keep) => { const gone = arr(S.picks[S.day]).filter(id => S.placed.includes(id) && !ids.includes(id)), K = gone.map(id => L.find(s => s.id === id)).filter(Boolean); S.placed = S.placed.filter(id => !gone.includes(id)); S.said = '';
  if (!keep && K.length) { S.want = S.want.filter(k => !K.some(s => E.film(s) === k)); S.said = `${K.map(s => s.title).join(' and ')} ${K.length > 1 ? 'are' : 'is'} off your list too.`; }
  S.picks[S.day] = [...new Set(ids)]; S.picks[S.day] = picks(L).sort((a, b) => a.start - b.start).map(s => s.id); };
$('board').onclick = e => { if (e.target.closest('[inert]')) return; if (e.target.closest('[data-all]')) { S.all = true; board(); b14(); return; } if (e.target.closest('[data-hide]')) { S.hide = !S.hide; board(); $('board').querySelector('[data-hide]')?.focus(); return; } const b = e.target.closest('[data-id]'); if (b) tapShow(b.dataset.id); };
const tapShow = id => { const p = arr(S.picks[S.day]), L = today(); if (!L.some(x => x.id === id)) return; const v = verdict(L.find(x => x.id === id), picks(L), L);
  S.ask = null; S.listBar = false; if (p.includes(id)) setPicks(p.filter(x => x !== id)); else if (v === 'no' || v === 'past') S.ask = id; else setPicks([...p, id]); draw(); if (document.activeElement === document.body) $('board').focus({ preventScroll: true }); };
$('vb').onclick = () => { S.view = 'board'; $('board').dataset.d = ''; draw(); }; $('vl').onclick = () => { S.view = 'list'; draw(); };
$('barGo').onclick = () => { if (S.listBar && S.want.length) { S.listBar = false; side(); $('week').scrollIntoView({ block: 'start' }); $('wgo').focus({ preventScroll: true }); return void fitWeek(); } $('side').scrollIntoView({ block: 'start' }); $('side').focus({ preventScroll: true }); };
$('board').onkeydown = e => { const k = { ArrowRight: 1, ArrowLeft: -1 }[e.key]; if (!k || !e.target.dataset.id) return; const B = [...$('board').querySelectorAll('[data-id]')], n = B[B.indexOf(e.target) + k]; if (n) { e.preventDefault(); n.focus(); } };
$('side').onclick = e => { const b = e.target.closest('button'); if (!b || b.closest('[inert]')) return; const p = arr(S.picks[S.day]);
  if (b.dataset.off) setPicks(p.filter(x => x !== b.dataset.off)); else if ('swap' in b.dataset) { const L = today(), s = L.find(x => x.id === S.ask), D = drops(s, picks(L)).map(x => x.id); setPicks([...p.filter(x => !D.includes(x)), s.id], L, true); } else if ('clear' in b.dataset) { setPicks([]); S.plans = S.plans.filter(x => !(x.asked && x.d === S.day)); } else if (b.dataset.plan) S.plans.splice(+b.dataset.plan, 1);
  if ('copy' in b.dataset) return void copy();
  S.ask = null; draw(); if ($('side').offsetParent) $('side').focus({ preventScroll: true }); else { $('h').scrollIntoView({ block: 'start' }); $('board').focus({ preventScroll: true }); } };
$('list').onclick = e => { const b = e.target.closest('[data-use]'); if (!b || b.closest('[inert]')) return; setPicks(b.dataset.use.split(','), today(), true); S.ask = null; draw(); $('h').scrollIntoView({ block: 'start' }); };
$('fseg').onclick = e => { const b = e.target.closest('[data-f]'); if (b) { S.find = $('ffind').value = ''; S.films = b.dataset.f; S.fshown = 6; films(); } };
$('ffind').oninput = e => { S.find = e.target.value; S.fshown = 6; films(); };
$('nearF').onsubmit = e => { e.preventDefault(); setNear(); }; $('near').onchange = () => setNear(true);
$('nearX').onclick = () => { S.near = null; $('near').value = ''; $('nerr').textContent = ''; draw(); $('near').focus(); };
function setNear(soft) { const v = $('near').value.trim(); $('nerr').textContent = ''; if (!v) { S.near = null; return draw(); } const M = findStation(v);
  if (M.length === 1) { S.near = { d: nowIn().d, station: M[0] }; return draw(); } if (soft) return;
  $('nerr').innerHTML = M.length ? `Which one? ${M.slice(0, 8).map(i => `<button type="button" class="btn" data-near="${i}">${esc(stations.labels[i])}</button>`).join(' ')}` : 'I don’t know that station. Try the name on the subway map.'; }
$('nerr').onclick = e => { const b = e.target.closest('[data-near]'); if (b) { $('near').value = stations.labels[+b.dataset.near]; setNear(); } };
$('fmore').onclick = () => { const n = S.fshown; S.fshown += 12; films(); $('films').children[n]?.querySelector('button')?.focus(); };
$('films').onclick = guard(async e => { const w = e.target.closest('[data-want]'), g = e.target.closest('[data-go]');
  if (w) { const k = w.dataset.want; if (S.want.includes(k)) { S.want = S.want.filter(x => x !== k); const A = all(), off = S.placed.filter(id => A.some(s => s.id === id && E.film(s) === k)); for (const d in S.picks) S.picks[d] = arr(S.picks[d]).filter(id => !off.includes(id)); S.placed = S.placed.filter(id => !off.includes(id)); if (off.length) { if (!S.want.length) S.plan = null; draw(); return; } } else if (S.want.length < 14) S.want.push(k); else { w.textContent = 'List is full at 14'; return; } S.listBar = true; films(); side(); store(); return; }
  if (!g) return; S.day = g.dataset.day; S.ask = null; S.all = false; S.shown = BILLS; await show(); if (S.day !== g.dataset.day) return; if (!arr(S.picks[S.day]).includes(g.dataset.go)) tapShow(g.dataset.go); $('h').scrollIntoView({ block: 'start' }); $('side').focus({ preventScroll: true }); });
for (const [id, k] of [['wper', 'per'], ['wfrom', 'wfrom'], ['wto', 'wto']]) $(id).onchange = e => { S[k] = +e.target.value; films(); store(); };
for (const [id, k] of [['wspread', 'spread'], ['wrisky', 'risky']]) $(id).onchange = e => { S[k] = e.target.checked; films(); store(); };
$('wgo').onclick = () => fitWeek();
$('wout').onclick = guard(async e => { if (e.target.closest('[data-copyweek]')) return copy(DAYS.filter(d => d >= nowIn().d).map(d => { const A = all(), F = S.plan.days.find(x => x.d === d)?.films || fixedOn(d, A); return F.length ? dayText(d, F, plansOn(d)) : ''; }).filter(Boolean).join('\n\n'), 'wcopied'); if (!e.target.closest('[data-putweek]')) return; if (stalePlan()) return films();
  for (const d in S.picks) S.picks[d] = arr(S.picks[d]).filter(id => !S.placed.includes(id)); S.placed = S.plan.days.flatMap(x => x.films.filter(f => !f.fixed).map(f => f.id)); for (const x of S.plan.days) S.picks[x.d] = x.films.map(f => f.id); S.day = S.plan.days[0].d; S.ask = null; await show(); $('h').scrollIntoView({ block: 'start' }); $('days').querySelector('[aria-pressed=true]').focus({ preventScroll: true }); });
$('more').onclick = () => { S.shown += 12; bills(); };
for (const id of ['n', 'from', 'to']) $(id).onchange = e => { S[id] = +e.target.value; S.shown = BILLS; bills(); store(); };
$('lfrom').onchange = e => { S.late = +e.target.value; S.all = false; $('board').dataset.d = ''; board(); side(); };
for (const id of ['film35', 'move', 'fresh', 'around']) $(id).onchange = e => { S[id] = e.target.checked; S.shown = BILLS; bills(); store(); };
const planFocus = () => $('plansec').firstElementChild.focus({ preventScroll: true });
const findStation = v => Ask.findStation(stations, v);
$('plan').onsubmit = e => { e.preventDefault(); const M = findStation($('ps').value), a = E.mins5($('pa').value || '20:00'); let b = E.mins($('pb').value || '21:30'); while (b < a) b += 1440; if (b - a > 600) return $('perr').textContent = 'That runs over ten hours. Check the two times.';
  if (M.length !== 1) { $('perr').innerHTML = M.length ? `Which one? ${M.slice(0, 8).map(i => `<button type="button" class="btn" data-st="${i}">${esc(stations.labels[i])}</button>`).join(' ')}` : 'I don’t know that station. Try the name on the subway map, like “14 St-Union Sq”.'; return; }
  $('perr').textContent = ''; S.plans.push({ title: $('pw').value.trim() || 'Plan', d: $('pd').value, station: M[0], start: a, end: b }); $('ps').value = ''; $('plansec').open = false; const d = $('pd').value, up = () => { $('h').scrollIntoView({ block: 'start' }); planFocus(); }; if (d !== S.day) { S.day = d; S.ask = null; show().then(up); } else { draw(); up(); } };
$('perr').onclick = e => { const b = e.target.closest('[data-st]'); if (b) { $('ps').value = stations.labels[+b.dataset.st]; $('plan').requestSubmit(); } };
$('plans').onclick = e => { const b = e.target.closest('[data-plan]'); if (b) { S.plans.splice(+b.dataset.plan, 1); draw(); planFocus(); } };
// Ask in your own words: Claude gives constraints, Ask.clean checks them, Ask.search answers from the board's own data.
var said = null; let askN = 0;      // var: the plan panel reads it before this line runs
const askCtx = () => { const N = nowIn(), m = new Map(); for (const s of all()) if (!m.has(E.film(s))) m.set(E.film(s), { k: E.film(s), title: s.title, year: s.year, director: s.director, runtime: s.runtime, genre: s.genre, about: s.about, home: s.home, note: s.note }); else if (s.note && !m.get(E.film(s)).note?.includes(s.note)) { const x = m.get(E.film(s)); x.note = [x.note, s.note].filter(Boolean).join('; ').slice(0, 160); }
  const has = new Set(all().map(s => s.cinema)); return { days: DAYS.filter(d => d >= N.d), today: N.d, now: N.m, films: [...m.values()], cinemas: Object.fromEntries(Object.entries(HOUSES).filter(([k]) => has.has(k)).map(([k, v]) => [k, v[0]])), stations }; };
const askDays = async s => { const A = all(), n = {}, N = nowIn(), at = d => here(d, arr(S.picks[d]).map(id => A.find(x => x.id === id)).filter(Boolean)), soon = !s.start && !at(N.d).length ? N.m + 15 : 0; for (const s of A) { const k = E.film(s); n[k] = (n[k] || 0) + 1; } return Promise.all(DAYS.filter(d => d >= nowIn().d).map(async d => ({ d, day: await load(d), plans: [...at(d), ...plansOn(d)], list: A.filter(s => s.d === d && !past(s) && (d !== N.d || s.start >= soon)).map(s => ({ ...s, once: !s.own && n[E.film(s)] === 1 })) }))); };      // no idea where you are: nothing about to start
$('askF').onsubmit = guard(async e => { e.preventDefault(); const q = $('aq').value.trim(); if (!q || !claudeAsk) return; const me = ++askN, go = $('ago'); go.disabled = true; $('aout').innerHTML = '<p>Working out what you’re after.</p>'; $('asr').textContent = 'Working it out.';
  try { if (nowIn().d > DAYS.at(-1)) { $('aout').innerHTML = '<p>This week’s listings are over.</p>'; said = null; return; } const c = askCtx(), a = await claudeAsk.json(Ask.prompt(q, c), { modelTier: 'default' }); if (me !== askN) return; const s = Ask.clean(a, c); if (!s) throw Error('unreadable'); said = { q, qs: [q], a, gone: {}, s, c, days: dropOld(await askDays(s), null, s), shown: 4 }; if (me === askN) answer(); }
  catch (x) { if (me !== askN) return; said = null; $('aout').innerHTML = `<p class="warn">${x?.code === 'rate_limited' ? 'Claude is busy just now. Wait a minute, then ask again.' : x?.code === 'not_granted' ? 'You turned down asking Claude, so use the filters below instead.' : 'I couldn’t make sense of that. Try it in other words, or use the filters below.'}</p>`; }
  finally { if (!said && me === askN) $('asr').textContent = $('aout').textContent; if (me === askN) go.disabled = false; } });
// A follow-up changes only what it names (Ask.merge). The last answer stays put if the new one can't be used.
const taken = p => p.title + p.start, dropOld = (days, L, s) => { const X = [...(L || []), ...(s ? s.busy.filter(b => b.station != null).map(taken) : [])]; return X.length ? days.map(D => ({ ...D, plans: D.plans.filter(p => !(p.asked && !p.edge && X.includes(taken(p)))) })) : days; };      // a dinner they called off no longer counts, though it is still on the board
const reread = async x => { const c = askCtx(), s = Ask.clean(x.a, c); if (!s) return null; if (x.ignore) s.ignore = true; const q = x.qs.slice(1).join('. Then: '); return { ...x, q: q ? `${x.qs[0].slice(0, 220)}. Then: ${q.slice(-260)}` : x.qs[0], s, c, days: dropOld(await askDays(s), x.off, s), shown: 4, picks: null }; };
const stepBack = b => ({ a: b.a, gone: b.gone, qs: b.qs, ignore: b.ignore, off: b.off, was: b.was, put: b.put, prev: b.prev }), calledOff = (b, a) => JSON.stringify(b.a.busy) === JSON.stringify(a.busy) ? b.off : [...(b.off || []), ...b.s.busy.map(taken)];
const toAnswer = () => { if (document.activeElement?.id !== 'am') $('aout').focus({ preventScroll: true }); };      // unless they are typing the next change
async function askMore(q) {
  const b = said; if (!q || !b || !claudeAsk || b.pending) return; const me = ++askN, say = t => { b.pending = t; if ($('amgo')) { $('amgo').disabled = !!t; $('amw').textContent = t; } $('asr').textContent = t; }; $('am').focus({ preventScroll: true }); say('Working out what changes.'); let msg = 'I couldn’t tell what to change. Try it in other words.';
  try { const c = askCtx(), P = b.picks || [], show = P.length ? P.map(p => b.R[p.i]) : b.R.slice(0, Math.min(8, b.shown)), old = [].concat(b.a.days || []), days = [...new Set(old.map(d => d >= c.today ? d : d === b.c.today ? c.today : null).filter(Boolean))], from = days.length ? { ...b.a, days } : b.a;      // "tonight", asked again the next day
    const r = await claudeAsk.json(Ask.morePrompt(q, c, { a: from, qs: b.qs, shown: show, gone: b.gone }), { modelTier: 'default' }); if (me !== askN || said !== b) return;
    const told = Ask.tell(r, show, opt()); if (told) throw { told };
    const now = [].concat(b.a.days || []), a = Ask.merge(days.length && JSON.stringify(now) === JSON.stringify(old) ? { ...b.a, days } : b.a, r), D = [].concat(a?.days || []);
    if (a && D.length && D.every(d => typeof d === 'string' && /^\d{4}-\d\d-\d\d$/.test(d) && d < c.today)) msg = `${dayName(D[0], { weekday: 'long' })} is over. Say which day you mean now.`;
    else if (a) { const fresh = r.new === true, n = await reread({ a, was: fresh ? null : b.s, gone: fresh ? {} : Ask.lost(b.a, a, b.gone), qs: fresh ? [q] : [...b.qs, q].slice(-8), ignore: fresh ? false : b.ignore, off: calledOff(b, a), put: fresh ? null : b.put, prev: stepBack(b) }); if (me !== askN || said !== b) return; if (n) { said = n; answer(); return $('aout').focus({ preventScroll: true }); } } }
  catch (x) { if (x?.told) msg = x.told; else if (x?.code === 'rate_limited') msg = 'Claude is busy just now. Wait a minute, then ask again.'; else if (x?.code === 'not_granted') msg = 'You turned down asking Claude, so use the filters below instead.'; }
  b.pending = ''; if (me === askN && said === b && $('amgo')) { say(''); $('amw').textContent = $('asr').textContent = msg; } }
let drawn = null;
// The last conversation comes back after a reload, for the rest of that day.
const KEEP = KEY + '-said', keepSaid = () => { try { said ? localStorage.setItem(KEEP, JSON.stringify({ on: nowIn().d, a: said.a, qs: said.qs, gone: said.gone, ignore: said.ignore, off: said.off, put: said.put })) : localStorage.removeItem(KEEP); } catch {} };
let booted = false;
async function backAgain() {
  if (!booted || !claudeAsk) return;      // whichever of the two comes last calls this
  try { const x = JSON.parse(localStorage.getItem(KEEP)); if (said || !x || x.on !== nowIn().d || !x.a || typeof x.a !== 'object' || !arr(x.qs).length || !x.qs.every(q => typeof q === 'string')) return; const me = askN, n = await reread({ a: x.a, qs: x.qs, gone: x.gone || {}, ignore: x.ignore === true, off: arr(x.off), put: x.put && Array.isArray(x.put.ids) ? x.put : null }); if (!n || said || me !== askN || $('aq').value) return; said = n; answer(); $('aq').value = x.qs[0]; $('asr').textContent = ''; side(); } catch {} }
$('side').addEventListener('click', e => { if (!e.target.closest('[data-rethink]') || !$('am')) return; $('aout').scrollIntoView({ block: 'start' }); $('am').focus({ preventScroll: true }); });
function answer() {
  const am = drawn === said ? $('am') : null, typed = am && { v: am.value, on: document.activeElement === am, a: am.selectionStart, b: am.selectionEnd }; drawn = said; keepSaid();
  const { s, c, days } = said, o = opt(), R = said.R = Ask.search(s, days, o), out = [...s.bad.map(x => `I left out ${x}.`), ...(R.length && s.missing.length ? [`${s.missing.join(' and ')} isn’t in these listings.`] : []), ...(s.cant.length ? [`This page can’t tell you about: ${s.cant.join('; ')}.`] : [])], own = days.filter(D => (!s.days || s.days.includes(D.d)) && D.plans.length && !s.ignore).flatMap(D => D.plans.filter(p => !p.here || p.edge).filter(p => R.length ? R[0].d !== D.d || R[0].plans.includes(p) : true).map(p => `${p.title.toLowerCase()} at ${hm(p.start)} on ${dayName(D.d, { weekday: 'long' })}`)), dark = s.days?.length === 1 ? unposted(s.days[0]).filter(x => !s.cinemas || s.cinemas.includes(x)).map(x => HOUSES[x][0]) : [], W = s.which;
  const home = s.leaveFrom?.station ?? s.start?.station, go = x => { const f = x.films[0], t = home == null ? null : Ask.leaveBy(days.find(D => D.d === x.d).day, home, f), at = s.start?.at; return t == null || x.ev.items.some(i => i.station != null && !i.edge && i.start < f.start) || (at != null && t - at < 25) ? '' : `<span class="meta">Leave ${esc(stations.stations[home][0])} by about ${hm(t)}.</span>`; };
  const legs = x => go(x) + x.ev.items.map((f, i) => { const j = x.ev.parts.find(p => p.a === x.ev.items[i - 1] && p.b === f); return (j ? `<span class="meta">${esc(how(j))}</span>` : '') + (f.station != null ? (f.here ? '' : `<span class="meta">${esc(f.title)}, ${hm(f.start)}${f.end > f.start ? ` to ${hm(f.end)}` : ''}</span>`) : `<strong>${esc(f.title)}</strong><span class="meta">${esc(meta(f))}${f.note ? `. ${esc(f.note)}.` : ''}</span>${s.count === 1 && f.about ? `<span>${esc(f.about)}</span>` : ''}`); }).join('') + (x.ev.items.at(-1).station == null ? `<span class="meta">Out about ${hm(E.out(x.films.at(-1), o))}.</span>` : '');
  const kept = said.put && R.length && R[0].d !== said.put.d && !s.days?.includes(said.put.d) && arr(S.picks[said.put.d]).some(id => said.put.ids.includes(id)) ? said.put.d : '';
  const P = said.picks || [], V = [...P.map(p => ({ x: R[p.i], i: p.i, why: p.why })), ...(P.length ? [] : R.slice(0, said.shown).map((x, i) => ({ x, i })))];
  const diff = said.was ? Ask.changed(said.was, s, c) : ''; $('asr').textContent = (P.length ? `Claude picked ${P.length}.` : Ask.say(R, s, c, o)) + (diff ? ' ' + diff : '');
  $('aout').innerHTML = `<h2>${esc(Ask.lead(R, s, c, o))}</h2>${diff ? `<p>${esc(diff)}</p>` : ''}<p class="meta">I took that as: ${esc(Ask.heard(s, c))}.</p><form id="moreF"><label for="am">Change something</label><div class="aq"><input id="am" maxlength="400" autocomplete="off" enterkeyhint="send" placeholder="Make it later"><button class="btn" id="amgo">Change</button>${said.prev ? '<button type="button" class="btn" data-aundo>Undo</button>' : ''}</div><p class="meta" id="amw">${said.pending || ''}</p></form>${out.map(x => `<p class="meta">${esc(x)}</p>`).join('')}${own.length ? `<p class="meta">${R.length ? 'It also fits around what is already on your board' : 'Already on your board, and maybe in the way'}: ${esc(own.join('; '))}.</p>` : ''}${dark.length ? `<p class="meta">${dark.join(' and ')} had posted few or no times for that day, so there is probably more on.</p>` : ''}` +
    (kept ? `<p>What you put on ${dayName(kept, { weekday: 'long' })} is still on your board. <button type="button" class="btn" data-atake>Take it off</button></p>` : '') + (R.length > 3 ? (said.picks ? `<h3>Claude would pick</h3>` : '<button type="button" class="btn main" data-apick>Help me choose</button>') : '') +
    s.busy.filter(b => b.station == null).map(b => `<p class="meta">${esc(b.title)} has no place with it, so getting there isn’t counted and it won’t go on the board.</p>`).join('') + W.map((W, n) => `<details class="st" ${said.open === n ? 'open' : ''}><summary>${W.key === 'start' ? 'Setting out from' : W.key === 'end' ? 'Ending up at' : 'Near'} ${esc(stations.labels[W.use ?? W.at[0]])}. Which ${esc(W.said)}?</summary>${W.at.map(i => `<button type="button" data-aw="${i}" data-n="${n}" class="btn want" aria-pressed="${(W.use ?? W.at[0]) === i}">${esc(stations.labels[i])}${Ask.manhattan(stations.stations[i]) ? '' : ', outside Manhattan'}</button>`).join('')}</details>`).join('') +
    (R.length ? `<ul class="bills">${V.map(({ x, i, why }) => `<li>${V.every(v => v.x.d === x.d) && s.days?.length === 1 ? '' : `<h3>${dayName(x.d, { weekday: 'long', month: 'short', day: 'numeric' })}</h3>`}${why ? `<p>${esc(why)}</p>` : ''}${legs(x)}${x.more.length ? `<span class="meta">${s.count > 1 ? 'Other ways to time it, starting' : 'Also'} ${x.more.slice(0, 3).map(y => `${dayName(y.d)} at ${hm(y.films[0].start)}`).join(', ')}${x.more.length > 3 ? ` and ${x.more.length - 3} more times` : ''}.</span>` : ''}<button type="button" class="btn" data-ause="${i}" aria-label="Put on the board: ${esc(x.films.map(f => f.title).join(' and '))}">Put on the board</button></li>`).join('')}</ul>${P.length ? `<button type="button" class="btn" data-aall>Show all ${R.length}</button>` : R.length > said.shown ? '<button type="button" class="btn" data-amore>Show more</button>' : ''}`
      : Ask.showings(s, days).map(x => `<p class="meta">${esc(x.at.length ? `${x.title} plays ${x.at.join(', ')}${x.more ? ` and ${x.more} more times` : ''}.` : `${x.title} has no showings left.`)}</p>`).join('') + Ask.relax(s, days, o).map(r => `<button type="button" class="btn" data-arelax="${r.k}">${esc(r.say)} (${r.n} plan${r.n > 1 ? 's' : ''})</button>`).join('')) + '<button type="button" class="btn" data-aclear>Clear</button>';
  if (said.pending) $('amgo').disabled = true; if (typed) { $('am').value = typed.v; if (typed.on) { $('am').focus({ preventScroll: true }); $('am').setSelectionRange(typed.a, typed.b); } }
}
$('aout').onsubmit = guard(async e => { e.preventDefault(); if (e.target.id === 'moreF') await askMore($('am').value.trim()); });
$('aout').onclick = guard(async e => { const b = e.target.closest('button'); if (!b) return; if ('aclear' in b.dataset) { said = null; keepSaid(); $('aout').innerHTML = ''; $('aq').value = ''; return $('aq').focus(); } if (!said) return;
  if ('aundo' in b.dataset) { const was = said, n = await reread(said.prev); if (said !== was || !n) return; askN++; said = n; answer(); return $('aout').focus({ preventScroll: true }); }
  if (b.dataset.arelax) { const k = b.dataset.arelax, a = Ask.follow(said.a, k, said.c); said.prev = stepBack(said); said.off = calledOff(said, a); said.days = dropOld(said.days, said.off); said.was = said.s; said.gone = Ask.lost(said.a, a, said.gone); said.a = a; if (k === 'ignore') said.ignore = true; said.picks = null; said.s = Ask.loosen(said.s, k); said.shown = 4; answer(); return $('aout').focus({ preventScroll: true }); }
  if ('atake' in b.dataset) { const { d, ids } = said.put; S.picks[d] = arr(S.picks[d]).filter(id => !ids.includes(id)); S.plans = S.plans.filter(p => !(p.asked && p.d === d)); said.days = said.days.map(D => D.d === d ? { ...D, plans: D.plans.filter(p => !p.asked) } : D); said.put = null; draw(); answer(); $('asr').textContent = 'Taken off.'; return $('aout').focus({ preventScroll: true }); }
  if ('aall' in b.dataset) { said.picks = null; answer(); return $('aout').focus({ preventScroll: true }); }
  if ('apick' in b.dataset) { const me = said, R = said.R; b.disabled = true; b.textContent = 'Claude is choosing'; let P = null; try { P = Ask.picked(await claudeAsk.json(Ask.pickPrompt(me.q, R, me.c), { modelTier: 'default' }), R); } catch {} if (said !== me || me.R !== R) return; if (P?.length) { me.picks = P; answer(); toAnswer(); } else { b.disabled = false; b.textContent = 'Claude couldn’t choose. Try again'; } return; }
  if ('amore' in b.dataset) { const n = said.shown; said.shown += 8; answer(); return $('aout').querySelectorAll('[data-ause]')[n]?.focus(); }
  if (b.dataset.aw) { const w = said.s.which[+b.dataset.n], i = +b.dataset.aw; said.prev = stepBack(said); if (!said.was) said.was = structuredClone(said.s); const s = said.s; for (const x of [s.closeTo, s.leaveFrom, s.start, s.end, ...s.busy]) if (x && x.key === w.key) x.station = i; said.a = Ask.settle(said.a, w.key, stations.labels[i]); w.use = i; said.picks = null; said.open = +b.dataset.n; answer(); return $('aout').querySelector(`[data-aw="${i}"][data-n="${b.dataset.n}"]`)?.focus(); }
  if (b.dataset.ause) { const x = said.R[+b.dataset.ause]; if (x.films.some(f => past(f))) { b.textContent = 'It has started, ask again'; return; } S.day = x.d; S.ask = null; S.all = false; const add = x.plans.filter(p => !S.plans.includes(p) && (!p.here || p.edge)); S.plans = S.plans.filter(p => !(p.asked && p.d === x.d) || x.plans.includes(p)); for (const p of add) S.plans.push({ title: p.title, d: x.d, station: p.station, start: p.start, end: p.end, asked: true, edge: p.edge });
    said.put = { d: x.d, ids: x.films.map(f => f.id) }; keepSaid(); await show(); setPicks(x.films.map(f => f.id), today(), true); draw(); (innerWidth <= 900 ? $('side') : $('h')).scrollIntoView({ block: 'start' }); $('side').focus({ preventScroll: true }); } });
let read = null;
let claudeAsk = null; window.claude?.use?.('sample').then(x => { claudeAsk = x; if (x) { $('asksec').hidden = false; backAgain(); } if (x) $('phow').textContent = 'Claude reads the text you paste, and I keep only titles and times that are really in it.'; }).catch(() => {});
$('paste').onsubmit = async e => { e.preventDefault(); const text = $('pt').value, o = { date: S.day, cinema: $('pc').value }, go = $('pgo'); if (go.disabled) return; let failed = '';
  if (claudeAsk && text.trim()) { go.disabled = true; $('pout').innerHTML = '<p>Claude is reading it.</p>';
    try { read = Paste.checked(await claudeAsk.json(Paste.ask(text, o), { modelTier: 'default' }), text, o); } catch (x) { failed = 'Claude couldn’t read it just now, so this is my simpler reader. Check the titles with care.'; read = null; } go.disabled = false; } else read = null;
  if (!read) read = Paste.parse(text, o); const n = read.shows.length;
  $('pout').innerHTML = (failed ? `<p class="warn">${failed}</p>` : '') + (n ? `<p><strong>${n} screening${n > 1 ? 's' : ''} read.</strong> Fix any title that came out wrong, untick what you don’t want, then add. Films with no running time in the text are counted as 2 hours.</p><ul class="links">${read.shows.map((s, i) => `<li><div class="chk"><input type="checkbox" checked data-k="${i}" aria-label="Add this one"><input class="ti" id="ti${i}" value="${esc(s.title)}" aria-label="Film title"><span>${date(s.d).toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric' })} ${hm(E.mins(s.t))}, ${s.runtime ? s.runtime + ' min' : 'no running time'}${s.soldOut ? ', sold out' : ''}</span></div></li>`).join('')}</ul><button class="btn main" type="button" data-add>Add to the board</button>` : '<p>I found no showtimes in that text. Copy the part of the page with film titles and times.</p>') + (read.unread.length ? `<p class="meta">${read.by ? 'Left out, not found in your text:' : 'Not understood:'} ${read.unread.slice(0, 8).map(esc).join(' · ')}</p>` : ''); };
$('pout').onclick = e => { if (e.target.closest('[data-add]')) { const on = [...$('pout').querySelectorAll('[data-k]')].filter(x => x.checked).map(x => ({ ...read.shows[+x.dataset.k], title: $('ti' + x.dataset.k).value.trim() || 'Untitled' }));
    for (const s of on) { const id = `o-${s.cinema}-${s.d}-${s.t}-${E.film(s)}`; if (!S.own.some(x => x.id === id)) S.own.push({ ...s, id, runtime: s.runtime || 120, note: s.runtime ? 'Pasted by you' : 'Pasted by you, running time assumed', url: null }); }
    $('pout').innerHTML = `<p><strong>Added ${on.length}.</strong></p>`; $('pt').value = ''; if (on.some(s => E.mins5(s.t) < S.late)) $('lfrom').value = S.late = 0; extras(); draw(); } };
function extras() { $('ext').innerHTML = EXT.map(c => { const n = S.own.filter(s => s.cinema === c).length; return `<li><a href="${HOUSES[c][1]}" target="_blank" rel="noopener">${HOUSES[c][0]}</a>, ${HOUSES[c][2]}${n ? ` (${n} added) <button type="button" class="btn" data-drop="${c}">Remove them</button>` : ''}</li>`; }).join(''); }
$('ext').onclick = e => { const b = e.target.closest('[data-drop]'); if (b) { S.own = S.own.filter(s => s.cinema !== b.dataset.drop); extras(); draw(); } };
$('nums').oninput = e => { if (e.target.value === '') return; const v = +e.target.value; if (!(v >= 0 && v <= 60)) return; const k = e.target.dataset.t; ['tight', 'tightMove', 'exit', 'extra'].includes(k) ? S.o[k] = v : S.o.trailers[k] = v; draw(); };

guard(async () => {
  const get = async f => { const r = await fetch(f); if (!r.ok) throw Error(f); return r.json(); };
  [data, stations] = await Promise.all([get('films.json'), get('stations.json')]);
  stations.labels = stations.stations.map((s, i) => `${s[0]} (${stations.lines[i]})`);
  $('st').innerHTML = stations.labels.map(l => `<option value="${esc(l)}">`).join('');
  const N = nowIn(); S.day = DAYS.includes(N.d) ? N.d : DAYS[0];
  let seen = N, sig = ''; const tick = () => { if (!day || document.hidden) return; const n = nowIn(); if (n.d !== seen.d && S.day === seen.d && DAYS.includes(n.d)) { seen = n; S.day = n.d; S.ask = null; return void show(); } seen = n; const g = S.day + today().filter(past).length; g !== sig ? draw() : board(); sig = g; };
  setInterval(tick, 60000); document.addEventListener('visibilitychange', tick);
  $('from').innerHTML = Array.from({ length: 12 }, (_, i) => `<option value="${600 + i * 60}">${hm(600 + i * 60)}</option>`).join('');
  $('to').innerHTML = Array.from({ length: 11 }, (_, i) => `<option value="${960 + i * 60}">${hm(960 + i * 60)}</option>`).join('');
  $('wfrom').innerHTML = $('from').innerHTML; $('wto').innerHTML = $('to').innerHTML; $('wper').value = S.per; $('wfrom').value = S.wfrom; $('wto').value = S.wto; $('wspread').checked = S.spread; $('wrisky').checked = S.risky; $('n').value = S.n; $('lfrom').innerHTML = $('from').innerHTML.replace('value="600">10:00 AM', 'value="0">Any time'); $('from').value = S.from; $('to').value = S.to; $('film35').checked = S.film35; $('move').checked = S.move; $('fresh').checked = S.fresh; $('around').checked = S.around;
  $('pc').innerHTML = EXT.map(c => `<option value="${c}">${HOUSES[c][0]}</option>`).join('');
  $('nums').innerHTML = [['extra', 'Extra time per trip', S.o.extra], ['tight', 'Tight under, same cinema', S.o.tight], ['tightMove', 'Tight under, new cinema', S.o.tightMove], ['exit', 'Getting out', S.o.exit], ...Object.keys(HOUSES).map(c => [c, HOUSES[c][0], S.o.trailers[c]])].map(([k, l, v]) => `<label>${l}<input type="number" min="0" max="60" id="t-${k}" data-t="${k}" value="${v}"></label>`).join('');
  $('freshL').hidden = !data.films.some(f => f.home); if (data.sample) S.fresh = false;
  $('sub').textContent = N.d > DAYS.at(-1) ? 'This week, December 26 to January 3, is over.' : data.sample ? `Sample week: ${data.shows.length} made-up screenings, with real cinemas and the real subway timetable.` : `${data.shows.length} screenings at five New York cinemas, December 26 to January 3. Pick one and see what else you can still reach by subway.`;
  $('foot').innerHTML = data.sample ? '<p>Every film and showtime here is made up. Train times come from the MTA’s timetable for each day and don’t know about live delays.</p>' : `<p>Showtimes were read from the cinemas’ own sites (${['filmforum', 'quad', 'moma', 'bam', 'momi'].map(c => `<a href="${HOUSES[c][1]}" target="_blank" rel="noopener">${HOUSES[c][0]}</a>`).join(', ')}) and can change, so check before you go. Train times come from the MTA’s timetable for each day, planned work included up to January 2, and don’t know about live delays. Walking is estimated from the map distance.</p>`;
  if (S.film35 || S.move || S.fresh) $('film35').closest('details').open = true;
  extras(); await show(); booted = true; backAgain(); if (S.fitted && S.want.length) fitWeek();
  if (!navigator.connection?.saveData) setTimeout(async () => { for (const d of DAYS.filter(d => d >= nowIn().d)) await load(d).catch(() => {}); }, 1500);      // the other days too, so an open page keeps working underground
})();
}
