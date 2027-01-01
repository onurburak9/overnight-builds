// Writes places and skylines for the Python check.
const {load,ids}=require('../tools/load.js'),L=require('../land.js');let s=7;const rnd=()=>(s=(s*16807)%2147483647)/2147483647;
const out=[];for(const id of ids){const A=load(id);for(let i=0;i<8;i++){const x=(rnd()-.5)*5000,y=(rnd()-.5)*5000,k=L.skyline(A,x,y,72);
 out.push({id,x,y,h:L.height(A,x,y),up:[...k.up],sum:A.names.filter(n=>n[1]=='Summit'&&Math.hypot(n[2]-x,n[3]-y)>300).slice(0,40).map(n=>({x:n[2],y:n[3],b:L.bearing(x,y,n[2],n[3]),see:L.seen(A,x,y,n[2],n[3],3)}))})}}
process.stdout.write(JSON.stringify(out));
