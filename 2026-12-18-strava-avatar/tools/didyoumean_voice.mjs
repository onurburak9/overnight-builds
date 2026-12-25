// Would a "Did you mean <trait word>?" confirm turn recover voice misses? For every heard question the router
// can't place, look for a word within edit distance 1 (2 for words of 6+ letters) of a trait or muscle word,
// substitute it, and route again. Counts: recovered (now right), wrong suggestion (routes, but to the wrong
// thing), and off-topic prompts (the question really was "unknown", yet a suggestion would be offered).
// node tools/didyoumean_voice.mjs test/ask_voice_*.json
import fs from 'node:fs'; import * as S from '../stats.js';
const WORDS = ['legs', 'glutes', 'hamstrings', 'calves', 'quads', 'delts', 'pecs', 'chest', 'shoulders', 'lats', 'traps', 'back', 'abs', 'core', 'obliques',
  'cardio', 'engine', 'endurance', 'stamina', 'explorer', 'consistency', 'consistent'];
const STOP = new Set(['score', 'scores', 'more', 'care', 'cord', 'back', 'last', 'late', 'lots', 'cast', 'calls', 'cares', 'tabs', 'bags']);   // common words one letter from a trait word
const ed = (a, b) => { const d = Array.from({ length: a.length + 1 }, (_, i) => [i]); for (let j = 1; j <= b.length; j++) d[0][j] = j;
  for (let i = 1; i <= a.length; i++) for (let j = 1; j <= b.length; j++) d[i][j] = Math.min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1)); return d[a.length][b.length]; };
function suggest(text) {
  const toks = text.toLowerCase().replace(/[^a-z0-9' ]+/g, ' ').split(/\s+/).filter(Boolean);
  for (let i = 0; i < toks.length; i++) {
    const t = toks[i]; if (t.length < 3 || WORDS.includes(t)) continue;
    const best = WORDS.map(w => [w, ed(t, w)]).filter(([w, e]) => e <= (w.length >= 8 ? 2 : 1) && e < t.length - 1 && !STOP.has(t)).sort((a, b) => a[1] - b[1])[0];
    if (best) { const out = toks.slice(); out[i] = best[0]; return { word: best[0], from: t, text: out.join(' ') }; }
  }
  return null;
}
let tot = { miss: 0, rec: 0, still: 0, wrongSug: 0, offN: 0, offPrompt: 0 }; const ex = [];
for (const f of process.argv.slice(2)) for (const [q, heard, i, t] of JSON.parse(fs.readFileSync(f, 'utf8'))) {
  const p = S.parseAsk(heard); if (p.intent !== 'unknown') continue;
  const sg = suggest(heard);
  if (i === 'unknown') { tot.offN++; if (sg) { tot.offPrompt++; ex.push(`  off-topic prompt: "${heard}" -> ${sg.word}?`); } continue; }
  tot.miss++; if (!sg) continue;
  const p2 = S.parseAsk(sg.text);
  if (p2.intent === i && p2.trait === t) tot.rec++; else if (['unknown', 'two'].includes(p2.intent)) { tot.still++; ex.push(`  right word, still unplaced: "${heard}" -> ${sg.word}?`); } else { tot.wrongSug++; ex.push(`  wrong: "${heard}" -> ${sg.word}? (${p2.intent} ${p2.trait}, want ${i} ${t})`); }
}
console.log(`heard questions the router couldn't place: ${tot.miss} real + ${tot.offN} truly off-topic`);
console.log(`a "did you mean" turn: recovers ${tot.rec}, still unplaced after it ${tot.still}, routes to the wrong answer ${tot.wrongSug}, prompts on ${tot.offPrompt} of ${tot.offN} off-topic`);
if (process.env.V) console.log(ex.join('\n'));
