{
const $=id=>document.getElementById(id);
const esc=s=>String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fmt=v=>v>=1e6?(v/1e6).toFixed(v>=1e7?0:2).replace(/\.?0+$/,'')+'M':Math.round(v).toLocaleString('en-US');
const SP={annuum:['C. annuum','--an'],baccatum:['C. baccatum','--ba'],chinense:['C. chinense','--ch'],frutescens:['C. frutescens','--fr'],pubescens:['C. pubescens','--pu']};
const MAX=Math.log10(4e6);
const x=v=>Math.log10(Math.max(1,v))/MAX*100;
const peppers=[...PEPPERS].sort((a,b)=>geo(a.lo,a.hi)-geo(b.lo,b.hi)||a.name.localeCompare(b.name));
const byId=Object.fromEntries(PEPPERS.map(p=>[p.id,p]));
const jal=byId.jalapeno;
let on=new Set(Object.keys(SP)),sel='habanero',mode='listed',lastEst=null;
let strained=document.getElementById('strain').checked; // straining out skins and seeds keeps about STRAIN_KEEP of the heat
let cal=0.6; // fresh-pod factor: 0.6 fits Huy Fong Sriracha's label (82.3% red jalapeño, 2,200 SHU); 0.10 is the scale's dry-mass definition
const fac=p=>(p.form==='dried'?DRY_FRACTION.dried:cal)*((opts().scale||{})[p.id]||1); // opts() adds the habanero box's per-pepper scale
const val=(p,v)=>mode==='eaten'?v*fac(p):v;

$('filters').innerHTML=`<button type="button" class="chip" data-sp="all">All</button>`+Object.entries(SP).map(([k,[l,c]])=>`<button type="button" class="chip" aria-pressed="true" data-sp="${k}"><span class="dot" style="background:var(${c})"></span>${l}</button>`).join('');
$('filters').addEventListener('click',e=>{const b=e.target.closest('button');if(!b)return;const k=b.dataset.sp;
 if(k==='all')on=new Set(Object.keys(SP));else if(on.has(k))on.delete(k);else on.add(k);
 for(const c of $('filters').children)if(c.dataset.sp!=='all')c.setAttribute('aria-pressed',on.has(c.dataset.sp));drawRows()});
$('q').addEventListener('input',drawRows);
$('axis').innerHTML=[[1,'0'],[10,'10'],[100,'100'],[1e3,'1k'],[1e4,'10k'],[1e5,'100k'],[1e6,'1M']].map(([v,t])=>`<span style="left:${x(v)}%">${t}</span>`).join('');
const ticks=[10,100,1e3,1e4,1e5,1e6].map(v=>`<b style="left:${x(v)}%"></b>`).join('');

function drawRows(){
 $('lnote').textContent=mode==='eaten'?`Heat per gram as you would eat it: fresh pods at ${cal===0.6?'0.6':'a tenth'} of their listed SHU, dried ones at 90%${habsep&&cal===0.6?`, habanero-type peppers at ×${habFit().toFixed(2)} in place of ×0.6, dried pods scaled alike`:''}.`+' Dashed lines are bottled sauces; the red band is your sauce from the estimator below.':'Bars run from each pepper\'s low to high published SHU, measured on dry pepper. Switch to As eaten to put fresh pods, bottled sauces and your own sauce on one scale.';
 const q=$('q').value.trim().toLowerCase();
 const list=peppers.filter(p=>on.has(p.species)&&(!q||(p.name+' '+p.origin+' '+p.flavor).toLowerCase().includes(q)));
 $('count').textContent=`${list.length} of ${PEPPERS.length} peppers`;
 $('rows').innerHTML=list.map(p=>{const l=x(val(p,p.lo)),w=Math.max(0,x(val(p,p.hi))-l);
  return`<div class="row${p.id===sel?' sel':''}" tabindex="${p.id===sel||(!list.some(q=>q.id===sel)&&p===list[0])?0:-1}" role="button" data-id="${p.id}" aria-label="${esc(p.name)}, ${mode==='eaten'?fmt(p.lo*fac(p))+' to '+fmt(p.hi*fac(p))+' SHU per gram as eaten':fmt(p.lo)+' to '+fmt(p.hi)+' SHU'}"><span class="nm">${esc(p.name)}</span><span class="tr">${ticks}<i style="left:${l}%;width:${w}%;background:var(${SP[p.species][1]})"></i></span></div>`}).join('')||'<p class="small">No pepper matches. Clear the search or turn a species back on.</p>';
}
function drawOverlay(){
 if(mode!=='eaten'){$('ov').innerHTML='';return}
 const ss=[...SAUCES].sort((a,b)=>geo(a.lo,a.hi)-geo(b.lo,b.hi));
 $('ov').innerHTML=(lastEst&&lastEst.parts.length?`<div class="yb" style="left:${x(lastEst.lo)}%;width:${Math.max(.5,x(lastEst.hi)-x(lastEst.lo))}%"><span>Your sauce</span></div>`:'')+ss.filter(s=>['valentina','sriracha','tabascohab'].includes(s.id)).map(s=>`<div class="sm" style="left:${x(geo(s.lo,s.hi))}%"><span>${esc(s.name)}</span></div>`).join('');
}
for(const[id,m]of[['mlisted','listed'],['meaten','eaten']])$(id).addEventListener('click',()=>{mode=m;$('mlisted').setAttribute('aria-pressed',m==='listed');$('meaten').setAttribute('aria-pressed',m==='eaten');drawRows();drawOverlay()});
$('rows').addEventListener('mouseover',e=>{const r=e.target.closest('.row');if(r&&r.dataset.id!==sel&&matchMedia('(hover: hover)').matches)pick(r.dataset.id)});
$('rows').addEventListener('click',e=>{const r=e.target.closest('.row');if(r)pick(r.dataset.id,true)});
$('rows').addEventListener('keydown',e=>{const r=e.target.closest('.row');if(!r)return;
 if(e.key==='Enter'||e.key===' '){e.preventDefault();pick(r.dataset.id)}
 if(e.key==='ArrowDown'||e.key==='ArrowUp'){e.preventDefault();const n=e.key==='ArrowDown'?r.nextElementSibling:r.previousElementSibling;if(n){n.focus();pick(n.dataset.id)}}});
function pick(id,scroll){sel=id;for(const r of $('rows').children)if(r.classList){r.classList.toggle('sel',r.dataset.id===id);r.tabIndex=r.dataset.id===id?0:-1}drawCard();if(scroll&&matchMedia('(max-width: 860px)').matches)$('card').scrollIntoView({block:'nearest'})}
function drawCard(){
 const p=byId[sel];if(!p)return;const g=geo(p.lo,p.hi),r=g/geo(jal.lo,jal.hi);
 const rel=p.hi===0?'No heat at all':r>=1.5?`About ${r>=10?fmt(Math.round(r)):r.toFixed(1)} times a jalapeño`:r<=0.67?`About ${(1/r)>=10?Math.round(1/r):(1/r).toFixed(1)} times milder than a jalapeño`:'About as hot as a jalapeño';
 $('card').innerHTML=`<p class="small" style="margin:0"><span class="dot" style="background:var(${SP[p.species][1]})"></span><i>${SP[p.species][0]}</i> · ${esc(p.origin)}</p>
 <h3 style="margin:6px 0 2px;font-size:22px">${esc(p.name)}</h3>
 <div class="big">${p.lo===p.hi?fmt(p.lo):fmt(p.lo)+'–'+fmt(p.hi)} SHU</div>
 <p style="margin:4px 0 10px">${rel}. ${esc(p.flavor)}.</p>
 <p class="small" style="margin:0 0 10px">${p.form==='dried'?'Usually sold dried, so a gram carries most of its listed heat.':`At the page's current factor, a fresh pod carries about ${fmt(p.lo*fac(p))}–${fmt(p.hi*fac(p))} SHU per gram as eaten${(opts().scale||{})[p.id]?', read at the habanero bottles\' fit':''}.`}</p>
 <button type="button" id="addp">Add 20 g to my sauce</button>
 <p class="small" style="margin:10px 0 0">Sources: ${p.src.split(' ').map(s=>`<a href="${SOURCES[s].url}">${esc(SOURCES[s].name)}</a>`).join(', ')}${p.src.split(' ').length<2?' (only one source found so far, so treat the range loosely)':''}</p>`;
 $('addp').onclick=()=>{guess=null;cur=-1;dirty=true;rows.push({name:p.name,pepperId:p.id,grams:20,form:p.form,auto:true});drawTable();estimateNow();$('estimator').scrollIntoView({behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'auto':'smooth'})};
}

