// Plays rounds in a real browser at desktop and phone size. Usage: node play.js [url] [shots folder]
let p;try{p=require('puppeteer')}catch{p=require('/home/user/wys/node_modules/puppeteer')}
const url=process.argv[2]||'http://localhost:8123/',dir=process.argv[3]||'/tmp';let bad=0,n=0;const ok=(c,t)=>{n++;if(!c){bad++;console.log('FAIL',t)}};
const wait=ms=>new Promise(r=>setTimeout(r,ms));
(async()=>{const b=await p.launch({args:['--no-sandbox']});
await Promise.all([['desk',1280,800],['phone',390,844],['pane',720,900]].map(async([nm,w,h])=>{const c=await b.createBrowserContext(),g=await c.newPage();const errs=[];g.on('pageerror',e=>errs.push(e.message));
 await g.setViewport({width:w,height:h,isMobile:w<500,hasTouch:w<500,deviceScaleFactor:w<500?2:1});await g.goto(url);await g.waitForFunction(()=>document.querySelector('#check')&&__wys.pano.tiles&&Object.keys(__wys.pano.tiles).length>3,{timeout:30000});
 ok(await g.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),nm+' no sideways scroll');await g.screenshot({path:`${dir}/${nm}-1.png`,fullPage:w<500});
 const tap=async(x,y)=>{const r=await g.evaluate((x,y)=>{const m=__wys.map;m.el.scrollIntoView({block:'center'});const q=m.el.getBoundingClientRect(),[a,b]=m.px(x,y);return[q.left+a,q.top+b]},x,y);w<500?await g.touchscreen.tap(...r):await g.mouse.click(...r);await wait(550)};
 const click=async s=>{await g.$eval(s,e=>e.scrollIntoView({block:'center'}));await g.click(s);await g.evaluate(()=>scrollTo(0,0))};
 const r=await g.evaluate(()=>{const r=__wys.R;return{x:r.x,y:r.y,key:r.key}});
 ok(await g.$eval('#check',e=>e.disabled),nm+' needs a pin');
 const away={x:r.x>0?r.x-1100:r.x+1100,y:r.y};await tap(away.x,away.y);const pin=await g.evaluate(()=>__wys.map.pins[0]);ok(pin&&Math.hypot(pin.x-away.x,pin.y-away.y)<25,nm+' pin lands where tapped');
 ok(await g.$eval('#check',e=>e.disabled),nm+' needs a circle');await click('#sure300');await click('#check');await wait(1500);
 ok(await g.$eval('#pano2',e=>!e.hidden&&e.clientHeight>60),nm+' second look shows');ok(await g.evaluate(()=>{const q=document.querySelector('#pano').getBoundingClientRect();return q.top>-5&&q.top<innerHeight/2}),nm+' second look is on screen');await g.screenshot({path:`${dir}/${nm}-2.png`,fullPage:w<500});
 await tap(r.x+40,r.y);await click('#sure100');await click('#check');await g.waitForSelector('.steps b',{timeout:30000});
 const t=await g.$eval('#side',e=>e.innerText);ok(/You found it/.test(t),nm+' finds it');ok(/after 1\.1 km/.test(t),nm+' remembers the first pin');
 const sh=await g.$$eval('.steps b',e=>e.map(x=>parseFloat(x.textContent)));ok(sh.length>=2&&sh.every((v,i)=>!i||v<=sh[i-1]),nm+' clues only ever shrink '+sh);
 const i=sh.length-1;await click(`.steps button[data-i="${i}"]`);await wait(300);
 ok(await g.evaluate(()=>__wys.map.left.includes(Clues.cellOf(__wys.R.x,__wys.R.y))),nm+' last clue keeps the truth');await wait(500);await g.screenshot({path:`${dir}/${nm}-3.png`,fullPage:w<500});
 await g.evaluate(()=>__wys.pano.go(__wys.pano.head,0));const turnms=await g.evaluate(()=>{const v=__wys.pano;let t=performance.now();for(let i=0;i<30;i++)v.go(v.head+3,0);return(performance.now()-t)/30});ok(turnms<50,nm+' turns in '+turnms.toFixed(1)+' ms');
 await g.evaluate(()=>{const v=__wys.pano;v.go(v.head,12)});ok(await g.evaluate(()=>__wys.pano.tip===12),nm+' can look up');
 await g.reload();await g.waitForSelector('.steps b',{timeout:30000});ok(await g.evaluate(k=>__wys.R.key===k&&__wys.store.done.length===1,r.key),nm+' answer survives a reload, counted once');
 await click('#on');await g.waitForFunction(k=>__wys.R.key!==k&&document.querySelector('#check'),{},r.key);ok(await g.evaluate(()=>__wys.store.done.length===1),nm+' kept in the record');
 // a half-done round comes back after a reload
 await g.waitForFunction(()=>__wys.map.A&&__wys.R.A);await tap(300,300);await g.evaluate(()=>localStorage.getItem('wys-1'));const k=await g.evaluate(()=>__wys.R.key);await g.reload();await g.waitForFunction(()=>document.querySelector('#check')&&__wys.R.A);ok(await g.evaluate(k=>__wys.R.key===k&&__wys.map.pins.length===1,k),nm+' comes back after reload');
 await g.evaluate(()=>location.hash='stand');await g.waitForFunction(()=>document.querySelector('#where')&&Object.keys(__wys.pano.tiles).length>2,{timeout:30000});await wait(800);await g.screenshot({path:`${dir}/${nm}-4.png`,fullPage:w<500});
 await g.evaluate(()=>location.hash='warmup');for(let i=0;i<5;i++){await g.waitForFunction(i=>{const m=document.querySelector('#warm .m');return m&&m.textContent.startsWith(i+1+' of')&&document.querySelector('.opts button')},{timeout:30000},i);const r=await g.evaluate(()=>{const q=__warm.last;return q&&String(q.right)});const k=await g.$$('.opts button');ok(k.length===(i%2?3:5),nm+' choices '+i);await wait(150);if(i===1)await g.screenshot({path:`${dir}/${nm}-6.png`,fullPage:true});const w=await g.evaluate(()=>String(__warm.last.right));await g.$eval(`.opts button[data-v="${w}"]`,e=>e.click());ok(await g.$eval('.ans h3',e=>e.textContent==='Yes.'),nm+' marks a right answer '+i);if(i===1||i===2)await g.screenshot({path:`${dir}/${nm}-${6+i}.png`,fullPage:true});await g.$eval('#warmnext',e=>e.click())}ok(/5 of 5 right/.test(await g.$eval('#warm h2',e=>e.textContent)),nm+' counts five');
 await g.evaluate(()=>location.hash='notes');await g.waitForSelector('.bars li');ok(await g.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),nm+' notes no sideways scroll');
 ok(!errs.length,nm+' errors '+errs.join('|'))}));
await b.close();console.log(`${n-bad} of ${n} passed`);process.exit(bad?1:0)})();
