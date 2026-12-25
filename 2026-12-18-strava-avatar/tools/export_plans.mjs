// Writes the avatar's body plan on a few dates as JSON, for the Blender portrait (tools/blender_portrait.py).
// Usage: node tools/export_plans.mjs > /tmp/plans.json
import { readFileSync } from 'node:fs';
import { parseCSV, anchors, traits, bodyPlan, weekEnds } from '../stats.js';
const acts = parseCSV(readFileSync(new URL('../activities.csv', import.meta.url), 'utf8'));
const END = '2026-12-18';
const anc = anchors(acts, END);
const weeks = weekEnds(acts, END);
const pick = want => weeks.find(w => w >= want) || weeks[weeks.length - 1];
const dates = [pick('2025-10-19'), pick('2026-02-15'), END];
console.log(JSON.stringify(dates.map(d => ({ date: d, traits: traits(acts, d, anc), plan: bodyPlan(traits(acts, d, anc)) })), null, 1));
