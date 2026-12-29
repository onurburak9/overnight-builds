// the run into each freeze is off here so that a tap means the same thing at any instant; tests/runup.js has it on
// the page ignores a second tap for 0.4 s after an answer appears, so tests press those buttons at a human pace
module.exports = b => { const n = b.newPage.bind(b); b.newPage = async () => { const p = await n(); if (!b.runup) await p.evaluateOnNewDocument(() => { window.noRunup = 1; }); const c = p.click.bind(p); p.click = async (s, o) => { if (/#(two|clock)$/.test(s) && !(await p.$eval('#opts', e => e.open))) await c('#opts summary'); if (/#(next|run|mv|again|daily|murky|solo)\b/.test(s)) await new Promise(r => setTimeout(r, 420)); return c(s, o); }; return p; }; return b; };

// on a phone the round's choices are folded away, so a test opens them first, as a person would