// ---- estimator ----
let rows=[],extra={salt:0,vinegar:0,water:0};
const popt=id=>'<option value="">Not a pepper</option>'+[...PEPPERS].sort((a,b)=>a.name.localeCompare(b.name)).map(p=>`<option value="${p.id}"${p.id===id?' selected':''}>${esc(p.name)}</option>`).join('');
function drawTable(){
 $('itab').tBodies[0].innerHTML=rows.map((r,i)=>`<tr data-i="${i}"><td><input aria-label="Ingredient name" data-k="name" value="${esc(r.name)}" maxlength="80"></td>
 <td><select aria-label="Pepper" data-k="pepperId">${popt(r.pepperId)}</select>${r.auto&&r.pepperId?'<span class="small" style="display:block">Matched from the name</span>':''}</td>
 <td><input aria-label="Grams" data-k="grams" type="number" min="0" step="1" inputmode="decimal" value="${r.grams}" style="width:6em"></td>
 <td><select aria-label="Form" data-k="form"><option value="fresh"${r.form!=='dried'?' selected':''}>Fresh</option><option value="dried"${r.form==='dried'?' selected':''}>Dried</option></select></td>
 <td><button type="button" class="alt" data-del="${i}" aria-label="Remove ${esc(r.name||'ingredient')}">Remove</button></td></tr>`).join('');
 $('salt').value=+extra.salt.toFixed(1);$('vin').value=extra.vinegar;$('wat').value=extra.water;
}
$('itab').addEventListener('input',e=>{const t=e.target,tr=t.closest('tr');if(!tr)return;guess=null;cur=-1;dirty=true;const r=rows[+tr.dataset.i],k=t.dataset.k;
 if(k==='grams')r.grams=Math.max(0,+t.value||0);else r[k]=t.value;
 if(k==='name'&&(r.auto||!r.pepperId)){const m=matchPepper(t.value);r.pepperId=m?m.id:'';r.auto=!!m;r.form=formFromName(t.value,m);tr.querySelector('[data-k=pepperId]').value=r.pepperId;tr.querySelector('[data-k=form]').value=r.form}
 if(k==='pepperId'||k==='form')r.auto=false;
 {const td=tr.querySelector('[data-k=pepperId]').parentNode,sp=td.querySelector('span');if(sp&&!(r.auto&&r.pepperId))sp.remove();else if(!sp&&r.auto&&r.pepperId)td.insertAdjacentHTML('beforeend','<span class="small" style="display:block">Matched from the name</span>')}
 if(k==='pepperId'&&byId[t.value]){r.form=byId[t.value].form;tr.querySelector('[data-k=form]').value=r.form}
 estimateNow()});
$('itab').addEventListener('change',e=>{if(e.target.tagName==='SELECT')e.target.dispatchEvent(new Event('input',{bubbles:true}))});
$('itab').addEventListener('click',e=>{const d=e.target.closest('[data-del]');if(!d)return;guess=null;cur=-1;dirty=true;rows.splice(+d.dataset.del,1);if(!rows.length){pinName='';dirty=false}drawTable();estimateNow()});
$('add').onclick=()=>{guess=null;cur=-1;dirty=true;rows.push({name:'',pepperId:'',grams:50,form:'fresh'});drawTable();estimateNow();const ins=$('itab').querySelectorAll('[data-k=name]');ins[ins.length-1]?.focus()};
for(const[id,k]of[['salt','salt'],['vin','vinegar'],['wat','water']])$(id).addEventListener('input',e=>{guess=null;cur=-1;dirty=true;extra[k]=Math.max(0,+e.target.value||0);estimateNow()});

const SEED={name:'Red fresno and carrot',method:'mash',heat:3,saltPct:2.5,waterG:0,vinegarMl:60,ingredients:[{name:'Red fresno chiles',grams:280},{name:'Habanero (orange or red)',grams:40},{name:'Carrot',grams:120},{name:'Garlic',grams:30},{name:'Shallot',grams:30}]};
let guess=null,pinName='',dirty=false;
const names=l=>l.length<=2?l.join(' and '):l.slice(0,-1).join(', ')+' and '+l[l.length-1];
// The estimate on the tracker's 1 to 5 heat field, with bands set by the bottles (calc.HEAT_BANDS), beside the heat the user gave it.
// The bands come from bottle SHU, which fit the ×0.6 factor, so at ×0.1 the page gives no level.
const lvlOf=e=>cal===0.6&&e.parts.length&&e.hi>0?heatLevel(geo(e.lo,e.hi)):0;
function lvl(e){const l=lvlOf(e);if(!l)return'';return guess?(guess===l?`That's a ${l} of 5 on the tracker's heat scale, the same heat you gave it there.`:`By the bottles on this page that's a ${l} of 5; the heat you gave it in the tracker is ${guess}.`):`By the bottles on this page that's a ${l} of 5 on the tracker's heat scale.`}
function place(e){const b=between(e.lo,e.hi);
 if(b.inside.length)return`In the same range as ${names(b.inside.map(s=>s.name))}.`;
 if(b.below&&b.above)return`Hotter than ${b.below.name}, milder than ${b.above.name}.`;
 return b.above?`Milder than every reference sauce here, even ${b.above.name}.`:`Hotter than every reference sauce here, including ${b.below.name}.`}
