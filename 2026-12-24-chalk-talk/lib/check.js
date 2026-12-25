// Is a play the wanted play? Same rule as bench/eq.js, without Node, for the live test on the page.
import { dist } from './court.js';
const same = (a, b, tol = 3.5) => a != null && b != null && (typeof a === 'string' ? a === b : typeof b !== 'string' && dist(a, b) <= tol);
const eq = (a, b) => a && b && a.act === b.act && (a.who ?? null) === (b.who ?? null) && (b.to == null || same(a.to, b.to));
export const okPlay = (got, want) => got.length === want.length && want.every((w, i) => eq(got[i], w));
/** First {...} in a model's answer, or null. */
export function firstJSON(text) { const i = text.indexOf('{'), j = text.lastIndexOf('}'); if (i < 0 || j < i) return null; try { return JSON.parse(text.slice(i, j + 1)); } catch { return null; } }
export const middle = (a) => { const s = [...a].sort((x, y) => x - y), n = s.length; return n ? (n % 2 ? s[(n - 1) / 2] : (s[n / 2 - 1] + s[n / 2]) / 2) : null; };
