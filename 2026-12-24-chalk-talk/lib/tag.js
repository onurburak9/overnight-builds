// Which words need resolving, and what the word alone tells us. Rules only.
import { SIDES, MIDDLE, mirror } from './court.js';

const NUM = { one: 1, two: 2, three: 3, four: 4, five: 5, '1': 1, '2': 2, '3': 3, '4': 4, '5': 5 };
const PRO = new Set(['he', 'him', 'she', 'her', "he's", "she's", "he'll", "she'll", "he'd", "she'd", 'they', 'them', 'his']);
const PLACE = new Set(['here', 'there']);
const DEM = new Set(['this', 'that']);
const PERSON = new Set(['guy', 'dude', 'kid', 'man', 'player', 'fella', 'defender', 'shooter', 'big', 'guard', 'forward', 'center', 'screener', 'one', 'girl', 'lady', 'boy', 'cutter', 'teammate', 'person']);
const AREA = new Set(['spot', 'area', 'space', 'side', 'corner', 'wing', 'elbow', 'block', 'hole', 'gap', 'place', 'zone', 'point', 'way', 'part']);
const NOT_PLAYER_AFTER = new Set(['dribble', 'dribbles', 'pass', 'second', 'seconds', 'more', 'time', 'times', 'pointer', 'step', 'steps', 'man', 'on', 'of', 'hand', 'handed', 'point', 'points', 'three', 'two']);
const NUM_BEFORE = new Set(['for', 'takes', 'take', 'another', 'plus', 'and']);
const ROLE = { 'point guard': 'O1', 'shooting guard': 'O2', 'small forward': 'O3', 'power forward': 'O4' };
const bare = (w) => w.replace(/'(s|ll|d|re|ve)$/, '');

function placeAt(words, i) {
  const w = words[i], p1 = words[i - 1], p2 = words[i - 2], back = words.slice(Math.max(0, i - 3), i);
  if (w === 'corner' && p1 === 'short') return side('short corner', back);
  if (w === 'key' && back.includes('top')) return { any: [MIDDLE.key] };
  if (w === 'key') return { any: [MIDDLE.paint] };
  if (w === 'top' && (words[i + 1] === 'of')) return null;
  if (w === 'line' && !(p1 === 'throw' || p1 === 'foul')) return null;
  if (w === 'middle' && words[i + 1] === 'of') return null;
  if (w === 'post') return p1 === 'low' ? side('block', back) : p1 === 'high' ? { any: [MIDDLE.post] } : null;
  if (SIDES[w]) return side(w, back);
  if (MIDDLE[w]) return { any: [MIDDLE[w]] };
  return null;
  function side(name, ctx) {
    const l = SIDES[name];
    if (ctx.includes('left')) return { any: [l] };
    if (ctx.includes('right')) return { any: [mirror(l)] };
    return { any: [l, mirror(l)], far: ctx.includes('other') || ctx.includes('far') || ctx.includes('opposite') || ctx.includes('weak') };
  }
}

/**
 * tag(words) -> [{w, word, kinds, named, form}]
 * kinds: which kinds of thing the word can mean. named: {player} or {any:[xy..]} when the words say it.
 * form: 'pro' | 'place' | 'dem' | 'named'
 */
export function tag(words) {
  const out = [];
  for (let i = 0; i < words.length; i++) {
    const w = words[i], n1 = words[i + 1], n2 = words[i + 2], p1 = words[i - 1];
    const add = (o) => out.push({ w: i, word: w, ...o });
    if (PLACE.has(w)) {
      if (w === 'there' && (n1 === 'is' || n1 === 'are') ) continue;
      add({ kinds: ['spot'], form: 'place', again: n1 === 'again' || n1 === 'too' });
      continue;
    }
    if (PRO.has(w)) {
      if (w === 'her' || w === 'his') { if (n1 && AREA.has(n1)) continue; }
      if (w === 'they' || w === 'them') continue;
      add({ kinds: ['player'], form: 'pro', obj: w === 'him' || w === 'her' });
      continue;
    }
    if (DEM.has(w)) {
      let k = null;
      for (const x of [n1, n2, words[i + 3]]) {
        if (!x || PRO.has(x) || PLACE.has(x) || DEM.has(x)) break;
        const b = bare(x);
        if (PERSON.has(b) && !(b === 'one' && prevSpotDem(out))) { k = 'player'; break; }
        if (AREA.has(b)) { k = 'spot'; break; }
        if (!/^(big|little|tall|other|whole|open|same|one)$/.test(b)) break;
      }
      if (!k && n1 === 'one' && prevSpotDem(out)) k = 'spot';
      if (!k && w === 'that' && (n1 === 'way' || p1 === 'like' || p1 === 'so' || p1 === 'after' || p1 === 'and' && n1 && /^(is|was)/.test(n1))) continue;
      add({ kinds: k ? [k] : ['spot', 'player'], form: 'dem', head: k ? true : false });
      if (k === 'player' || (k === 'spot' && n1 !== undefined)) { // skip the noun so "this corner" isn't tagged twice
        for (let j = i + 1; j <= i + 3 && j < words.length; j++) if (PERSON.has(bare(words[j])) || AREA.has(bare(words[j]))) { i = j; break; }
      }
      continue;
    }
    const b = bare(w);
    if (words[i + 1] && ROLE[`${w} ${bare(n1)}`]) { i++; out.push({ w: i, word: words[i], kinds: ['player'], form: 'named', named: { player: ROLE[`${w} ${bare(n1)}`] } }); continue; }
    if (NUM[b] && !(p1 && (DEM.has(p1)))) {
      const x = p1 === 'x' || p1 === 'defender';
      const count = !x && w === b && ((n1 && NOT_PLAYER_AFTER.has(n1) && !(n1 === 'on')) || (NUM_BEFORE.has(p1) && /dribble|step|second/.test(n1 || '')) || (p1 === 'a' || p1 === 'the') && NUM[b] === 3 );
      if (!count) { add({ kinds: ['player'], form: 'named', named: { player: (x ? 'X' : 'O') + NUM[b] } }); continue; }
    }
    const pl = placeAt(words, i);
    if (pl) { add({ kinds: pl.any && /^(wing|corner|post|point|elbow|slot)$/.test(w) ? ['spot', 'player'] : ['spot'], form: 'named', named: pl }); continue; }
    if (PERSON.has(b) && b !== 'one' && b !== 'man' && !(b === 'big' && n1 && PERSON.has(bare(n1)))) {
      if (p1 && /^(a|the|our|big|my|his)$/.test(p1)) add({ kinds: ['player'], form: 'dem', weak: true });
    }
  }
  return out;
}
const prevSpotDem = (out) => { const l = [...out].reverse().find((s) => s.form === 'dem'); return !!l && l.kinds.length === 1 && l.kinds[0] === 'spot'; };
