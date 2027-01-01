// Choose places to practise from. Usage: node build_rounds.js <area>   -> results/rounds-<area>.json
// A stand-in map reader with a person's blunt eye tries each place 24 times; only places it usually finds are kept.
const fs=require('fs'),{load}=require('./load.js'),L=require('../land.js'),C=require('../clues.js');
const id=process.argv[2],A=load(id);let seed=[...id].reduce((a,c)=>a*31+c.charCodeAt(0)|0,17)>>>0;
const rnd=()=>{seed=seed+0x6D2B79F5|0;let t=Math.imul(seed^seed>>>15,1|seed);t=t+Math.imul(t^t>>>7,61|t)^t;return((t^t>>>14)>>>0)/4294967296};
const gauss=()=>Math.sqrt(-2*Math.log(1-rnd()))*Math.cos(2*Math.PI*rnd());
const all=C.survey(A),mist=C.survey(A,350);
const BLUR=+(process.env.BLUR||1.5),HEAD=+(process.env.HEAD||5),N=24;
function reader(f,set,zone,x,y){ // share of tries within reach metres, median miss
  const miss=[];
  for(let n=0;n<N;n++){const w=[gauss(),gauss(),gauss(),gauss(),gauss(),gauss(),gauss(),gauss(),gauss()],sh=gauss()*HEAD,da=gauss()*12,ds=gauss()*3;
    const up=Array.from({length:36},(_,k)=>{const p=k/4,i=p|0,t=p-i,q=L.mod(k-sh/10,36),a=q|0,u=q-a;return f.up[a]*(1-u)+f.up[(a+1)%36]*u+BLUR*1.25*(w[i]*(1-t)+w[(i+1)%9]*t)});
    let best=1e9,at=-1;for(const i of zone){const g=set[i];let e=0;for(let k=0;k<36;k++){const d=Math.min(9,Math.abs(g.up[k]-up[k]));e+=d*d}e/=36*BLUR*BLUR*2;
      const sd=(g.deg-f.deg-ds)/4,sl=Math.min(g.deg,f.deg)<4?0:L.turn(g.down,f.down+da)/22;e+=(Math.min(9,sd*sd)+Math.min(9,sl*sl))/4;if(e<best){best=e;at=i}}
    miss.push(Math.hypot(C.cx(at)-x,C.cy(at)-y))}
  miss.sort((a,b)=>a-b);return{hit:miss.filter(m=>m<=300).length/N,mid:miss[N>>1]}}
const fine=(x,y)=>Math.max(Math.abs(x),Math.abs(y))<2250&&!L.coverAt(A,x,y)&&![[40,0],[-40,0],[0,40],[0,-40]].some(([a,b])=>L.coverAt(A,x+a,y+b)&2)&&L.slope(A,x,y,20).deg<26;
const spots=[];for(let n=0;n<4000&&spots.length<170;n++){const x=Math.round((rnd()-.5)*4500),y=Math.round((rnd()-.5)*4500);if(fine(x,y)&&!spots.some(s=>Math.hypot(s.x-x,s.y-y)<180))spots.push({x,y})}
const ev=C.everywhere(),used=[],rounds=[],free=(x,y,d)=>!used.some(u=>Math.hypot(u.x-x,u.y-y)<d);
let tried=0,ok=0;const cold=[];
for(const s of spots){const f=C.look(A,s.x,s.y),r=reader(f,all,ev,s.x,s.y);tried++;if(r.hit>=.75)ok++;const k=C.strike(all,C.clues(A,f,s),ev);cold.push({...s,...r,left:k.left.length/ev.length,n:k.steps.length,relief:Math.max(...f.up)-Math.min(...f.up)})}
for(const s of cold.filter(s=>s.hit>=.75&&s.n>=3&&s.left<.06&&s.relief>7).sort((a,b)=>b.hit-a.hit||a.left-b.left))
  {if(rounds.length>=4)break;if(free(s.x,s.y,900)){used.push(s);rounds.push({area:id,mode:'cold',x:s.x,y:s.y,hit:+s.hit.toFixed(2),mid:Math.round(s.mid)})}}
