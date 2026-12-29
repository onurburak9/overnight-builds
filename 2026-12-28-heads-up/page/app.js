{
const $ = i => document.getElementById(i), esc = s => String(s).replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`), pc = v => Math.round(v * 100) + "%";
const calm = matchMedia("(prefers-reduced-motion: reduce)").matches, N = 8, KEY = "heads-up-v2";
const store = { get() { try { return JSON.parse(localStorage.getItem(KEY)) || {}; } catch { return {}; } }, set(v) { try { localStorage.setItem(KEY, JSON.stringify(v)); } catch { } } };
const RK = "heads-up-round", keep = () => { try { localStorage.setItem(RK, JSON.stringify({ set: S.set, ids: S.ids, at: S.at, ans: S.ans, two: !!S.two, back: S.back, wins: S.wins, won: S.won, clock: S.clock, ended: S.ended, key: S.key, day: today() })); } catch { } };
const kept = () => { try { const v = JSON.parse(localStorage.getItem(RK)); return v && (v.set !== DAY || v.day === today()) && Array.isArray(v.ans) ? v : null; } catch { return null; } };
let all = [], M, byId, S = { set: "All matches", ids: [], at: 0, ans: [] }, k, P, tall, B, cur = -1, phase = "guess", look = null, moved = null, roll = 0, BE = {}, raf = 0, hush = 0, fresh = -1e9;
// 2 points for the first guess, 1 for the second, the same for both sides
const order = p => p.map((v, i) => i).sort((a, b) => p[b] - p[a]).slice(0, 2), pts = (g, t) => g[0] === t ? 2 : g[1] === t ? 1 : 0;
const botOf = m => m.bot ??= order(Core.price(M, m).pick), over = (a, m) => !!a && (S.two ? a[0] != null && a[1] != null : a.length > 1 || a[0] === m.t);
// two people on one phone: a guess each, ans holds [yellow, blue]; right is 1 point, 2 when the machine missed it
const SIDE = ["Yellow", "Blue"], HUE = ["var(--you)", "var(--duo)"], two = () => S.two && !look, worth = (a, m, w) => a?.[w] === m.t ? botOf(m)[0] === m.t ? 1 : 2 : 0;
const turn = () => { const f = S.at % 2; return S.ans[S.at]?.[f] == null ? f : 1 - f; }, tried = i => !S.two && !!S.ans[S.at]?.includes(i), blame = () => two() ? {} : off(k);
const TEAM = { Turkey: "Türkiye" }, tn = t => TEAM[t] || t.replace(" Women's", "").replace(" Women", "");
const cup = c => c.comp.replace("FIFA ", "").replace("UEFA ", "") + " " + c.year;

// the name on the back of the shirt: De Paul, van Dijk, Di María
const last = n => { const a = n.split(" "); let i = a.length - 1; while (i > 0 && (/^(de|di|del|der|den|van|von|ter|ten|le|la|el|al|da|dos|do)$/i.test(a[i - 1]) || i === a.length - 1 && /^[a-z]/.test(a[i]))) i--; return a.slice(i).join(" "); };

// a phone held sideways: the pitch beside the words, as on a wide screen
const flat = matchMedia("(min-width:600px) and (max-height:480px)");
// ---- pitch: attack runs up the screen on a phone, left to right on a wide one
const xy = a => tall ? [a[1], 120 - a[0]] : [a[0], a[1]];
function frame() {
  tall = innerWidth < 760 && !flat.matches;
  const pts = [k.ball, ...k.m, ...k.o, ...[k.cf, k.came].filter(Boolean), ...(phase === "guess" ? [] : [k.end, ...k.then.flatMap(s => [[s[2], s[3]], [s[4], s[5]]])])].map(xy);
  let x0 = Math.min(...pts.map(p => p[0])) - 5, x1 = Math.max(...pts.map(p => p[0])) + 5, y0 = Math.min(...pts.map(p => p[1])) - 5, y1 = Math.max(...pts.map(p => p[1])) + 5;
  const W = $("pitch").clientWidth || 390, most = flat.matches ? innerHeight - 58 : innerWidth >= 1080 ? Math.max(420, Math.min(innerHeight - 104, W * .84)) : Math.min(innerHeight * (tall ? .6 : .66), W * (tall ? 1.15 : .62));
  if (tall && x1 - x0 < 46) { const c = Math.min(Math.max((x0 + x1) / 2, 21), 59); x0 = c - 23; x1 = c + 23; }
  // the height is set by what you can see before guessing, so it neither jumps nor hints when the answer shows
  if (phase === "guess" || k.hw !== W) { k.hw = W; k.hh = tall ? Math.min(most, Math.max(W * .82, (y1 - y0) / (x1 - x0) * W)) : most; }
  const H = k.hh, r = W / H;
  let w = x1 - x0, h = y1 - y0; if (w / h < r) { x0 -= (h * r - w) / 2; w = h * r; } else { y0 -= (w / r - h) / 2; h = w / r; }
  // keep the view on the grass where it fits
  // but never at the cost of a player: some stand beyond the touchline
  const fit = (a, len, end, i) => { const c = len >= end + 8 ? (end - len) / 2 : Math.min(Math.max(a, -4), end + 4 - len), v = pts.map(p => p[i]); return Math.max(Math.min(c, Math.min(...v) - 3), Math.max(...v) + 3 - len); };
  x0 = fit(x0, w, tall ? 80 : 120, 0); y0 = fit(y0, h, tall ? 120 : 80, 1);
  B = { x0, y0, w, h, px: W / w }; box(B); $("pitch").style.height = H + "px";
}
const box = b => $("pitch").setAttribute("viewBox", [b.x0, b.y0, b.w, b.h].map(v => v.toFixed(2)).join(" "));
// glide from the old view to the new one, so nobody loses their place when the answer shows
function glide(then, to) {
  halt(); const a = { ...B }; cancelAnimationFrame(raf); if (to) { B = to; box(B); } else frame(); draw(); if (calm) return then(); const z = { ...B }, t0 = performance.now(), px = z.px * z.w; cancelAnimationFrame(raf);
  const step = t => { const f = Math.min(1, (t - t0) / 380), e = f * f * (3 - 2 * f), m = {}; for (const c of ["x0", "y0", "w", "h"]) m[c] = a[c] + (z[c] - a[c]) * e; m.px = px / m.w; m.z = z.z; B = f < 1 ? m : z; box(B); draw(); f < 1 ? raf = requestAnimationFrame(step) : then(); };
  raf = requestAnimationFrame(step);
}
// players on top of each other: the first tap picks the nearest and moves in close, so a second tap can correct it
const inside = (p, r) => k.m.filter((m, i) => !tried(i) && Math.hypot(m[0] - p[0], m[1] - p[1]) * B.px < r).length;
function closer(p) {
  const Z = 2.4, [x, y] = xy(p), w = B.w / Z, h = B.h / Z, c = (v, a, l, e) => Math.min(Math.max(v - l / 2, a), a + e - l);
  glide(() => { }, { x0: c(x, B.x0, w, B.w), y0: c(y, B.y0, h, B.h), w, h, px: B.px * Z, z: 1 });
}
const L = (a, b) => { const p = xy(a), q = xy(b); return `M${p[0]} ${p[1]}L${q[0]} ${q[1]}`; };
const rect = (a, b) => `M${xy(a)}L${xy([b[0], a[1]])}L${xy(b)}L${xy([a[0], b[1]])}Z`;
function ground() {
  let s = ""; for (let i = 0; i < 20; i += 2) s += `<path d="${rect([i * 6, 0], [i * 6 + 6, 80])}" fill="var(--mown)"/>`;
  const c = xy([60, 40]), lines = [rect([0, 0], [120, 80]), L([60, 0], [60, 80])];
  for (const f of [x => x, x => 120 - x]) lines.push(rect([f(0), 18], [f(18), 62]), rect([f(0), 30], [f(6), 50]), rect([f(0), 36], [f(-2), 44]));
  s += `<path d="${lines.join("")}M${c[0] - 10} ${c[1]}a10 10 0 1 0 20 0a10 10 0 1 0-20 0" fill="none" stroke="#fff" stroke-opacity=".62" stroke-width="${Math.min(.32, 2.6 / B.px)}"/>`;
  if (k.va.length > 5) {
    let d = `M-300-300H500V500H-300Z`; for (let i = 0; i < k.va.length; i += 2) d += (i ? "L" : "M") + xy([k.va[i], k.va[i + 1]]);
    s += `<path d="${d}Z" fill="#07200f" fill-opacity=".42" fill-rule="evenodd"/>`;
  }
  return s;
}
function shirt(p, fill, line, r, extra = "") {
  const [x, y] = p; return `<g transform="translate(${x.toFixed(2)} ${y.toFixed(2)}) scale(${r})" ${extra}><ellipse cy="1.05" rx="1" ry=".32" fill="#000" opacity=".28"/><path d="M-.45-1 .45-1 1.25-.45.9.15.62-.02.62 1-.62 1-.62-.02-.9.15-1.25-.45Z" fill="${fill}" stroke="${line}" stroke-width=".16" stroke-linejoin="round"/></g>`;
}
const arrow = (a, b, c, w, off = 0, dash = "", edge = 0) => {
  const p = xy(a), q = xy(b), d = Math.hypot(q[0] - p[0], q[1] - p[1]) || 1, u = [(q[0] - p[0]) / d, (q[1] - p[1]) / d], n = [-u[1] * off, u[0] * off], e = d - 2;
  if (e < 1) return ""; const X = t => (p[0] + u[0] * t + n[0]).toFixed(2), Y = t => (p[1] + u[1] * t + n[1]).toFixed(2), h = w * 2.6;
  return `${edge ? `<path d="M${X(1.8)} ${Y(1.8)}L${X(e - h)} ${Y(e - h)}" stroke="#0c2e1b" stroke-width="${w + edge}" fill="none"/>` : ""}<path d="M${X(1.8)} ${Y(1.8)}L${X(e - h)} ${Y(e - h)}" stroke="${c}" stroke-width="${w}" ${dash && `stroke-dasharray="${dash}"`} fill="none"/><path transform="translate(${X(e)} ${Y(e)}) rotate(${Math.atan2(u[1], u[0]) * 180 / Math.PI})" d="M0 0L${-h} ${h * .6}V${-h * .6}Z" fill="${c}" ${edge && `stroke="#0c2e1b" stroke-width="${edge}" paint-order="stroke"`}/>`;
};
// put each number where it hides no shirt, no arrow head and no other number; the ones that matter choose first
// with say, a hint before the answer: nothing here may depend on who got the ball
function labels(at, R, f, val, main, say) {
  const moving = phase === "move" || !!say, sq = !moving && blame().d != null ? xy(k.o[blame().d]) : null, key = i => moving ? 0 : main.includes(i) ? 1 : 0, shirts = [...at.m, ...at.o, at.ball].map(xy), put = [], out = [], b0 = xy(k.ball), e0 = xy(k.end), way = moving ? [] : Array.from({ length: 13 }, (_, j) => [b0[0] + (e0[0] - b0[0]) * j / 12, b0[1] + (e0[1] - b0[1]) * j / 12]);
  const L = at.m.map((_, i) => i).filter(i => !say || say(i)).filter(i => moving || key(i) || val(i) >= (tall ? .1 : .05)).sort((a, b) => key(b) - key(a) || val(b) - val(a));
  for (const i of L) {
    const p = xy(at.m[i]), t = i === k.t && !moving ? `${last(k.to)} ${pc1(val(i))}` : say ? say(i) : pc(val(i)), w = f(4.2 + (t.length > 6 ? 3.9 : 4.3) * t.length), h = f(8), ring = key(i) ? 1.9 : 1.3; let best = null;
    [[0, -1], [0, 1], [1, 0], [-1, 0], [.8, -.8], [-.8, -.8], [.8, .8], [-.8, .8]].forEach(([dx, dy], n) => {
      const x = p[0] + dx * (R * ring + w), y = p[1] + dy * (R * ring + h); let c = n * .15;
      const hit = (q, a, e) => Math.max(0, a + w - Math.abs(q[0] - x)) * Math.max(0, e + h - Math.abs(q[1] - y)) / (w * h);
      shirts.forEach(q => c += hit(q, R, R) * 1.5); put.forEach(q => c += hit(q, q[2], h) * 6); if (sq) c += hit(sq, R * 1.7, R * 1.7) * 4; way.forEach((q, j) => c += hit(q, f(5), f(5)) * (j > 10 ? 2 : .7));
      if (x - w < B.x0 || x + w > B.x0 + B.w || y - h < B.y0 || y + h > B.y0 + B.h) c += 50;
      if (key(i) && !moving) { const v = [b0[0] - p[0], b0[1] - p[1]], d = Math.hypot(...v) || 1; for (const g of [2, 3.5, 5, 7]) c += hit([p[0] + v[0] / d * R * g, p[1] + v[1] / d * R * g], f(3), f(3)); }
      if (!best || c < best[0]) best = [c, x, y];
    });
    if (!key(i) && !moving && (tall ? best[0] > .7 : best[0] > 3 && val(i) < .04)) continue; // on a phone a number that would sit on a shirt says less than it hides
    put.push([best[1], best[2], w]); out.push([i, best[1], best[2] + f(6), t]);
  }
  return out;
}
function draw() {
  const u = 1 / B.px, R = B.z ? 13 * u : Math.max(Math.min(1.35, 16 * u), 9.5 * u), f = v => v * u, done = phase !== "guess", bot = botOf(k)[0], both = two(), tries = (look || both && !done ? null : S.ans[S.at]?.filter(i => i != null && (both || i >= 0))) || [], you = both ? tries[0] : tries.includes(k.t) ? k.t : tries[0], at = moved || k;
  let s = ground();
  const tip = !done && !both && !look && !roll && S.tip === S.at ? clue() : null;
  const why = done && phase !== "move" && !hush && blame().h;
  if ((phase === "guess" || phase === "move" || why) && !roll) {
    const w = why ? "var(--bot)" : "#fff"; if (k.came) { const c = xy(k.came); s += `<circle cx="${c[0]}" cy="${c[1]}" r="${f(6)}" fill="var(--deep)" fill-opacity=".5" stroke="${w}" stroke-width="${f(2)}"/>`; }
    if (k.came) s += `<path d="${L(k.came, k.cf || k.ball)}" stroke="${w}" stroke-opacity=".8" stroke-width="${f(2)}" stroke-dasharray="${f(2)} ${f(6)}" fill="none"/>`;
    if (k.cf) s += `<path d="${L(k.cf, k.ball)}" stroke="${w}" stroke-opacity=".8" stroke-width="${f(2.5)}" fill="none"/>`;
  }
  at.o.forEach((p, i) => s += shirt(xy(p), p[2] ? "#ff7a2e" : "var(--them)", "#fff", R, `data-o="${i}"`));
  const front = i => done && (i === k.t || tries.includes(i) || i === bot) ? 1 : 0; at.m.map((p, i) => [p, i]).sort((a, b) => front(a[1]) - front(b[1])).forEach(([p, i]) => { s += shirt(xy(p), p[2] ? "#bfe6ff" : "#fff", "#0c2e1b", R, `data-m="${i}"${tip?.out[i] ? ' opacity=".35"' : ""}`); });
  const me = xy(at.who_ || at.ball); s += `<circle cx="${me[0]}" cy="${me[1]}" r="${R * 1.9}" fill="#fff" fill-opacity=".26"/>` + shirt(me, "#fff", "#0c2e1b", R * 1.15);
  if (!done && tries.length && !roll) { const p = xy(k.m[tries[0]]), d = R * 1.3; s += `<path d="M${p[0] - d} ${p[1] - d}l${2 * d} ${2 * d}m0 ${-2 * d}l${-2 * d} ${2 * d}" stroke="var(--you)" stroke-width="${f(4)}"/>`; }
  if (cur >= 0 && !done && !roll) { const p = xy(k.m[cur]); s += `<circle cx="${p[0]}" cy="${p[1]}" r="${R * 1.75}" fill="none" stroke="${both ? HUE[turn()] : "var(--you)"}" stroke-width="${f(3)}"/>`; }
  if (done && phase !== "move") {
    const same = [you == null || you === k.t, bot === k.t, you === bot], o = f(4), late = both ? null : tries.find(i => i !== k.t && i !== you) ?? null, t = k.m[k.t], picks = both ? [[tries[0], HUE[0]], [tries[1], HUE[1]], [bot, "var(--bot)"]].map(([i, c], j, a) => [i, c, a.slice(0, j).filter(q => q[0] === i).length, a.filter(q => q[0] === i).length]) : [];
    if (Math.hypot(t[0] - k.end[0], t[1] - k.end[1]) * B.px > 16) s += `<path d="${L(t, k.end)}" stroke="#fff" stroke-width="${f(2.5)}" stroke-dasharray="${f(1)} ${f(5)}" stroke-linecap="round"/>`;
    { const p = xy(t); s += `<circle cx="${p[0]}" cy="${p[1]}" r="${R * 1.45}" fill="none" stroke="#fff" stroke-width="${f(3)}"/>`; }
    if (!hush && late != null) { const p = xy(k.m[late]); s += `<circle data-second cx="${p[0]}" cy="${p[1]}" r="${R * (late === bot ? 2.25 : 1.75)}" fill="none" stroke="var(--you)" stroke-width="${f(2.5)}" stroke-dasharray="${f(5)} ${f(4)}"/>`; }
    if (!hush && both) for (const [i, c, n, all] of picks) if (i !== k.t) s += arrow(k.ball, k.m[i], c, f(4), (n - (all - 1) / 2) * 2 * o);
    if (!hush && !both) { if (!same[1]) s += arrow(k.ball, k.m[bot], "var(--bot)", f(4), same[2] ? -o : 0); if (!same[0]) s += arrow(k.ball, k.m[you], "var(--you)", f(4), same[2] ? o : 0); }
    s += arrow(k.ball, k.end, "#fff", f(6), 0, "", f(3));
    if (!hush && blame().d != null) { const p = xy(k.o[blame().d]), q = R * 1.7; s += `<rect data-off x="${p[0] - q}" y="${p[1] - q}" width="${2 * q}" height="${2 * q}" rx="${R * .4}" fill="none" stroke="var(--bot)" stroke-width="${f(2.5)}"/>`; }
    if (!hush) for (const [i, c, r] of both ? picks.map(([i, c, n]) => [i, c, 1.75 + n * .45]) : [...(you == null ? [] : [[you, "var(--you)", 1.75]]), [bot, "var(--bot)", you === bot ? 2.25 : 1.75]]) { const p = xy(k.m[i]); s += `<circle cx="${p[0]}" cy="${p[1]}" r="${R * r}" fill="none" stroke="${c}" stroke-width="${f(3)}"/>`; }
  }
  if (phase === "move") { const p = xy(at.m[order(P.pick)[0]]); s += `<circle data-now cx="${p[0]}" cy="${p[1]}" r="${R * 1.75}" fill="none" stroke="var(--bot)" stroke-width="${f(3)}"/>`; }
  const top = tip && order(tip.z.map((v, i) => tries.includes(i) ? -1e9 : v))[0]; if (tip) s += labels(at, R, f, i => tip.z[i], [], i => tip.out[i] || tries.includes(i) ? "" : secs(tip.late[i])).map(([i, x, y, t]) => `<text x="${x.toFixed(2)}" y="${y.toFixed(2)}" text-anchor="middle" font-size="${f(16)}" fill="${i === top ? "var(--you)" : "#fff"}" stroke="#0c2e1b" stroke-width="${f(4)}" paint-order="stroke" data-tip="${i}">${t}</text>`).join("");
  if (done && !(hush && phase !== "move")) s += labels(at, R, f, i => phase === "move" ? P.arrive[i] : P.pick[i], [k.t, you, bot, ...tries]).map(([i, x, y, t]) =>
    `<text x="${x.toFixed(2)}" y="${y.toFixed(2)}" text-anchor="middle" font-size="${f(17)}" fill="#fff" stroke="#0c2e1b" stroke-width="${f(4)}" paint-order="stroke" data-l="${i}">${t}</text>`).join("");
  const b = xy(at.ball); s += `<circle id="ball" cx="${b[0]}" cy="${b[1] + R * .9}" r="${Math.max(.5, f(5))}" fill="#fff" stroke="#111" stroke-width="${f(1.5)}"/>`;
  $("pitch").innerHTML = s;
}