function loadRecipe(r){const t=fromTrackerRecipe(r);pinName=cur>=0&&!r.name&&r.name!==0?'Recipe '+(cur+1):t.name;dirty=false;const h=Math.round(+r.heat);guess=r.heat!=null&&r.heat!==''&&h>=1&&h<=5?h:null;rows=t.items.map(i=>({name:i.name,pepperId:i.pepperId||'',grams:i.grams,form:i.form,auto:!!i.pepperId}));extra={...t.extra};drawTable();estimateNow()}
$('seed').onclick=()=>{$('ferr').textContent='';cur=-1;$('recipes').selectedIndex=-1;loadRecipe(SEED)};
$('ghost').onclick=()=>{const r=rows.find(r=>r.pepperId==='habanero');if(!r){$('ferr').textContent='No habanero in the list to swap. Load the starter recipe first.';return}
 $('ferr').textContent='';guess=null;cur=-1;dirty=true;r.pepperId='ghost';r.name='Ghost pepper';r.form='fresh';r.auto=true;drawTable();estimateNow()};
let fileRecipes=[];
$('file').addEventListener('change',async e=>{const f=e.target.files[0];e.target.value='';if(!f)return;if(f.size>5e6){$('ferr').textContent=`Couldn't read ${f.name}: that file is over 5 MB.`;return}loadFileData(await f.text(),f.name)});
function loadFileData(text,label){$('ferr').textContent='';
 try{let d=JSON.parse(text);if(Array.isArray(d))d={recipes:d};
  if(!d||!Array.isArray(d.recipes)||!d.recipes.length)throw new Error("it has no recipes list, so it doesn't look like a Hot Sauce Tracker file");
  fileRecipes=d.recipes.filter(r=>r&&Array.isArray(r.ingredients)).slice(0,200);drawBatches();
  if(!fileRecipes.length)throw new Error('none of its recipes has ingredients');
  $('recipes').innerHTML=fileRecipes.map((r,i)=>`<option value="${i}">${esc(String(r.name||'Recipe '+(i+1)).slice(0,120))}</option>`).join('');$('recipes').hidden=fileRecipes.length<2;cur=0;loadRecipe(fileRecipes[0]);
 }catch(err){fileRecipes=[];drawBatches();$('recipes').innerHTML='';$('recipes').hidden=true;$('ferr').textContent=`Couldn't read ${label}: ${err.message}.`}}
$('pasteload').addEventListener('click',()=>{const t=$('paste').value.trim();if(!t){$('ferr').textContent='Paste the JSON first.';return}if(t.length>5e6){$('ferr').textContent='That paste is over 5 MB.';return}loadFileData(t,'the pasted text')});
$('recipes').addEventListener('change',e=>{cur=+e.target.value;loadRecipe(fileRecipes[cur])});
// Every recipe in an opened file, estimated with the current factor and strain setting, hottest first. A tap loads that recipe.
let cur=-1;
function drawBatches(){
 const box=$('batches'),fe=document.activeElement,had=fe&&fe.closest&&fe.closest('#blist .b')?fe.dataset.i:null;if(fileRecipes.length<2){box.hidden=true;$('blist').innerHTML='';return}
 const all=fileRecipes.map((r,i)=>{const t=fromTrackerRecipe(r),e=estimate(t.items,t.extra,opts());const h=Math.round(+r.heat);return{i,name:String(r.name||'Recipe '+(i+1)).slice(0,120),e,unm:t.unmatched.length,heat:r.heat!=null&&r.heat!==''&&h>=1&&h<=5?h:null}}).sort((a,b)=>geo(b.e.lo,b.e.hi)-geo(a.e.lo,a.e.hi));
 $('blist').innerHTML=all.map(b=>{const has=b.e.parts.length;return`<button type="button" class="b" data-i="${b.i}" aria-current="${b.i===cur}"><span class="n">${esc(b.name)}</span><span class="t" aria-hidden="true">${has?`<i style="left:${Math.min(98.5,sx(b.e.lo))}%;width:${Math.max(1.5,sx(b.e.hi)-Math.min(98.5,sx(b.e.lo)))}%"></i>`:''}</span><span class="v">${has?fmt(b.e.lo)+'–'+fmt(b.e.hi)+' SHU':'no peppers found'}${lvlOf(b.e)?` · reads ${lvlOf(b.e)}/5`:''}${b.heat?`${lvlOf(b.e)?',':' ·'} your ${b.heat}/5`:''}</span></button>`}).join('');
 // Do the tracker's 1-5 guesses order the recipes the way the estimates do? Count pairs where a hotter estimate has a lower guess.
 const g=all.filter(b=>b.heat&&b.e.parts.length);let off=[];for(let x=0;x<g.length;x++)for(let y=x+1;y<g.length;y++)if(g[x].heat<g[y].heat&&geo(g[x].e.lo,g[x].e.hi)>1.5*geo(g[y].e.lo,g[y].e.hi))off.push([g[x],g[y]]);
 const agree=g.length<3?'':off.length?` Your heat guesses and the estimates disagree on ${off.length===1?'one pair':off.length+' pairs'}: for example ${off[0][0].name} (your ${off[0][0].heat}/5) estimates hotter than ${off[0][1].name} (your ${off[0][1].heat}/5).`:' Your heat guesses rank these recipes the same way the estimates do.';
 const anyUnm=all.some(b=>b.unm);$('bnote').textContent='Same scale as the strip below, 50 to 200,000 SHU as eaten. Tap a recipe to load it.'+agree+(anyUnm?' Some ingredients in these recipes aren\'t matched to a pepper and count as filler.':'');
 box.hidden=false;if(had){const f=$('blist').querySelector(`[data-i="${had}"]`);f&&f.focus()}}
$('blist').addEventListener('click',e=>{const b=e.target.closest('.b');if(!b||!fileRecipes[+b.dataset.i])return;cur=+b.dataset.i;$('recipes').value=String(cur);loadRecipe(fileRecipes[cur])});

