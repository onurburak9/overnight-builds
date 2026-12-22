// Plays two rounds of the turn-it-off game by keyboard and mouse, and takes pictures.
const p=require('puppeteer'),fs=require('fs'),http=require('http'),D='/tmp/night/';const s=http.createServer((q,r)=>{const f=D+(q.url=='/'?'index.html':q.url.slice(1));fs.existsSync(f)?(r.setHeader('content-type',f.endsWith('json')?'application/json':f.endsWith('js')?'text/javascript':'text/html'),r.end(fs.readFileSync(f))):(r.statusCode=404,r.end())}).listen(8127);
const wait=t=>new Promise(r=>setTimeout(r,t));
(async()=>{const b=await p.launch({args:['--no-sandbox','--ignore-certificate-errors']});
for(const [n,w,h,th] of [['od',1280,900,'light'],['op',390,844,'dark']]){const g=await b.newPage();g.on('pageerror',e=>console.log('ERR',e.message));await g.setViewport({width:w,height:h});await g.goto('http://localhost:8127/',{waitUntil:'networkidle2'});await g.evaluate(t=>document.documentElement.dataset.theme=t,th);await wait(200);
 await g.screenshot({path:n+'_top.png'});const see=()=>g.evaluate(()=>document.querySelector('.two').scrollIntoView({block:'start'}));await see();await g.screenshot({path:n+'1.png'});
 for(let i=0;i<8;i++){if(i%2)await g.click('#offb button[data-k="1"]');else{await g.focus('#offb button[data-k=""]');await g.keyboard.press('Enter')}
  if(i==0){await wait(1300);await see();await g.screenshot({path:n+'2.png'})}if(i<2)console.log(await g.$eval('#off',e=>e.innerText.replace(/\n+/g,' | ')));a=await g.evaluate(()=>document.activeElement.id);if(a!='nx')console.log('focus',a);await g.keyboard.press('Enter')}
 await see();await g.screenshot({path:n+'3.png'});console.log(await g.$eval('#off',e=>e.innerText.replace(/\n+/g,' | ')),'overflow',await g.evaluate(()=>document.documentElement.scrollWidth-innerWidth));await g.keyboard.press('Enter');console.log('restart',await g.$eval('#off',e=>e.innerText.slice(0,14)))}
await b.close();s.close()})();