// ---- a moment
function load() {
  cancelAnimationFrame(raf); $("pitch").classList.remove("run"); grab = null; hush = 0; S.ended = false; $("how").open = false; $("pitch").setAttribute("aria-label", "The pitch at the moment of the pass"); k = byId[look || S.ids[S.at]]; P = Core.price(M, k); cur = -1; moved = null; phase = look || over(S.ans[S.at], k) ? "shown" : "guess";
  $("list").hidden = $("mine").hidden = true; roll = 0; frame(); draw(); say(); if (k.ran !== S.key && !S.ans[S.at]?.some(v => v != null)) runup(); wind();
}
// the second or two before the pass, in real time, running into the freeze. Only frames from before the pass; the machine never gets this
const canRun = () => phase === "guess" && !look && !calm && !window.noRunup && !!BE[k.id];
function runup() {
  if (!canRun()) return; const b = BE[k.id], T = b.dt, turn = k.cf && k.on > .2 && k.on < T - .15 ? 1 - k.on / T : 0, mix = (a, z, f) => [a[0] + (z[0] - a[0]) * f, a[1] + (z[1] - a[1]) * f];
  cancelAnimationFrame(raf); roll = 1; frame(); let el = 0, was = performance.now(); // always on the whole pitch, or the ball could be out of the picture
  const at = f => ({ ...k, m: k.m.map((p, i) => b.m[i] ? [...mix(b.m[i], p, f), p[2]] : p), o: k.o.map((p, i) => b.o[i] ? [...mix(b.o[i], p, f), p[2]] : p), who_: f < turn ? mix(b.who, k.cf, f / turn) : turn ? mix(k.cf, k.ball, (f - turn) / (1 - turn)) : mix(b.who, k.ball, f), ball: f < turn ? mix(b.ball, k.cf, f / turn) : turn ? mix(k.cf, k.ball, (f - turn) / (1 - turn)) : mix(b.ball, k.ball, f) });
  const step = t => { if (inSight()) el += Math.max(0, Math.min(.1, (t - was) / 1000)); was = t; const f = el / T; if (f >= 1) return halt(); moved = at(f); draw(); raf = requestAnimationFrame(step); }; moved = at(0); draw(); raf = requestAnimationFrame(step);
}
function halt() { if (!roll) return false; cancelAnimationFrame(raf); roll = 0; k.ran = S.key; moved = null; draw(); wind(); return true; }
// time only passes while the pitch is on the screen and no panel is open
const inSight = () => { const r = $("pitch").getBoundingClientRect(); return r.bottom > r.height * .4 && r.top < innerHeight - r.height * .4 && !$("how").open && !($("opts").open && !broad.matches); };
const sc = k => `${tn(k.home)} ${k.sc[0]}\u2013${k.sc[1]} ${tn(k.away)}`;
function say() {
  const on = document.activeElement?.id; tell();
  if (on && on !== document.activeElement?.id) (on !== "play" ? $(on) || on === "next" && $("pitch") || null : !$("play") ? $("next") : $("play").disabled ? $("pitch") : $("play"))?.focus({ preventScroll: true });
}
const choices = () => { $("two").hidden = !!S.two && !!S.ended; $("two").textContent = S.two ? "Play the machine alone" : "Play with a friend"; $("clock").hidden = !!S.two; $("clock").textContent = S.clock ? "New untimed round" : "Race the clock"; };
function tell() {
  const g = (look ? null : S.ans[S.at]) || [], you = g[0], bot = botOf(k), A = $("acts");
  $("where").textContent = `${sc(k)}, ${k.min + 1}', ${cup(k)} ${k.stage.toLowerCase()}`;
  document.body.classList.toggle("two", !!S.two); choices(); $("ny").textContent = S.two ? SIDE[0] : "You"; $("nb").textContent = S.two ? SIDE[1] : "Machine";
  if (phase === "guess" && two()) {
    const w = turn(), first = w === S.at % 2;
    $("ask").textContent = first ? `${SIDE[w]} first. ${k.who} has the ball for ${tn(k.us ? k.away : k.home)}. Who gets it next?` : `${SIDE[w]}, your turn. Who does ${k.who} find?`; $("ask").innerHTML = `<span style="color:${HUE[w]}">${SIDE[w]}</span>${esc($("ask").textContent.slice(SIDE[w].length))}`;
    $("more").textContent = first ? S.at ? `${SIDE[1 - w]}, look away. ${hold()}` : `${SIDE[1 - w]}, look away. One guess each. A right one is 1 point, or 2 if the machine missed it.` : `${SIDE[1 - w]}\u2019s pick is locked in. No hints. ${hold()}`;
  } else if (phase === "guess") {
    $("ask").textContent = g.length ? g[0] < 0 ? "Time\u2019s up. One more try." : "Not there. One more try." : `${k.who} has the ball for ${tn(k.us ? k.away : k.home)}. Who gets it next?`;
    $("more").textContent = g.length ? `${g[0] < 0 ? "" : k.who + " passed to someone else. "}This one is worth 1 point.` : S.clock && !S.at ? `${CLK} seconds a guess. Whoever is picked when the bar runs out is your guess. Half the players here had about ${half()} or less.` : S.at || store.get().seen ? hold() : `Tap the white shirt you think gets it. The machine guesses too: 2 points if the first guess is right, 1 if the second is.`;
  }
  if (phase === "guess") {
    $("how").hidden = false; $("howt").textContent = `White shirts are ${k.who}'s team, attacking ${tall ? "up the screen" : "to the right"}. ${canRun() ? "The second or two before the pass runs in real time and then freezes, tap to skip it. The machine only gets the frozen picture. " : ""}The white line shows how the ball got here: dotted for a pass, solid for a run. No line means it wasn't a teammate's pass or a run. Keepers are in light blue and orange. Darker grass was off camera, so someone may be missing. ${S.two ? "You each get one guess, and the first to guess changes every moment. A right one is 1 point, or 2 if the machine\u2019s first pick was wrong." : "A right first guess is 2 points, a right second guess 1, for you and for the machine."}`;
    A.innerHTML = `<button class="go" id="play" ${cur < 0 ? "disabled" : ""}>${cur < 0 ? "Tap a white shirt" : two() && turn() === S.at % 2 ? `Lock it in, pass to ${SIDE[1 - turn()]}` : two() ? "Lock it in, show the pass" : "Play it there"}</button>`; $("play").onclick = commit;
    if (canRun() && !S.clock) { A.insertAdjacentHTML("beforeend", `<button id="rerun">Run it again</button>`); $("rerun").onclick = () => { const z = B.z; halt(); runup(); if (z) say(); $("pitch").focus({ preventScroll: true }); }; }
    if (g.length && !two() && !S.clock) {
      if (S.tip === S.at) $("more").textContent = "The number is how many seconds late the first defender would be, so higher is safer. The highest is right about 4 times in 10." + (clue().out.some(Boolean) ? " Faded teammates are behind the passer\u2019s run, but can still get it." : "");
      else { A.insertAdjacentHTML("beforeend", `<button id="tip">Give me a hint</button>`); $("tip").onclick = () => { S.tip = S.at; draw(); say(); $("pitch").focus({ preventScroll: true }); }; }
    }
    if (B.z) { A.insertAdjacentHTML("beforeend", `<button id="out">Show the whole pitch</button>`); $("out").onclick = () => { glide(() => { }); say(); }; $("more").textContent = (two() ? `${SIDE[1 - turn()]}, look away. ` : "") + "Players are close together here, so this is a closer look. Tap another shirt to change your pick."; }
  } else if (phase === "move") {
    $("how").hidden = true; $("ask").textContent = "Drag anyone but the passer. The numbers are the odds of a pass arriving.";
    $("more").textContent = "The pink ring is who the machine would pick now. It goes by where people stand: it can't see who is sprinting or which way anyone faces.";
    A.innerHTML = `<button class="go" id="next">${label()}</button><button id="reset">Put them back</button><button id="back">Show the pass</button>`;
    $("next").onclick = next; $("reset").onclick = () => { moved = copy(); P = Core.price(M, k); draw(); }; $("back").onclick = () => { moved = null; phase = "shown"; P = Core.price(M, k); frame(); draw(); say(); };
  } else {
    $("how").hidden = true; const y = pts(g, k.t), b = pts(bot, k.t), W = ["got it wrong twice", "needed two guesses", "got it first time"];
    $("ask").textContent = `${y ? "Yes, " + k.to : "It went to " + k.to}. ${y === b && !y ? "Neither of you had it." : `The machine ${W[b]}${y === b && !(y === 1 && g[0] < 0) ? " too" : ""}.`}`;
    const by = k.then[k.then.length - 1][1], fin = { goal: `${by} scored at the end of this attack.`, shot: `It led to a shot by ${by}.`, lost: "The attack broke down.", on: "They kept the ball." }[k.fin];
    // both later sentences keep their place from the start, so the buttons don't move when they appear
    const cause = blame().d != null ? ` The defender in the pink square put the machine off: without them it picks ${last(k.to)}, at ${pc(off(k).v)}.` : blame().h ? ` The thin pink line is how the ball got here, and it put the machine off: without that it picks ${last(k.to)}, at ${pc(off(k).v)}.` : "", wait = (t, on) => t && `<span${on ? "" : ' style="visibility:hidden"'}>${esc(t)}</span>`;
    let odds = `The machine gave that pass ${pc(P.pick[k.t])}${y > 1 || you < 0 ? "" : ` and your first pick ${pc(P.pick[you])}`}.${you < 0 && !y && g[1] < 0 ? " You ran out of time." : ""}`;
    if (look) { $("ask").textContent = `${k.who} found ${k.to}. The machine gave it ${pc1(P.pick[k.t])}.`; odds = `The machine expected the pink pass. The odds of this one arriving were ${pc(P.arrive[k.t])}.`; }
    if (two()) {
      const a = [0, 1].map(w => worth(g, k, w)), hit = botOf(k)[0] === k.t;
      $("ask").textContent = `It went to ${k.to}. ${a[0] && a[1] ? "You both had it." : a[0] ? "Yellow had it." : a[1] ? "Blue had it." : g[0] === g[1] ? "You made the same wrong guess." : "Neither of you had it."}`;
      const any = a[0] || a[1]; if (!hit) S.pink ??= S.at; odds = `The machine ${hit ? any ? "had it too, so that\u2019s 1 point" : "did" : any ? "missed it, so that\u2019s 2 points" : "missed it too"}. It gave that pass ${pc1(P.pick[k.t])}.${hit || S.pink !== S.at ? "" : " Pink is its own pick."}`;
    }
    $("more").innerHTML = esc(odds) + wait(cause, !hush) + wait(" " + fin, calm || k.saw);
    // the text changes twice while the replay runs; the buttons stay the same ones, or a tap in that instant would be lost
    if (!($("run") && $("next").textContent === label())) A.innerHTML = `<button class="go" id="next">${label()}</button><button id="run">Watch it play out</button><button id="mv">Move the players</button>`;
    $("next").onclick = next; $("run").onclick = () => play(); $("mv").onclick = () => { cancelAnimationFrame(raf); hush = 0; moved = copy(); phase = "move"; $("pitch").classList.remove("run"); frame(); draw(); say(); };
  }
  if (phase === "guess") fresh = -1e9; else if (phase === "shown" && fresh < 0) fresh = performance.now();
  $("pitch").classList.toggle("move", phase === "move"); tally(); if (!look) keep();
}
const hold = () => k.on < .3 ? k.got ? "Playing it first time." : "The ball has only just come loose to them." : `On the ball for ${k.on < 1.5 ? "a second" : Math.round(k.on) + " seconds"}.`;
const toTop = () => scrollTo({ top: 0, behavior: calm ? "auto" : "smooth" });
const label = () => look ? "Back to the game" : S.back ? "Back to the round" : S.at < S.ids.length - 1 ? "Next moment" : "See the round", pc1 = v => v < .01 ? (v * 100).toFixed(1) + "%" : pc(v);
const copy = () => ({ ...k, m: k.m.map(a => [...a]), o: k.o.map(a => [...a]), ball: [...k.ball] });
function tally() {
  let y = 0, b = 0; $("dots").innerHTML = S.ids.map((id, i) => { const a = S.ans[i], m = byId[id], c = i === S.at ? "now" : ""; if (!over(a, m)) return `<i class="${c}"></i>`; const u = S.two ? worth(a, m, 0) : pts(a, m.t), v = S.two ? worth(a, m, 1) : pts(botOf(m), m.t); if (!u && !v) return `<i class="${c} none"></i>`; y += u; b += v; return `<i class="${c}"><span class="${u ? "u" + u : ""}"></span><span class="${v ? "m" + v : ""}"></span></i>`; }).join("");
  $("at").textContent = `${S.at + 1} of ${S.ids.length}`; $("ty").textContent = y; $("tb").textContent = b;
}
function commit(late) {
  if (cur < 0 && late !== true || phase !== "guess") return; halt(); stop(); $("how").open = false;
  if (S.two) {
    (S.ans[S.at] ??= [null, null])[turn()] = cur; cur = -1; if (!over(S.ans[S.at], k)) { $("pitch").setAttribute("aria-label", "The pitch, for the second guess"); cancelAnimationFrame(raf); frame(); draw(); say(); toTop(); return; }
    // these count as seen when dealing, but never towards your own record against the machine
    const d = store.get(); d.duo = [...new Set([...(d.duo || []), k.id])]; store.set(d); phase = "shown"; hush = calm ? 0 : 1; say(); glide(() => calm || play(1)); return;
  }
  const g = S.ans[S.at] ??= []; if (cur >= 0 && g.includes(cur)) return; g.push(cur); cur = -1;
  if (!over(g, k)) { $("pitch").setAttribute("aria-label", "The pitch, for your second guess"); if (B.z) glide(() => { }); else draw(); say(); wind(); return; }
  // a timed guess is another game: seen when dealing, but not part of your record
  phase = "shown"; const d = store.get(); d.seen ??= {}; if (S.clock) { if (!d.seen[k.id]) d.duo = [...new Set([...(d.duo || []), k.id])]; } else if (!d.seen[k.id] && !d.duo?.includes(k.id)) d.seen[k.id] = [pts(g, k.t), pts(botOf(k), k.t), +ahead(k, g[0]), +ahead(k, k.t), where(k, g[0]), where(k, k.t)]; store.set(d);
  hush = calm ? 0 : 1; say(); glide(() => calm || play(1));
}
function play(auto) {
  cancelAnimationFrame(raf); $("pitch").classList.remove("run"); frame(); draw(); const on = auto !== 1 || /goal|shot/.test(k.fin), legs = [[k.ball, k.end, Math.max(k.dur, .4)], ...(on ? k.then : []).map(s => [[s[2], s[3]], [s[4], s[5]], s[0] === "carry" ? 1 : .7])];
  if (calm) { trail(legs.length - 1, 1, legs); over2(); return; }
  const rest = legs.slice(1).reduce((t, l) => t + Math.min(l[2], 1.3), 0), fast = auto === 1 ? Math.min(1, 3 / rest) : 1;
  let i = 0, t0 = performance.now(); const step = t => { const f = Math.max(0, Math.min(1, (t - t0) / 1000 / (Math.min(legs[i][2], 1.3) * (i ? fast : 1)))); trail(i, f, legs); if (f >= 1) { i++; t0 = t; if (i === 1) { t0 += 900; if (hush) { hush = 0; draw(); trail(0, 1, legs); if (phase === "shown") say(); } } if (i >= legs.length) { over2(); return; } } raf = requestAnimationFrame(step); }; raf = requestAnimationFrame(step);
}
function over2() {
  $("pitch").classList.remove("run"); $("pitch").querySelector(`[data-m="${k.t}"]`)?.setAttribute("opacity", 1);
  const u = 1 / B.px, t = { goal: "Goal!", shot: "Shot" }[k.fin]; k.saw = 1; if (phase === "shown") say(); const g0 = $("pitch").querySelector("#tr"); if (g0) { g0.setAttribute("opacity", ".4"); g0.querySelectorAll("g,text").forEach(e => e.remove()); }
  if (!t) return; const g = k.fin === "goal", e = document.createElementNS("http://www.w3.org/2000/svg", "text"), F = Math.min(g ? 84 : 40, B.w * B.px / 5) * u, w = F * t.length * .24, crowd = [...k.m, ...k.o, k.ball].map(xy).concat([...$("pitch").querySelectorAll("[data-l]")].map(e => [+e.getAttribute("x"), +e.getAttribute("y") - 6 * u])), spot = [.5, .28, .72].flatMap(x => [.84, .5, .25].map(y => [B.x0 + B.w * x, B.y0 + B.h * y]))
    .map(q => [crowd.filter(c => Math.abs(c[0] - q[0]) < w + 12 * u && Math.abs(c[1] - q[1] + F * .35) < F * .5 + 10 * u).length, q]).sort((a, b) => a[0] - b[0])[0][1], a = { x: Math.min(Math.max(spot[0], B.x0 + w), B.x0 + B.w - w), y: spot[1], "text-anchor": "middle", "font-size": F, fill: g && !two() ? "var(--you)" : "#fff", stroke: "#0c2e1b", "stroke-width": F / 9, "paint-order": "stroke", id: "end" };
  for (const n in a) e.setAttribute(n, a[n]); e.textContent = t; $("pitch").appendChild(e);
}
function trail(i, f, legs) {
  const g = $("pitch").querySelector("#tr") || $("pitch").appendChild(Object.assign(document.createElementNS("http://www.w3.org/2000/svg", "g"), { id: "tr" })), u = 1 / B.px;
  const [a, b] = legs[i], p = [a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f], q = xy(p), R = Math.max(Math.min(1.35, 16 * u), 9.5 * u), st = i ? k.then[i - 1] : null, t = k.m[k.t];
  // whoever has the ball: the receiver running on to it, then each player who carries or passes it on
  const w = xy(st ? st[0] === "carry" ? p : a : [t[0] + (k.end[0] - t[0]) * f, t[1] + (k.end[1] - t[1]) * f]), show = st || Math.hypot(t[0] - k.end[0], t[1] - k.end[1]) > 1.5;
  g.innerHTML = `<path d="${legs.slice(0, i).map(l => L(l[0], l[1])).join("")}${L(a, p)}" stroke="#fff" stroke-width="${2.5 * u}" fill="none" stroke-dasharray="${6 * u} ${4 * u}"/>` + (show && !calm ? shirt(w, "#fff", "#0c2e1b", R) : "") + (st && !calm ? `<text x="${Math.min(Math.max(w[0], B.x0 + last(st[1]).length * 4.4 * u + 4 * u), B.x0 + B.w - last(st[1]).length * 4.4 * u - 4 * u)}" y="${w[1] - R * 1.4}" text-anchor="middle" font-size="${17 * u}" fill="#fff" stroke="#0c2e1b" stroke-width="${4 * u}" paint-order="stroke">${esc(last(st[1]))}</text>` : "");
  // the receiver runs to the ball, so their shirt leaves its place; it is back for the answer
  $("pitch").classList.toggle("run", !calm && i > 0); $("pitch").querySelector(`[data-m="${k.t}"]`)?.setAttribute("opacity", !i && !calm && show ? 0 : 1);
  const c = $("pitch").querySelector("#ball"); c.setAttribute("cx", q[0]); c.setAttribute("cy", q[1]); $("pitch").appendChild(c);
}
// ---- against the clock: a guess each time the bar runs out, with whoever is picked by then
const CLK = 7, half = () => { const a = main().map(m => m.on).sort((x, y) => x - y); return `${a[a.length >> 1].toFixed(1)} seconds`; };
let turnKey = "", left = 0, tick = 0, cold = true; const bar = () => { $("clk").firstChild.style.transform = `scaleX(${left / CLK})`; $("clk").classList.toggle("last", left < 2.5); };
const stop = () => { cancelAnimationFrame(tick); tick = 0; };
function wind() {
  stop(); const on = !!S.clock && !S.two && !look; $("clk").hidden = !on; if (!on) return; // coming back from a gallery pass is the same guess, with the time that was left
  const key = [S.key, S.at, S.ans[S.at]?.length || 0].join(); if (phase !== "guess") left = 0; else if (key !== turnKey) left = CLK; turnKey = key; bar(); if (phase !== "guess" || roll) return;
  let was = performance.now(); const go = t => {
    const dt = Math.max(0, Math.min(.25, (t - was) / 1000)); was = t;
    // it waits while the pitch is off the screen, a panel is open, or nobody has touched the page yet
    if (!cold && inSight()) left -= dt;
    if (left <= 0) { left = 0; bar(); commit(true); return; } bar(); tick = requestAnimationFrame(go);
  }; tick = requestAnimationFrame(go);
}
for (const t of ["pointerdown", "keydown"]) addEventListener(t, () => cold = false, true);
function next() { cancelAnimationFrame(raf); if (look) { const e = S.wasEnded; look = null; e ? summary() : load(); return; } if (S.back) { S.back = 0; summary(); toTop(); return; } if (S.at < S.ids.length - 1) { S.at++; load(); if (scrollY > 0 && $("pitch").getBoundingClientRect().top < 0) toTop(); } else summary(); }
function summary2() {
  cancelAnimationFrame(raf); $("pitch").classList.remove("run"); stop(); $("clk").hidden = true; phase = "end"; fresh = performance.now(); S.ended = true; look = null; hush = 0; choices(); $("how").hidden = $("mine").hidden = true; document.body.classList.add("two"); $("ny").textContent = SIDE[0]; $("nb").textContent = SIDE[1];
  const m = S.ids.map(i => byId[i]), T = [0, 1].map(w => m.map((k, i) => worth(S.ans[i], k, w))), sum = a => a.reduce((x, y) => x + y, 0), [y, b] = T.map(sum), hits = T.map(a => a.filter(Boolean).length), bot = m.filter(k => botOf(k)[0] === k.t).length;
  // the read worth showing: the one the machine thought least likely
  const best = m.map((k, i) => [gave(k), i]).filter(([, i]) => T[0][i] || T[1][i]).sort((a, b) => a[0] - b[0])[0];
  S.at = best ? best[1] : 7; if (S.at >= m.length) S.at = m.length - 1; k = m[S.at]; P = Core.price(M, k); moved = null; frame(); draw();
  S.wins ??= [0, 0]; if (S.won !== S.key) { S.won = S.key; if (y !== b) S.wins[+(b > y)]++; } const W = S.wins;
  $("where").textContent = ""; $("ask").textContent = y === b ? `Level, ${y} points each.` : `${SIDE[+(b > y)]} wins, ${Math.max(y, b)} points to ${Math.min(y, b)}.`;
  const who2 = best && (T[0][S.at] && T[1][S.at] ? "you both read" : SIDE[T[0][S.at] ? 0 : 1] + " read");
  $("more").textContent = `Yellow named ${hits[0]} of ${m.length}, Blue ${hits[1]}, the machine ${bot}.${best ? ` Read of the round: ${who2} ${k.who} to ${k.to}, which the machine gave ${pc1(best[0])}.` : ""}${W[0] + W[1] > 1 ? ` Rounds won: Yellow ${W[0]}, Blue ${W[1]}.` : ""}`;
  $("list").innerHTML = m.map((q, i) => `<li class="${["", "ya", "bl"][T[0][i] > T[1][i] ? 1 : T[1][i] > T[0][i] ? 2 : 0]}"><button data-i="${i}">${esc(q.who)} to ${esc(q.to)}<span class="at">${esc(sc(q))}</span></button><span class="y">Yellow ${T[0][i]}</span><span class="b">Blue ${T[1][i]}</span></li>`).join(""); $("list").hidden = false;
  $("list").onclick = e => { const i = e.target.closest("[data-i]")?.dataset.i; if (i != null) { S.at = +i; look = null; S.back = 1; load(); toTop(); } };
  $("acts").innerHTML = `<button class="go" id="again">${y === b ? "Settle it with another eight" : "Play another eight"}</button><button id="solo">Play the machine alone</button>`;
  $("again").onclick = () => { if (S.set === DAY) S.set = $("set").value = "All matches"; deal(); load(); }; $("solo").onclick = () => pair(false);
  tally(); $("at").textContent = ""; keep();
}
const pair = on => { cancelAnimationFrame(raf); look = null; const was = S, old = park[+on]; park[+!on] = S; if (old && !old.ended) { S = old; $("set").value = S.set; load(); return; } S = { set: was.set === DAY ? "All matches" : was.set, ids: [], at: 0, ans: [], two: on, wins: old?.wins, clock: !on && old?.clock }; $("set").value = S.set; deal(); load(); }, park = [];
function summary() {
  if (S.two) return summary2();
  cancelAnimationFrame(raf); $("pitch").classList.remove("run");
  stop(); $("clk").hidden = true; phase = "end"; fresh = performance.now(); S.ended = true; choices(); $("how").hidden = true; const won = S.ids.map((id, i) => [byId[id], i]).filter(([m, i]) => S.ans[i][0] === m.t && botOf(m)[0] !== m.t).sort((a, b) => gave(a[0]) - gave(b[0]));
  look = null; hush = 0; S.at = won.length ? won[0][1] : S.ids.length - 1; k = byId[S.ids[S.at]]; P = Core.price(M, k); moved = null; frame(); draw(); let y = 0, b = 0; const li = S.ids.map((id, i) => { const m = byId[id], u = pts(S.ans[i], m.t), v = pts(botOf(m), m.t); y += u; b += v; return `<li${u > v ? ' class="won"' : ""}><button data-i="${i}">${esc(m.who)} to ${esc(m.to)}<span class="at">${esc(sc(m))}</span></button><span class="y">You ${u}</span><span class="b">Machine ${v}</span></li>`; }).join("");
  $("ask").textContent = y > b ? `You win, ${y} points to ${b}.` : y < b ? `The machine takes it, ${b} points to ${y}.` : `Level, ${y} points each.`;
  const h = Object.values(store.get().seen || {}), n = h.length, a = h.reduce((s, x) => s + x[0], 0), c = h.reduce((s, x) => s + x[1], 0), u = h.filter(x => x[0] > x[1]).length, v = h.filter(x => x[1] > x[0]).length;
  $("more").textContent = S.clock ? `That was at ${CLK} seconds a guess${(c => c ? `, and time ran out on ${c}` : "")(S.ids.filter((id, i) => S.ans[i].includes(-1)).length)}. Timed rounds stay out of your record. ` : n > N ? `Over ${n} moments you have ${a} points and the machine ${c}. ${Core.luck(u, v) > .01 ? "That's still close enough to be luck." : u > v ? "That's more than luck." : "The machine is ahead by more than luck."}` : `The machine averages ${mean()} points a round. `;
  const hb = S.clock ? "" : habit(n > N ? h.filter(x => x.length > 3) : S.ids.map((id, i) => [0, 0, +ahead(byId[id], S.ans[i][0]), +ahead(byId[id], byId[id].t)]));
  $("where").textContent = ""; $("list").innerHTML = li; $("list").hidden = false; $("list").onclick = e => { const i = e.target.closest("[data-i]")?.dataset.i; if (i != null) { S.at = +i; look = null; S.back = 1; load(); scrollTo({ top: 0, behavior: calm ? "auto" : "smooth" }); } };
  if (won.length) $("more").textContent = `You read ${won[0][0].who} to ${won[0][0].to} first time. The machine gave that ${pc1(gave(won[0][0]))}.${(c => c > 1 ? ` You beat it on ${c} moments in all.` : "")(S.ids.filter((id, i) => pts(S.ans[i], byId[id].t) > pts(botOf(byId[id]), byId[id].t)).length)} ` + $("more").textContent;
  const st = store.get(), key = S.key, old = st.best || 0; if (!S.clock && st.lastRound !== key && !S.ids.some(i => st.duo?.includes(i))) { st.lastRound = key; st.prev = old; st.best = Math.max(old, y); store.set(st); }
  if (n > N && st.lastRound === key) $("ask").textContent += y > (st.prev || 0) ? " Your best round yet." : ` Your best is ${st.best}.`;
  { const z = S.ids.reduce((t, id) => t + pts(order(Core.thumb(byId[id]).z), byId[id].t), 0); $("more").insertAdjacentHTML("beforeend", ` <a href="#rule">The rule of thumb</a> would have had ${z}.`); }
  mine(S.clock ? [] : h, hb); $("acts").innerHTML = `<button class="go" id="again">${y < b && b - y < 4 ? `Rematch, you lost by ${b - y}` : "Play another eight"}</button>${S.set !== DAY ? `<button id="daily">Today\u2019s eight</button>` : ""}${S.set === "All matches" ? `<button id="murky">Try eight murky ones</button>` : ""}`; $("again").onclick = () => { if (S.set === DAY) S.set = $("set").value = "All matches"; deal(); load(); }; if ($("daily")) $("daily").onclick = () => { S.clock = false; S.set = $("set").value = DAY; deal(); load(); }; if ($("murky")) $("murky").onclick = () => { S.set = $("set").value = "Murky pictures"; deal(); load(); };
  tally(); $("at").textContent = ""; keep();
}
// the same idea of forward as the boards below: within 67.5 degrees of straight ahead
const ahead = (m, i) => Math.abs(Math.atan2(m.m[i][1] - m.ball[1], m.m[i][0] - m.ball[0])) < Math.PI * .375;
// which of the 24 cells of a board a teammate is in
const where = (m, i) => { const x = m.m[i][0] - m.ball[0], y = m.m[i][1] - m.ball[1], d = Math.hypot(x, y); return (Math.round(Math.atan2(y, x) / Math.PI * 4) + 8) % 8 * 3 + (d >= 30 ? 2 : d >= 15 ? 1 : 0); };
const MIN = 40;
function mine(h, hb) {
  h = h.filter(x => x.length > 5); $("mine").hidden = !h.length; if (!h.length) return;
  const n = h.length; if (n < MIN) { $("mine").innerHTML = `<p>${hb.trim()}</p><p>${MIN - n} more moments and you get a board of your own: where you expect the ball, against where it goes.</p>`; return; }
  const s = Array.from({ length: 24 }, (_, c) => { const g = h.filter(x => x[4] === c).length, t = h.filter(x => x[5] === c).length, d = h.filter(x => (x[4] === c) !== (x[5] === c)).length; return [1000 * g / n, 1000 * t / n, d ? (g - t) / Math.sqrt(d) : 0]; });
  const top = s.map((c, i) => [c[0] - c[1], i, c]).filter(a => Math.abs(a[2][2]) >= 2.5).sort((a, b) => Math.abs(b[0]) - Math.abs(a[0])).slice(0, 2);
  $("mine").innerHTML = `<svg viewBox="-101 -101 202 202" role="img" aria-label="Your board over ${n} moments">${board(s.map(c => [c[0] / 2.5, c[1] / 2.5, c[2] * 1.5]))}</svg><div><h3>Your board, ${n} moments</h3><p>Pink is where you expect the ball more often than it goes, navy is where it goes without you. Up is forward.</p><p>${top.length ? top.map(a => `${LEN[a[1] % 3]} passes ${DIR[a[1] / 3 | 0]}: you say ${Math.round(a[2][0] / 10)}%, they play ${Math.round(a[2][1] / 10)}%.`).join(" ") : "Nothing stands clear of luck yet."}</p><p>${hb.trim()}</p></div>`;
}
const habit = h => {
  const n = h.length, g = h.reduce((s, x) => s + x[2], 0), t = h.reduce((s, x) => s + x[3], 0), d = g - t;
  return n < N ? "" : ` You looked forward on ${g} of ${n}, and the ball went forward on ${t}.${n >= 24 && Math.abs(d) >= 3 && Math.abs(d) >= n * .15 ? d > 0 ? " You see the bold pass more often than they play it." : " You expect safety more often than they do." : ""}`;
};
const main = () => all.filter(m => !m.gem && !m.by), mean = () => { const g = pool(S.set); return Math.round(N * g.reduce((s, m) => s + pts(botOf(m), m.t), 0) / g.length); };
// why the machine's first guess missed: leave out one defender at a time, then the way the ball came, and see whether that turns the real receiver into its first pick
const off = m => m.off ??= (() => {
  const p = Core.price(M, m).pick[m.t]; if (botOf(m)[0] === m.t) return {};
  const w = m.o.map((_, j) => Core.price(M, { ...m, o: m.o.filter((_, i) => i !== j) }).pick), v = w.map(a => a[m.t]), d = v.indexOf(Math.max(...v)), q = Core.price(M, { ...m, cf: null, came: null }).pick, D = order(w[d])[0] === m.t && v[d] >= p + .1, H = order(q)[0] === m.t && q[m.t] >= p + .1;
  return D && (!H || v[d] >= q[m.t]) ? { d, v: v[d] } : H ? { h: 1, v: q[m.t] } : {};
})();
const gave = m => Core.price(M, m).pick[m.t];
const sure = m => { if (m.sure == null) { const p = Core.price(M, m).pick; m.sure = Math.max(...p); m.bot ??= order(p); } return m.sure; }, LEVEL = { "Clearer pictures": m => sure(m) >= .62, "Murky pictures": m => sure(m) < .42 };
// the same eight for everyone on a given day: the shuffle is seeded by the viewer's date
const DAY = "Today's eight", today = () => { const d = new Date(); return d.getFullYear() * 1e4 + (d.getMonth() + 1) * 100 + d.getDate(); };
const dice = n => () => { n = n + 0x6D2B79F5 | 0; let t = Math.imul(n ^ n >>> 15, 1 | n); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; };
const pool = s => s === DAY ? main() : LEVEL[s] ? main().filter(LEVEL[s]) : s.startsWith("By ") ? all.filter(m => !m.gem && !EX.includes(m.id) && "By " + m.who === s) : main().filter(m => s === "All matches" || cup(m) === s || tn(m.us ? m.away : m.home) === s);
function deal() {
  const day = S.set === DAY, seen = day ? {} : { ...store.get().seen, ...Object.fromEntries((store.get().duo || []).map(i => [i, 1])) }, roll = day ? dice(today()) : Math.random, p = pool(S.set).map(m => [(m.id in seen ? 1 : 0) + roll() * .99, m]).sort((a, b) => a[0] - b[0]).map(a => a[1]);
  const pick = [], used = {}; for (const m of p) { const g = m.home + m.away + m.year; if ((used[g] || 0) < (S.set === "All matches" || day || LEVEL[S.set] ? 1 : 3) && pick.length < N) { used[g] = (used[g] || 0) + 1; pick.push(m); } } for (const m of p) if (pick.length < N && !pick.includes(m)) pick.push(m);
  S.ids = pick.map(m => m.id); { const j = S.ids.findIndex(i => BE[i]); if (j > 0) S.ids.unshift(...S.ids.splice(j, 1)); } S.at = 0; // open on a moment that runs, so the first look shows what this is
  S.ans = []; S.back = 0; S.tip = null; S.key = Date.now() + Math.random(); if (scrollY > 40) toTop();
}

