// With a dinner in between, the wait before it counts as well as the one after.
const test = require('node:test'), A = require('node:assert'), { Engine: E } = require('../src/engine.js');
test('an idle afternoon before dinner ranks below a short wait', () => {
  const f = (title, slack1) => ({ films: [{ title }, { title: 'Late' }], links: [{ slack: 26, parts: [{ slack: slack1 }, { slack: 26 }] }] });
  A.deepEqual(E.best([f('Noon', 205), f('Three', 30)]).map(c => c.films[0].title), ['Three', 'Noon']);
});
test('a ride counts against a bill, but less than a long wait', () => {
  const g = (title, slack, n) => ({ films: [{ title }, { title: 'Late' }], links: [{ slack, parts: [{ slack, t: { legs: Array(n).fill(0) } }] }] });
  A.deepEqual(E.best([g('Two trains', 25, 2), g('Same house', 30, 0), g('Long wait', 90, 0)]).map(c => c.films[0].title), ['Same house', 'Two trains', 'Long wait']);
});
test('a Q&A makes the film end later', () => A.equal(E.out({ cinema: 'quad', start: 730, runtime: 94, talk: 25 }, E.DEF) - E.out({ cinema: 'quad', start: 730, runtime: 94 }, E.DEF), 25));
