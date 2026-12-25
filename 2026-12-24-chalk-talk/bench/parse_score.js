import { load, same } from './score.js'; import { tag } from '../lib/tag.js'; import { fuse } from '../lib/fuse.js'; import { resolve } from '../lib/resolve.js'; import { parse } from '../lib/parse.js'; import { simulate } from './gen.js';
import { okPlay, hit } from './eq.js';
const f = process.argv[2] ?? 'dev', show = process.argv[3]; const data = load(`./${f}.jsonl`); let a = 0, b = 0, n = 0, sa = 0, sb = 0, sn = 0;
data.forEach((d, di) => { const g = parse(d.words, d.refs.filter((r) => !r.dropped).map((r) => ({ w: r.w, kind: r.kind, value: r.means })), d.ball); const ok = okPlay(g, d.answer); a += ok; sa += hit(g, d.answer); sn += d.answer.length;
  if (show && !ok) console.log(d.id, d.words.join(' '), '\n  got ', JSON.stringify(g), '\n  want', JSON.stringify(d.answer));
  const T = tag(d.words); for (let k = 0; k < 10; k++) { const s = simulate(d, 1000 * di + 7 + k), sl = T.map((x) => ({ ...x, t: s.heard[x.w] })), r = resolve(sl, fuse(sl, s.touches).picks, d.ball, d.words); const p = parse(d.words, r, d.ball); b += okPlay(p, d.answer); sb += hit(p, d.answer); n++; } });
console.log(f, 'right references given:', `${a}/${data.length} plays, ${sa}/${sn} steps`, '| words and touches only:', (100 * b / n).toFixed(1) + '% plays,', (100 * sb / (10 * sn)).toFixed(1) + '% steps');