// ---- input
const pt = e => { const r = $("pitch").getBoundingClientRect(), x = B.x0 + (e.clientX - r.left) / r.width * B.w, y = B.y0 + (e.clientY - r.top) / r.height * B.h; return tall ? [120 - y, x] : [x, y]; };
const near = (p, L) => { let b = -1, d = 1e9; L.forEach((q, i) => { const e = Math.hypot(q[0] - p[0], q[1] - p[1]); if (e < d) { d = e; b = i; } }); return [b, d]; };
let grab = null, busy = 0;
$("acts").addEventListener("click", e => { if (e.isTrusted && e.detail && performance.now() - fresh < 400) e.stopPropagation(); }, true);
$("pitch").addEventListener("pointerdown", e => {
  if (phase === "move") { const p = pt(e), o = near(p, moved.o), m = near(p, moved.m), h = o[1] < m[1] ? ["o", ...o] : ["m", ...m]; if (h[2] * B.px < 34) { grab = h; $("pitch").setPointerCapture(e.pointerId); } }
});
$("pitch").addEventListener("pointermove", e => { if (!grab || !moved) return; const p = pt(e), t = moved[grab[0]][grab[1]]; t[0] = Math.min(120, Math.max(0, p[0])); t[1] = Math.min(80, Math.max(0, p[1])); if (!busy) busy = requestAnimationFrame(() => { busy = 0; if (phase !== "move") return; P = Core.price(M, moved); draw(); }); });
for (const t of ["pointerup", "pointercancel"]) $("pitch").addEventListener(t, () => grab = null);
$("pitch").addEventListener("click", e => { if (phase !== "guess" || halt()) return; const [i, d] = near(pt(e), k.m.map((m, j) => tried(j) ? [1e6, 1e6] : m)); if (d * B.px < 60) { const p = [...k.m[i]]; cur = i; if (!B.z && inside(p, 24) > 1) closer(p); else draw(); say(); } });
addEventListener("keydown", e => {
  if (/SELECT|SUMMARY/.test(e.target.tagName) || e.metaKey || e.ctrlKey || e.altKey) return;
  if (roll && /^(Enter|Escape| |Arrow\w+)$/.test(e.key) && !e.target.closest?.("button,a")) { e.preventDefault(); halt(); return; }
  if (phase === "guess" && /^Arrow(Left|Right|Up|Down)$/.test(e.key)) {
    if (e.target !== $("pitch") && e.target.id !== "play") return; e.preventDefault(); halt();
    const o = k.m.map((m, i) => [Math.atan2(xy(m)[1] - xy(k.ball)[1], xy(m)[0] - xy(k.ball)[0]), i]).sort((a, b) => a[0] - b[0]).map(a => a[1]).filter(i => !tried(i)), j = o.indexOf(cur); cur = o[(j < 0 ? 0 : j + (/Right|Down/.test(e.key) ? 1 : -1) + o.length) % o.length]; draw(); say();
    $("pitch").setAttribute("aria-label", `Teammate ${o.indexOf(cur) + 1} of ${o.length}, ${Math.round(Math.hypot(k.m[cur][0] - k.ball[0], k.m[cur][1] - k.ball[1]))} yards away, ${k.m[cur][0] > k.ball[0] ? "ahead" : "behind"}`);
  } else if (e.key === "Enter" && !e.target.closest?.("button,a")) { if (e.repeat || phase !== "guess" && performance.now() - fresh < 400) return; if (phase === "guess") commit(); else if (phase === "shown" || phase === "move") next(); else if (phase === "end") $("again")?.click(); }
});
// on a phone the choices fold away; next to the pitch there is room to leave them open
const broad = matchMedia("(min-width:1080px)"), fold = () => { $("opts").open = broad.matches; }; broad.addEventListener("change", fold); fold();
$("two").onclick = () => { fold(); pair(!S.two); toTop(); };
let flip = -1e9; $("clock").onclick = () => { if (performance.now() - flip < 500) return; flip = performance.now(); fold(); look = null; S.clock = !S.clock; if (S.set === DAY) S.set = $("set").value = "All matches"; deal(); load(); toTop(); $("pitch").focus({ preventScroll: true }); };
$("set").onchange = e => { fold(); look = null; S.set = e.target.value; if (S.set === DAY) S.clock = false; deal(); load(); };
let wid = innerWidth, was = flat.matches; addEventListener("resize", () => { if (!k || innerWidth === wid && flat.matches === was) return; wid = innerWidth; was = flat.matches; frame(); draw(); if (phase !== "end") say(); who(); bold(); sides(); rule(); held(); });