const SMIN=Math.log10(50),SMAX=Math.log10(200000);
const sx=v=>Math.min(100,Math.max(0,(Math.log10(Math.max(1,v))-SMIN)/(SMAX-SMIN)*100));
function estimateNow(){
 const e=estimate(rows.filter(r=>r.grams>0).map(r=>({grams:r.grams,pepperId:r.pepperId||null,form:r.form})),extra,opts());
 const hasPep=e.parts.length>0;lastEst=e;drawOverlay();if($('tgt').options.length)drawTarget();if($('swt').options.length)drawSwap();
 if(!rows.length){$('res').textContent='Add ingredients';$('resline').textContent='Or load the starter recipe above.';}
 else if(!hasPep){$('res').textContent='0 SHU';$('resline').textContent='None of these ingredients is a pepper the atlas knows. Pick one in the Pepper column.'}
 else{
  $('res').textContent=`${fmt(e.lo)}–${fmt(e.hi)} SHU`;
  $('resline').textContent=`Estimated heat as eaten, over ${fmt(e.total)} g in the jar. `+(lvl(e)?lvl(e)+' ':'')+place(e)+' '+spoon(e)+habNote(e)+superNote(e)+boxNote(e)}
 // strip
 const ss=[...SAUCES].sort((a,b)=>geo(a.lo,a.hi)-geo(b.lo,b.hi));
 $('strip').innerHTML=(pinA?(()=>{const a=estOf(pinA.rows,pinA.extra);if(!a.parts.length)return'';const l=Math.min(98.4,sx(a.lo));return`<div class="pa" style="left:${l}%;width:${Math.max(.6,sx(a.hi)-l)}%"><b>A</b></div>`})():'')+(hasPep?(e.lo>200000?`<div class="you off" style="left:98.4%;width:1.6%"></div><span class="small offl">Off the scale, past 200,000 →</span>`:`<div class="you" style="left:${Math.min(98.4,sx(e.lo))}%;width:${Math.max(.6,sx(e.hi)-Math.min(98.4,sx(e.lo)))}%"></div>`+((a=>a&&a.hi<=200000?`<div class="altr" title="At the bottles' own fits: ${fmt(a.lo)}–${fmt(a.hi)} SHU" style="left:${Math.min(98.4,sx(Math.max(50,a.lo)))}%;width:${Math.max(.6,sx(Math.max(50,a.hi))-Math.min(98.4,sx(Math.max(50,a.lo))))}%"><b>at bottle fits</b></div>`:'')(altReading(e)))):'')+
  ss.map((s,i)=>{const v=geo(s.lo,s.hi),l=sx(v);const right=l>55;return`<div class="m" style="left:${l}%;height:${18+i*15}px"><span style="top:${4+i*15}px;${right?'left:auto;right:4px':''}">${esc(s.name)}</span></div>`}).join('')+
  [100,1000,10000,100000].map(v=>`<span class="small" style="position:absolute;bottom:0;left:${sx(v)}%;transform:translateX(-50%)">${fmt(v)}</span>`).join('');
 const un=rows.filter(r=>r.grams>0&&!r.pepperId).map(r=>r.name||'unnamed');
 $('unm').textContent=un.length?`Counted as filler, not heat: ${un.join(', ')}. If one of these is a pepper, pick it in the Pepper column.`:'';
 const pct=v=>v<1&&v>0?'<1':String(Math.round(v)),top=hasPep?e.parts.reduce((a,b)=>(a.shareLo+a.shareHi)>=(b.shareLo+b.shareHi)?a:b):null;
 $('shares').innerHTML=hasPep?e.parts.map(p=>{const s=(p.shareLo+p.shareHi)/2*100,m=p.grams/e.total*100;return`<div class="share"><span>${esc(byId[p.id].name)}</span><span class="bars"><i class="h" style="width:${Math.max(1,s)}%"></i><i class="w" style="width:${Math.max(1,m)}%"></i></span><span>${pct(s)}% <span class="small">· ${pct(m)}%</span></span></div>`}).join('')+
  `<p class="small">Red: share of the sauce's capsaicin from each pepper, at the middle of its range. Grey, after the dot: share of the jar's weight.${top&&e.parts.length>1?` ${esc(byId[top.id].name)} is ${pct(top.grams/e.total*100)}% of the jar and about ${pct((top.shareLo+top.shareHi)/2*100)}% of the heat.`:''}</p>`:'<p class="small">Nothing yet.</p>';
 drawBatches();drawPin(e);
}
// A teaspoon (about 5 g) of sauce, in grams of fresh jalapeño at the same factor.
function spoon(e){const j=geo(jal.lo,jal.hi)*cal,g=5*geo(e.lo,e.hi)/j;return g<0.05?'':`A teaspoon has about the heat of ${g<1?g.toFixed(1):g<10?g.toFixed(1).replace(/\.0$/,''):fmt(Math.round(g))} g of fresh jalapeño, roughly ${mg(e.lo/16*0.005)}–${mg(e.hi/15*0.005)} mg of capsaicinoids.`}
// SHU to ppm: Wikipedia gives both x16 and x15, so the range uses /16 at the low end and /15 at the high end. 5 g is a teaspoon.
const mg=v=>v<0.005?'under 0.01':v<0.1?v.toFixed(2):v<10?v.toFixed(1):fmt(Math.round(v));
// Pinned recipe A: its estimate at the time it was pinned, recomputed from its rows when the factor or strain box changes.
let pinA=null;
function estOf(rs,ex){return estimate(rs.filter(r=>r.grams>0).map(r=>({grams:r.grams,pepperId:r.pepperId||null,form:r.form})),ex,opts())}
function drawPin(e){
 $('unpin').hidden=!pinA;if(!pinA){$('cmp').textContent='';return}
 const a=estOf(pinA.rows,pinA.extra);if(!a.parts.length||!e||!e.parts.length){$('cmp').textContent=`A is "${pinA.name}".`;return}
 if(a.hi===0||e.hi===0){$('cmp').textContent=a.hi===0&&e.hi===0?`A ("${pinA.name}") and this recipe both have no heat.`:a.hi===0?`A ("${pinA.name}") has no heat, so there's no ratio to give.`:`This recipe has no heat; A ("${pinA.name}") is ${fmt(a.lo)}–${fmt(a.hi)} SHU.`;return}
 const r=geo(e.lo,e.hi)/geo(a.lo,a.hi);
 $('cmp').textContent=`A ("${pinA.name}") is ${fmt(a.lo)}–${fmt(a.hi)} SHU. This recipe is `+(r>=1.15?`about ${r<9.95?r.toFixed(1):fmt(Math.round(r))} times as hot as A.`:r<=1/1.15?`about ${r>=0.1?Math.round(r*100)+'% as hot as A':'1/'+fmt(Math.round(1/r))+' as hot as A'}.`:'about as hot as A.')+((la,le)=>la&&le&&la!==le?` On the 1 to 5 scale A reads ${la} and this one ${le}.`:'')(lvlOf(a),lvlOf(e))}
$('pin').addEventListener('click',()=>{if(!lastEst||!lastEst.parts.length){$('cmp').textContent='Add a pepper first, then pin.';return}
 pinA={name:((pinName||'Your recipe').slice(0,80)+(dirty?' (edited)':'')),rows:rows.map(r=>({...r})),extra:{...extra}};estimateNow()});
