// End to end: words (as said, or as heard by Whisper) + touches in order -> the whole play. Writes bench/llm/play_{said,heard}.txt
import fs from 'node:fs'; import { load } from './score.js'; import { simulate } from './gen.js'; import { turnText } from '../lib/prompt.js';
const D = load('./heldout.jsonl'), H = new Map(JSON.parse(fs.readFileSync(new URL('./llm/heard_heldout.json', import.meta.url))).map((x) => [x.id, x.heard]));
for (const k of ['said', 'heard']) fs.writeFileSync(new URL(`./llm/play_${k}.txt`, import.meta.url), D.map((d, i) => `${d.id} ball=${d.ball}\n  ${turnText(k === 'said' ? d.words : H.get(d.id).split(' '), null, simulate(d, 1000 * i + 7, {}).touches).replace('\n', '\n  ')}`).join('\n'));
