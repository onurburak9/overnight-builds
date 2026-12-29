// node model/made_up.js [folder]: a playable copy of the page on invented moments, for when the match data can't be passed on.
// Players, teams, scores and positions are made up; the machine is the real one. The sections about real players are left out.
const fs = require("fs"), path = require("path"), page = path.join(__dirname, "../page"), out = path.resolve(process.argv[2] || path.join(__dirname, "../sample"));
const Core = require(page + "/core.js"), M = JSON.parse(fs.readFileSync(page + "/models.json"));
let n = 20261228; const rnd = () => { n = n + 0x6D2B79F5 | 0; let t = Math.imul(n ^ n >>> 15, 1 | n); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; };
const bell = s => (rnd() + rnd() + rnd() + rnd() - 2) * 1.7 * s, r1 = v => Math.round(v * 10) / 10, lim = (v, a, b) => Math.min(b, Math.max(a, v)), any = a => a[Math.floor(rnd() * a.length)], dist = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]);
const A = ["Ash", "Birch", "Cedar", "Elm", "Hazel", "Juniper", "Linden", "Maple", "Oak", "Rowan"], B = ["North", "South", "East", "West", "Upper", "Lower", "Old", "New", "Far", "Near", "High"], TEAMS = ["Red Harbour", "Blue Valley", "Green Hill", "Grey Point", "White Bridge", "Black Sands"];
const name = (team, num) => `${A[(team * 3 + num) % 10]} ${B[(num + team) % 11]}`;
// a 4-3-3 seen from its own goal; the side with the ball attacks to the right
const SHAPE = [[4, 40, 1], [24, 12], [20, 30], [20, 50], [24, 68], [38, 40], [44, 24], [44, 56], [62, 14], [66, 40], [62, 66]];
// ids of the six moments the page's rule is shown on
const EX = ["76f51f46", "979da878", "bc45abe9", "31d555ea", "0229b249", "4e685d61"];
function moment(id) {
  const push = 8 + rnd() * 34, side = bell(5), us = +(rnd() < .5), home = Math.floor(rnd() * 6), away = (home + 1 + Math.floor(rnd() * 5)) % 6, mine = us ? away : home;
  const place = (p, x, y) => [r1(lim(x, 1, 119)), r1(lim(y, 1, 79)), p[2] || 0];
  let white = SHAPE.map((p, i) => [...place(p, p[2] ? 5 + push * .6 : p[0] + push + bell(4), p[1] + side + bell(4)), i]), navy = SHAPE.map(p => place(p, p[2] ? 116 : 120 - p[0] * .82 + push * .35 - 6 + bell(3), 40 + (p[1] - 40) * .78 + side + bell(3.5)));
  const h = 1 + Math.floor(rnd() * 10), ball = white[h].slice(0, 2);
  // the nearest defender steps towards the ball; nobody stands on anybody
  navy.sort((a, b) => dist(a, ball) - dist(b, ball)); { const d = navy[0], q = dist(d, ball), w = 2 + rnd() * 5; if (q > w && !d[2]) for (const j of [0, 1]) d[j] = r1(ball[j] + (d[j] - ball[j]) * w / q); }
  const see = p => Math.abs(p[0] - ball[0]) < 36 && Math.abs(p[1] - ball[1]) < 44, m = white.filter((p, i) => i !== h && see(p)), o = navy.filter(see), all = [...m, ...o, ball];
  if (m.length < 5 || o.length < 6 || all.some((p, i) => all.some((q, j) => j < i && dist(p, q) < 2))) return null;
  const x0 = Math.min(...all.map(p => p[0])) - 3, x1 = Math.max(...all.map(p => p[0])) + 3, lean = 4 + rnd() * 6, from = rnd() < .85 ? any(white.filter((p, i) => i !== h)) : null, ran = rnd() < .7 || EX.includes(id), a = (rnd() - .5) * 2.4, l = 2 + rnd() * 9;
  const cf = ran ? [r1(lim(ball[0] - Math.cos(a) * l, 1, 119)), r1(lim(ball[1] - Math.sin(a) * l, 1, 79))] : null, on = ran ? r1(l / 4.5 + rnd()) : r1(rnd() * .4), k = { ball, m, o, cf, came: from ? from.slice(0, 2) : null, held: ran ? on : 0 };
  const P = Core.price(M, k).pick; let u = rnd(), t = P.findIndex(p => (u -= p) < 0); if (t < 0) t = P.indexOf(Math.max(...P)); // who gets it is drawn from the machine's own odds
  if (dist(m[t], ball) < 4) return null;
  const end = [r1(lim(m[t][0] + bell(1), 0, 120)), r1(lim(m[t][1] + bell(1), 0, 80))], num = i => i + 1, to = name(mine, num(m[t][3])), then = []; let at = end, who = to, i = 0, s = dist(ball, end) / 16;
  for (const legs = 1 + Math.floor(rnd() * 3); i < legs; i++) {
    const c = [r1(lim(at[0] + 2 + rnd() * 7, 0, 112)), r1(lim(at[1] + bell(3), 3, 77))]; then.push(["carry", who, ...at, ...c, r1(s)]); s += 1.2; at = c; if (i === legs - 1) break;
    const e = [r1(lim(at[0] + bell(12) + 6, 0, 112)), r1(lim(at[1] + bell(14), 3, 77))]; then.push(["pass", who, ...at, ...e, r1(s)]); s += 1; at = e; who = name(mine, 1 + num(Math.floor(rnd() * 10)));
  }
  let fin = any(["lost", "lost", "on"]); if (at[0] > 88) { fin = rnd() < .3 ? "goal" : "shot"; then.push(["shot", who, ...at, 120, r1(38 + rnd() * 4), r1(s)]); }
  return { id, comp: "Made-up Cup", year: "2026", stage: any(["Group Stage", "Quarter-finals", "Final"]), home: TEAMS[home], away: TEAMS[away], sc: [Math.floor(rnd() * 3), Math.floor(rnd() * 3)], us, min: 5 + Math.floor(rnd() * 84), sec: Math.floor(rnd() * 60), who: name(mine, num(h)), num: num(h), to, tonum: num(m[t][3]), t, ball, end, dur: r1(dist(ball, end) / 16), high: false, m: m.map(p => p.slice(0, 3)), o, va: [x0, 80, x0 - lean, 0, x1 + lean, 0, x1, 80, x0, 80].map(r1), cf, came: k.came, held: k.held, on, got: 1, then, fin, hit: P[t] === Math.max(...P), chance: P[t], real: Math.max(...P) < .75 };
}
const all = [], hex = () => Math.floor(rnd() * 2 ** 32).toString(16).padStart(8, "0"), take = (id, want) => { for (;;) { const k = moment(id); if (k && k.to !== k.who && want(k)) { delete k.real; all.push(k); return k; } } };
for (const id of EX) take(id, k => k.o.length > 7);
while (all.length < 72) take(hex(), k => k.real);
for (let i = 0; i < 12; i++) { const k = take(hex(), k => k.chance <= .05 && /shot|goal/.test(k.fin)); k.gem = +k.chance.toFixed(4); }
// where everyone stood a second or so earlier, for half of them
const before = {}; for (const k of all) { delete k.chance; if (rnd() < .55 && k.cf) { const dt = r1(1 + rnd()), shift = p => [r1(lim(p[0] - bell(1.4) * dt - 1, 0, 120)), r1(lim(p[1] - bell(1.4) * dt, 0, 80))]; before[k.id] = { dt, who: k.cf, m: k.m.map(shift), o: k.o.map(shift), ball: k.cf }; } }
// stand-ins so the page can start; the sections that would show them are hidden
const readers = Array.from({ length: 12 }, (_, i) => ({ p: `Made-up player ${i + 1}`, t: "Made-up", n: 300, g: 9, x: (i - 6) / 100, se: .02, lo: 1, hi: 12, hit: .6, top: .6, why: null, s: Array(24).fill([42, 42, 0]), f: [i - 6, 80, 80, 100, 3, 6 - i] })), teams = { rate: Object.fromEntries(["surprise", "forward", "arrive", "plain"].map(v => [v, [50, 40, 60]])), m: [["Red Harbour", "Blue Valley", "Made-up Cup", "2026", [1, 0], .1, 1, 1, 1, .5], ["Green Hill", "Grey Point", "Made-up Cup", "2026", [0, 1], -.1, -1, -1, -1, .5]] };
fs.mkdirSync(out, { recursive: true }); for (const f of ["core.js", "app.js", "models.json"]) fs.copyFileSync(path.join(page, f), path.join(out, f));
for (const [f, v] of Object.entries({ moments: all, before, readers, teams })) fs.writeFileSync(path.join(out, f + ".json"), JSON.stringify(v));
let html = fs.readFileSync(page + "/index.html", "utf8"); const cut = (a, b) => { if (html.split(a).length !== 2) throw new Error("page changed, look at: " + a); html = html.replace(a, b); };
cut("</style>", "#boards,nav a[href='#boards'],nav a[href='#boards']~a{display:none}.made{background:#ffd91a;color:#151a00;padding:8px 16px;margin:0;text-align:center;font-weight:600}</style>");
cut("<header>", `<p class="made">Made-up players and moments. The machine is the real one, trained on real matches.</p><header>`);
fs.writeFileSync(path.join(out, "index.html"), html);
const main = all.filter(k => !k.gem); console.log("moments", all.length, "run-ups", Object.keys(before).length, "machine first guess", (main.filter(k => k.hit).length / main.length).toFixed(2), "to", path.relative(process.cwd(), out));