$('unpin').addEventListener('click',()=>{pinA=null;estimateNow()});
// The six peppers with the widest published range (high / low), skipping those with no heat at the low end.
function drawWide(){$('wide').innerHTML=PEPPERS.filter(p=>p.lo>0).map(p=>({p,r:p.hi/p.lo})).sort((a,b)=>b.r-a.r).slice(0,6).map(({p,r})=>`<li><a href="#ladder" data-pick="${p.id}">${esc(p.name)}</a>: ${fmt(p.lo)}–${fmt(p.hi)} SHU, high is ${r<10?r.toFixed(1).replace(/\.0$/,''):Math.round(r)} times the low</li>`).join('')+`<li style="list-style:none">Not counted: ${names(PEPPERS.filter(p=>p.lo===0&&p.hi>0).map(p=>p.name))}, which can have no heat at all.</li>`}
$('wide').addEventListener('click',e=>{const a=e.target.closest('[data-pick]');if(!a)return;e.preventDefault();pick(a.dataset.pick);$('card').scrollIntoView({block:'nearest'})});
function summary(){
 const e=lastEst;if(!e||!e.parts.length)return'';

 const lines=rows.filter(r=>r.grams>0).map(r=>`- ${r.name||'(unnamed)'}: ${r.grams} g${r.pepperId?` (${byId[r.pepperId].name}, ${r.form})`:''}`);
 if(extra.salt)lines.push(`- Salt: ${+extra.salt.toFixed(1)} g`);if(extra.vinegar)lines.push(`- Vinegar: ${extra.vinegar} g`);if(extra.water)lines.push(`- Water kept: ${extra.water} g`);if(strained)lines.push('- Strained: skins and seeds taken out (estimate keeps 3/4 of the heat)');if(habsep&&cal===0.6)lines.push(`- Habanero-type peppers read at the habanero bottles' fit (×${habFit().toFixed(2)}) in place of ×0.6, dried pods scaled the same way`);
 return`Estimated heat: ${fmt(e.lo)}-${fmt(e.hi)} SHU as eaten (Heat Atlas estimate)\n`+(lvl(e)?lvl(e)+' ':'')+place(e)+' '+spoon(e)+habNote(e)+superNote(e)+boxNote(e)+'\n'+lines.join('\n')+($('cmp').textContent&&pinA?'\n'+$('cmp').textContent:'');
}
$('copy').addEventListener('click',async()=>{const t=summary();if(!t){$('copied').textContent='Add a pepper first.';return}
 try{await navigator.clipboard.writeText(t);$('copied').textContent='Copied.'}catch(err){$('copied').textContent="Your browser didn't allow copying here."}});
for(const[id,v]of[['cal6',0.6],['cal1',0.1]])$(id).addEventListener('click',()=>{cal=v;$('cal6').setAttribute('aria-pressed',v===0.6);$('cal1').setAttribute('aria-pressed',v===0.1);$('habsep').disabled=v!==0.6;$('haboff').hidden=v===0.6;drawRows();drawCard();estimateNow()});
// Back-test: bottles whose label gives the pepper share. fit = the factor that puts the model's middle on the published middle.
const BACK=[{sauce:'sriracha',pep:'jalapeno',what:'82.3% red jalapeño (label)'},{sauce:'tabascosauce',pep:'tabasco',what:'19% tabasco pepper (UK label)'},{sauce:'franks',pep:'cayenne',what:'35% aged cayenne (UK label)'},{sauce:'cholula',pep:['arbol','pequin'],what:'5% árbol and pequin (UK label; split not given, read as half each)'},{sauce:'tabascogreen',pep:'jalapeno',what:'30% jalapeño (UK label)'},{sauce:'tabascohab',pep:'habanero',what:'28% habanero and 11.5% original Tabasco (UK label; Tabasco rates it over 7,000)',floor:true,base:{sauce:'tabascosauce',share:0.115}},{sauce:'yucared',pep:'habanero',what:'30% habanero (UK label)'},{sauce:'yucagreen',pep:'habanero',what:'30% habanero (UK label)'},{sauce:'yucacarib',pep:'habanero',what:'28% habanero (Irish label)'},{sauce:'yucajal',pep:'jalapeno',what:'30% jalapeño (UK label; same maker as the three habanero sauces above)'},{sauce:'tabascosriracha',pep:'jalapeno',what:'42.8% red jalapeño (UK label)'},{sauce:'tabascopicante',pep:'jalapeno',what:'35% red jalapeño and a little Tabasco-style chili sauce (Swedish label; that part\'s share isn\'t given)'},{sauce:'tabascoscorpion',pep:'moruga',what:'40% Trinidad Scorpion (EU label; read as Moruga, the type isn\'t named)'}];
// A blend with no split given is read as half and half: average the low ends and the high ends.
const bp=b=>{const l=[].concat(b.pep).map(id=>byId[id]);return{lo:l.reduce((a,p)=>a+p.lo,0)/l.length,hi:l.reduce((a,p)=>a+p.hi,0)/l.length}};
// b.base: another sauce mixed in (Tabasco Habanero holds 11.5% original Tabasco); its heat comes off the published middle first.
const baseShu=b=>{if(!b.base)return 0;const o=SAUCES.find(s=>s.id===b.base.sauce);return b.base.share*geo(o.lo,o.hi)};
function backFit(b){const p=bp(b),sc=SAUCES.find(s=>s.id===b.sauce);return (geo(sc.lo,sc.hi)-baseShu(b))/(sc.share*geo(p.lo,p.hi))}
$('strain').addEventListener('change',e=>{strained=e.target.checked;estimateNow()});
$('habsep').addEventListener('change',e=>{habsep=e.target.checked;drawRows();drawCard();estimateNow()});
function drawBack(){
 $('back').tBodies[0].innerHTML=BACK.map(b=>{const p=bp(b),sc=SAUCES.find(s=>s.id===b.sauce),row=f=>`${fmt(sc.share*f*p.lo+baseShu(b))}–${fmt(sc.share*f*p.hi+baseShu(b))}`;
  return `<tr><td>${esc(sc.name)}</td><td>${esc(b.what)}</td><td>${row(0.1)}</td><td>${row(0.6)}</td><td>${sc.lo===sc.hi?fmt(sc.lo):fmt(sc.lo)+'–'+fmt(sc.hi)}</td><td>×${backFit(b).toFixed(2)}</td></tr>`}).join('');
 const tb=BACK.find(b=>b.sauce==='tabascosauce'),tp=bp(tb),ts=SAUCES.find(x=>x.id===tb.sauce);$('tab6').textContent=`${fmt(ts.share*0.6*tp.lo)}–${fmt(ts.share*0.6*tp.hi)}`;$('tabfit').textContent=`×${backFit(tb).toFixed(2)}`;$('frfit').textContent=`×${backFit(BACK[2]).toFixed(2)}`;$('chfit').textContent=`×${backFit(BACK[3]).toFixed(2)}`;$('tgfit').textContent=`×${backFit(BACK[4]).toFixed(2)}`;$('thfit').textContent=`×${backFit(BACK[5]).toFixed(2)}`;$('yufit').textContent=`×${backFit(BACK[6]).toFixed(2)}`;$('yjfit').textContent=`×${backFit(BACK.find(b=>b.sauce==='yucajal')).toFixed(2)}`;$('scfit').textContent=`×${backFit(BACK.find(b=>b.sauce==='tabascoscorpion')).toFixed(2)}`;$('tsfit').textContent=`×${backFit(BACK.find(b=>b.sauce==='tabascosriracha')).toFixed(2)}`;{const pu=byId.puya,v=SAUCES.find(x=>x.id==='valentina');$('valdry').textContent=`${fmt(0.15*DRY_FRACTION.dried*pu.lo)}–${fmt(0.15*DRY_FRACTION.dried*pu.hi)}`}$('spfit').textContent=`×${backFit(BACK.find(b=>b.sauce==='tabascopicante')).toFixed(2)}`;$('habk').textContent=`×${habFit().toFixed(2)}`;const nonC=BACK.filter(b=>![].concat(b.pep).every(id=>byId[id].species==='chinense')&&b.sauce!=='franks').map(backFit);$('is6').textContent=`×${median(nonC).toFixed(2)}`;$('is6n').textContent=`${nonC.length}`;$('ishab').textContent=`×${habFit().toFixed(2)}`;$('issc').textContent=$('scfit').textContent;$('isfr').textContent=$('frfit').textContent;drawLoo();drawFitPlot()}
