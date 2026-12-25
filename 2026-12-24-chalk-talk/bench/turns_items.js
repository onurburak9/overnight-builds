// turns.json: the 80 held-out turns as a model would read them (words + touches in order), with the wanted play. For live_llm.py.
import fs from 'node:fs'; import { load } from './score.js'; import { simulate } from './gen.js'; import { turnText, SYSTEM } from '../lib/prompt.js';
fs.writeFileSync(new URL('./turns.json', import.meta.url), JSON.stringify({ system: SYSTEM, turns: load('./heldout.jsonl').map((d, i) => ({ id: d.id, user: `Ball starts with ${d.ball}.\n${turnText(d.words, null, simulate(d, 1000 * i + 7, {}).touches)}`, want: d.answer })) }, null, 1));
