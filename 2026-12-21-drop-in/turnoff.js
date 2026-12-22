/* "Would you have turned it off?": eight real leads from last season, one decision each. */
const Turnoff=(()=>{
 const SIZE=8;
 function deal(all,rnd=Math.random){ // a mix: two moments from each quarter of the odds range, shuffled
  const s=[...all].sort((a,b)=>a.p-b.p),q=s.length/4,out=[];
  for(let i=0;i<4;i++){const pool=s.slice(Math.round(i*q),Math.round((i+1)*q));for(let j=0;j<SIZE/4;j++)out.push(pool.splice(Math.floor(rnd()*pool.length),1)[0])}
  for(let i=out.length-1;i>0;i--){const j=Math.floor(rnd()*(i+1));[out[i],out[j]]=[out[j],out[i]]}
  return out}
 function score(ms,kept){ // kept: array of booleans. The odds get to keep exactly as many games as you did.
  const k=kept.filter(Boolean).length,close=ms.filter(m=>m.live).length,you=ms.filter((m,i)=>m.live&&kept[i]).length;
  const top=[...ms].sort((a,b)=>b.p-a.p).slice(0,k);
  return{n:ms.length,k,close,you,missed:close-you,sat:k-you,odds:top.filter(m=>m.live).length}}
 const quarter=l=>{const q=4-Math.floor((l-.001)/12);return `Q${q} ${l-(4-q)*12}:00`};
 function situation(m){const h=m.now[1]>m.now[0],lead=Math.abs(m.now[1]-m.now[0]),up=h?m.h:m.a,fav=m.sp?(m.sp>0?m.h:m.a):null;
  return{up,lead,time:m.left==24?'Halftime':quarter(m.left),fav:fav?`${fav} came in favored by ${Math.abs(m.sp)}.`:'Neither side was favored.'}}
 function outcome(m){const h=m.end[1]>m.end[0],w=h?m.h:m.a,s=situation(m),f=`${w} won ${Math.max(...m.end)}–${Math.min(...m.end)}${m.ot?' in overtime':''}`;
  return m.live?`It got close. ${f}${w!=s.up?', from behind':''}.`:`It wasn't close at the end. ${f}${w!=s.up?', from behind':''}.`}
 function summary(s){if(!s.k)return s.close?'You turned everything off. That is one way to save an evening.':'You turned everything off, and missed no close finish.';
  const g=s.k==1?'1 game':s.k+' games',dud=s.sat==0?(s.k==1?'It got close.':'All of them got close.'):s.sat==s.k?(s.k==1?"It wasn't close at the end.":'None of them was close at the end.'):s.sat==1?"1 wasn't close at the end.":`${s.sat} weren't close at the end.`;
  return `You kept ${g} on. ${dud} `+(s.close&&s.k<s.n?`Keeping the same number, the odds would have caught ${s.odds}.`:'')}
 function path(m){const L=m.line.slice(0,(48-m.left)*2+1),hi=Math.max(...L),lo=Math.min(...L);return hi>0&&lo<0?`So far the biggest leads were ${m.h} by ${hi} and ${m.a} by ${-lo}.`:`So far the biggest lead was ${hi>0?m.h:m.a} by ${Math.max(hi,-lo)}. ${hi>0?m.a:m.h} hasn't led.`}
 function add(t,s){return{n:t.n+s.n,k:t.k+s.k,close:t.close+s.close,you:t.you+s.you,odds:t.odds+s.odds,rounds:t.rounds+1}} // running total over rounds
 return{deal,score,summary,path,add,situation,outcome,quarter,SIZE}})();
