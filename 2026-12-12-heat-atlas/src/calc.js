// Heat Atlas math. Pure functions, no DOM.
(function(root){
const D=(typeof module!=='undefined')?require('./data.js'):root;
// Find the pepper an ingredient name refers to: the longest alias contained in the name wins.
// Names are lower-cased, accents and apostrophes removed, hyphens read as spaces; an alias may take a plural s/es.
const norm=t=>String(t||'').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'').replace(/['\u2019]/g,'').replace(/[^a-z0-9]+/g,' ').trim();
function matchPepper(name,peppers){
 peppers=peppers||D.PEPPERS;
 const n=' '+norm(name)+' ';
 let best=null,len=0;
 for(const p of peppers)for(const a0 of p.alias){
  const a=norm(a0);if(!a)continue;
  const re=new RegExp('(^|[^a-z0-9])'+a.replace(/[.*+?^${}()|[\]\\]/g,'\\$&')+'(e?s)?([^a-z0-9]|$)');
  if(a.length>len&&re.test(n)){best=p;len=a.length}
 }
 return best;
}
// The form named in an ingredient: dried words win, then wet ones; otherwise the pepper's usual form.
function formFromName(name,p){
 const n=' '+norm(name)+' ';
 if(/ (dried|dry|flakes?|powder|ground|crushed|smoked dried) /.test(n))return'dried';
 if(p&&p.id==='amarillo'&&/ mirasol /.test(n))return'dried'; // aji mirasol is the dried aji amarillo
 if(/ (adobo|canned|pickled|fresh|frozen|roasted) /.test(n))return'fresh';
 return p?p.form:'fresh';
}
// items: [{grams, pepperId?, form?}] where non-pepper items have no pepperId.
// extra: grams of salt, vinegar, water that dilute the sauce.
// Returns {lo, hi, total, parts:[{id,grams,lo,hi,shareLo,shareHi}]}.
// Estimate: sauce SHU (as eaten) = sum(grams_i x dryFraction_i x SHU_i) / total grams.
function estimate(items,extra,opt){
 opt=opt||{};const dry=Object.assign({},D.DRY_FRACTION,opt.dry||{});
 const byId=Object.fromEntries(D.PEPPERS.map(p=>[p.id,p]));
 let total=0,lo=0,hi=0;const parts=[];
 for(const it of items){
  const g=Math.min(1e6,Math.max(0,+it.grams||0));total+=g;
  const p=it.pepperId&&byId[it.pepperId];if(!p)continue;
  const fm=it.form||p.form,f=(dry[fm]??dry.fresh)*((opt.scale&&opt.scale[p.id])||1); // opt.scale: per-pepper multiplier on the listed SHU, fresh or dried, e.g. habanero at its own bottle fit (it corrects the pepper's range, so dried pods keep the same ratio to fresh)
  const l=g*f*p.lo,h=g*f*p.hi;lo+=l;hi+=h;const q=parts.find(x=>x.id===p.id);if(q){q.grams+=g;q.lo+=l;q.hi+=h}else parts.push({id:p.id,grams:g,lo:l,hi:h});
 }
 for(const k of ['salt','vinegar','water'])total+=Math.min(1e6,Math.max(0,+(extra&&extra[k])||0));
 if(total<=0)return{lo:0,hi:0,total:0,parts:[]};
 for(const x of parts){x.shareHi=hi?x.hi/hi:0;x.shareLo=lo?x.lo/lo:x.shareHi}
 const k=opt.strained?D.STRAIN_KEEP:1;
 return{lo:k*lo/total,hi:k*hi/total,total,parts};
}
// Turn a Hot Sauce Tracker recipe into estimator input. Salt follows the tracker: (produce + water) x salt% .
// For a brine batch most of the water is drained, so water does not count toward the sauce.
// A number from a tracker field: 40, '40' and '40 g' read as 40; anything else as 0.
const num=v=>typeof v==='string'?(parseFloat(v.replace(',','.'))||0):(+v||0);
function fromTrackerRecipe(r){
 const ing=(r.ingredients||[]).map(i=>{const nm=String(i&&i.name||'').slice(0,80),p=matchPepper(nm);return{name:nm,grams:Math.min(1e6,Math.max(0,num(i&&i.grams))),pepperId:p?p.id:null,form:formFromName(nm,p)}});
 const produce=ing.reduce((s,i)=>s+i.grams,0),water=Math.min(1e6,Math.max(0,+r.waterG||0));
 const salt=(r.method==='brine'?produce:produce+water)*(+r.saltPct||0)/100; // brine: the salt water is poured off
 return{name:String(r.name||'Recipe').slice(0,120),items:ing,extra:{salt:Math.max(0,salt||0),vinegar:Math.max(0,+r.vinegarMl||0),water:r.method==='brine'?0:Math.max(0,water||0)},
  unmatched:ing.filter(i=>!i.pepperId).map(i=>i.name)};
}
// Where a band sits among reference sauces: sauces whose middle falls inside [lo, hi], else the nearest below and above.
function between(lo,hi,sauces){
 if(hi===undefined)hi=lo;
 sauces=(sauces||D.SAUCES).map(s=>({...s,mid:Math.sqrt(Math.max(1,s.lo)*Math.max(1,s.hi))})).sort((a,b)=>a.mid-b.mid);
 const inside=sauces.filter(s=>s.mid>=lo&&s.mid<=hi);
 let below=null,above=null;
 for(const s of sauces){if(s.mid<lo)below=s;else if(s.mid>hi&&!above)above=s}
 return{inside,below,above};
}
// Grams of one pepper to add so the sauce's middle estimate reaches a target SHU.
// Solves (C + g*f*S) / (T + g) = X for g, with C the current capsaicin sum (middle), T total grams, S the pepper's middle SHU.
// Returns 0 when the sauce is already at or above the target, Infinity when the pepper can't get there (f*S <= X).
function gramsToTarget(items,extra,pepperId,target,opt){
 const p=D.PEPPERS.find(q=>q.id===pepperId);if(!p||!(target>0))return NaN;
 const e=estimate(items,extra,opt),mid=Math.sqrt(Math.max(1,e.lo)*Math.max(1,e.hi));
 if(e.parts.length&&mid>=target)return 0;
 const dry=Object.assign({},D.DRY_FRACTION,(opt&&opt.dry)||{}),f=(dry[p.form]??dry.fresh)*((opt&&opt.scale&&opt.scale[p.id])||1);
 const S=Math.sqrt(Math.max(1,p.lo)*Math.max(1,p.hi)),C=e.parts.length?mid*e.total:0,T=e.total;
 if(!(T>0))return NaN; // nothing in the jar yet
 const k=(opt&&opt.strained)?D.STRAIN_KEEP:1;
 if(!e.parts.length&&k*f*S<=target)return Infinity;
 const g0=k*f*S>target?Math.max(0,(target*T-C)/(k*f*S-target)):1;
 // The shown middle is the geometric mean of the summed low and high, so the linear answer can overshoot a little. Bisect on the real middle.
 const midAt=g=>{const x=estimate(items.concat([{grams:g,pepperId:p.id}]),extra,opt);return Math.sqrt(Math.max(1,x.lo)*Math.max(1,x.hi))};
 let lo=0,hi=Math.max(g0,1e-6);for(let i=0;i<60&&midAt(hi)<target;i++)hi*=2;
 if(midAt(hi)<target)return Infinity; // even a huge amount doesn't get there
 for(let i=0;i<60;i++){const m=(lo+hi)/2;if(midAt(m)<target)lo=m;else hi=m}
 return hi;
}
// Grams of a no-heat base (carrot, bell pepper, water, vinegar) to blend in so the sauce's middle estimate falls to a target.
// Adding g grams of filler scales low and high by T/(T+g), so the middle does too: g = T x (middle/target - 1).
// That's exact unless the summed low is under 1 SHU (the middle clamps it to 1); then it bisects on the real middle.
// Returns 0 when the sauce is already at or below the target, Infinity when no amount gets there, NaN when there's nothing in the jar or no target.
function gramsToDilute(items,extra,target,opt){
 if(!(target>0))return NaN;const e=estimate(items,extra,opt);if(!(e.total>0))return NaN;
 const m=x=>Math.sqrt(Math.max(1,x.lo)*Math.max(1,x.hi)),mid=m(e);if(!e.parts.length||mid<=target)return 0;
 const g0=e.total*(mid/target-1),midAt=g=>m(estimate(items.concat([{grams:g}]),extra,opt));
 if(Math.abs(midAt(g0)/target-1)<1e-9)return g0;
 if(target<=1)return Infinity; // the middle never reads under 1 SHU
 let lo=0,hi=g0;for(let i=0;i<60&&midAt(hi)>target;i++)hi*=2;if(midAt(hi)>target)return Infinity;for(let i=0;i<80;i++){const q=(lo+hi)/2;if(midAt(q)>target)lo=q;else hi=q}
 return hi;
}
// For the next batch: grams less of one pepper (everything else kept) so the middle estimate falls to a target.
// Every row of that pepper shrinks by the same share, so a fresh row and a powder row of it are cut alike.
// Bisects on the real middle. Returns 0 when already at or below, Infinity when leaving that pepper out entirely isn't enough,
// NaN when the pepper isn't in the recipe or there's no target.
function gramsToCut(items,extra,pepperId,target,opt){
 if(!(target>0))return NaN;const have=items.filter(i=>i.pepperId===pepperId).reduce((a,i)=>a+Math.max(0,+i.grams||0),0);if(!(have>0))return NaN;
 const midAt=c=>{const k=1-c/have,it=items.map(i=>i.pepperId!==pepperId?i:{...i,grams:Math.max(0,+i.grams||0)*k});const e=estimate(it,extra,opt);return e.parts.length&&e.hi>0?Math.sqrt(Math.max(1,e.lo)*Math.max(1,e.hi)):0};
 if(midAt(0)<=target)return 0;if(midAt(have)>target)return Infinity;
 let lo=0,hi=have;for(let i=0;i<60;i++){const m=(lo+hi)/2;if(midAt(m)>target)lo=m;else hi=m}
 return hi;
}
// Swap one pepper for another and keep the heat: grams of toId that, in place of every fromId row, give the same middle estimate.
// Other rows stay as they are. Bisects on the real middle. Returns NaN when fromId isn't in the recipe, Infinity when no amount of toId
// is hot enough, and 0 when the recipe is as hot or hotter with fromId left out entirely.
function swapGrams(items,extra,fromId,toId,opt){
 const to=D.PEPPERS.find(q=>q.id===toId);if(!to||!items.some(i=>i.pepperId===fromId&&+i.grams>0))return NaN;
 const m=x=>x.parts.length&&x.hi>0?Math.sqrt(Math.max(1,x.lo)*Math.max(1,x.hi)):0;
 const target=m(estimate(items,extra,opt));if(!(target>0))return NaN;
 const rest=items.filter(i=>i.pepperId!==fromId),midAt=g=>m(estimate(rest.concat([{grams:g,pepperId:toId,form:to.form}]),extra,opt));
 if(midAt(0)>=target)return 0;
 let lo=0,hi=1;for(let i=0;i<40&&midAt(hi)<target;i++)hi*=2;if(midAt(hi)<target)return Infinity;
 for(let i=0;i<80;i++){const q=(lo+hi)/2;if(midAt(q)<target)lo=q;else hi=q}
 return hi;
}
// A 1 to 5 heat level for the tracker's heat field, set by where bottles fall (middle SHU as eaten):
// 1 under 1,000 (Frank's, Texas Pete, Valentina), 2 to 3,300 (Cholula, Sriracha, Crystal, Tapatío),
// 3 to 20,000 (Tabasco, Tabasco Habanero, El Yucateco), 4 to 100,000 (Tabasco Scorpion, Dawson's), 5 above (Da Bomb).
const HEAT_BANDS=[1000,3300,20000,100000];
function heatLevel(mid){if(!(mid>0))return 0;let l=1;for(const b of HEAT_BANDS)if(mid>=b)l++;return l}
// Leave one out: for each bottle, fit the factor on the others (their median, so one outlier like Frank's
// doesn't pull it) and say how many times off the model would read that bottle. off>1 means the model reads
// the bottle hotter than published by that many times; off<1 means milder. Needs at least two fits.
function median(a){const b=[...a].sort((x,y)=>x-y),n=b.length;return n?(n%2?b[(n-1)/2]:(b[n/2-1]+b[n/2])/2):NaN}
// groups (optional, same length): fit each bottle only on the others in its group, or on all others if it is alone.
function leaveOneOut(fits,groups){if(!(fits.length>=2))return[];return fits.map((f,i)=>{let others=fits.filter((_,j)=>j!==i&&(!groups||groups[j]===groups[i]));if(!others.length)others=fits.filter((_,j)=>j!==i);const k=median(others);return{fit:f,factor:k,off:k/f,times:Math.max(k/f,f/k)}})}
const geo=(lo,hi)=>Math.sqrt(Math.max(1,lo)*Math.max(1,hi));
const api={leaveOneOut,median,swapGrams,HEAT_BANDS,heatLevel,gramsToTarget,gramsToDilute,gramsToCut,matchPepper,formFromName,estimate,fromTrackerRecipe,between,geo,norm};
if(typeof module!=='undefined')module.exports=api;else Object.assign(root,api);
})(typeof window!=='undefined'?window:globalThis);
