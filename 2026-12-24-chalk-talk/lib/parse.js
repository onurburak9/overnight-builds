// Words + resolved references -> play steps. Rules only: this is the instant preview, a model can redo it better.
import { PASS } from './resolve.js';
import { START } from './court.js';
const V = {
  screen: /^(screen|screens|screening|pick|picks|stagger|picking|flare|pindown)$/, handoff: /^(handoff|handoffs|dho)$/,
  dribble: /^(dribbles?|dribbling|drives?|driving|attacks?|penetrates?|brings?|bring)$/,
  shoot: /^(shoots?|shooting|shot|shots|layup|dunks?|jumper|floater|scores?|splash|bang|pullup)$/,
  mark: /^(mark|marks|highlight|circle|show|light|watch|look)$/,
  move: /^(cuts?|cutting|runs?|running|goes|go|going|moves?|moving|rolls?|rolling|pops?|popping|dives?|diving|slides?|drifts?|spaces?|space|lifts?|flash|flashes|curls?|clears?|clear|comes?|come|get|gets|sagging|sags|stunts?|tags?|recovers?|rotates?|fades?|relocates?|slips?|slip|sprints?|heads?|stands?|stand|stays?|jump|jumps|drops|steps?|meet|meets|stick|put|swap|switch|backdoor|loops?|chases?|sits?|sprint|walks?|steals?|seals?|posts|fills?|settles?|darts?|streaks?|through|up|down|over|out)$/,
};
const base = (w) => w.replace(/'(s|ll|d|re|ve)$/, '');
const WEAK = /^(up|down|over|out|through|look|show|gets?|bring|brings|space|light|put|come|comes)$/;
function verbAt(words, i, isRef) {
  if (isRef.has(i)) return null; const w = words[i], n = words[i + 1], b = base(w);
  if (/^(hands?|hand)$/.test(w)) return 'handoff';
  if (/^pulls?$/.test(w) && n === 'up') return 'shoot';
  if (/^(layup|shot)$/.test(w) && words[i - 1] === 'no') return null;
  if (/^sets?$/.test(w)) return 'screen';
  if (w === 'drops' && n !== 'back') return 'pass';
  if (w === 'drop' || w === 'ball' || w === 'entry') return null;
  if (w === 'swing' || (PASS.test(w) && !/^(hands?|handoff|fires?|drops?)$/.test(w))) return 'pass';
  if (/^fires?$/.test(w)) return 'shoot';
  for (const k in V) if (V[k].test(b)) return k;
  return null;
}
/** refs: [{w, kind, value}] in word order. Returns [{act, who, to, for, with_prev, w}] */
export function parse(words, refs, ball = 'O1') {
  refs = correct(words, refs.filter((r) => r.value != null));
  const isRef = new Map(refs.map((r) => [r.w, r])), marks = [];
  for (let i = 0; i < words.length; i++) { const r = isRef.get(i), v = verbAt(words, i, isRef); if (r) marks.push({ i, r }); else if (v) marks.push({ i, v, weak: WEAK.test(words[i]) }); }
  // drop weak verbs next to a real one
  const M = marks.filter((m, k) => !m.weak || !(marks[k - 1]?.v && !marks[k - 1].weak && m.i - marks[k - 1].i <= 3) && !(marks[k + 1]?.v && marks[k + 1].i - m.i <= 2));
  const steps = []; let actor = null, holder = ball, open = null, pendingPlayers = [];
  const start = {}; const objPrep = (i) => /^(to|for|with|at|from|on|off|by|it|onto)$/.test(words[i - 1] ?? '') || /^(him|her)$/.test(words[i]) && !['then', 'and', 'so', 'have', 'get', 'want', 'like'].includes(words[i - 1]) && i > 0 && !isRef.has(i - 1);
  const push = (s) => { steps.push(s); open = s; return s; };
  for (let k = 0; k < M.length; k++) {
    const m = M[k], next = M[k + 1];
    if (m.v) {
      if (/^(up|down|over|out|through)$/.test(words[m.i]) && open && !pendingPlayers.length && !open.to && ['screen', 'move', 'dribble', 'shoot'].includes(open.act)) continue;
      if (open && open.act === m.v && open.vi != null && m.i - open.vi <= 4 && !M.slice(0, k).some((q) => q.r && q.i > open.vi)) { open.vi = m.i; continue; }
      if (open && m.v === 'screen' && open.act === 'screen' && !open.full) { open.vi = m.i; continue; }
      let who = pendingPlayers.at(-1) ?? null;
      if (m.v === 'pass' || m.v === 'shoot' || m.v === 'handoff' || m.v === 'dribble') who = who ?? holder;
      else who = who ?? actor ?? (m.v === 'mark' ? null : null);
      if (m.v === 'move' && !who) who = pendingObj(k) ? null : holder;
      if (pendingPlayers.length > 1 && m.v === 'move') for (const p of pendingPlayers.slice(0, -1)) push({ act: 'move', who: p, w: m.i, group: k });
      const s = push({ act: m.v, who, w: m.i, vi: m.i, group: pendingPlayers.length > 1 ? k : null }); if (who && m.v !== 'mark') actor = who; pendingPlayers = [];
      if (m.v === 'pass' && who) holder = who;
      continue;
    }
    const r = m.r;
    if (r.kind === 'player') {
      const actsNext = next && (next.v && !(open?.act === 'pass' && !open.to) || next.r?.kind === 'spot' && !(open && ['pass', 'handoff'].includes(open.act) && !open.to));
      const isObj = open && objPrep(m.i);
      if (open?.act === 'mark' && !open.who && !open.to) { open.who = r.value; continue; }
      if (open?.act === 'screen' && !open.who) { open.who = r.value; actor = r.value; continue; }
      if (open?.act === 'move' && !open.who) { open.who = r.value; actor = r.value; continue; }
      if (open?.act === 'screen' && words[m.i - 1] === 'by') { open.who = r.value; continue; }
      if (open?.act === 'screen' && !open.for && (isObj && words[m.i - 1] !== 'then' || words[m.i - 1] === 'for' || !next)) { open.for = r.value; if (actsNext && next.v && next.v !== 'screen') pendingPlayers = []; continue; }
      if (['pass', 'handoff'].includes(open?.act) && !open.to) { if (words[m.i - 1] === 'from') { open.who = r.value; continue; } open.to = r.value; holder = r.value; if (actsNext && next.r?.kind === 'spot') pendingPlayers = [r.value]; continue; }
      if (open && !actsNext && words[m.i - 1] === 'to') { push({ act: 'pass', who: holder, to: r.value, w: m.i }); holder = r.value; continue; }
      if (!pendingPlayers.includes(r.value)) pendingPlayers.push(r.value); continue;
    }
    // a spot
    const listed = /^(then|and)$/.test(words[m.i - 1] ?? '');
    if (pendingPlayers.length) { const g = pendingPlayers; pendingPlayers = []; g.forEach((p, q) => push({ act: 'move', who: p, to: r.value, w: m.i, group: g.length > 1 ? k : null })); actor = g.at(-1); continue; }
    if (open && !open.to && open.act !== 'pass' && open.act !== 'handoff') { open.to = r.value; if (open.group != null) for (const s of steps) if (s.group === open.group && !s.to) s.to = r.value; continue; }
    if (open?.act === 'mark') { push({ act: 'mark', to: r.value, w: m.i }); continue; }
    if (open?.act === 'pass' && open.to) { steps.push({ act: 'move', who: open.to, to: r.value, w: m.i, with_prev: true }); continue; }
    push({ act: open?.act === 'dribble' ? 'dribble' : 'move', who: actor ?? holder, to: r.value, w: m.i });
  }
  // leftovers: only players and nothing else
  if (pendingPlayers.length && !steps.length) { if (pendingPlayers.length >= 2) { let h = pendingPlayers[0]; for (const p of pendingPlayers.slice(1)) { steps.push({ act: 'pass', who: h, to: p }); h = p; } } else steps.push({ act: 'mark', who: pendingPlayers[0] }); }
  if (/^(this|that|here)$/.test(words[0]) && /^(is|was)$/.test(words[1] ?? '') && refs.length === 1) { const r = refs[0]; return [r.kind === 'player' ? { act: 'mark', who: r.value } : { act: 'mark', to: r.value }]; }
  if (!steps.length) for (const r of refs) steps.push(r.kind === 'player' ? { act: 'mark', who: r.value } : { act: 'mark', to: r.value });
  return tidy(steps, words, ball);
  function pendingObj(k) { return M[k + 1]?.r?.kind === 'player'; }
}
/** "him, no, him": keep the later of two same-kind references with a correction word between them. */
export function correct(words, refs) {
  const out = []; for (const r of refs) { const p = out.at(-1); const mid = p ? words.slice(p.w + 1, r.w) : [];
    if (p && p.kind === r.kind && r.w - p.w <= 7 && mid.some((w, i) => /^(no|sorry|wait|actually|scratch|oops|rather)$/.test(w) || (w === 'i' && mid[i + 1] === 'mean')) && !mid.some((w) => /^(then|and)$/.test(w))) out.pop();
    out.push(r); } return out;
}
function tidy(steps, words, ball) {
  let holder = ball; const out = [];
  for (const s of steps) {
    const c = { act: s.act }; let { who, to } = s;
    if (s.act === 'move' && /swap|switch/.test(words.join(' ')) && !to) { const o = steps.find((x) => x !== s && x.group === s.group); if (o) to = START[o.who]; }
    if (s.act === 'pass' || s.act === 'handoff') { if (!to || to === who) continue; if (who !== holder && who?.[0] === 'O' && who !== to) who = to === holder ? who : holder; }
    if (s.act === 'move' || s.act === 'dribble') { if (!to || !who) continue; c.act = who === holder ? 'dribble' : 'move'; }
    if (s.act === 'screen' && !who) continue;
    if (s.act === 'shoot') who = holder;
    if (s.act === 'mark' && !who && !to) continue;
    if (who) c.who = who; if (to) c.to = to; if (s.for && s.for !== who) c.for = s.for; if (s.with_prev || (s.group != null && out.length && s.group === out.at(-1)._g) || (out.length && s.w && /^(while|as)$/.test(lastJoin(words, s.w)))) c.with_prev = true;
    if (s.act === 'pass' || s.act === 'handoff') holder = to;
    Object.defineProperty(c, '_g', { value: s.group, enumerable: false }); out.push(c);
  }
  return out;
}
function lastJoin(words, i) { for (let k = i - 1; k >= Math.max(0, i - 4); k--) if (/^(while|as|then|and)$/.test(words[k])) return words[k]; return ''; }
