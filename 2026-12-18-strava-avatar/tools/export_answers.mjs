// Writes answerAsk's answers for today (every trait x level/best/take/compare, plus nudge and week) as
// <dir>/<n>.txt, for the TTS -> ASR round trip (tools/batch.py). node tools/export_answers.mjs <dir>
import fs from 'node:fs'; import * as S from '../stats.js';
const acts = S.parseCSV(fs.readFileSync(new URL('../activities.csv', import.meta.url), 'utf8'));
const END = acts.map(a => a.date).sort().pop(), anc = S.anchors(acts, END), ws = S.weekEnds(acts, END);
const N = { upper: 'Chest & shoulders', back: 'Back', legs: 'Legs', core: 'Core', engine: 'Engine', endurance: 'Endurance', explorer: 'Explorer', consistency: 'Consistency' };
const qs = S.TRAITS.flatMap(k => [{ intent: 'level', trait: k }, { intent: 'best', trait: k }, { intent: 'take', trait: k, target: null }, { intent: 'compare', trait: k, weeks: 12 }]).concat([{ intent: 'nudge' }, { intent: 'week' }]);
qs.forEach((q, i) => fs.writeFileSync(`${process.argv[2]}/${String(i).padStart(2, '0')}-${q.intent}-${q.trait || ''}.txt`, S.answerAsk(acts, END, anc, N, q, ws)));
console.log(qs.length, 'answers');
