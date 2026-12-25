import { same } from './score.js';
export const eq = (a, b) => a && b && a.act === b.act && (a.who ?? null) === (b.who ?? null) && (b.to == null ? true : same('', a.to, b.to));
export const okPlay = (got, want) => got.length === want.length && want.every((w, i) => eq(got[i], w));
/** steps right, matched in order (longest common subsequence) */
export const hit = (g, w) => { const L = Array.from({ length: g.length + 1 }, () => new Array(w.length + 1).fill(0)); for (let i = 1; i <= g.length; i++) for (let j = 1; j <= w.length; j++) L[i][j] = eq(g[i - 1], w[j - 1]) ? L[i - 1][j - 1] + 1 : Math.max(L[i - 1][j], L[i][j - 1]); return L[g.length][w.length]; };
