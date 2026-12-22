const a=require('assert'),T=require('../ringtool.js'),R=require('../ring_replay.json'),u=R['unseen|never on|'];
a(T.never(u).includes(`${Math.round(u.caught)} of ${Math.round(u.close)}`));for(const k in R){a(R[k].caught<=R[k].close&&R[k].caught<=R[k].rang+.01&&R[k].rang<=R[k].games);}
a.equal(R['unseen|rule|'].close,require('../rule.json')['plus|unseen'].close);const N=T.night(require('../one_night.json'));a.equal(N.rows.length,3);a(N.head.includes('15 games: 3 rang, 12'));a(N.rows[0].startsWith('8:51'));console.log('4 ring tool tests passed');
