// Turn picks into players and places: the touch if there is one, else the name, else what the word refers back to.
import { START, dist } from './court.js';
export const PASS = /^(pass|passes|passing|hits?|hitting|finds?|finding|feeds?|dish|dishes|kicks?|kick|swings?|swing|throws?|throw|gives?|give|dumps?|lobs?|skips?|skip|dimes?|delivers?|drops?|hands?|hand|tosses|toss|sends?|dumps|lob|zips?|fires?|bounces?|entry|handoff|ball)$/;
const base = (w) => (w ?? '').replace(/'(s|ll|d|re|ve)$/, '');

export function resolve(slots, picks, ball = 'O1', words = []) {
  const out = []; const last = { player: null, spot: null }; let subj = null, holder = ball;
  slots.forEach((s, i) => {
    const pk = picks[i]; let kind = pk?.kind ?? s.kinds[0], value = pk?.touch != null ? pk.value : null, how = value != null ? 'touch' : null;
    const prevW = out.length ? out.at(-1).w : -1, between = words.slice(prevW + 1, s.w), next = words.slice(s.w + 1, s.w + 4);
    const passBefore = between.some((w) => PASS.test(w)), passAfter = next.slice(0, 2).some((w) => PASS.test(w));
    if (value == null && s.named?.player) { kind = 'player'; value = s.named.player; how = 'name'; }
    if (value == null && s.named?.any) { kind = 'spot'; how = 'name'; const from = lastXY(); value = [...s.named.any].sort((a, b) => (dist(a, from) - dist(b, from)) * (s.named.far ? -1 : 1))[0]; }
    if (value == null) {
      how = 'back'; kind = s.kinds[0];
      if (kind === 'player') {
        const seen = out.filter((r) => r.kind === 'player' && r.value).map((r) => r.value).reverse();
        if (s.obj) value = seen.find((v) => v !== subj) ?? seen[0] ?? ball;             // "him" is rarely the one acting
        else if (passAfter) value = holder;                                              // only the ball holder can pass
        else if (subj && words[s.w - 1] === 'then') value = subj;                        // "...and then he" keeps the actor
        else value = seen[0] ?? ball;
      } else value = last.spot;
    }
    out.push({ slot: i, w: s.w, kind, value, how, p: pk?.p ?? 1, ask: !!pk?.ask });
    if (kind === 'player' && value) { if (passBefore && value !== holder && String(value)[0] === 'O' && !passAfter) { holder = value; } if (!s.obj) subj = value; }
    if (value != null) last[kind] = value;
  });
  return out;
  function lastXY() { const p = [...out].reverse().find((r) => r.value); return !p ? START[ball] : p.kind === 'player' ? START[p.value] : p.value; }
}
