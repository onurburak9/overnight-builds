const assert=require('assert');
const D=require('../src/data.js'),C=require('../src/calc.js');
let n=0;const t=(name,f)=>{f();n++;console.log('ok',name)};
t('every pepper is well formed',()=>{
 const ids=new Set();
 for(const p of D.PEPPERS){
  assert(!ids.has(p.id),'dup '+p.id);ids.add(p.id);
  assert(p.lo>=0&&p.lo<=p.hi,p.id+' lo<=hi');
  assert(['annuum','baccatum','chinense','frutescens','pubescens'].includes(p.species),p.id+' species');
  assert(p.flavor&&p.origin&&p.alias.length,p.id+' fields');
  const s=p.src.split(' ');assert(s.length>=1&&s.every(x=>D.SOURCES[x]),p.id+' sources');
  assert(['fresh','dried'].includes(p.form));
 }
 assert(D.PEPPERS.length>=45,'at least 45 peppers');
});
t('most peppers have two or more SHU sources (not counting the species list L)',()=>{
 const two=D.PEPPERS.filter(p=>p.src.split(' ').filter(x=>x!=='L').length>=2).length;
 assert(two/D.PEPPERS.length>=0.75,'two-source share '+two);
});
t('sauces are well formed',()=>{for(const s of D.SAUCES){assert(s.lo<=s.hi&&s.src.split(' ').every(x=>D.SOURCES[x]),s.id)}});
t('ingredient names match peppers',()=>{
 const m=x=>(C.matchPepper(x)||{}).id;
 assert.equal(m('Red fresno chiles'),'fresno');
 assert.equal(m('Habanero (orange or red)'),'habanero');
 assert.equal(m('Chocolate habanero'),'chocohab');
 assert.equal(m('Trinidad Scorpion Butch T'),'butcht');
 assert.equal(m('Moruga scorpion'),'moruga');
 assert.equal(m('Naga morich'),'nagamorich');
 assert.equal(m('Carrot'),undefined);
 assert.equal(m('Garlic'),undefined);
 assert.equal(m('Shallot'),undefined);
 assert.equal(m('Jalapeño'),'jalapeno');
 assert.equal(m('dried chile de arbol'),'arbol');
});
t('matcher handles plurals, accents, hyphens and avoids false hits',()=>{
 const m=x=>(C.matchPepper(x)||{}).id;
 assert.equal(m('Jalapeños'),'jalapeno');assert.equal(m('habaneros'),'habanero');assert.equal(m('Fresnos'),'fresno');
 assert.equal(m("bird's-eye chilies"),'thai');assert.equal(m('7pot'),'sevenpot');assert.equal(m('chile pequín'),'pequin');
 assert.equal(m('Thai chilies'),'thai');assert.equal(m('peri peri'),'piripiri');
 assert.equal(m('Thai basil'),undefined);assert.equal(m('carolina gold rice'),undefined);assert.equal(m('limon juice'),undefined);
});
t('form comes from the name',()=>{
 assert.equal(C.formFromName('ghost pepper flakes',C.matchPepper('ghost')),'dried');
 assert.equal(C.formFromName('dried cayenne',C.matchPepper('cayenne')),'dried');
 assert.equal(C.formFromName('chipotle in adobo',C.matchPepper('chipotle')),'fresh');
 assert.equal(C.formFromName('ancho',C.matchPepper('ancho')),'dried');
 const x=C.fromTrackerRecipe({ingredients:[{name:'Ghost pepper flakes',grams:5}]});assert.equal(x.items[0].form,'dried');
});
t('estimate: hand case, 100 g habanero alone',()=>{
 const e=C.estimate([{grams:100,pepperId:'habanero'}],{});
 // 100 x 0.1 x 100000 / 100 = 10000 ; high 35000
 assert.equal(Math.round(e.lo),10000);assert.equal(Math.round(e.hi),35000);
});
t('estimate: dilution with salt and vinegar',()=>{
 const e=C.estimate([{grams:50,pepperId:'jalapeno'},{grams:50}],{salt:0,vinegar:100});
 // 50 x .1 x 2500 / 200 = 62.5 ; 50 x .1 x 8000 / 200 = 200
 assert.equal(e.lo,62.5);assert.equal(e.hi,200);assert.equal(e.total,200);
});
t('estimate: dried pepper uses 90% dry mass',()=>{
 const e=C.estimate([{grams:10,pepperId:'arbol'},{grams:90}],{});
 // 10 x .9 x 15000 / 100 = 1350
 assert.equal(Math.round(e.lo),1350);
});
t('Valentina-style recipe (15% dried puya) lands on Valentina red',()=>{
 const D=require('../src/data.js');const v=D.SAUCES.find(x=>x.id==='valentina');
 const e=C.estimate([{grams:15,pepperId:'puya'},{grams:85}],{});
 // 15 x .9 x 5,000-8,000 / 100 = 675-1,080, which spans Valentina's 900
 assert.equal(Math.round(e.lo),675);assert.equal(Math.round(e.hi),1080);assert(e.lo<=v.lo&&e.hi>=v.hi);
 assert.equal(D.PEPPERS.find(x=>x.id==='puya').form,'dried');
});
t('estimate: empty input',()=>{assert.deepEqual(C.estimate([],{}),{lo:0,hi:0,total:0,parts:[]})});
t('tracker seed recipe sits in the Cholula to Sriracha range',()=>{
 const r={name:'Red fresno and carrot',method:'mash',saltPct:2.5,waterG:0,vinegarMl:60,
  ingredients:[{name:'Red fresno chiles',grams:280},{name:'Habanero (orange or red)',grams:40},{name:'Carrot',grams:120},{name:'Garlic',grams:30},{name:'Shallot',grams:30}]};
 const x=C.fromTrackerRecipe(r);
 assert.deepEqual(x.unmatched,['Carrot','Garlic','Shallot']);
 assert.equal(x.extra.salt,12.5);
 const e=C.estimate(x.items,x.extra);
 assert.equal(e.total,572.5);
 assert.equal(Math.round(e.lo),821);assert.equal(Math.round(e.hi),2934);
 const b=C.between(e.lo,e.hi);
 assert(b.inside.length>=2&&b.inside.every(s=>{const m=Math.sqrt(Math.max(1,s.lo)*s.hi);return m>=e.lo&&m<=e.hi}));
 assert(b.inside.some(s=>s.id==='sriracha'));
 // habanero is ~85% of the heat
 const h=e.parts.find(p=>p.id==='habanero');assert(h.shareLo>0.8);
});
t('swap habanero for ghost moves the sauce up past Tapatio',()=>{
 const e=C.estimate([{grams:280,pepperId:'fresno'},{grams:40,pepperId:'ghost'},{grams:180}],{salt:12.5,vinegar:60});
 assert(C.geo(e.lo,e.hi)>3000);
});
t('brine water does not count',()=>{
 const x=C.fromTrackerRecipe({method:'brine',saltPct:3,waterG:500,vinegarMl:0,ingredients:[{name:'Serrano',grams:500}]});
 assert.equal(x.extra.water,0);assert.equal(x.extra.salt,15);
});
t('grams to reach a target',()=>{
 // 100 g carrot, no heat. Habanero mid = sqrt(1e5*3.5e5)=187,083; f=0.1 -> 18,708 per g. Target 1,000: g = 1000*100/(18708-1000) = 5.65
 const g=C.gramsToTarget([{grams:100}],{},'habanero',1000);assert(Math.abs(g-5.647)<0.01,g);
 // check by estimating with g added
 const e=C.estimate([{grams:100},{grams:g,pepperId:'habanero'}],{});assert(Math.abs(C.geo(e.lo,e.hi)-1000)<1);
 assert.equal(C.gramsToTarget([{grams:100,pepperId:'ghost'}],{},'bell',10),0);
 assert.equal(C.gramsToTarget([{grams:100}],{},'bell',10),Infinity);
 assert(Number.isNaN(C.gramsToTarget([{grams:100}],{},'nope',10)));
});
t('sauces with a label pepper share cite a source that exists',()=>{const D=require('../src/data.js');const w=D.SAUCES.filter(x=>x.share);assert(w.length>=2);for(const x of w){assert(x.share>0&&x.share<1);assert(D.SOURCES[x.shareSrc],x.id)}});
t('aji mirasol is aji amarillo, plain mirasol is the Mexican one',()=>{assert.equal(C.matchPepper('Aji mirasol, dried').id,'amarillo');assert.equal(C.matchPepper('fresh mirasol').id,'mirasol');assert.equal(C.formFromName('Aji mirasol',C.matchPepper('Aji mirasol')),'dried');assert.equal(C.formFromName('Aji amarillo',C.matchPepper('Aji amarillo')),'fresh')});
t('straining keeps STRAIN_KEEP of the heat, and grams to target accounts for it',()=>{const a=C.estimate([{grams:100,pepperId:'habanero'}],{}),b=C.estimate([{grams:100,pepperId:'habanero'}],{},{strained:true});assert(Math.abs(b.lo/a.lo-0.75)<1e-9&&Math.abs(b.hi/a.hi-0.75)<1e-9);
 const g=C.gramsToTarget([{grams:100}],{},'habanero',1000,{strained:true});const e=C.estimate([{grams:100},{grams:g,pepperId:'habanero'}],{},{strained:true});assert(Math.abs(C.geo(e.lo,e.hi)-1000)<1,g)});
