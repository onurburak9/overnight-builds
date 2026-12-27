importScripts('engine.js');
const F = new Map();
onmessage = ({ data: m }) => {
  try {
    if (m.add) { const f = TT.features(m.x, p => postMessage({ id: m.add, progress: p })); F.set(m.add, f); postMessage({ id: m.add, done: true, dur: f.dur, notes: TT.onsets(f).length }); }
    if (m.drop) F.delete(m.drop);
    if (m.songs) postMessage({ job: m.job, songs: TT.songs(m.songs.map(i => F.get(i))) });
    if (m.sum) postMessage({ job: m.job, sum: TT.summary(m.sum.map(i => F.get(i))) });
    if (m.slow) { const y = TT.slower(m.slow, m.sr, m.rate); postMessage({ job: m.job, y }); }
  } catch (e) { postMessage({ job: m.job, id: m.add, error: String(e) }); }
};
