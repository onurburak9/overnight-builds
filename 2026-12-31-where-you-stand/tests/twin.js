// The look-alike: hint before, comparison after, both views lined up by shape. Usage: node twin.js [url] [shots folder]
let p;try{p=require('puppeteer')}catch{p=require('/home/user/wys/node_modules/puppeteer')}
const url=process.argv[2]||'http://localhost:8123/',dir=process.argv[3]||'/tmp';const LT=require('../land.js').turn;let bad=0,n=0;const ok=(c,t)=>{n++;if(!c){bad++;console.log('FAIL',t)}};
(async()=>{const b=await p.launch({args:['--no-sandbox']});await Promise.all([['tdesk',1280,800],['tphone',390,844]].map(async([nm,w,h])=>{const g=await(await b.createBrowserContext()).newPage(),errs=[];g.on('pageerror',e=>errs.push(e.message));
 await g.setViewport({width:w,height:h,isMobile:w<500,hasTouch:w<500,deviceScaleFactor:w<500?2:1});await g.goto(url);await g.waitForFunction(()=>window.__wys&&__wys.R&&__wys.R.A);
 const ks=await g.evaluate(()=>__wys.book.rounds.filter(r=>r.twin).map(r=>r.key));ok(ks.length>3,'some rounds have one');
 for(const k of ks){await g.evaluate(k=>__wys.begin(k),k);await g.waitForFunction(k=>__wys.R.key===k&&__wys.R.A&&document.querySelector('#check'),{},k);ok(/same big shapes/.test(await g.$eval("#side",e=>e.innerText)),nm+k+" hint");
  const fell=k===ks[1];await g.evaluate(fell=>{const m=__wys.map,r=__wys.R,q=fell?r.twin:r;r.first={x:q.x,y:q.y,circle:300,d:900};m.pins=[r.first,{x:q.x,y:q.y}];m.circle=300;document.querySelector('#sure300').click();document.querySelector('#check').click()},fell);
  await g.waitForSelector('#twin');if(fell)ok(/You found the look-alike/.test(await g.$eval('#side',e=>e.innerText)),nm+' says so when fooled');
  await g.evaluate(()=>document.querySelector('#twin').click());const o=await g.evaluate(()=>[__wys.pano.head,__wys.pano2.head,__wys.R.twin.turn,document.querySelector('#pano2').hidden]);ok(!o[3]&&Math.abs(LT(o[1],o[0]+o[2]))<.01,nm+k+' lined up '+o);
  if(k===ks[0]||k===ks[2]||k===ks[4]){await g.waitForFunction(()=>Object.keys(__wys.pano2.tiles).length>4,{timeout:20000});await g.screenshot({path:`${dir}/${nm}-${k}.png`,fullPage:w<500})}
  await g.evaluate(()=>__wys.pano2.go(__wys.pano2.head+30,0));const q=await g.evaluate(()=>[__wys.pano.head,__wys.pano2.head,__wys.R.twin.turn]);ok(Math.abs(LT(q[1],q[0]+q[2]))<.01,nm+k+' still lined up when the lower one is dragged');
  await g.evaluate(()=>document.querySelector('#twin').click());ok(await g.$eval('#pano2',e=>e.hidden),nm+k+' goes back')}
 ok(!errs.length,nm+errs.join())}));await b.close();console.log(`${n-bad} of ${n} passed`);process.exit(bad?1:0)})();