// Both habanero bottles fit far below the others. When habanero gives most of a recipe's heat, say what the
// estimate reads with the habanero part at the habanero bottles' fit instead of the factor picked.
let habsep=false;const habFit=()=>median(BACK.filter(b=>b.pep==='habanero').map(backFit));
// Habanero-type peppers: C. chinense with habanero's published range or close to it (100,000 to 400,000). They get the habanero fit too.
const HABTYPE=['habanero','scotchbonnet','datil','fatalii','devilstongue'];
function opts(){if(!(habsep&&cal===0.6))return{dry:{fresh:cal},strained};const k=habFit()/0.6;return{dry:{fresh:cal},strained,scale:Object.fromEntries(HABTYPE.map(id=>[id,k]))}}
function habNote(e){if(cal!==0.6||habsep||!(e.hi>0))return'';const h=e.parts.filter(x=>HABTYPE.includes(x.id)),sl=h.reduce((a,x)=>a+x.shareLo,0),sh=h.reduce((a,x)=>a+x.shareHi,0);
 if((sl+sh)/2<0.25)return'';const hf=median(BACK.filter(b=>b.pep==='habanero').map(backFit)),k=hf/cal,lo=e.lo*(1-sl*(1-k)),hi=e.hi*(1-sh*(1-k));
 return ` Habanero-type peppers give ${shareWords((sl+sh)/2)} of this heat, and the ${['','one','two','three','four','five','six'][BACK.filter(b=>b.pep==='habanero').length]||BACK.filter(b=>b.pep==='habanero').length} habanero bottles fit about ×${hf.toFixed(2)} rather than the page's factor, so with only those peppers read lower it may really sit nearer ${fmt(lo)}–${fmt(hi)} SHU, ${place({lo,hi}).replace(/^./,c=>c.toLowerCase()).replace(/\.$/,'')}.`}
// With the habanero box on, say what the recipe reads at the page's plain x0.6, so both can be compared without toggling.
function boxNote(e){if(!(habsep&&cal===0.6)||!(e.hi>0))return'';const it=curItems(),p=estimate(it,extra,{dry:{fresh:cal},strained});
 if(Math.abs(p.hi/e.hi-1)<0.005)return'';return ` With every pepper at ×0.6 (habanero box off) it reads ${fmt(p.lo)}–${fmt(p.hi)} SHU.`}
// Share in words for the notes: 'most' over half, else 'about N%'.
const shareWords=x=>x>0.55?'most':`about ${Math.round(x*100)}%`;
// Superhots: C. chinense with a published low of 400,000 SHU or more (Red Savina, chocolate habanero, ghost and up). The one
// superhot bottle (Tabasco Scorpion, type not named) fits far below even habanero, so say what the estimate reads at that fit.
// It is a note, not a setting: one bottle is too little to change the number by default.
const SUPER=PEPPERS.filter(p=>p.species==='chinense'&&p.lo>=400000).map(p=>p.id);
const scFit=()=>backFit(BACK.find(b=>b.sauce==='tabascoscorpion'));
const curItems=()=>rows.filter(r=>r.grams>0).map(r=>({grams:r.grams,pepperId:r.pepperId||null,form:r.form}));
const sharesOf=(e,ids)=>{const h=e.parts.filter(x=>ids.includes(x.id));return[h.reduce((a,x)=>a+x.shareLo,0),h.reduce((a,x)=>a+x.shareHi,0)]};
function superNote(e){if(cal!==0.6||!(e.hi>0))return'';
 // The share in words comes from the plain estimate, so it doesn't change when the habanero box is ticked; the reading scales the shown estimate.
 const e0=habsep?estimate(curItems(),extra,{dry:{fresh:cal},strained}):e,[s0l,s0h]=sharesOf(e0,SUPER);if((s0l+s0h)/2<0.25)return'';
 const [sl,sh]=sharesOf(e,SUPER),f=scFit(),k=f/cal,lo=e.lo*(1-sl*(1-k)),hi=e.hi*(1-sh*(1-k));
 let t=` Superhot peppers give ${shareWords((s0l+s0h)/2)} of this heat${habsep?' at the plain ×0.6':''}, and the one superhot bottle on this page (Tabasco Scorpion, scorpion type not named) fits about ×${f.toFixed(2)}, so with only those peppers read lower it may really sit nearer ${fmt(lo)}–${fmt(hi)} SHU, ${place({lo,hi}).replace(/^./,c=>c.toLowerCase()).replace(/\.$/,'')}. That rests on one bottle.`;
 if(!habsep){const [hl,hh]=sharesOf(e,HABTYPE);if((hl+hh)/2>=0.25){const kh=habFit()/cal,cl=e.lo*(1-hl*(1-kh)-sl*(1-k)),ch=e.hi*(1-hh*(1-kh)-sh*(1-k));t+=` With both groups at their bottle fits it would sit nearer ${fmt(cl)}–${fmt(ch)} SHU.`}}
 return t}
// The second reading drawn on the strip: the shown estimate with each group that gets a note (habanero-type with the box off,
// superhots) at its bottles' fit. Same sums as habNote and superNote, so the band and the text agree. null when no note shows.
function altReading(e){if(cal!==0.6||!(e.hi>0))return null;const e0=habsep?estimate(curItems(),extra,{dry:{fresh:cal},strained}):e;
 const [s0l,s0h]=sharesOf(e0,SUPER),sup=(s0l+s0h)/2>=0.25,[hl,hh]=sharesOf(e,HABTYPE),hab=!habsep&&(hl+hh)/2>=0.25;if(!sup&&!hab)return null;
 const [sl,sh]=sharesOf(e,SUPER),ks=scFit()/cal,kh=habFit()/cal;
 return{lo:e.lo*(1-(hab?hl*(1-kh):0)-(sup?sl*(1-ks):0)),hi:e.hi*(1-(hab?hh*(1-kh):0)-(sup?sh*(1-ks):0))}}
