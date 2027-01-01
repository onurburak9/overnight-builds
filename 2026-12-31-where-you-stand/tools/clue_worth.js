// Over many open places in every area: how much of the 5 km square does each kind of clue leave, on its own and in turn?
// Usage: node clue_worth.js <area>  -> one JSON line
const {load}=require('./load.js'),L=require('../land.js'),C=require('../clues.js');const id=process.argv[2],A=load(id),all=C.survey(A),ev=C.everywhere();let s=99;const rnd=()=>(s=(s*48271)%2147483647)/2147483647;
const by={},end=[],bad=[];let n=0;while(n<150){const x=(rnd()-.5)*4600,y=(rnd()-.5)*4600;if(L.coverAt(A,x,y)&2)continue;n++;const f=C.look(A,x,y),list=C.clues(A,f,{x,y});for(const c of list){if(!c.keep(f))bad.push(c.kind);const k=c.kind==='form'?'form '+c.form:c.kind;(by[k]||=[]).push(ev.filter(i=>c.keep(all[i])).length/ev.length)}end.push(C.strike(all,list,ev).left.length/ev.length)}
console.log(JSON.stringify({id,n,by,end,bad}));
