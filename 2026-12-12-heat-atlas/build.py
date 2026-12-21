import sys,re
d='src/'
page=open(d+'page.html').read()
data=open(d+'data.js').read().replace("if(typeof module!=='undefined')module.exports={SOURCES,PEPPERS,SAUCES,DRY_FRACTION,STRAIN_KEEP};","Object.assign(globalThis,{SOURCES,PEPPERS,SAUCES,DRY_FRACTION,STRAIN_KEEP});")
calc=open(d+'calc.js').read()
app=open(d+'app.js').read()
page=page.replace('/*DATA*/',data).replace('/*CALC*/',calc).replace('/*APP*/',app)
open('index.html','w').write(page)
print(len(page))
