// Paints sharp strips of the view away from the page. First message: the land. Then one message a strip.
importScripts('land.js', 'paint.js');
const lands = {};
onmessage = e => { const m = e.data; if (m.forget) { delete lands[m.forget]; return; } if (m.land) { lands[m.id] = m.land; return; }
  const P = Land.panorama(lands[m.id], m.x, m.y, m.o), px = Paint.view(lands[m.id], P, m.p); postMessage({ n: m.n, P, px }, [P.dist.buffer, px.buffer]); };