// the rule on the moment in play, without the teammate already tried; if it rules out everyone left, it rules out nobody
const clue = () => { const T = Core.thumb(k), left = k.m.map((_, i) => i).filter(i => !tried(i)); if (left.every(i => T.out[i])) T.out = T.out.map(() => false); return T; };
const secs = v => `${v <= -.05 ? "\u2212" : v < .05 ? "" : "+"}${Math.abs(v).toFixed(1)} s`;
// ---- a rule a viewer can use, shown on six moments kept out of the game: right on three, wrong on three
const EX = ["76f51f46", "979da878", "bc45abe9", "31d555ea", "0229b249", "4e685d61"]; let ex = 0;
const RULES = [["Most space, at any distance", 23], ["Nearest teammate", 32], ["Most space within 25 yards", 41], ["Safest pass by the machine\u2019s odds", 43], ["The rule", 50, 1], ["The machine", 63]]; // results/thumb_checks.txt, results/choice.txt
function rule() { const was = tall; tall = true; try { sample(); } finally { tall = was; } } // always attacking up, so it lies flat
function sample() {
  const m = byId[EX[ex]], T = Core.thumb(m), best = order(T.z)[0], s = $("ex"), W = s.clientWidth || 560, pts = [...m.m, ...m.o, m.ball, m.cf].map(xy), x0 = Math.min(...pts.map(p => p[0])) - 5, x1 = Math.max(...pts.map(p => p[0])) + 5, y0 = Math.min(...pts.map(p => p[1])) - 6, y1 = Math.max(...pts.map(p => p[1])) + 8;
  const u = (x1 - x0) / W, R = Math.max(1.1, 10 * u); s.setAttribute("viewBox", `${x0} ${y0} ${x1 - x0} ${y1 - y0}`); s.style.height = (y1 - y0) / u + "px";
  let o = `<path d="${rect([0, 0], [120, 80])}${L([60, 0], [60, 80])}${rect([102, 18], [120, 62])}${rect([0, 18], [18, 62])}" fill="none" stroke="#fff" stroke-opacity=".5" stroke-width="${1.6 * u}"/><path d="${L(m.cf, m.ball)}" stroke="#fff" stroke-width="${3 * u}" /><circle cx="${xy(m.cf)[0]}" cy="${xy(m.cf)[1]}" r="${4 * u}" fill="#fff"/>`;
  m.m.forEach((p, i) => { if (!T.out[i] && i !== best) o += `<path d="${L(m.ball, p)}" stroke="#fff" stroke-opacity=".55" stroke-width="${1.5 * u}"/>`; }); o += arrow(m.ball, m.m[best], "var(--you)", 5 * u);
  o += m.o.map(p => shirt(xy(p), p[2] ? "#ff7a2e" : "var(--them)", "#fff", R)).join("") + m.m.map((p, i) => shirt(xy(p), p[2] ? "#bfe6ff" : "#fff", "#0c2e1b", R, `data-x="${i}" opacity="${T.out[i] ? .3 : 1}"`)).join("") + shirt(xy(m.ball), "#fff", "#0c2e1b", R * 1.25);
  const c = (i, col, r) => { const p = xy(m.m[i]); return `<circle cx="${p[0]}" cy="${p[1]}" r="${R * r}" fill="none" stroke="${col}" stroke-width="${3 * u}"/>`; }; o += c(best, "var(--you)", 1.75) + c(m.t, "#fff", 1.4);
  o += m.m.map((p, i) => { if (T.out[i]) return ""; const q = xy(p), f = 16 * u, up = q[1] - R * 2 - f > y0 && !(i === best && xy(m.ball)[1] < q[1] && q[1] + R * 2 + f < y1); return `<text x="${Math.min(Math.max(q[0], x0 + 22 * u), x1 - 22 * u)}" y="${up ? q[1] - R * 1.95 : q[1] + R * 1.95 + f * .8}" text-anchor="middle" font-size="${f}" font-weight="800" fill="${i === best ? "var(--you)" : "#fff"}" stroke="#0c2e1b" stroke-width="${4 * u}" paint-order="stroke">${secs(T.late[i])}</text>`; }).join("");
  s.innerHTML = o; s.setAttribute("aria-label", `${m.who} on the ball, with how late the first defender would be for each pass`);
  $("ext").textContent = `${m.who} for ${tn(m.us ? m.away : m.home)}, ${cup(m)}. ${best === m.t ? `The rule picks ${m.to}, and that\u2019s who got it.` : `The rule picks the yellow ring, but it went to ${m.to}.`}`;
}
$("exn").onclick = () => { ex = (ex + 1) % EX.length; rule(); };

