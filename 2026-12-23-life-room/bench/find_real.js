// find.js PHOTO.js OUT.json [part of]
const Photo=require(process.argv[2]),fs=require("fs"),L=JSON.parse(fs.readFileSync("/home/user/rt/list.json")),o={},k=+(process.argv[4]||0),n=+(process.argv[5]||1);
for(const [i,w,h] of L.filter((_,i)=>i%n===k)){const d=new Uint8ClampedArray(fs.readFileSync(`/home/user/rt/${i}.raw`)),t=Date.now(),f=Photo.findSheet({w,h,d});o[i]={q:f&&f.corners,score:f&&f.score,ms:Date.now()-t}}
fs.writeFileSync(process.argv[3],JSON.stringify(o));
