/* "Is there a team you should never turn off?": each team's close finishes from behind, against the odds. */
const Teams=(()=>{
 const gap=t=>100*(t[2]-t[3])/t[1];
 const five=s=>[...s.teams].sort((a,b)=>gap(b)-gap(a)).slice(0,5).map(t=>t[0]);
 const band=(sd,n)=>196*sd/Math.sqrt(n);
 const name=y=>`${y-1}-${String(y).slice(2)}`;
 const pts=x=>{const r=Math.round(Math.abs(x));return r?`${r} ${r==1?'point':'points'} ${x>0?'above':'below'}`:'level with'};
 function line(t,s,sn){const r=Math.round(t[3]),o=Math.abs(gap(t))>band(s.sd,t[1]);
  return `${sn}: ${t[0]} fell behind by 8 or more in ${t[1]} games. ${t[2]} got close at the end; the odds expected about ${r}. ${o?`That is outside the band.${t[0]==s.top?` It was the furthest out of ${s.teams.length} teams, and luck alone puts some team that far out in ${Math.round(s.top_p*100)}% of seasons like this one.`:''}`:'That is inside what luck alone does.'}`}
 function mean(s,ids){const v=s.teams.filter(t=>ids.includes(t[0])).map(gap);return v.length?v.reduce((a,b)=>a+b)/v.length:null}
 // label spots: above, below, right or left of each dot, whichever first overlaps no other label or marked dot
 function place(pts,w,h,r){const S=[[0,-1],[0,1],[1,0],[-1,0],[1,-1],[-1,-1],[1,1],[-1,1],[0,-2.1],[0,2.1],[1,-2],[-1,-2],[1,2],[-1,2]];
  const box=(p,k)=>[p[0]+S[k][0]*(w/2+r+3),p[1]+S[k][1]*(S[k][0]?h/2+r*.6:h/2+r+2)],at=pts.map(()=>0);
  for(let pass=0;pass<4;pass++)pts.forEach((p,i)=>{let low=1e9;for(let k=0;k<S.length;k++){const b=box(p,k);let hit=k*.01;pts.forEach((q,j)=>{if(j==i)return;const o=box(q,at[j]);if(Math.abs(o[0]-b[0])<w&&Math.abs(o[1]-b[1])<h)hit+=2;if(Math.abs(q[0]-b[0])<w/2+r&&Math.abs(q[1]-b[1])<h/2+r)hit++});if(hit<low){low=hit;at[i]=k}}});
  return pts.map((p,i)=>box(p,at[i]))}
 return{place,gap,five,band,name,pts,line,mean}})();