// ---- who hides the pass
let R = [];
function who() {
  const s = $("who"), W = s.clientWidth || 700, small = W < 620, row = small ? 15 : 17, lo = -.2, hi = .19, lw = small ? 128 : 190, Z = v => lw + (v - lo - -.06) / (hi + .06 - lo + .06) * (W - lw - 6), X = Z, sel = $("find").value, cols = [];
  const show = new Set([...R.slice(-(small ? 6 : 9)), ...R.slice(0, small ? 3 : 4)].map(r => r.p)); show.add(sel);
  let out = "", bins = {}, maxy = 0; R.forEach(r => { const b = Math.round(X(r.x) / 11); r.b = b; r.y = bins[b] = (bins[b] || 0) + 1; maxy = Math.max(maxy, r.y); });
  const base = maxy * 12 + 14; R.forEach(r => { const on = r.p === sel; out += `<circle cx="${r.b * 11}" cy="${base - r.y * 11}" r="${on ? 7 : 5}" fill="${on ? "#e0218a" : show.has(r.p) ? "#1d6b3c" : "#a9cbb6"}"><title>${esc(r.p)}</title></circle>`; });
  out += `<path d="M${lw} ${base}H${W}" stroke="#10231a"/><text x="${lw}" y="${base + 18}" font-size="13" fill="#10231a">Easier to read</text><text x="${W}" y="${base + 18}" font-size="13" text-anchor="end" fill="#10231a">Harder to read</text>`;
  let H = base + 50; const T = [...R].filter(r => show.has(r.p)).reverse(); T.forEach(r => { const y = H + row, on = r.p === sel; out += `<text x="0" y="${y}" font-size="${small ? 13 : 15}" font-weight="${on ? 700 : 500}" fill="${on ? "#b3126a" : "#10231a"}">${esc(r.p)}</text>`; const a = Z(r.x - 1.96 * r.se), b = Z(r.x + 1.96 * r.se); out += `<path d="M${Z(0)} ${y - 13}v${row + 5}" stroke="#10231a" stroke-opacity=".25"/>${r === T[0] ? `<text x="${Z(0)}" y="${y - 18}" font-size="13" text-anchor="middle" fill="#10231a">average</text>` : ""}<path d="M${Math.max(lw, a)} ${y - 5}H${Math.min(W, b)}" stroke="${on ? "#e0218a" : "#1d6b3c"}" stroke-width="2.5" stroke-opacity=".5"/><circle cx="${Z(r.x)}" cy="${y - 5}" r="5" fill="${on ? "#e0218a" : "#1d6b3c"}"/>`; H += row + 8; });
  s.setAttribute("viewBox", `0 0 ${W} ${H + 8}`); s.style.height = H + 8 + "px"; s.innerHTML = out;
  const r = R.find(r => r.p === sel); $("caveat").textContent = CAVEAT; $("wn").textContent = `${r.p} (${tn(r.t)}): the machine named ${pc(r.hit)} of ${r.n.toLocaleString("en-US")} passes and expected to name ${pc(r.top)}. Allowing for job, position and time on the ball, they rank ${r.lo === r.hi ? th(r.lo) : `somewhere between ${th(r.lo)} and ${th(r.hi)}`} hardest to read of ${R.length}.${why(r)}`;
}