// staying found: left a named place some minutes ago
const DOT={Summit:1,Lake:1,Gap:1,Reservoir:1,Flat:1,Spring:1,Pillar:1,Cliff:1,Cape:1};
// hilltops that stand clear of everything within 250 m, so areas with few names still have places to start from
const tops=[];for(let i=0;i<C.M*C.M;i++){const x=C.cx(i),y=C.cy(i);if(Math.max(Math.abs(x),Math.abs(y))>2300)continue;let bx=x,by=y,bh=L.height(A,x,y);for(let n=0;n<12;n++){let m=0;for(const[a,b]of[[10,0],[-10,0],[0,10],[0,-10]]){const h=L.height(A,bx+a,by+b);if(h>bh){bh=h;bx+=a;by+=b;m=1;break}}if(!m)break}
  if(tops.some(t=>Math.hypot(t.x-bx,t.y-by)<400))continue;let ok=1,drop=1e9;for(let b=0;b<360;b+=15)for(const r of[60,120,250]){const h=L.height(A,bx+Math.sin(b*Math.PI/180)*r,by+Math.cos(b*Math.PI/180)*r);if(h>=bh)ok=0;if(r===250)drop=Math.min(drop,bh-h)}
  if(ok&&drop>6&&!A.names.some(n=>n[1]==='Summit'&&Math.hypot(n[2]-bx,n[3]-by)<250))tops.push({x:bx,y:by,ft:Math.round(bh/.3048)})}
const starts=A.names.filter(n=>DOT[n[1]]&&Math.max(Math.abs(n[2]),Math.abs(n[3]))<2300&&n[0].length<26).map(n=>({name:n[0],kind:n[1],x:n[2],y:n[3]}));
// nobody strolls off a spire: leave out names that stand on very steep ground
for(let i=starts.length-1;i>=0;i--){const q=starts[i];if(q.kind==='Summit'||q.kind==='Pillar'||q.kind==='Cliff'){let m=0;for(let b=0;b<360;b+=45)m+=L.slope(A,q.x+Math.sin(b*Math.PI/180)*40,q.y+Math.cos(b*Math.PI/180)*40,15).deg/8;if(m>27)starts.splice(i,1)}}
starts.sort(()=>rnd()-.5);if(starts.length<9)for(const t of tops.slice(0,12))starts.push({name:`the ${t.ft.toLocaleString('en-US')} ft hilltop`,kind:'Top',x:t.x,y:t.y});
// stand beside a lake, not in it
for(const s of starts){let d=0;while(L.coverAt(A,s.x,s.y)&2&&d<1500){d+=10;let hit=0;for(let b=0;b<360;b+=15){const X=s.x+Math.sin(b*Math.PI/180)*d,Y=s.y+Math.cos(b*Math.PI/180)*d;if(!(L.coverAt(A,X,Y)&2)){s.x=Math.round(X);s.y=Math.round(Y);hit=1;break}}if(hit)break}}
const found=[];for(const s of starts){const T=C.walk(A,s.x,s.y);for(const p of cold){const d=Math.hypot(p.x-s.x,p.y-s.y),t=T[C.cellOf(p.x,p.y)];if(d<700||d>2400||!(t>12&&t<80))continue;if(t>d/(60)*2.2)continue;
  const m=Math.round(t/5)*5,b=Math.round(L.bearing(s.x,s.y,p.x,p.y)/45)*45%360,z=C.zone(s,T,m,b);if(z.length<60||!z.includes(C.cellOf(p.x,p.y)))continue;found.push({p,s,m,b,z})}}
for(let i=found.length-1;i>0;i--){const j=rnd()*(i+1)|0;[found[i],found[j]]=[found[j],found[i]]}
const quota={found:4,cloud:2},from={};
for(const f of found){const mode=quota.found>0&&(quota.found>=quota.cloud*2||!quota.cloud)?'found':quota.cloud>0?'cloud':'found';if(!quota[mode])break;if(!free(f.p.x,f.p.y,600)||(from[f.s.name]||0)>=1)continue;
  const set=mode==='cloud'?mist:all,F=C.look(A,f.p.x,f.p.y,mode==='cloud'?350:undefined),r=reader(F,set,f.z,f.p.x,f.p.y),near=.7;
  const k=C.strike(set,C.clues(A,F,{...f.p,cloud:mode==='cloud'?350:0}),f.z);
  if(r.hit<near||k.steps.length<2||(mode==='cloud'&&F.form==='side'&&F.deg<8))continue;
  used.push(f.p);from[f.s.name]=1;quota[mode]--;rounds.push({area:id,mode,x:f.p.x,y:f.p.y,hit:+r.hit.toFixed(2),mid:Math.round(r.mid),from:f.s,mins:f.m,b:f.b})}
if(process.env.BLUR||process.env.HEAD){console.log(id,process.env.BLUR||"",process.env.HEAD||"",Math.round(100*ok/tried));process.exit()}
fs.writeFileSync(`${__dirname}/../results/rounds-${id}.json`,JSON.stringify({id,tried,ok,tops,rounds}));
console.log(id,'places tried',tried,'found by the blunt reader 3 in 4 times',ok,'| rounds',rounds.map(r=>r.mode[0]+r.hit).join(' '),'starts',starts.length,'tops',tops.length);
