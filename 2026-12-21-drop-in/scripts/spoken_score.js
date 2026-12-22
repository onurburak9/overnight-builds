// Scores what scripts/spoken.py heard. ok: same reading. asked: asked back. wrong: a confident different reading.
// RAW=1 skips the dictation repair, to show what it buys.
const M=require('../ask.js'),{q,heard}=require(process.argv[2]||'/tmp/voice/heard.json'),parseAsk=process.env.RAW?M.parseRaw:M.parseAsk,R={};
for(const k in heard){const r={n:q.length,ok:0,asked:0,wrong:0};q.forEach(([t,l,m,w],i)=>{const x=parseAsk(heard[k][i]),o=x.error?'asked':x.lead==l&&x.left==m&&x.who==w?'ok':'wrong';r[o]++;if(o!='ok')console.log(k,o,'|',t,'|',heard[k][i],'|',x.error?'':JSON.stringify(x)+' want '+[l,m,w])});R[k]=r}
console.log(JSON.stringify(R));