if(typeof module!='undefined')module.exports=Teams;
if(typeof document!='undefined')fetch('teams.json').then(r=>r.json()).then(R=>{
 const $=i=>document.getElementById(i),Y=Object.keys(R.by_season).map(Number),last=Y.at(-1),T=y=>R.by_season[y];let y=last-2,from=y,sel='';
 const W=640,H=400,L=54,B=60,TOP=10,X=n=>L+n/64*(W-L-8),V=g=>TOP+(45-Math.max(-45,Math.min(45,g)))/90*(H-TOP-B),NS='http://www.w3.org/2000/svg',svg=$('tm'),dots={};
 const el=(n,a,p=svg)=>{const e=document.createElementNS(NS,n);for(const k in a)e.setAttribute(k,a[k]);p.append(e);return e},txt=(s,a)=>{el('text',{'font-size':15,'font-weight':600,fill:'currentColor',...a}).textContent=s};
 const bandEl=el('path',{style:'fill:var(--off)',opacity:.55});el('line',{x1:L,x2:W-8,y1:V(0),y2:V(0),stroke:'currentColor','stroke-width':1.5});
 for(const g of [-40,-20,0,20,40])txt(g>0?'+'+g:g,{x:L-8,y:V(g)+5,'text-anchor':'end'});for(const n of [10,20,30,40,50,60])txt(n,{x:X(n),y:H-B+24,'text-anchor':'middle'});
 txt('Games they fell behind by 8 or more',{x:(L+W)/2,y:H-4,'text-anchor':'middle'});
 const all=[...new Set(Y.flatMap(z=>T(z).teams.map(t=>t[0])))].sort();
 for(const t of all){const g=el('g',{class:'dot'});el('circle',{r:17,fill:'transparent'},g);el('line',{class:'k'},g);el('circle',{class:'c',r:7},g);const l=el('text',{'font-size':15,'font-weight':700,'text-anchor':'middle'},g);l.textContent=t;g.onclick=()=>{sel=sel==t?'':t;draw()};dots[t]=g}
 $('ty').innerHTML=[...Y].reverse().map(z=>`<option value="${z}">${Teams.name(z)}${z==last?' so far':''}</option>`).join('');$('tt').innerHTML='<option value="">Top five</option>'+all.map(t=>`<option>${t}</option>`).join('');
 function draw(){const s=T(y),hot=Teams.five(T(from));let p='';for(let n=4;n<=64;n++)p+=(p?'L':'M')+X(n)+','+V(Teams.band(s.sd,n));for(let n=64;n>=4;n--)p+='L'+X(n)+','+V(-Teams.band(s.sd,n));bandEl.setAttribute('d',p+'Z');
  for(const t of all){const q=s.teams.find(x=>x[0]==t),g=dots[t],on=sel?t==sel:hot.includes(t);g.style.display=q?'':'none';if(q)g.style.transform=`translate(${X(q[1])}px,${V(Teams.gap(q))}px)`;g.classList.toggle('on',on);g.classList.toggle('sel',t==sel)}
  const on=all.filter(t=>dots[t].classList.contains('on')&&dots[t].style.display!='none'),P0=on.map(t=>{const q=s.teams.find(x=>x[0]==t);return[X(q[1]),V(Teams.gap(q))]}),ph=matchMedia('(max-width:640px)').matches,fs=ph?24:15;
  Teams.place(P0,fs*2,fs*1.05,ph?10:7).forEach((b,i)=>{const l=dots[on[i]].querySelector('text');l.setAttribute('x',b[0]-P0[i][0]);const dy=b[1]-P0[i][1],dx=b[0]-P0[i][0],k=dots[on[i]].querySelector('line');l.setAttribute('y',dy+fs*.35);k.setAttribute('x2',Math.abs(dx)>1?dx-Math.sign(dx)*fs*1.1:0);k.setAttribute('y2',Math.abs(dy)>fs*.5?dy-Math.sign(dy)*fs*.45:dy)});
  for(const t of on)svg.append(dots[t]);if(sel)svg.append(dots[sel]);
  $('ty').value=y;$('tt').value=sel;const q=sel&&s.teams.find(x=>x[0]==sel),m=Teams.mean(s,hot);
  const sn=Teams.name(y)+(y==last?' so far':''),few=y==last?` That is only ${Math.min(...s.teams.map(t=>t[1]))} to ${Math.max(...s.teams.map(t=>t[1]))} games a team, so expect wild swings.`:'',P=sel&&R.pooled.live.teams[sel];
  $('tl').textContent=sel?(q?Teams.line(q,s,sn):`${sel} has fallen behind by 8 or more fewer than 5 times this season.`)+(P?` All six seasons together: ${Teams.pts(P[1])} the odds over ${P[0]} games.`:''):y==from?`${sn}: the five best at making it close again (${hot.join(', ')}) averaged ${Teams.pts(m)} the odds.`:`The same five in ${sn} (${hot.join(', ')}): ${Teams.pts(m)} the odds.${few}`;
  const b=$('tn');b.disabled=y==from&&y==last;b.textContent=y==from?(y==last?'No next season yet':'Same five, a season later'):`Back to ${Teams.name(from)}`}
 $('tn').onclick=()=>{sel='';y=y==from?from+1:from;draw()};$('ty').onchange=e=>{y=from=+e.target.value;draw()};$('tt').onchange=e=>{sel=e.target.value;draw()};
 const f=R.five,l=R['behind|live'],near=x=>Math.abs(x)<1.5?'about level with the odds':Teams.pts(x)+' the odds';
 $('tf').textContent=`Over five pairs of seasons, each year's top five averaged ${Teams.pts(f.best[0])} the odds. A year later the same teams were ${near(f.best[1])}. The bottom five went from ${Math.round(-f.worst[0])} below to ${near(f.worst[1])}.`;
 const c=Object.values(R.by_quality);$('tb').textContent=`Better teams do make it close more often: ${c[0][1]}% of the time when a big favorite is the one behind, ${c[1][1]}% when a big underdog is. The odds already count that. What's missing is a team that beats its odds year after year.`;
 $('tc').textContent=`If teams typically sat 4 points from their odds, this test would have noticed about ${Math.round(l.power['0.04']*100)}% of the time. It could miss smaller habits, or one odd team among 30. Winning outright after falling behind is less clear: teams that did it more than expected one season tended to slightly the next, too weakly to rule out luck.`;
 draw();matchMedia('(max-width:640px)').onchange=draw}).catch(()=>{document.getElementById('team-s').hidden=true});
