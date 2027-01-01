// Looks from every candidate place away from the page, so the page stays quick on a slow phone.
importScripts('land.js', 'clues.js');
onmessage = e => { const { near, far, cover, reach } = e.data, A = { near, far, cover }, n = Clues.M * Clues.M, up = new Float32Array(n * 36), at = new Float32Array(n * 36), wet = new Float32Array(n * 36), rest = new Array(n);
  for (let i = 0; i < n; i++) { const f = Clues.look(A, Clues.cx(i), Clues.cy(i), reach || undefined); up.set(f.up, i * 36); at.set(f.at, i * 36); wet.set(f.wet, i * 36); rest[i] = [f.deg, f.down, f.form, f.cov, f.h]; }
  postMessage({ up, at, wet, rest }, [up.buffer, at.buffer, wet.buffer]); };
