// Must every turn pay the longer silence? Rules that look at the words and touches so far and decide whether a finger may still be coming.
// node bench/turn/unsure.js > results/unsure.txt. The verbs in OPEN were added after looking at what dev.jsonl missed. The totals of the other
// sets had been printed once by then, but not their misses. Then right, no, you and
// they came out: in real phone calls (calls.py) people end turns on them.
// "cut points" = the words before each touched "he / here / there": where someone could fall silent to point. "finished" = the whole sentence.
import { readFileSync } from 'node:fs';
const read = (f) => readFileSync(new URL(`../${f}`, import.meta.url), 'utf8').trim().split('\n').map(JSON.parse);
const POINT = /^(he|him|she|her|this|that|here|there|these|those)$/;
const OPEN = /^(a|an|the|to|from|for|with|at|on|in|into|onto|by|of|off|over|around|behind|between|under|near|towards?|and|or|then|but|so|because|while|when|if|as|like|his|my|your|their|our|is|are|was|be|goes|go|cuts|passes|pass|puts?|moves?|swap|um|uh|i|we|it's|he's|she's|i'd|i'll|gonna|wanna|want|not|just|even|all|kind|sort|number|about|give|gives|get|gets|take|takes|make|show|mark|highlight|have|has|had|i'd|i'm|want|need|let|let's|find|bring|brings|hit|hits|send|sends)$/;
export const RULES = {
  'every turn': () => true,
  'only turns with a touch or a pointing word': (w, t) => t > 0 || w.some((x) => POINT.test(x)),
  'only when the last word leaves the sentence open': (w) => OPEN.test(w.at(-1)),
  'open last word, or the turn points but its last word does not': (w, t) => !POINT.test(w.at(-1)) && (t > 0 || w.some((x) => POINT.test(x)) || OPEN.test(w.at(-1))),
};
const sets = { dev: read('dev.jsonl'), heldout: read('heldout.jsonl'), room: read('room/room.jsonl') };
// the follow-ups list their touches in order without saying which word each is for: used for "finished" only
const follow = read('follow/follow.jsonl').map((d) => ({ words: d.words.toLowerCase().replace(/[^a-z0-9' ]/g, ' ').split(/\s+/).filter(Boolean), refs: [], n: d.touches.length }));
// turns that have nothing to do with the screen, typical of any call. Written by me.
const plain = `yes|no|yeah that sounds good|okay|thanks|what time do you close|can you repeat that|run it again|start over|hold on a second|my name is sam|i'd like to book for tomorrow|is it raining in denver|who has the ball|make it faster|no that's wrong|undo|it's four one five|how much does it cost|i'll call you back|looks great|not really|could you slow down|let's do the next one|clear the board|good morning|that's all i needed|what do you think|show me the last play|never mind`.split('|').map((s) => ({ words: s.split(' '), refs: [], n: 0 }));
const row = (D) => { const F = [], P = []; for (const d of D) { const taps = d.refs.filter((r) => r.tap); F.push([d.words, d.n ?? taps.length]); for (const r of taps) if (r.w && POINT.test(d.words[r.w])) P.push([d.words.slice(0, r.w), taps.filter((x) => x.w < r.w).length]); } return { F, P }; };
if (process.argv[1].endsWith('unsure.js')) for (const [name, D] of Object.entries({ ...sets, follow, plain })) {
  const { F, P } = row(D); console.log(`\n${name}: ${F.length} finished sentences, ${P.length} cut points`);
  for (const [r, f] of Object.entries(RULES)) { const pct = (X) => X.length ? `${Math.round((100 * X.filter(([w, t]) => f(w, t)).length) / X.length)}%` : 'n/a'; console.log(`  wait longer ${r}: finished turns that pay ${pct(F)}, cut points covered ${pct(P)}`); if (process.env.V && name === process.env.V) console.log('   missed:', P.filter(([w, t]) => !f(w, t)).map(([w]) => w.slice(-4).join(' ')).join(' | ')); }
}