t('grams to target lands on the target middle even with peppers already in',()=>{const it=[{grams:280,pepperId:'fresno'},{grams:120}];for(const [pep,tg,o] of [['ghost',82000,{dry:{fresh:0.6}}],['habanero',7000,{dry:{fresh:0.6},strained:true}]]){const g=C.gramsToTarget(it,{salt:10},pep,tg,o);const e=C.estimate(it.concat([{grams:g,pepperId:pep}]),{salt:10},o);assert(Math.abs(C.geo(e.lo,e.hi)/tg-1)<1e-6,pep+' '+g)}});
t('every source is used, every link is https, every sauce cites real sources',()=>{const used=new Set();for(const p of D.PEPPERS)p.src.split(' ').forEach(x=>used.add(x));for(const x of D.SAUCES){x.src.split(' ').forEach(k=>{assert(D.SOURCES[k],x.id+' '+k);used.add(k)});if(x.shareSrc)used.add(x.shareSrc);assert(x.lo>0&&x.lo<=x.hi,x.id)}
 const page=require('fs').readFileSync(__dirname+'/../src/page.html','utf8');for(const [k,v] of Object.entries(D.SOURCES)){assert(/^https:\/\//.test(v.url),k);assert(used.has(k)||k==='W'||page.includes(v.url),'unused source '+k)}});
t('red savina beats plain habanero in matching',()=>{assert.equal(C.matchPepper('Red Savina habanero').id,'redsavina');assert.equal(C.matchPepper('Orange habanero').id,'habanero')});
t('the same pepper twice becomes one part',()=>{const e=C.estimate([{grams:20,pepperId:'habanero'},{grams:30,pepperId:'habanero',form:'dried'},{grams:50}],{});assert.equal(e.parts.length,1);assert.equal(e.parts[0].grams,50);assert(Math.abs(e.parts[0].shareLo-1)<1e-9);assert(Math.abs(e.lo-(20*0.1*100000+30*0.9*100000)/100)<1e-6,e.lo)});
t('zero-low pepper gets its full share; empty jar gives NaN grams; huge grams stay finite',()=>{const e=C.estimate([{grams:100,pepperId:'padron'}],{});assert.equal(e.parts[0].shareLo,1);assert.equal(e.parts[0].shareHi,1);
 assert(Number.isNaN(C.gramsToTarget([],{},'habanero',1000)));assert(Number.isNaN(C.gramsToTarget([{grams:0}],{},'habanero',1000)));
 const h=C.estimate([{grams:1e308,pepperId:'habanero'},{grams:5}],{salt:1e308});assert(isFinite(h.lo)&&isFinite(h.hi))});
t('grams to target finds a mix that peaks above the added pepper alone',()=>{const it=[{grams:100,pepperId:'aleppo'}],o={dry:{fresh:0.6}};const g=C.gramsToTarget(it,{},'fish',7450,o);assert(isFinite(g)&&g>0,g);const e=C.estimate(it.concat([{grams:g,pepperId:'fish'}]),{},o);assert(Math.abs(C.geo(e.lo,e.hi)/7450-1)<1e-6);assert.equal(C.gramsToTarget(it,{},'fish',7600,o),Infinity)});
t('no two peppers share an alias',()=>{const seen={};for(const p of D.PEPPERS)for(const a of p.alias){const k=C.norm(a);assert(!seen[k]||seen[k]===p.id,k+': '+seen[k]+' and '+p.id);seen[k]=p.id}});
t('grams to dilute brings the middle down to the target exactly',()=>{const it=[{grams:280,pepperId:'fresno'},{grams:40,pepperId:'habanero'},{grams:120}],ex={salt:10},o={dry:{fresh:0.6}};
 const g=C.gramsToDilute(it,ex,2500,o);assert(g>0&&isFinite(g),g);const e=C.estimate(it.concat([{grams:g}]),ex,o);assert(Math.abs(C.geo(e.lo,e.hi)/2500-1)<1e-9,g);
 assert.equal(C.gramsToDilute(it,ex,1e6,o),0);assert.equal(C.gramsToDilute([{grams:100}],{},10),0);
 assert(Number.isNaN(C.gramsToDilute([],{},100)));assert(Number.isNaN(C.gramsToDilute(it,ex,0)));
 const s=C.gramsToDilute(it,ex,2500,{dry:{fresh:0.6},strained:true});assert(s<g,'straining leaves less to dilute')});
t('grams to cut finds how much less of one pepper reaches the target',()=>{const it=[{grams:280,pepperId:'fresno'},{grams:40,pepperId:'habanero'},{grams:120}],ex={salt:10},o={dry:{fresh:0.6}};
 const c=C.gramsToCut(it,ex,'habanero',2500,o);assert(c>0&&c<40,c);const e=C.estimate([{grams:280,pepperId:'fresno'},{grams:40-c,pepperId:'habanero'},{grams:120}],ex,o);assert(Math.abs(C.geo(e.lo,e.hi)/2500-1)<1e-6,c);
 assert.equal(C.gramsToCut(it,ex,'habanero',1e6,o),0);assert.equal(C.gramsToCut(it,ex,'habanero',50,o),Infinity);
 assert(Number.isNaN(C.gramsToCut(it,ex,'ghost',2500,o)));assert(Number.isNaN(C.gramsToCut(it,ex,'habanero',0,o)));
 const two=[{grams:20,pepperId:'habanero'},{grams:20,pepperId:'habanero'},{grams:300}];const c2=C.gramsToCut(two,{},'habanero',5000,o);const e2=C.estimate([{grams:40-c2,pepperId:'habanero'},{grams:300}],{},o);assert(Math.abs(C.geo(e2.lo,e2.hi)/5000-1)<1e-6,'split rows count as one pepper')});
t('heat level puts every bottle in the band its comment names',()=>{const D=require('../src/data.js');const want={franks:1,texaspete:1,valentina:1,cholula:2,franksxtra:2,valentinablack:2,sriracha:2,crystal:2,tapatio:2,tabascosauce:3,tabascogreen:1,tabascohab:3,yucared:3,yucagreen:3,yucacarib:3,yucajal:2,tabascosriracha:2,tabascopicante:2,tabascoscorpion:4,yucaxxx:3,yucaghost:3,dawsons:4,dabomb:5};
 for(const s of D.SAUCES)assert.equal(C.heatLevel(C.geo(s.lo,s.hi)),want[s.id],s.id);assert.equal(Object.keys(want).length,D.SAUCES.length);
 assert.equal(C.heatLevel(0),0);assert.equal(C.heatLevel(999),1);assert.equal(C.heatLevel(1000),2);assert.equal(C.heatLevel(5e6),5)});
t('cut shrinks every row of the pepper alike, whatever the row order',()=>{const o={dry:{fresh:0.6}},a=[{grams:20,pepperId:'habanero',form:'fresh'},{grams:5,pepperId:'habanero',form:'dried'},{grams:300}],b=[a[1],a[0],a[2]];
 const ca=C.gramsToCut(a,{},'habanero',5000,o),cb=C.gramsToCut(b,{},'habanero',5000,o);assert(Math.abs(ca-cb)<1e-6,ca+' '+cb);const k=1-ca/25,e=C.estimate([{grams:20*k,pepperId:'habanero',form:'fresh'},{grams:5*k,pepperId:'habanero',form:'dried'},{grams:300}],{},o);assert(Math.abs(C.geo(e.lo,e.hi)/5000-1)<1e-6)});
t('dilute lands on the target even when the summed low is under 1',()=>{const o={dry:{fresh:0.6}},it=[{grams:30,pepperId:'padron'},{grams:300}];const e0=C.estimate(it,{},o);const m0=C.geo(e0.lo,e0.hi);assert(e0.lo<1&&m0>2,m0);const g=C.gramsToDilute(it,{},m0/2,o);const e=C.estimate(it.concat([{grams:g}]),{},o);assert.equal(C.gramsToDilute(it,{},0.5,o),Infinity);assert(Math.abs(C.geo(e.lo,e.hi)/(m0/2)-1)<1e-6,g)});
t('heat level edges',()=>{for(const [v,l] of [[3299,2],[3300,3],[19999,3],[20000,4],[99999,4],[100000,5]])assert.equal(C.heatLevel(v),l,v)});
t('swap keeps the middle estimate',()=>{const o={dry:{fresh:0.6}},it=[{grams:280,pepperId:'fresno'},{grams:40,pepperId:'habanero'},{grams:120}],ex={salt:10};
 const b=C.estimate(it,ex,o);for(const to of ['scotchbonnet','ghost','cayenne']){const g=C.swapGrams(it,ex,'habanero',to,o);assert(g>0&&isFinite(g),to+' '+g);const e=C.estimate([it[0],{grams:g,pepperId:to},it[2]],ex,o);assert(Math.abs(C.geo(e.lo,e.hi)/C.geo(b.lo,b.hi)-1)<1e-6,to)}
 assert(C.swapGrams(it,ex,'habanero','ghost',o)<40);assert(C.swapGrams(it,ex,'habanero','cayenne',o)>40);assert.equal(C.swapGrams(it,ex,'habanero','jalapeno',o),Infinity);
 assert(Number.isNaN(C.swapGrams(it,ex,'ghost','habanero',o)));assert(Number.isNaN(C.swapGrams(it,ex,'habanero','nope',o)));
 assert.equal(C.swapGrams(it,ex,'habanero','bell',o),Infinity);assert.equal(C.swapGrams([{grams:300,pepperId:'ghost'},{grams:1,pepperId:'bell'}],{},'bell','jalapeno',o),0)});
t('swap from a dried pepper and with straining still keeps the middle',()=>{for(const o of [{dry:{fresh:0.6}},{dry:{fresh:0.6},strained:true},{dry:{fresh:0.1}}]){const it=[{grams:10,pepperId:'arbol',form:'dried'},{grams:300},{grams:50,pepperId:'fresno'}];const b=C.estimate(it,{vinegar:40},o);const g=C.swapGrams(it,{vinegar:40},'arbol','habanero',o);assert(g>0&&isFinite(g),g);const e=C.estimate([{grams:300},{grams:50,pepperId:'fresno'},{grams:g,pepperId:'habanero'}],{vinegar:40},o);assert(Math.abs(C.geo(e.lo,e.hi)/C.geo(b.lo,b.hi)-1)<1e-6,JSON.stringify(o))}});
const median5=a=>C.median(a);
t('leave one out uses the median of the other bottles',()=>{assert.equal(C.median([3,1,2]),2);assert.equal(C.median([4,1,3,2]),2.5);assert(Number.isNaN(C.median([])));
 assert.deepEqual(C.leaveOneOut([0.5]),[]);const r=C.leaveOneOut([0.64,0.48,0.03,0.63,0.63,0.13]);assert.equal(r.length,6);
 assert.equal(r[0].factor,0.48);assert(Math.abs(r[0].off-0.48/0.64)<1e-12);assert.equal(r[2].factor,0.63);assert(Math.abs(r[2].times-21)<1e-9);
 const g=C.leaveOneOut([0.64,0.48,0.13,0.15,0.5],['a','a','h','h','z']);assert.equal(g[2].factor,0.15);assert.equal(g[3].factor,0.13);assert.equal(g[0].factor,0.48);assert.equal(g[4].factor,median5([0.64,0.48,0.13,0.15]));
 for(const x of r)assert(x.times>=1&&Math.abs(Math.max(x.off,1/x.off)-x.times)<1e-12)});
t('scale multiplies one pepper only, in estimate and gramsToTarget',()=>{const o={dry:{fresh:0.6}},os={dry:{fresh:0.6},scale:{habanero:0.25}},it=[{grams:40,pepperId:'habanero'},{grams:100,pepperId:'jalapeno'},{grams:300}];
 const a=C.estimate(it,{},o),b=C.estimate(it,{},os),j=C.estimate([it[1],it[2],{grams:40}],{},o),h=C.estimate([{grams:40,pepperId:'habanero'},{grams:400}],{},o);assert(Math.abs(b.lo-(j.lo+0.25*h.lo))<1e-9);assert(b.hi<a.hi);
 const g=C.gramsToTarget([{grams:300}],{},'habanero',5000,os),e=C.estimate([{grams:300},{grams:g,pepperId:'habanero'}],{},os);assert(Math.abs(C.geo(e.lo,e.hi)/5000-1)<1e-6);assert(g>C.gramsToTarget([{grams:300}],{},'habanero',5000,o))});
t('scale applies to dried pods too, keeping the dried to fresh ratio',()=>{const os={dry:{fresh:0.6},scale:{habanero:0.25}},d=C.estimate([{grams:10,pepperId:'habanero',form:'dried'},{grams:90}],{},os),f=C.estimate([{grams:10,pepperId:'habanero',form:'fresh'},{grams:90}],{},os);assert.ok(Math.abs(d.hi/f.hi-1.5)<1e-9)});
t('tracker recipe with a number name and negative extras is cleaned',()=>{const r=C.fromTrackerRecipe({name:42,ingredients:[{name:'habanero',grams:10}],waterG:-500,vinegarMl:-60,saltPct:-3});assert.equal(r.name,'42');assert.equal(r.extra.water,0);assert.equal(r.extra.vinegar,0);assert.equal(r.extra.salt,0)});
t('tracker grams written with a unit still count',()=>{const r=C.fromTrackerRecipe({name:'x',ingredients:[{name:'habanero',grams:'40g'},{name:'carrot',grams:'60 g'},{name:'onion',grams:'abc'}]});assert.deepEqual(r.items.map(i=>i.grams),[40,60,0])});
console.log(n+' tests passed');