// ---- how often the machine is right, by how long the passer had the ball
const HELD = [["First time", 67.6, 66.1, 69], ["0 to \u00bd", 64.9, 62.3, 67.3], ["\u00bd to 1", 68.3, 66.7, 70], ["1 to 2", 67.1, 66.2, 68.1], ["2 to 3", 62.1, 60.7, 63.4], ["3 to 5", 58.9, 57.1, 60.5], ["Over 5", 56.6, 53.7, 59.3]]; // results/held.json
function held() {
  const s = $("held"), W = Math.min(760, s.clientWidth || 700), small = W < 520, H = 290, X = i => (i + .5) * W / 7, Y = v => 40 + (71 - v) / 19 * (H - 104), f = small ? 13 : 15;
  let o = `<path d="${HELD.map((d, i) => `${i ? "L" : "M"}${X(i)} ${Y(d[1])}`).join("")}" fill="none" stroke="#1d6b3c" stroke-opacity=".45" stroke-width="2"/>`;
  HELD.forEach((d, i) => { const c = "#1d6b3c", w = small && !i ? d[0].split(" ") : [d[0]]; o += `<path d="M${X(i)} ${Y(d[2])}V${Y(d[3])}" stroke="${c}" stroke-width="4" stroke-opacity=".4"/><circle cx="${X(i)}" cy="${Y(d[1])}" r="7" fill="${c}"/><text x="${X(i)}" y="${Y(d[3]) - 10}" font-size="${f + 3}" font-weight="700" text-anchor="middle">${Math.round(d[1])}%</text>${small && w.length === 2 ? w.map((t, j) => `<text x="${X(i)}" y="${H - 42 + j * 16}" font-size="${f}" text-anchor="middle">${t}</text>`).join("") : `<text x="${X(i)}" y="${H - 34}" font-size="${f}" text-anchor="middle">${d[0]}</text>`}`; });
  o += `<text x="${(X(1) + X(6)) / 2}" y="${H - 8}" font-size="${f}" text-anchor="middle">Seconds since the ball arrived</text>`;
  s.setAttribute("viewBox", `0 0 ${W} ${H}`); s.style.height = H + "px"; s.innerHTML = o; s.setAttribute("aria-label", "How often the machine names the receiver, by seconds on the ball: " + HELD.map(d => `${d[0]} ${Math.round(d[1])}%`).join(", "));
}
// ---- the dartboard: eight directions, three lengths, what a player did against what the machine expected
const DIR = ["straight ahead", "ahead to the right", "to the right", "back to the right", "straight back", "back to the left", "to the left", "ahead to the left"], LEN = ["Short", "Medium", "Long"], STARS = ["Toni Kroos", "Lionel Messi", "Luka Modri\u0107", "Marco Verratti", "Neymar", "Sergio Busquets", "Sergio Ramos", "Virgil van Dijk"];
const mix = v => { const t = Math.min(1, Math.abs(v)), a = [228, 236, 231], b = v > 0 ? [209, 27, 128] : [34, 53, 110]; return `rgb(${a.map((x, i) => Math.round(x + (b[i] - x) * t))})`; };
// colour is the gap in points, faded where a few matches could have made it by luck
const tint = ([a, e, z]) => mix((a - e) / 40 * Math.min(1, Math.max(0, (Math.abs(z) - 1) / 2)));
function board(s, big) {
  let o = ""; const r = [0, 42, 74, 100], q = (R, d) => { const t = (d * 45 - 112.5) * Math.PI / 180; return `${(R * Math.cos(t)).toFixed(1)} ${(R * Math.sin(t)).toFixed(1)}`; };
  s.forEach((c, i) => { const d = i / 3 | 0, l = i % 3, a = r[l], b = r[l + 1]; o += `<path data-c="${i}" d="M${q(a, d)}L${q(b, d)}A${b} ${b} 0 0 1 ${q(b, d + 1)}L${q(a, d + 1)}${a ? `A${a} ${a} 0 0 0 ${q(a, d)}` : ""}Z" fill="${tint(c)}" stroke="#f7fbf8" stroke-width="${big ? 1.4 : 2.5}"/>`; });
  if (big) s.forEach((c, i) => { const v = (c[0] - c[1]) / 10; if (Math.abs(c[2]) < 3 || Math.abs(v) < 1) return; const t = ((i / 3 | 0) * 45 - 90) * Math.PI / 180, R = [27, 58, 87][i % 3], dark = Math.abs(v) > 1.9; o += `<text x="${(R * Math.cos(t)).toFixed(1)}" y="${(R * Math.sin(t) + 2.6).toFixed(1)}" text-anchor="middle" font-size="7.4" font-weight="600" fill="${dark ? "#fff" : "#10231a"}">${v > 0 ? "+" : "\u2212"}${Math.abs(v).toFixed(1)}</text>`; });
  return o;
}
const cell = (i, c) => `${LEN[i % 3]} passes ${DIR[i / 3 | 0]}: ${(c[0] / 10).toFixed(1)}% of all, ${(c[1] / 10).toFixed(1)}% expected`;
function dart() {
  const r = R.find(r => r.p === $("find").value), d = $("dart"), fwd = [0, 1].map(j => r.s.reduce((t, c, i) => t + ([0, 1, 7].includes(i / 3 | 0) ? c[j] : 0), 0) / 10);
  d.setAttribute("viewBox", "-104 -116 208 220"); d.setAttribute("aria-label", `${r.p}: passes by direction and length against what the machine expected`);
  d.innerHTML = `<path d="M0-114l5 8h-10z" fill="#10231a"/>` + board(r.s, 1); $("dn").textContent = `${r.p}, ${tn(r.t)}`;
  const base = `${Math.round(fwd[0])}% of these passes went forward. From the same pictures the machine expected ${Math.round(fwd[1])}%.`; $("dt").textContent = base;
  const big = r.s.map((c, i) => [c[0] - c[1], i, c]).filter(a => Math.abs(a[2][2]) >= 3 && Math.abs(a[0]) >= 10).sort((a, b) => Math.abs(b[0]) - Math.abs(a[0])).slice(0, 4);
  $("dl").innerHTML = big.length ? big.map(a => `<li>${esc(cell(a[1], a[2]))}</li>`).join("") : `<li>No direction or length stands clear of luck.</li>`;
  const over = e => { const i = e.target.dataset?.c; d.querySelectorAll("[data-on]").forEach(p => { p.removeAttribute("data-on"); p.setAttribute("stroke", "#f7fbf8"); }); if (i == null) { $("dt").textContent = base; return; } e.target.dataset.on = 1; e.target.setAttribute("stroke", "#10231a"); $("dt").textContent = cell(+i, r.s[i]) + (Math.abs(r.s[i][2]) < 2 ? ". Too close to call." : "."); };
  d.onpointermove = d.onclick = over; d.onpointerleave = e => e.pointerType === "mouse" && over({ target: d });
  const n = pool("By " + r.p).length; $("dp").innerHTML = STAR(r.p) ? `<button class="go" id="read">Try to read ${esc(r.p)} (${n} moments)</button>` : ""; if ($("read")) $("read").onclick = () => { S.set = "By " + r.p; $("set").value = S.set; look = null; deal(); load(); scrollTo({ top: 0, behavior: calm ? "auto" : "smooth" }); };
  document.querySelectorAll("#stars button").forEach(b => b.setAttribute("aria-pressed", b.dataset.p === r.p));
}
// ---- further forward than expected, and more of it arriving than the odds say
function bold() {
  const s = $("bold"), W = s.clientWidth || 700, small = W < 620, H = small ? 400 : 520, D = R.filter(r => r.f).map(r => ({ r, x: r.f[0], y: r.f[5] })), sel = $("find").value, px = 11, up = v => Math.ceil(v / 5) * 5;
  const x0 = -10, x1 = up(Math.max(...D.map(d => d.x)) + .5), y0 = -up(-Math.min(...D.map(d => d.y)) + .5), y1 = up(Math.max(...D.map(d => d.y)) + .5), X = v => 30 + (Math.max(v, x0) - x0) / (x1 - x0) * (W - 30 - px), Y = v => 30 + (y1 - v) / (y1 - y0) * (H - 68);
  let o = `<rect x="${X(0)}" y="${Y(y1)}" width="${X(x1) - X(0)}" height="${Y(0) - Y(y1)}" fill="#fbe3f0"/>`; const sg = v => v > 0 ? "+" + v : v < 0 ? "\u2212" + -v : "0";
  for (let v = x0; v <= x1; v += 5) o += `<path d="M${X(v)} ${Y(y1)}V${Y(y0)}" stroke="#10231a" stroke-opacity="${v ? .08 : .45}"/><text x="${X(v)}" y="${Y(y0) + 17}" font-size="13" text-anchor="middle" fill="#10231a">${sg(v)}</text>`;
  for (let v = y0; v <= y1; v += 5) o += `<path d="M${X(x0)} ${Y(v)}H${X(x1)}" stroke="#10231a" stroke-opacity="${v ? .08 : .45}"/><text x="24" y="${Y(v) + 4}" font-size="13" text-anchor="end" fill="#10231a">${sg(v)}</text>`;
  o += `<text x="${X(x1)}" y="${H - 3}" font-size="13" text-anchor="end" fill="#10231a">Points more forward than the average player</text><text x="0" y="15" font-size="13" fill="#10231a">Points more arriving than the average player</text>`;
  const far = d => (d.x / 5) ** 2 + (d.y / 5) ** 2 + (d.x > 0 && d.y > 0 ? 2 : 0), order = [...D].sort((a, b) => (b.r.p === sel) - (a.r.p === sel) || (STARS.includes(b.r.p)) - (STARS.includes(a.r.p)) || far(b) - far(a)), put = [], dots = D.map(d => [X(d.x), Y(d.y)]); let names = "";
  for (const d of order.slice(0, small ? 16 : 34)) {
    const w = d.r.p.length * 6.6 + 4, cx = X(d.x), cy = Y(d.y), must = d.r.p === sel, at = [[cx + 11, cy + 4], [cx - 11 - w, cy + 4], [cx - w / 2, cy - 12], [cx - w / 2, cy + 22], [W - w - 2, cy - 12], [W - w - 2, cy + 22]].slice(0, must ? 6 : 4);
    for (const [n, [x, y]] of [...at, ...(must ? at : [])].entries()) {
      const b = [x, y - 11, x + w, y + 3], out = b[0] < X(x0) || b[2] > W || b[1] < Y(y1) || b[3] > Y(y0) || !must && (b[0] < X(0) && b[2] > X(0) || b[1] < Y(0) && b[3] > Y(0)), hit = put.some(q => b[0] < q[2] && b[2] > q[0] && b[1] < q[3] && b[3] > q[1]) || dots.some(q => q[0] > b[0] - 4 && q[0] < b[2] + 4 && q[1] > b[1] - 4 && q[1] < b[3] + 4);
      if (!out && (!hit || n > 5)) { put.push(b); names += `<text x="${x}" y="${y}" font-size="13" font-weight="${must ? 700 : 500}" fill="${must ? "#b3126a" : "#10231a"}">${esc(d.r.p)}</text>`; break; }
    }
  }
  o += [...D].sort((a, b) => (a.r.p === sel) - (b.r.p === sel)).map(d => { const on = d.r.p === sel; return `<g data-p="${esc(d.r.p)}"><circle cx="${X(d.x)}" cy="${Y(d.y)}" r="${on ? 8 : 5}" fill="${on ? "#d11b80" : "#1d6b3c"}" fill-opacity="${on ? 1 : .62}"/><title>${esc(d.r.p)}</title></g>`; }).join("") + names;
  s.setAttribute("viewBox", `0 0 ${W} ${H}`); s.style.height = H + "px"; s.innerHTML = o;
  const r = R.find(r => r.p === sel), f = r.f; $("bt").textContent = f ? `${r.p}: ${Math.abs(f[0])} points ${f[0] < 0 ? "less" : "more"} forward than the average player here. ${Math.round(f[1])}% of ${f[3].toLocaleString("en-US")} forward passes arrived, and the odds said ${Math.round(f[2])}%. The average player here beats the odds by ${BEAT} points, which puts this one ${Math.abs(f[5])} ${f[5] < 0 ? "below" : "above"} average${Math.abs(f[5]) < 2 * f[4] ? ", which could be luck" : ""}.` : `${r.p} has too few forward passes for this one.`;
  s.onclick = e => { const b = s.getBoundingClientRect(), q = [e.clientX - b.left, e.clientY - b.top], n = D.map((d, i) => [Math.hypot(dots[i][0] - q[0], dots[i][1] - q[1]), d]).sort((a, b) => a[0] - b[0])[0]; if (n[0] < 26) choose(n[1].r.p); };
}
// ---- each dot a match: the side with more of the measure in the first half, and how its chances compared after the break
let TM, meas = 0; const MEAS = [["Harder to read", "surprised the machine more"], ["Bolder than expected", "went forward more than the machine expected"], ["Passes beat the odds", "had more passes arrive than the odds said"], ["Higher share completed", "completed a larger share of its passes"]], KEYS = ["surprise", "forward", "arrive", "plain"];
function sides() {
  if (!TM) return; const s = $("team"), W = s.clientWidth || 700, small = W < 620, H = small ? 360 : 440, D = TM.m.map(m => { const v = m[5 + meas], f = v < 0 ? -1 : 1; return { m, v: v * f, y: m[9] * f, more: v < 0 ? 1 : 0 }; }).filter(d => d.v && d.y), rate = TM.rate[KEYS[meas]];
  const pos = v => (v - 30) / 45 * 100;
  $("meas").innerHTML = MEAS.map((m, i) => ((v, a, b) => `<button data-i="${i}" aria-pressed="${i === meas}"><span>${m[0]}</span><i><u style="left:${pos(a)}%;width:${pos(b) - pos(a)}%"></u><s style="left:${pos(v)}%"></s></i><b>${v}%</b></button>`)(...TM.rate[KEYS[i]])).join("");
  const vs = D.map(d => d.v).sort((a, b) => a - b), x1 = vs[Math.floor(vs.length * .985)], y1 = 2, X = v => 14 + Math.sqrt(Math.min(v, x1) / x1) * (W - 28), Y = v => 26 + (y1 - Math.max(-y1, Math.min(y1, v))) / (2 * y1) * (H - 60);
  const up = D.filter(d => d.y > 0).length; let o = `<rect x="0" y="${Y(y1) - 8}" width="${W}" height="${Y(0) - Y(y1) + 8}" fill="#fbe3f0"/><path d="M0 ${Y(0)}H${W}" stroke="#10231a"/>`;
  o += D.map((d, i) => `<circle data-n="${i}" cx="${X(d.v).toFixed(1)}" cy="${Y(d.y).toFixed(1)}" r="${small ? 4 : 5}" fill="${d.y > 0 ? "#d11b80" : "#22356e"}" fill-opacity=".62"/>`).join("");
  o += `<text x="0" y="12" font-size="13" font-weight="600" fill="#b3126a">Better chances after the break: ${up} matches</text><text x="0" y="${H - 14}" font-size="13" font-weight="600" fill="#22356e">Worse: ${D.length - up}</text><text x="${W}" y="${H - 14}" font-size="13" text-anchor="end" fill="#10231a">Bigger gap between the sides${small ? "" : " (the largest sit at the edge)"}</text>`;
  s.setAttribute("viewBox", `0 0 ${W} ${H - 8}`); s.style.height = H - 8 + "px"; s.innerHTML = o; s.setAttribute("aria-label", `${D.length} matches. The side that ${MEAS[meas][1]} had the better chances after the break in ${up}.`);
  const text = `Of ${D.length} matches, the side that ${MEAS[meas][1]} made the better chances after the break in ${up}. With this many matches, the true share could plausibly be anywhere from ${rate[1]}% to ${rate[2]}%. ${["Half a match is a short look at a team, and most of the gap between two sides here is noise. A small effect either way could be hiding. A big advantage would probably have shown.", "Bold sides also have less of the ball, and with that allowed for no clear difference is left. The bold passing may be what costs them the ball.", "It goes along with plain completion so closely that we can't tell the two apart here.", "Better teams complete more passes, so this may only show who was better. In tournaments alone it is about 60%."][meas]}`;
  $("tt").textContent = text;
  s.onclick = e => {
    const r = s.getBoundingClientRect(), q = [e.clientX - r.left, e.clientY - r.top], n = D.map((d, i) => [Math.hypot(X(d.v) - q[0], Y(d.y) - q[1]), i]).sort((a, b) => a[0] - b[0])[0];
    s.querySelectorAll("[data-on]").forEach(c => { c.removeAttribute("data-on"); c.removeAttribute("stroke"); }); if (n[0] > 24) { $("tt").textContent = text; return; }
    const c = s.querySelector(`[data-n="${n[1]}"]`), d = D[n[1]], m = d.m, a = tn(m[d.more]), b = tn(m[1 - d.more]); c.dataset.on = 1; c.setAttribute("stroke", "#10231a"); c.setAttribute("stroke-width", 3); s.appendChild(c);
    $("tt").textContent = `${tn(m[0])} ${m[4][0]}\u2013${m[4][1]} ${tn(m[1])}, ${cup({ comp: m[2], year: m[3] })}. ${a} ${MEAS[meas][1]} while it was level before the break. After it, ${d.y > 0 ? a : b} made the better chances.`;
  };
  $("meas").onclick = e => { const b = e.target.closest("[data-i]"); if (b) { meas = +b.dataset.i; sides(); $("meas").children[meas].focus({ preventScroll: true }); } };
}
const choose = p => { $("find").value = p; who(); dart(); bold(); };
const STAR = p => all.some(m => m.by && m.who === p);
function stars() {
  $("stars").innerHTML = STARS.map(p => R.find(r => r.p === p)).filter(Boolean).map(r => `<button data-p="${esc(r.p)}"><svg viewBox="-101 -101 202 202" aria-hidden="true">${board(r.s)}</svg>${esc(r.p)}</button>`).join("");
  $("stars").onclick = e => { const b = e.target.closest("[data-p]"); if (b) choose(b.dataset.p); };
}

