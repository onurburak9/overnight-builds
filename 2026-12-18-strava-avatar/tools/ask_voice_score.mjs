// Scores stats.parseAsk on the typed question and on what Whisper heard after Piper spoke it.
// node tools/ask_voice_score.mjs <rows.json from ask_voice.py>
import fs from 'node:fs'; import * as S from '../stats.js';
const rows = JSON.parse(fs.readFileSync(process.argv[2], 'utf8')); const by = {};
const res = (q, i, t) => { const p = S.parseAsk(q); return p.intent === i && p.trait === t ? 'ok' : ['unknown', 'two'].includes(p.intent) ? 'safe' : 'wrong'; };
for (const [q, heard, i, t, set] of rows) {
  const b = by[set] ||= { n: 0, typed: { ok: 0, safe: 0, wrong: 0 }, heard: { ok: 0, safe: 0, wrong: 0 }, flips: [] };
  b.n++; const a = res(q, i, t), h = res(heard, i, t); b.typed[a]++; b.heard[h]++;
  if (a !== h) b.flips.push(`  ${a}->${h}: "${q}" heard "${heard}"`);
}
for (const [set, b] of Object.entries(by)) {
  console.log(`${set}: typed ${b.typed.ok}/${b.n} (${b.typed.wrong} wrong) | spoken+ASR ${b.heard.ok}/${b.n} (${b.heard.wrong} wrong)`);
  if (process.env.V) console.log(b.flips.join('\n'));
}
