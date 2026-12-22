const T=require('../teams.js'),R=require('../teams.json'),a=require('assert');let n=0;const t=(k,f)=>{f();n++};
t('gap in points per 100 games',()=>a.equal(T.gap(['X',20,10,6]),20));
t('five best, in order',()=>a.deepEqual(T.five({teams:[1,2,3,4,5,6].map(i=>['T'+i,10,i,3])}),['T6','T5','T4','T3','T2']));
t('band narrows with games',()=>{a.ok(T.band(.44,10)>T.band(.44,40));a.equal(T.band(.5,100),9.8)});
t('wording near zero',()=>{a.equal(T.pts(.3),'level with');a.equal(T.pts(-1),'1 point below');a.equal(T.pts(12.2),'12 points above')});
t('team line agrees with band',()=>{a.match(T.line(['X',13,10,5.7],{sd:.445,top:'X',top_p:.11,teams:[1,2]},'2025-26'),/outside.*11% of seasons/);a.match(T.line(['X',16,4,4.4],{sd:.445},'2025-26'),/inside/)});
t('season name',()=>{a.equal(T.name(2026),'2025-26');a.equal(T.name(2030),'2029-30')});
t('mean skips missing teams',()=>{a.equal(T.mean({teams:[['A',10,5,4]]},['A','B']),10);a.equal(T.mean({teams:[]},['A']),null)});
t('page text matches data',()=>{let b=[],c=[];for(let y=2022;y<2027;y++){const s=R.by_season[y],f=T.five(s);b.push(...s.teams.filter(q=>f.includes(q[0])).map(T.gap));c.push(...R.by_season[y+1].teams.filter(q=>f.includes(q[0])).map(T.gap))}
 const m=v=>v.reduce((p,q)=>p+q)/v.length;a.ok(Math.abs(m(b)-R.five.best[0])<.3,m(b));a.ok(Math.abs(m(c)-R.five.best[1])<.3,m(c))});
t('counts are possible',()=>{for(const s of Object.values(R.by_season))for(const q of s.teams)a.ok(q[2]<=q[1]&&q[3]>0&&q[3]<q[1]&&q[1]>=5)});
t('pooled counts add up',()=>{for(const [k,v] of Object.entries(R.pooled.live.teams)){const c=Object.values(R.by_season).flatMap(s=>s.teams).filter(q=>q[0]==k).reduce((p,q)=>p+q[1],0);a.ok(v[0]-c>=0&&v[0]-c<5,k)}});
t('labels never overlap in any season, wide or phone',()=>{for(const [f,r] of [[15,7],[24,10]])for(let y=2022;y<=2027;y++)for(const from of [y,y-1]){if(!R.by_season[from])continue;const h=T.five(R.by_season[from]),P=R.by_season[y].teams.filter(q=>h.includes(q[0])).map(q=>[54+q[1]/64*578,10+(45-Math.max(-45,Math.min(45,T.gap(q))))/90*330]),b=T.place(P,f*2,f*1.05,r);for(let i=0;i<b.length;i++)for(let j=0;j<i;j++)a.ok(Math.abs(b[i][0]-b[j][0])>=f*2||Math.abs(b[i][1]-b[j][1])>=f*1.05,[f,y,from].join())}});
console.log(n+' team tests passed');
