// Half court in feet: x 0..50, y 0..47, baseline at y=0, hoop at (25,5.25). Left/right as seen on screen.
export const START = {
  O1: [25, 30], O2: [7, 24], O3: [43, 24], O4: [17, 17], O5: [33, 17],
  X1: [25, 27], X2: [10, 21], X3: [40, 21], X4: [18, 14], X5: [32, 14],
};
export const HOOP = [25, 5.25];
export const dist = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]);
export const SIDES = {
  corner: [3, 3], wing: [7, 24], elbow: [17, 19], block: [18, 7], slot: [17, 28], 'short corner': [9, 4],
};
export const MIDDLE = {
  rim: [25, 6], basket: [25, 6], hoop: [25, 6], paint: [25, 11], lane: [25, 11], key: [25, 30], top: [25, 30],
  nail: [25, 19], line: [25, 19], post: [25, 19], halfcourt: [25, 45], middle: [25, 19],
};
export const mirror = ([x, y]) => [50 - x, y];
/** Players near a touch, closest first. */
export function hits(xy, pos = START, r = 3) {
  return Object.entries(pos).map(([id, p]) => ({ id, d: dist(p, xy) })).filter((h) => h.d <= r).sort((a, b) => a.d - b.d);
}
