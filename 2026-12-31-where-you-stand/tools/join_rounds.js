// One file the page loads: areas with how often the blunt reader found itself, and the rounds, easiest first.
// Rounds with a look-alike that only a compass rules out (alike.js) carry it as `twin`. Rounds left with a single clue are dropped.
const fs=require('fs'),{load}=require('./load.js'),C=require('../clues.js'),T0=require('../land.js'),d=__dirname+'/../',A=fs.readdirSync(d+'results').filter(f=>/^rounds-/.test(f)).map(f=>JSON.parse(fs.readFileSync(d+'results/'+f)));
// places a careful blind reader missed by over a kilometre come late
const bl=f=>JSON.parse(fs.readFileSync(d+'results/'+f)),hard=new Set;{const m=new Map(bl('blind_bare_last.json').rows.map(r=>[r.id,r.miss]));for(const k of bl('blind_key_bare_last.json'))if(m.get(k.id)>1000)hard.add(k.x+','+k.y)}
const nm=id=>JSON.parse(fs.readFileSync(`${d}data/${id}.json`));
const areas=A.map(a=>{const n=nm(a.id);return{id:a.id,name:n.name,lat:n.lat,lon:n.lon,tried:a.tried,ok:a.ok,tops:a.tops}}).sort((x,y)=>y.ok/y.tried-x.ok/x.tried);
const rounds=A.flatMap(a=>{const L=load(a.id),T=JSON.parse(fs.readFileSync(`${d}results/alike-${a.id}.json`));return a.rounds.map((r,i)=>{const key=`${a.id}-${i+1}`,t=T[key],o={key,...r};if(hard.has(r.x+','+r.y))o.hard=1;if(r.from&&C.sheer(L,r.from,r)>=40)o.around=1;/* the straight line would cross 40 m or more over 35 degrees */
  if(t.none.far>=.12&&t.compass.far<=.1&&(t.best.fit<2||t.none.far>.5)&&Math.abs(t.best.turn)>=40&&Math.hypot(t.best.x-r.x,t.best.y-r.y)>800){// what a person sees first has to agree with the turn: the highest ground, or in cloud the slope underfoot
    const c=r.mode==='cloud'?350:undefined,f=C.look(L,r.x,r.y,c),g=C.look(L,t.best.x,t.best.y,c),[p,q]=c?[f.down,g.down]:[C.top(f).b,C.top(g).b];if(Math.abs(T0.turn(q-p,t.best.turn))<=35)o.twin={x:t.best.x,y:t.best.y,turn:t.best.turn}}return o}).filter(r=>{const c=r.mode==='cloud'?350:0;return C.clues(L,C.look(L,r.x,r.y,c||undefined),{x:r.x,y:r.y,cloud:c}).length>1})});
fs.writeFileSync(d+'rounds.json','{"areas":[\n'+areas.map(a=>JSON.stringify(a)).join(',\n')+'],\n"rounds":[\n'+rounds.map(r=>JSON.stringify(r)).join(',\n')+']}');
console.log(rounds.length,'rounds',areas.map(a=>a.name+' '+Math.round(100*a.ok/a.tried)+'%').join(', '));

// How often the blunt reader gets within 300 m, with a compass and without, for the notes page.
{const o=A.flatMap(a=>Object.entries(JSON.parse(fs.readFileSync(`${d}results/alike-${a.id}.json`)))).filter(([k])=>rounds.some(r=>r.key===k)).map(e=>e[1]),m=(v,k)=>+(v.reduce((s,e)=>s+e[k].hit,0)/v.length).toFixed(3),f=v=>({compass:m(v,'compass'),none:m(v,'none'),n:v.length});
fs.writeFileSync(d+'results/alike.json',JSON.stringify({rounds:o.length,all:f(o),cold:f(o.filter(e=>e.mode==='cold')),found:f(o.filter(e=>e.mode==='found')),cloud:f(o.filter(e=>e.mode==='cloud'))}))}
