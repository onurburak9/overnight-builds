// Needs the folder served on port 8130: python3 -m http.server 8130
// each data file missing in turn, then broken saved values
const p=require('puppeteer');(async()=>{const b=await p.launch({args:['--no-sandbox','--ignore-certificate-errors']});
await Promise.all(['still','list','rule','moments','games','teams','watcher','earlier','none'].map(async f=>{const c=await b.createBrowserContext(),g=await c.newPage();const E=[];g.on('pageerror',e=>E.push(e.message));await g.setRequestInterception(true);g.on('request',r=>r.url().endsWith('/'+f+'.json')?r.abort():r.continue());
await g.evaluateOnNewDocument(()=>{localStorage.setItem('dropin-turnoff','{"rounds":1}');localStorage.setItem('dropin-ratings','{"a":1,"__proto__":3,"5":9}')});
await g.goto('http://localhost:8130/',{waitUntil:'networkidle2'});await g.evaluate(()=>{for(const s of ['#one','#lvl button','#af button','#offb button','[data-r]','#pre button'])document.querySelector(s)?.click()});await new Promise(r=>setTimeout(r,400));
console.log(f,'errors',E.length,E[0]||'','|',await g.evaluate(()=>[...document.querySelectorAll('#ans,#rule,#list,#off')].map(e=>e.innerText.slice(0,45).replace(/\n/g,' ')).join(' | ')+' NaN '+/NaN|undefined/.test(document.body.innerText)+' taste '+document.getElementById('taste').hidden))}));await b.close()})()