// Dot plot of each bottle's fitted factor on a log scale from 0.02 to 2, sorted, with the page's 0.6 and the habanero fit marked.
const FMIN=Math.log10(0.02),FMAX=Math.log10(2),fxp=v=>Math.min(100,Math.max(0,(Math.log10(v)-FMIN)/(FMAX-FMIN)*100));
function drawFitPlot(){const hf=habFit(),items=BACK.map(b=>({b,f:backFit(b),sc:SAUCES.find(s=>s.id===b.sauce)})).sort((x,y)=>x.f-y.f);
 const refs=`<i class="ref" aria-hidden="true" style="left:${fxp(0.6)}%"></i><i class="ref" aria-hidden="true" style="left:${fxp(hf)}%"></i>`;
 $('fitplot').innerHTML=items.map(({b,f,sc})=>{const h=b.pep==='habanero',lab=`${sc.name} fits ×${f.toFixed(2)}${b.floor?' (published figure is a floor, so the real fit may be higher)':''}`;
  return `<div class="fr"><span title="${esc(sc.name)}">${esc(sc.name)}</span><div class="ft">${refs}<i class="dot ${h?'hab':'oth'}" style="left:${fxp(f)}%" title="${esc(lab)}" role="img" aria-label="${esc(lab)}"></i>${b.floor?`<span class="flr" style="left:calc(${fxp(f)}% + 9px)" aria-hidden="true">→</span>`:''}</div></div>`}).join('')
  +`<div class="fr" aria-hidden="true"><span></span><div class="ax">${[0.03,0.1,0.3,1].map(v=>`<span style="left:${fxp(v)}%;top:0">×${v}</span>`).join('')}<span class="rr" style="left:${fxp(0.6)}%;top:16px">page ×0.6</span><span class="rl" style="left:${fxp(hf)}%;top:16px">habanero ×${hf.toFixed(2)}</span></div></div>`}
// Leave one out over the back-test bottles: how many times off the model reads a bottle it wasn't fitted to.
function drawLoo(){const fits=BACK.map(backFit),grp=BACK.map(b=>b.pep==='habanero'?'h':'o'),fixed=fits.map(f=>({fit:f,factor:0.6,off:0.6/f,times:Math.max(0.6/f,f/0.6)})),one=leaveOneOut(fits),two=leaveOneOut(fits,grp),three=leaveOneOut(fits,BACK.map(b=>[].concat(b.pep).every(id=>byId[id].species==='chinense')?'c':'o')),fi=BACK.findIndex(b=>b.sauce==='franks');
 const n=x=>x<10?x.toFixed(1):String(Math.round(x)),word=(x,b)=>x.times<1.05?'on it':`reads ${n(x.times)}× ${x.off>1?'high':'low'}${b.floor?(x.off>1?' (against a floor, so likely less off)':' (against a floor)'):''}`,cell=(x,b)=>`×${x.factor.toFixed(2)}: ${word(x,b)}`;
 $('loo').tBodies[0].innerHTML=BACK.map((b,i)=>`<tr><th scope="row">${esc(SAUCES.find(s=>s.id===b.sauce).name)}</th><td>${cell(fixed[i],b)}</td><td>${cell(one[i],b)}</td><td>${cell(two[i],b)}</td><td>${cell(three[i],b)}</td></tr>`).join('');
 const near=r=>r.filter(x=>Math.round(x.times*10)/10<=1.5).length,worstOK=r=>Math.max(...r.filter((x,i)=>i!==fi).map(x=>x.times));
 $('loosum').textContent=`At the page's fixed ×0.6, ${near(fixed)} of ${fixed.length} land within 1.5 times of the published middle (worst apart from Frank's: ${n(worstOK(fixed))} times off). Fitting one factor on the other bottles, ${near(one)||'none'} ${near(one)===1?'does':'do'} (worst ${n(worstOK(one))} times), since nearly half the bottles (the habanero sauces, Tabasco Scorpion and Frank's) fit low and pull the median down. With habanero apart, ${near(two)} do (worst ${n(worstOK(two))} times), though that mostly fits El Yucateco on El Yucateco. Grouping every pepper of habanero's species (C. chinense, so Tabasco Scorpion too), ${near(three)} do (worst ${n(worstOK(three))} times). Frank's reads ${n(fixed[fi].times)}, ${n(one[fi].times)}, ${n(two[fi].times)} and ${n(three[fi].times)} times high in the four columns.`}

$('tgt').innerHTML=[...SAUCES].sort((a,b)=>geo(a.lo,a.hi)-geo(b.lo,b.hi)).map(s=>`<option value="${s.id}"${s.id==='tabascosauce'?' selected':''}>${esc(s.name)} (${s.lo===s.hi?fmt(s.lo):fmt(s.lo)+'–'+fmt(s.hi)})</option>`).join('');
$('tpep').innerHTML=peppers.filter(p=>p.hi>0).map(p=>`<option value="${p.id}"${p.id==='habanero'?' selected':''}>${esc(p.name)}</option>`).join('');
let tg=0,td=0,sw=null;
$('swt').innerHTML=peppers.filter(p=>p.hi>0).map(p=>`<option value="${p.id}"${p.id==='scotchbonnet'?' selected':''}>${esc(p.name)}</option>`).join('');
// Swap: grams of another pepper that, in place of every row of one pepper in the recipe, keep the middle estimate the same.
let swapped='';
function drawSwap(){const items=rows.filter(r=>r.grams>0).map(r=>({grams:r.grams,pepperId:r.pepperId||null,form:r.form}));
 const inRec=[...new Set(items.filter(i=>i.pepperId).map(i=>i.pepperId))].map(id=>byId[id]).filter(p=>p.hi>0).sort((a,b)=>geo(b.lo,b.hi)-geo(a.lo,a.hi)),was=$('swf').value;
 $('swf').innerHTML=inRec.map(p=>`<option value="${p.id}">${esc(p.name)}</option>`).join('');if(inRec.some(p=>p.id===was))$('swf').value=was;
 sw=null;$('swgo').hidden=true;if(swapped){$('swres').textContent=swapped;swapped='';return}
 const f=byId[$('swf').value],t=byId[$('swt').value];
 if(!f){$('swres').textContent='Add a pepper with some heat to the recipe first.';return}if(!t)return;
 if(f.id===t.id){$('swres').textContent='Pick a different pepper to swap in.';return}
 const mine=items.filter(i=>i.pepperId===f.id),have=mine.reduce((a,i)=>a+i.grams,0),forms=[...new Set(mine.map(i=>i.form||f.form))];
 const what=forms.length>1?forms.map(fm=>`${gr(mine.filter(i=>(i.form||f.form)===fm).reduce((a,i)=>a+i.grams,0))} g ${fm}`).join(' and ')+` ${f.name}`:`${gr(have)} g of ${f.name}`;
 const o=opts(),g=swapGrams(items,extra,f.id,t.id,o);
 if(g===Infinity){$('swres').textContent=`No amount of ${t.name} gets back to this heat in place of the ${what}.`;return}
 if(!(g>0)){$('swres').textContent=g===0?`The recipe is as hot without the ${f.name}, so ${t.name} isn't needed.`:'';return}
 const rg=Math.round(g*10)/10;
 if(rg<0.1){$('swres').textContent=`It would take under 0.1 g of ${t.name} in place of the ${what}, too little to weigh at home.`;return}
 const now=estimate(items,extra,o),nw=estimate(items.filter(i=>i.pepperId!==f.id).concat([{grams:g,pepperId:t.id,form:t.form}]),extra,o);
 sw={from:f.id,to:t.id,g:rg,have,fname:f.name};$('swgo').hidden=false;
 const jar=g>have*1.5?', so the jar gets bigger and the flavor shifts toward it':g<have*0.67?`, so the jar gets about ${gr(have-g)} g lighter (adding that much base back would lower the heat)`:'';
 $('swres').textContent=`Use about ${gr(g)} g of ${t.name} in place of ${what} for about the same heat${jar}.`
  +(Math.abs(nw.lo/now.lo-1)>0.02||Math.abs(nw.hi/now.hi-1)>0.02?` The range would read ${fmt(nw.lo)}–${fmt(nw.hi)} SHU, against ${fmt(now.lo)}–${fmt(now.hi)} now, since the two peppers' published ranges differ in width.`:'')
  +(f.lo===0?` ${f.name}'s range starts at no heat, so this match is rough.`:'')
  +(forms.some(fm=>fm!==t.form)?` Fresh and dried weigh in differently, so this holds at the factor picked now.`:'')
  +(habsep&&cal===0.6&&HABTYPE.includes(f.id)!==HABTYPE.includes(t.id)?` With the habanero box on, only habanero-type peppers are read lower, so this swap leans on that choice.`:'')
  +` ${t.name}: ${t.flavor}.`}
