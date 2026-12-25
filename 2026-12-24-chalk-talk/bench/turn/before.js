// What if a touch made shortly BEFORE the voice stopped also held the turn? The price: finished sentences that then wait for nothing.
// node bench/turn/before.js. Simulated speakers (bench/gen.js), 80 sentences x 30, silence 0.8 s, hold 2 s. "What if" numbers.
import { load } from '../score.js'; import { simulate } from '../gen.js';
const D = load('./heldout.jsonl'), POINT = /^(he|him|she|her|this|that|here|there|these|those)$/;
for (const before of [0.15, 0.3, 0.5, 1, 1.5]) for (const spare of [false, true]) { let n = 0, held = 0, wait = 0;
  D.forEach((d, i) => { for (let s = 0; s < 30; s++) { const m = simulate(d, 1000 * i + s, {}), last = m.times.at(-1) + 0.09 + 0.045 * d.words.at(-1).length; n++;
    const said = d.words.filter((w) => POINT.test(w)).length; let end = 0.8; if (!spare || m.touches.length > said) for (const t of m.touches.map((t) => t.t - last)) if (t > -before && t < end) end = Math.max(end, t + 2); held += end > 0.81; wait += end; } });
  console.log(`touch up to ${before} s before the voice stops${spare ? ', only if more touches than pointing words' : ''}: ${(100 * held / n).toFixed(0)}% of finished sentences held, mean wait ${(wait / n).toFixed(2)} s`); }