if(typeof module!='undefined')module.exports=Turnoff;
if(typeof document!='undefined')(()=>{
 const $=i=>document.getElementById(i);let all,round,kept,at,shown,done,tot={n:0,k:0,close:0,you:0,odds:0,rounds:0};try{const t=JSON.parse(localStorage.getItem('dropin-turnoff'));if(t&&Object.keys(tot).every(k=>Number.isInteger(t[k])&&t[k]>=0))tot=t}catch{}
 function chart(m,full){const W=600,H=220,x=i=>i*30/Math.max(2880,(m.line.length-1)*30)*W,cut=(48-m.left)*2,L=Math.max(12,...m.line.map(Math.abs)),y=v=>H/2-v/L*(H/2-14);
  const pts=(a,b)=>m.line.slice(a,b+1).map((v,i)=>`${x(i+a).toFixed(1)},${y(v).toFixed(1)}`).join(' ');
  const q=[24,48,72,96].filter(i=>i<m.line.length-1).map(i=>`<line x1="${x(i)}" x2="${x(i)}" y1="0" y2="${H}" stroke="currentColor" opacity=".2"/>`).join('');
  return `<div class="tl"><span>${m.h} ahead</span><svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" aria-hidden="true">${q}<rect x="0" width="${W}" y="${y(3)}" height="${y(-3)-y(3)}" fill="currentColor" opacity=".16"/><line x1="0" x2="${W}" y1="${y(0)}" y2="${y(0)}" stroke="currentColor" opacity=".5"/>`+
  `<polyline points="${pts(0,cut)}" fill="none" stroke="currentColor" stroke-width="3" vector-effect="non-scaling-stroke"/>`+(full?`<polyline class="rest" pathLength="1" points="${pts(cut,m.line.length-1)}" fill="none" style="stroke:var(--paint)" stroke-width="3"/>`:`<line x1="${x(cut)}" x2="${x(cut)}" y1="0" y2="${H}" style="stroke:var(--paint)" stroke-width="2" vector-effect="non-scaling-stroke"/>`)+`</svg><span>${m.a} ahead</span></div>`}
 const date=d=>new Date(d+'T12:00').toLocaleDateString('en-US',{month:'long',day:'numeric',year:'numeric'});
 function draw(focus){const e=$('off');
  if(at==round.length){const s=Turnoff.score(round,kept);
   if(!done){done=true;tot=Turnoff.add(tot,s);try{localStorage.setItem('dropin-turnoff',JSON.stringify(tot))}catch{}}
   const rows=round.map((m,i)=>({m,k:kept[i],s:Turnoff.situation(m)})).sort((a,b)=>b.m.p-a.m.p).map(({m,k,s})=>`<tr><td>${Math.round(m.p*100)}%</td><td>${s.up} up ${s.lead} on ${s.up==m.h?m.a:m.h}, ${s.time=='Halftime'?'halftime':s.time}</td><td>${k?'On':'Off'}</td><td>${m.live?'<b>Yes</b>':'No'}</td></tr>`).join('');
   e.innerHTML=`<p class="say2" style="min-height:0">${s.close?`<strong>${s.you} of ${s.close}</strong>${s.close==1?(s.you?'You kept on':'You turned off')+' the one game that got close.':'close finishes caught.'}`:'<strong>None</strong>of these eight got close.'}</p><p>${Turnoff.summary(s)}</p><div class="scroll"><table><thead><tr><th>Odds</th><th>Game</th><th>You</th><th>Close?</th></tr></thead><tbody>${rows}</tbody></table></div><p class="small">${tot.rounds>1?`Over ${tot.rounds} rounds: you caught ${tot.you} of ${tot.close} close games, the odds ${tot.odds} by keeping the same number.`:'Eight games is a small sample, so one round says little about your eye.'}</p><button id="again">Play another eight</button>`;
   $('again').onclick=()=>start(true);if(focus)$('again').focus();return}
  const m=round[at],s=Turnoff.situation(m);
  e.innerHTML=`<p class="small">Game ${at+1} of ${round.length}. ${m.a} at ${m.h}, ${date(m.d)}${m.po?', playoffs':''}</p><p class="say2" id="offs" style="min-height:0;margin-bottom:6px">${s.time}. ${s.up} up ${s.lead}, ${Math.max(...m.now)}–${Math.min(...m.now)}.</p><p id="offp">${s.fav}<span class="vh"> ${Turnoff.path(m)}</span></p>${chart(m,shown)}<p id="offr"></p><div class="row" id="offb"></div>`;
  if(shown){$('offr').innerHTML=`<strong>${Turnoff.outcome(m)}</strong> You ${kept[at]?'kept it on':'turned it off'}, and the odds of a close finish were ${Math.round(m.p*100)}%.`;$('offb').innerHTML=`<button id="nx" aria-describedby="offr">${at+1<round.length?'Next game':'See how you did'}</button>`;$('nx').onclick=()=>{at++;shown=false;draw(true)};if(focus)$('nx').focus()}
  else{$('offb').innerHTML='<button data-k="1" aria-describedby="offs offp">Keep watching</button><button data-k="">Turn it off</button>';$('offb').onclick=v=>{if(v.target.dataset.k==null)return;kept[at]=!!v.target.dataset.k;shown=true;$('offb').onclick=null;draw(true)};if(focus)$('offb').firstChild.focus()}}
 function start(focus){round=Turnoff.deal(all.moments);kept=[];at=0;done=false;shown=false;draw(focus)}
 fetch('moments.json').then(r=>r.json()).then(j=>{all=j;$('offrate').textContent=`${Math.round(j.rate*100)}%`;start(false)}).catch(()=>{$('off').textContent="The games didn't load. Reload the page to try again."});
})();
