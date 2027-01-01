// One file for the Walk page: 24 walks, clearest areas first, and the test over all the walks tried, with how much it moves from seed to seed.
const fs=require('fs'),d=__dirname+'/../',B=JSON.parse(fs.readFileSync(d+'rounds.json')),W=B.areas.map(a=>JSON.parse(fs.readFileSync(`${d}results/walks-${a.id}.json`)));
// the seeds are packed into one file, results/walk_seeds.json, which is used when the separate ones are gone
const sd=d+'results/seeds/',pk=d+'results/walk_seeds.json';if(fs.existsSync(sd)&&fs.readdirSync(sd).length){const gone=B.areas.flatMap(a=>[1,2,3,4,5].map(s=>`walks-${a.id}-${s}.json`)).filter(f=>!fs.existsSync(sd+f));if(gone.length){console.error('missing seeds, nothing written:',gone.join(' '));process.exit(1)}fs.writeFileSync(pk,JSON.stringify(Object.fromEntries(fs.readdirSync(sd).map(f=>[f.slice(6,-5),JSON.parse(fs.readFileSync(sd+f)).all]))))}
const pack=JSON.parse(fs.readFileSync(pk)),seeds=[W,...[1,2,3,4,5].map(s=>B.areas.map(a=>({all:pack[`${a.id}-${s}`]})))];
const med=a=>a.sort((x,y)=>x-y)[a.length>>1],all=(w,k)=>w.flatMap(w=>w.all[k]),off=v=>v.filter(m=>m[3]>500).length/v.length;
const sum=k=>{const v=seeds.flatMap(w=>all(w,k)),o=seeds.map(w=>off(all(w,k)));return{mid:[0,1,2,3].map(i=>Math.round(med(v.map(m=>m[i])))),off500:+off(v).toFixed(3),low:+Math.min(...o).toFixed(3),high:+Math.max(...o).toFixed(3)}};
const walks=[0,1].flatMap(i=>W.flatMap(w=>w.walks[i]?[{key:`${w.id}-w${i+1}`,area:w.id,...w.walks[i]}]:[])),test={walks:seeds.flatMap(w=>all(w,'blind')).length,seeds:seeds.length,blind:sum('blind'),late:sum('late'),look:sum('look')};
fs.writeFileSync(d+'walks.json','{"test":'+JSON.stringify(test)+',\n"walks":[\n'+walks.map(w=>JSON.stringify(w)).join(',\n')+']}');console.log(walks.length,JSON.stringify(test));