$('swf').addEventListener('change',drawSwap);$('swt').addEventListener('change',drawSwap);
$('swgo').addEventListener('click',()=>{if(!sw)return;const t=byId[sw.to],i=rows.findIndex(r=>r.pepperId===sw.from);guess=null;cur=-1;dirty=true;
 const keep=rows.filter(r=>r.pepperId!==sw.from);keep.splice(Math.max(0,Math.min(i,keep.length)),0,{name:t.name,pepperId:t.id,grams:sw.g,form:t.form,auto:true});rows=keep;
 swapped=`Swapped in ${gr(sw.g)} g of ${t.name} for ${gr(sw.have)} g of ${sw.fname}.`;$('swt').value=sw.from;drawTable();estimateNow();$('swres').focus()});
// For a recipe hotter than the bottle: the next-batch fix, less of the pepper that gives the most heat.
const gr=v=>v<10?v.toFixed(1).replace(/\.0$/,''):fmt(Math.round(v));
function cutLine(items,sc,o,now){const top=now.parts.reduce((a,b)=>(a.shareLo+a.shareHi)>=(b.shareLo+b.shareHi)?a:b),p=byId[top.id],c=gramsToCut(items,extra,top.id,geo(sc.lo,sc.hi),o);
 if(c===Infinity)return` Even leaving out all the ${p.name} wouldn't bring it down to ${sc.name}.`;
 if(!(c>0))return'';const left=top.grams-c;
 return left<0.5?` Or, next batch, leave out the ${p.name}.`:` Or, next batch, use about ${gr(left)} g of ${p.name} instead of ${gr(top.grams)} g (${Math.round(c/top.grams*100)}% less).`}
function drawTarget(){const sc=SAUCES.find(s=>s.id===$('tgt').value),p=byId[$('tpep').value];if(!sc||!p)return;
 const items=rows.filter(r=>r.grams>0).map(r=>({grams:r.grams,pepperId:r.pepperId||null,form:r.form}));
 const o=opts(),now=estimate(items,extra,o),near=now.parts.length&&Math.abs(geo(now.lo,now.hi)/geo(sc.lo,sc.hi)-1)<0.02; // within 2% counts as there already
 const g=!items.length?NaN:near?0:gramsToTarget(items,extra,p.id,geo(sc.lo,sc.hi),o);tg=g;$('tadd').hidden=!(g>0&&isFinite(g));
 const tot=now.total;
 let d=g===0&&!near?gramsToDilute(items,extra,geo(sc.lo,sc.hi),o):0;if(!(d>0&&isFinite(d)))d=0;
 td=Math.round(d*10)/10;$('tdil').hidden=!(td>0);
 const share=tot>0?(d/tot<1?`, about ${Math.max(1,Math.round(d/tot*100))}% of what's in the jar now`:`, ${d/tot<10?(d/tot).toFixed(1).replace(/\.0$/,''):fmt(Math.round(d/tot))} times what's in the jar now`):'';
 $('tres').textContent=!items.length?'Add ingredients with some grams first.'
  :g===0?(d>0?`This recipe is already hotter than ${sc.name}. To bring it down there, blend in about ${gr(d)} g of a base with no heat (carrot, bell pepper, water or vinegar)${share}. That dilutes the salt and acid too, so re-check salt and pH after.`+cutLine(items,sc,o,now):`This recipe is already at about ${sc.name}.`)
  :g===Infinity?`${p.name} alone can't get a sauce that hot.`
  :!isFinite(g)?'Add ingredients with some grams first.'
  :`Add about ${gr(g)} g of ${p.name} to land near ${sc.name}.${tot>0&&g>tot?" That's more than the whole jar now, so a hotter pepper is the easier way there.":''} It's an estimate at the middle of each range.`}
$('tdil').addEventListener('click',()=>{if(!(td>0&&isFinite(td)))return;guess=null;cur=-1;dirty=true;rows.push({name:'No-heat base',pepperId:'',grams:td,form:'fresh',auto:false});drawTable();estimateNow()});
$('tgt').addEventListener('change',drawTarget);$('tpep').addEventListener('change',drawTarget);
$('tadd').addEventListener('click',()=>{const p=byId[$('tpep').value];if(!(tg>0&&isFinite(tg)))return;guess=null;cur=-1;dirty=true;rows.push({name:p.name,pepperId:p.id,grams:Math.round(tg*10)/10,form:p.form,auto:true});drawTable();estimateNow()});
$('srcs').innerHTML=Object.entries(SOURCES).map(([k,s])=>`<li><a href="${s.url}">${esc(s.name)}</a></li>`).join('')+`<li>Reference sauce figures are the makers' or retailers' published numbers as these sources report them (Chili Pepper Madness, Pepper Geek, Tabasco, Wikipedia, HotSauce.com); where two disagree, the range spans both. Pepper shares for the back-test come from the bottles' European labels (Irish Times for Sriracha, Morrisons for Tabasco, Tabasco Green, Cholula and Frank's, Ocado for Tabasco Habanero, Tabasco Sriracha and El Yucateco red, green and jalapeño, Tesco Ireland for El Yucateco Caribbean, Kärkkäinen in Finland for Tabasco Scorpion).</li>`;
$("npep").textContent=PEPPERS.length;drawWide();drawRows();drawCard();loadRecipe(SEED);drawBack();
// Served by the tracker's server.py (at /atlas): load the recipes saved there, so there's nothing to paste.
if(/^https?:$/.test(location.protocol)&&typeof fetch==='function')fetch('api/data',{cache:'no-store',credentials:'same-origin'}).then(r=>r.ok&&r.headers.get('X-Data-Version')&&(r.headers.get('Content-Type')||'').includes('json')?r.text():null).then(t=>{
 if(!t)return;$('backlink').hidden=false;let d;try{d=JSON.parse(t)}catch(e){return}
 if(d&&Array.isArray(d.recipes)&&d.recipes.some(r=>r&&Array.isArray(r.ingredients)&&r.ingredients.length))loadFileData(t,'your tracker recipes')}).catch(()=>{});
}