function gems() {
  $("gems").innerHTML = all.filter(m => m.gem).sort((a, b) => (b.fin === "goal") - (a.fin === "goal") || a.gem - b.gem).slice(0, innerWidth < 760 && !S.moreGems ? 6 : 12).map(m => {
    const a = m.ball, b = m.end, x0 = Math.min(Math.max((a[0] + b[0]) / 2 - 38, 0), 44), d = Math.atan2(b[1] - a[1], b[0] - a[0]) * 180 / Math.PI, dot = (q, c, r) => `<circle cx="${q[0]}" cy="${q[1]}" r="${r}" fill="${c}"/>`;
    return `<button data-g="${m.id}"><svg viewBox="${x0} 0 76 80" aria-hidden="true"><path d="M60 0V80M120 18H102V62H120M120 30H114V50H120M0 0H120V80H0ZM18 18V62H0" fill="none" stroke="#fff" stroke-opacity=".5" stroke-width=".6"/>${m.o.map(q => dot(q, "#101c38", 1.7)).join("")}${m.m.map(q => dot(q, "#fff", 1.7)).join("")}<path d="M${a}L${b}" stroke="var(--you)" stroke-width="1.5"/><path transform="translate(${b[0]} ${b[1]}) rotate(${d})" d="M1.5 0L-4-2.6V2.6Z" fill="var(--you)"/>${dot(a, "#fff", 2.4)}</svg><span><b>${esc(m.who)} to ${esc(m.to)}</b>${esc(tn(m.home))} v ${esc(tn(m.away))}, ${m.min + 1}'. <em>${pc1(m.gem)}${m.fin === "goal" ? ", goal" : ""}</em></span></button>`;
  }).join("");
  $("gm").hidden = innerWidth >= 760 || !!S.moreGems; $("gm").onclick = () => { S.moreGems = 1; gems(); };
  $("gems").onclick = e => { const g = e.target.closest("[data-g]"); if (!g) return; if (!look) S.wasEnded = S.ended; look = g.dataset.g; load(); scrollTo({ top: 0, behavior: calm ? "auto" : "smooth" }); if (!calm) setTimeout(() => look && phase === "shown" && play(), 700); };
}
// pricing every moment takes a slow phone two seconds, so the game shows first and this follows a few at a time
function warm(game) {
  let i = 0; const facts = () => {
    $("facts").innerHTML = FACTS.map(f => f.map(x => x.replace("BOT", Math.round(100 * game.filter(m => botOf(m)[0] === m.t).length / game.length)).replace("ALL", Math.round(100 * ALLPASS)).replace("TWO", Math.round(100 * game.filter(m => pts(botOf(m), m.t)).length / game.length)))).map(f => `<div><span class="big">${f[0]}</span>${f[1]}</div>`).join("");
    for (const o of $("set").options) if (LEVEL[o.value]) o.textContent = `${o.value} (${pool(o.value).length})`;
  }, go = () => { const t = performance.now(); while (i < game.length && performance.now() - t < 12) { const m = game[i++]; sure(m); botOf(m); } i < game.length ? setTimeout(go, 8) : facts(); };
  setTimeout(go, 60);
}
async function start(old) {
  try {
    const get = f => fetch(f).then(r => { if (!r.ok) throw new Error(f); return r.json(); });
    [all, M, R, TM, BE] = await Promise.all([get("moments.json"), get("models.json"), get("readers.json"), get("teams.json"), get("before.json").catch(() => ({}))]); // the game works without the run-ups
  } catch { $("ask").textContent = "The moments didn't load. Reload the page to try again."; return; }
  byId = Object.fromEntries(all.map(m => [m.id, m]));
  const game = main(), count = {}; game.forEach(m => { count[cup(m)] = (count[cup(m)] || 0) + 1; }); const teams = {}; game.forEach(m => { const t = tn(m.us ? m.away : m.home); teams[t] = (teams[t] || 0) + 1; });
  const opt = o => o.map(([a, n]) => `<option value="${esc(a)}">${esc(a)} (${n})</option>`).join("");
  $("set").innerHTML = `<option value="All matches">All matches (${game.length} moments)</option>` + `<option value="${esc(DAY)}">Today\u2019s eight</option>` + `<optgroup label="How sure the machine is">${Object.keys(LEVEL).map(n => `<option value="${n}">${n}</option>`).join("")}</optgroup><optgroup label="Tournament">${opt(Object.entries(count).filter(a => a[1] >= N))}</optgroup><optgroup label="Team on the ball">${opt(Object.entries(teams).filter(a => a[1] >= N).sort())}</optgroup><optgroup label="Read one player">${[...new Set(all.filter(m => m.by).map(m => m.who))].map(p => `<option value="By ${esc(p)}">${esc(p)} (${pool("By " + p).length})</option>`).join("")}</optgroup>`;
  if (!old?.ids) old = kept(); if (old?.ids?.every(i => byId[i]) && old.ids.length) S = old; else deal(); $("set").value = S.set; S.ended ? (S.at = S.ids.length - 1, summary()) : load();
  const lead = R.some(r => r.p === STARS[0]) ? STARS[0] : R[0].p; // the made-up sample has none of the real names
  $("find").innerHTML = [...R].sort((a, b) => a.p.localeCompare(b.p)).map(r => `<option>${esc(r.p)}</option>`).join(""); $("find").value = lead; $("find").onchange = () => choose($("find").value); stars(); choose(lead); gems(); sides(); $("bars").innerHTML = RULES.map(([n, v, me]) => `<li${me ? ' class="me"' : ""}><span>${n}</span><i><u style="width:${v / .7}%"></u></i><b>${v}%</b></li>`).join(""); rule(); held();
  warm(game);
  $("foot").innerHTML = `Match data: StatsBomb open data. The machine learned from 328 other matches and never saw the ones you play here. Its odds come from passes players chose to try. Every pass in the game arrived: ones that were cut out don't say who they were meant for. Receivers off camera are left out.`;
}
const why = r => r.why ? ` It shows most in ${r.why[0]} passes: the machine named ${pc(r.why[2])} of those and expected ${pc(r.why[3])}.` : "";
const th = n => n + (n % 100 > 10 && n % 100 < 14 ? "th" : ["th", "st", "nd", "rd"][n % 10] || "th");
const ALLPASS = .595; // results/choice.txt, every completed pass
const FACTS = [["63%", "of completed passes in open play go where the machine says, on matches it never saw, when the receiver was on camera. Count every completed pass and it's about ALL%. Always choosing the safest teammate gets 43%."], ["BOT%", "is what it gets first time on the moments here, which were picked to have a real choice. With its second guess, TWO%."], ["65%", "is as far as any machine we tried got, putting two kinds together. Telling ours how each player had moved in the second or two before the pass added half a point. So most of what it misses probably isn't in where people stand or which way they run."], ["0.65", "is how closely players' readability in half their games matches the other half, where 1 is perfect and 0 is chance."]];
const BEAT = 2.8; // results/payoff.txt, the average player's gap
const CAVEAT = "Across all players, long passes surprise it most, but length isn't what puts these names on top: with it taken out, Kroos stays 3rd and Messi 6th. With most teammates in view Kroos is 6th but Messi about 29th, so the camera may explain part of Messi's place. Leah Williamson is somewhere in the top five.";
const h = window.claude?.hot; h?.snapshot?.(() => S); h?.ready ? h.ready(start) : start(h?.data);
}
