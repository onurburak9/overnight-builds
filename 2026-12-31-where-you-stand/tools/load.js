// Read an area from data/ in Node. Uses pngjs.
const fs=require('fs'),path=require('path');
let PNG;try{PNG=require('pngjs').PNG}catch{PNG=require('/home/user/wys/node_modules/pngjs').PNG}
const Land=require('../land.js');
const dir=path.join(__dirname,'..','data');
exports.load=id=>{const r=f=>PNG.sync.read(fs.readFileSync(`${dir}/${id}-${f}.png`)).data;
  return Object.assign(Land.unpack(r('near'),r('far')),JSON.parse(fs.readFileSync(`${dir}/${id}.json`)))};
exports.ids=fs.readdirSync(dir).filter(f=>/^[a-z]+\.json$/.test(f)&&fs.existsSync(`${dir}/${f.slice(0,-5)}-near.png`)).map(f=>f.slice(0,-5));
