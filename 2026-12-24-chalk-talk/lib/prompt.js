// What to hand a language model: the words, with each touch written in where it fell. The LiveKit adapter writes the same text.
import { hits } from './court.js';
const pt = (p) => `(${p[0].toFixed(0)},${p[1].toFixed(0)})`;
export function touchText(t, i, pos) {
  const near = (p) => { const h = hits(p, pos, 3)[0]; return h ? ` near ${h.id}` : ''; };
  return t.type === 'drag' ? `#${i + 1} drag ${pt(t.from)}${near(t.from)} to ${pt(t.to)}` : `#${i + 1} ${t.type === 'circle' ? 'circle' : 'touch'} ${pt(t.xy)}${near(t.xy)}`;
}
/** Words with touches placed between them by time: "he [#1 touch (33,17) near O5] sets a screen here". Without times: words, then touches in order. */
export function turnText(words, times, touches, pos) {
  const T = [...touches].sort((a, b) => a.t - b.t);
  if (!times) return `${words.join(' ')}\ntouches in order: ${T.map((t, i) => touchText(t, i, pos)).join('; ') || 'none'}`;
  const out = []; let k = 0; words.forEach((w, i) => { while (k < T.length && T[k].t < times[i]) out.push(`[${touchText(T[k], k++, pos)}]`); out.push(w); }); while (k < T.length) out.push(`[${touchText(T[k], k++, pos)}]`); return out.join(' ');
}
export const SYSTEM = `You turn what a basketball fan or coach says while touching a play board into play steps.
Court in feet: x 0-50 left to right, y 0 at the baseline up to 47, hoop at (25,5). Offense O1-O5 ("one".."five"), defense X1-X5 ("x two").
Named places: rim (25,6), corners (3,3) (47,3), wings (7,24) (43,24), elbows (17,19) (33,19), blocks (18,7) (32,7), top of the key (25,30).
The touches are listed after the words, in the order they were made. People often touch up to a second BEFORE the word, sometimes after it. A touch may be a stray. "he" often has no touch and refers back.
On a self-correction keep only the corrected version. The ball holder's movement is "dribble"; everyone else's is "move".
If a "he", "him", "here" or "there" can't be settled, don't guess: put a short question in "ask".
Answer with JSON only: {"steps":[{"act":"move|dribble|pass|handoff|screen|shoot|mark","who":"O5","to":[24,29] or "O2" for a pass,"for":"O1" (screens only),"with_prev":true (same time as the step before)}],"ask":null}`;

/** A follow-up turn: the play so far, where everyone stands now, then the new words and touches. The answer is the whole play again. */
export function followText(steps, words, touches, pos, holder) {
  const O = Object.keys(pos).filter((k) => k[0] === 'O').map((k) => `${k} ${pt(pos[k])}`).join(', ');
  return `The play so far: ${JSON.stringify(steps.map(({ act, who, to, for: f, with_prev }) => ({ act, who, to: Array.isArray(to) ? to.map(Math.round) : to, for: f, with_prev })))}\nAfter it the players stand at ${O}, and ${holder} has the ball. "near" below uses these places.\nThe new words may add steps or change earlier ones. Keep every step they don't change, exactly as it is. Answer with the whole play.\n${turnText(words, null, touches, pos)}`;
}
