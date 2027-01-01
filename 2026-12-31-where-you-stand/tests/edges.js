// Faults found in review, each kept away by a check. Usage: node edges.js [url]
let p;try{p=require('puppeteer')}catch{p=require('/home/user/wys/node_modules/puppeteer')}
const url=process.argv[2]||'http://localhost:8123/';let bad=0,n=0;const ok=(c,t)=>{n++;if(!c){bad++;console.log('FAIL',t)}},wait=ms=>new Promise(r=>setTimeout(r,ms));
(async()=>{const b=await p.launch({args:['--no-sandbox']}),g=await b.newPage(),errs=[];g.on('pageerror',e=>errs.push(e.message));await g.setViewport({width:1280,height:800});await g.goto(url);await g.waitForFunction(()=>window.__wys&&__wys.R&&__wys.R.A);
 // taps while the next area loads
 ok(await g.evaluate(()=>{__wys.begin('reyes-1');__wys.tapMap(0,0);return __wys.map.pins.length===0}),'a tap while loading leaves no pin');await g.waitForFunction(()=>__wys.R.A&&document.querySelector('#check'));
 // skipping goes through a whole area and round again
 const ks=await g.evaluate(async()=>{const s=document.querySelector('#pick');s.value='ansel';s.onchange({target:s});const o=[];for(let i=0;i<24;i++){while(!(__wys.R.A&&document.querySelector('#skip')))await new Promise(r=>setTimeout(r,5));o.push(__wys.R.key);document.querySelector('#skip').click();await new Promise(r=>setTimeout(r,5))}return o});ok(new Set(ks.slice(12,22)).size>=9,'skipping keeps going round '+new Set(ks.slice(12,22)).size);
 // the cross after a drag
 await g.waitForFunction(()=>__wys.R.A&&document.querySelector('#check'));await g.evaluate(()=>{const m=__wys.map;for(let i=0;i<4;i++)m.zoomAt(1.5);m.x=1500;m.y=1200;m.hold();m.el.focus()});await g.keyboard.press('Enter');ok(await g.evaluate(()=>{const m=__wys.map,q=m.pins[0],[a,c]=m.px(q.x,q.y);return a>0&&c>0&&a<m.w&&c<m.h}),'Enter pins inside the picture');
 // looking up counts once a drag
 const r=await g.evaluate(()=>{const q=document.querySelector('#pano').getBoundingClientRect();return[q.x+200,q.y+60]});await g.mouse.move(...r);await g.mouse.down();for(let i=1;i<5;i++){await g.mouse.move(r[0],r[1]+i*35);await wait(200)}await g.mouse.up();await wait(200);ok(await g.evaluate(()=>(__wys.store.ups||0)===1),'one drag, one look up');
 // compass off puts the sheet back
 await g.evaluate(()=>{document.querySelector('#compass').click();document.querySelector('#turnmap').click();__wys.pano.go(140,0);const m=__wys.map;m.z=1;m.x=-2000;m.hold();document.querySelector('#compass').click()});ok(await g.evaluate(()=>Math.abs(__wys.map.x)<400),'map is back in its frame');
 // turning does not follow into Explore
 await g.evaluate(()=>{document.querySelector('#compass').click();document.querySelector('#turnmap').click();location.hash='stand'});await g.waitForFunction(()=>document.querySelector('#where'));await g.evaluate(()=>__wys.pano.go(200,0));ok(await g.evaluate(()=>__wys.map.rot===0),'Explore stays north up');
 const t0=await g.evaluate(()=>({...__wys.map.truth}));await g.evaluate(()=>__wys.map.el.focus());await g.keyboard.press('ArrowRight');await g.keyboard.press('ArrowRight');await g.keyboard.press('Enter');ok(await g.evaluate(t=>__wys.map.truth.x!==t.x||__wys.map.truth.y!==t.y,t0),'Enter moves you in Explore');
 // squares crossed out at one stop are not carried to the next
 await g.evaluate(()=>location.hash='walk');await g.waitForSelector('#walkon');await g.waitForFunction(()=>__wys.T&&__wys.T.A);await g.evaluate(()=>{__wys.map.out.add(3);__wys.tapMap(100,100);document.querySelector('#walkon').click()});ok(await g.evaluate(()=>__wys.T.leg===1&&__wys.map.out.size===0),'a new stop starts uncrossed');
 ok(!errs.length,errs.join());await b.close();console.log(`${n-bad} of ${n} passed`);process.exit(bad?1:0)})();
