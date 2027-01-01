// Questions are fair: shapes are what they say by a second measure, and the wrong views differ from the right one. node drill_check.js
const {load,ids}=require('../tools/load.js'),L=require('../land.js'),C=require('../clues.js'),Q=require('../drill.js');let s=3;const rnd=()=>(s=(s*48271)%2147483647)/2147483647;let n=0,bad=0,none={};const t0=Date.now();
for(const id of ids){const A=load(id);for(let k=0;k<12;k++){const q=Q.viewQuestion(A,rnd);if(!q){none.view=(none.view||0)+1;continue}n++;q.options.forEach((o,i)=>{if(i!==q.right&&Q.apart(o.s,q.options[q.right].s)<=6)bad++})}
 for(const w of Object.keys(Q.SHAPE))for(let k=0;k<6;k++){const q=Q.shapeQuestion(A,rnd,w);if(!q){none[w]=(none[w]||0)+1;continue}n++;
  // second measure: heights 150 m away across the slope and along it, straight from the grid
  const h=(b,d=150)=>L.height(A,q.x+Math.sin(b*Math.PI/180)*d,q.y+Math.cos(b*Math.PI/180)*d)-L.height(A,q.x,q.y),g=L.slope(A,q.x,q.y,40),c=(h(g.down+90)+h(g.down-90))/2;
  const ok={spur:c<-9,draw:c>9,side:Math.abs(c)<9,top:[0,60,120,180,240,300].filter(b=>h(b)<0).length>=5,saddle:(()=>{const v=Array.from({length:24},(_,i)=>h(i*15));let f=0;v.forEach((a,i)=>{if((a>0)!==(v[(i+1)%24]>0))f++});return f>=4})()}[w];if(!ok){bad++;console.log('odd',id,w,c.toFixed(1))}}}
console.log(n,'questions',bad,'bad; none found:',JSON.stringify(none),Date.now()-t0,'ms');process.exit(bad?1:0);
