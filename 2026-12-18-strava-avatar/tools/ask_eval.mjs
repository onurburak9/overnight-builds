// Scores stats.parseAsk on labelled question sets: node tools/ask_eval.mjs test/ask_*.json [--stats=path]
// "safe miss" = it said "I can't answer that" to a real question; "wrong answer" = it answered something
// other than what was asked (worse in a voice agent: the person hears a confident wrong number).
import fs from 'node:fs'; import path from 'node:path'; import url from 'node:url';
const args = process.argv.slice(2), so = args.find(a => a.startsWith('--stats='));
const S = await import(url.pathToFileURL(so ? so.slice(8) : path.join(path.dirname(url.fileURLToPath(import.meta.url)), '..', 'stats.js')));
for (const f of args.filter(a => !a.startsWith('--'))) {
  const rows = JSON.parse(fs.readFileSync(f, 'utf8')); let ok = 0, safe = 0, wrong = 0; const miss = [];
  for (const [q, i, t] of rows) {
    const p = S.parseAsk(q);
    if (p.intent === i && p.trait === t) { ok++; continue; }
    if (['unknown', 'two'].includes(p.intent)) safe++; else wrong++;
    miss.push(`  ${['unknown', 'two'].includes(p.intent) ? 'safe ' : 'WRONG'} ${JSON.stringify(q)} -> ${p.intent} ${p.trait} (want ${i} ${t})`);
  }
  console.log(`${path.basename(f)}: ${ok}/${rows.length} right, ${safe} safe misses, ${wrong} wrong answers`);
  if (process.env.V) console.log(miss.join('\n'));
}
