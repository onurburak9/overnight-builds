// Writes every timeline week's spoken recap as JSON (stdout), for a voice check-in agent to read or for
// tools/batch.py. Usage: node tools/export_recaps.mjs [cooldownWeeks=1] > recaps.json
import { readFileSync } from 'node:fs';
import * as S from '../stats.js';
const N = { upper: 'Chest & shoulders', back: 'Back', legs: 'Legs', core: 'Core', engine: 'Engine', endurance: 'Endurance', explorer: 'Explorer', consistency: 'Consistency' };
const acts = S.parseCSV(readFileSync(new URL('../activities.csv', import.meta.url), 'utf8'));
const end = acts.map(a => a.date).sort().at(-1), cd = +(process.argv[2] ?? 1);
const weeks = S.weekEnds(acts, end), anc = S.anchors(acts, end), hist = S.nudgeHistory(acts, weeks, anc, cd);
const out = weeks.map((w, i) => {
  const wc = S.weekChange(acts, w, anc), nd = S.nudge(acts, w, anc, hist[i].trait);
  return { week: w, sessions: wc.sessions, minutes: wc.minutes, moves: wc.moves, nudge: nd && { trait: nd.trait, drop: nd.drop, perWeek: nd.route.perWeek, label: nd.route.label }, script: S.spokenRecap(acts, w, anc, N, hist[i].trait) };
});
process.stdout.write(JSON.stringify({ end, cooldownWeeks: cd, weeks: out }, null, 1) + '\n');
