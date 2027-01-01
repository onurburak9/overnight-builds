// The same rules as lib/policy.py, so the page replays every turn when a setting changes. tests/parity.js checks they agree.
const FLOOR = 0.256, ONSET = 0.064, THR = 0.249899, PADS = [0.49, 0.25, 0.05], HEARD = 0.27, THINK = 0.07, SMART = 0.269;
// a segment: [start, end, has words, smart-turn p, LiveKit p from the turn's start, then from this segment, one back, two back]
// LiveKit p can be a list of three: how it answers when 0.49, 0.25 or 0.05 s of sound before the turn is left (a dropped reply empties its buffer)
function lkP(s, j, start, pad) {
  let q = start === 0 ? s[4] : s[5 + j - start]; if (q === undefined || q === null) q = s[4];
  if (!Array.isArray(q)) return q; let k = 0; PADS.forEach((p, i) => { if (Math.abs(p - pad) < Math.abs(PADS[k] - pad)) k = i; }); return q[k];
}
// set: {use: 'silence' | 'livekit' | 'smart', lo, hi, thr, lag: when the words are there, slow: Set of kinds, hold: when it sounds finished, hold2: when it doesn't, stop: hold only from the first digit until the whole number is heard}
function delay(turn, j, start, pad, set) {
  const s = turn.s[j], lag = set.lag || 0; let d, sure = true;
  if (set.use === 'silence') d = set.lo;
  else {
    sure = set.use === 'smart' ? s[3] >= 0.5 : lkP(s, j, start, pad)  >= (set.thr || THR); const ready = set.use === 'smart' ? SMART : HEARD + THINK * Math.min(2, s[1] - turn.s[start][0] + pad + HEARD);
    d = Math.max(ready, sure ? set.lo : Math.max(set.lo, set.hi));
  }
  d = Math.max(FLOOR, lag, d);
  if (!set.slow || !set.slow.has(turn.k)) return d;
  const x = set.stop && turn.h ? turn.h[j] : 'h';
  return x !== 'h' ? d : Math.max(d, sure ? set.hold : Math.max(set.hold, set.hold2 || 0));
}
function play(turn, set, L) {
  const S = turn.s; let last = S.length - 1; while (!S[last][2]) last--;
  let start = 0, pad = PADS[0], cut = -1, wasted = 0; const said = [];
  for (let j = 0; j < S.length; j++) {
    const decide = S[j][1] + delay(turn, j, start, pad, set), sound = decide + L, next = S[j + 1];
    if (next && next[0] + ONSET <= decide) continue;
    if (j >= last) { said.push({ decide, sound, what: 'answer' }); return { cut, wasted, delay: decide - S[last][1], said }; }
    let r = j + 1; while (!S[r][2]) r++;
    if (S[r][0] > sound) { if (cut < 0) cut = j; said.push({ decide, sound, what: 'cut' }); } else { wasted++; said.push({ decide, sound, what: 'dropped' }); }
    start = j + 1; pad = Math.min(PADS[0], Math.max(0, next[0] - decide));
  }
}
function score(turns, set, L) {
  let cut = 0, wasted = 0, sum = 0, slow = 0; const d = [], by = {};
  for (const t of turns) {
    const r = play(t, set, L), b = by[t.k] || (by[t.k] = { n: 0, cut: 0, d: [] });
    b.n++; b.d.push(r.delay); sum += r.delay; d.push(r.delay); if (r.delay > 1.5) slow++; if (r.wasted) wasted++; if (r.cut >= 0) { cut++; b.cut++; }
  }
  d.sort((a, b) => a - b); const n = turns.length;
  return { n, cut: 100 * cut / n, wasted: 100 * wasted / n, mean: sum / n, p50: d[n >> 1], p90: d[Math.floor(n * .9)], slow: 100 * slow / n, by };
}
if (typeof module !== 'undefined') module.exports = { play, score, FLOOR };
