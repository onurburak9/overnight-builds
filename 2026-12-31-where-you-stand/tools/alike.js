// Which rounds have a twin: a place far away that a person could take for the right one? Usage: node alike.js <area> -> results/alike-<area>.json
// The blunt reader of build_rounds.js tries each round 16 times, with the compass and without it (then every way of turning the view is allowed).
const fs=require('fs'),{load}=require('./load.js'),L=require('../land.js'),C=require('../clues.js');
const id=process.argv[2],A=load(id),B=JSON.parse(fs.readFileSync(`${__dirname}/../results/rounds-${id}.json`));let seed=[...id].reduce((a,c)=>a*37+c.charCodeAt(0)|0,9)>>>0;
const rnd=()=>{seed=seed+0x6D2B79F5|0;let t=Math.imul(seed^seed>>>15,1|seed);t=t+Math.imul(t^t>>>7,61|t)^t;return((t^t>>>14)>>>0)/4294967296},gauss=()=>Math.sqrt(-2*Math.log(1-rnd()))*Math.cos(2*Math.PI*rnd());
const all=C.survey(A),mist=C.survey(A,350),N=16,BLUR=1.5,out={};
// trees give a place away too, so only open ground with about as much woodland around it can be taken for the round's place
const wood=(x,y)=>{let n=0,k=0;for(const r of [40,90,150,230])for(let b=0;b<360;b+=24){k++;n+=L.coverAt(A,x+Math.sin(b*Math.PI/180)*r,y+Math.cos(b*Math.PI/180)*r)&1}return n/k},W=Float32Array.from({length:C.M*C.M},(_,i)=>wood(C.cx(i),C.cy(i)));
const see=f=>{const w=Array.from({length:9},gauss),sh=gauss()*5;return{deg:f.deg+gauss()*3,down:f.down+gauss()*12,up:Float64Array.from({length:36},(_,k)=>{const p=k/4,i=p|0,t=p-i,q=L.mod(k-sh/10,36),a=q|0,u=q-a;return f.up[a]*(1-u)+f.up[(a+1)%36]*u+BLUR*1.25*(w[i]*(1-t)+w[(i+1)%9]*t)})}};
// how badly a place fits what was seen, the view turned by r tens of degrees; stops early once worse than `stop`
function off(g,s,r,stop){const sd=(g.deg-s.deg)/4,sl=Math.min(g.deg,s.deg)<4?0:L.turn(g.down,s.down+r*10)/22;let e=(Math.min(9,sd*sd)+Math.min(9,sl*sl))/4;if(e>=stop)return e;const k2=1/(36*BLUR*BLUR*2);for(let k=0;k<36;k++){const d=g.up[k]-s.up[(k-r+36)%36],q=d*d;e+=(q<81?q:81)*k2;if(e>=stop)return e}return e}
B.rounds.forEach((r,n)=>{const cloud=r.mode==='cloud',set=cloud?mist:all,f=C.look(A,r.x,r.y,cloud?350:undefined),z=(r.mode==='cold'?C.everywhere():C.zone(r.from,C.walk(A,r.from.x,r.from.y),r.mins,r.b)).filter(i=>{const w=W[i],v=wood(r.x,r.y);return Math.hypot(C.cx(i)-r.x,C.cy(i)-r.y)<100||Math.abs(w-v)<.2&&!L.coverAt(A,C.cx(i),C.cy(i))}),o={mode:r.mode};
  for(const[name,turns]of[['compass',[0]],['none',Array.from({length:36},(_,k)=>k)]]){const miss=[],twins=[];
    for(let t=0;t<N;t++){const s=see(f);let best=1e9,at=-1;for(const i of z)for(const r of turns){const e=off(set[i],s,r,best);if(e<best){best=e;at=i}}const X=C.cx(at),Y=C.cy(at),m=Math.hypot(X-r.x,Y-r.y);miss.push(m);if(m>500)twins.push([X,Y])}
    o[name]={hit:miss.filter(m=>m<=300).length/N,far:twins.length/N,twin:twins[0]&&{x:twins[0][0],y:twins[0][1],d:Math.round(Math.hypot(twins[0][0]-r.x,twins[0][1]-r.y))}}}
  // the best look-alike without any blur: the place over 500 m away that fits best, however the view is turned
  const s={deg:f.deg,down:f.down,up:f.up};let best=1e9;for(const i of z){if(Math.hypot(C.cx(i)-r.x,C.cy(i)-r.y)<=500)continue;for(let t=0;t<36;t++){const e=off(set[i],s,t,best);if(e<best){best=e;o.best={x:C.cx(i),y:C.cy(i),turn:t>18?t*10-360:t*10,fit:+e.toFixed(2)}}}}
  out[`${id}-${n+1}`]=o});
fs.writeFileSync(`${__dirname}/../results/alike-${id}.json`,JSON.stringify(out));
