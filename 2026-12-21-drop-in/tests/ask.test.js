const {parseAsk:p}=require('../ask.js'),a=require('assert');
const ok=[
['Down 14 with ten minutes left',14,10,''],['the favorite is down 14, 10 minutes left',14,10,'u'],['underdog up 14 with 10 to go',14,10,'u'],['favorite up 8, 6:30 left',8,7,'f'],
['underdog down 9 in the third, 4 minutes left',9,16,'f'],["Lakers trail by 20 at halftime",20,24,''],['up twenty-two at the half',22,24,''],['98-84 Q4 7:12',14,7,''],
['tied with 2 minutes to go',0,2,''],['Q3 5:00 down 11',11,17,''],['warriors losing by 6, 45 seconds left',6,1,''],['18 point lead end of the third quarter',18,12,''],
['down 12 start of the 4th',12,12,''],['102 to 95 with 3 minutes remaining',7,3,''],['12 down, 8 left',12,8,''],['leading by 15 in the second quarter with 6 minutes left',15,30,''],
['they are ahead by one, 1 minute left',1,1,''],['It is a 16-point game with 9 minutes left in the fourth quarter',16,9,''],['fourth quarter 11:20 left down by 13',13,11,''],
// phrasings written after the parser, 9 of 15 right first time, none answered wrongly
["celtics are getting killed, down 25 at half",25,24,''],["we're up 9 w/ 4 min left",9,4,''],["Is a 17 pt lead safe with 8 mins to play?",17,8,''],["OKC up 13, 3 min left in 3rd",13,15,''],["Nuggets 88 Suns 80, 5 minutes to go",8,5,''],["down a dozen with 6 left",12,6,''],["knicks trailing 71-60 at the half",11,24,''],["game's tied, 90 seconds left",0,2,''],["up 5 with under a minute left",5,1,''],["down fifteen going into the fourth",15,12,''],["the underdog leads by 10 at halftime",10,24,'u'],["down 14 and ten to go in the 4th",14,10,''],["23 point deficit midway through the third",23,18,''],["favorites trail by 6 with 2:15 left",6,2,'u'],["can they come back from 18 down after 3 quarters",18,12,''],
// second fresh set, 11 of 15 right first time, one wrong ("2 possessions" read as 2 points)
["heat down 19 entering the 4th",19,12,''],["bucks lead 101-93, 4:40 to play",8,5,''],["is it over? trailing by twelve, five minutes remaining",12,5,''],["favorite losing by 11 at half time",11,24,'u'],["my team is behind 10 with 3 and a half minutes left",10,4,''],["up 21 middle of the second quarter",21,30,''],["even score starting the fourth quarter",0,12,''],["underdog ahead 7 with 30 seconds left",7,1,'u'],["lead is 6 with 1:05 on the clock",6,1,''],
// third fresh set, 17 of 20 right first time, 3 asked back, none wrong
["Mavs down 7 with four and a half to play",7,5,''],
["we're trailing 88-79, just under 6 minutes left in the game",9,6,''],
["20 point lead, 3rd quarter, 8:15 on the clock",20,20,''],
["up by 11 at the end of the first",11,36,''],
["Suns lead the Kings by 16 with 5 min to go in Q3",16,17,''],
["favorite trailing by a dozen at the break",12,24,'u'],
["down 10, 2 min left, is it over",10,2,''],
["4th quarter, 9 minutes left, down eighteen",18,9,''],
["one point game, 20 seconds to go",1,1,''],
["underdogs are leading by 5 after three",5,12,'u'],
["it's 54-54 at half",0,24,''],
["down 3 with 1:30 remaining in regulation",3,2,''],
["blowing a 17 point lead, 6 left in the fourth",17,6,''],
["ahead 12 w/ 7:45 in the third",12,20,''],
["the better team is losing by 9 with 11 to go",9,11,'u'],
["lost the lead, now down 4 with 3 mins on the clock",4,3,''],
["13-pt deficit, start of the third quarter",13,24,''],
["25-point lead halfway through the 2nd",25,30,''],
// early and late in a quarter: 10 and 2 minutes left in it (the page shows how it read the question)
['down by 6 early in the 4th',6,10,''],['Boston by 13 early in the 4th',13,10,''],['up 9 late in the third quarter',9,14,''],
// what a fresh reviewer found read wrong
["up 14, 3 minutes into the 4th",14,9,''],["down 12, 3 minutes gone in the fourth",12,9,''],["7 minutes into the third, up 16",16,17,''],["up 9 five minutes into Q3",9,19,''],["down 14 two minutes into the second half",14,22,''],["up 10 with 2 minutes left in the half",10,26,''],["down 7 with 3 minutes left in the half",7,27,''],["up 12, 4 minutes left in the first half",12,28,''],["up 10 with 2 minutes left in the first half",10,26,''],["down 9 with 5 minutes left in the second half",9,5,''],["my team was up 20 but now it's 5 with 6 minutes left",5,6,''],["Lakers were down 20, now down 6, 8 min left",6,8,''],["up 3-1 in the series, down 8 at halftime",8,24,''],["up 11 with a minute and a half left",11,2,''],["down 8 early fourth",8,10,''],["down 8, fourth quarter just started",8,12,''],["up 15 with a quarter to go",15,12,''],["up 13 with half a quarter left",13,6,''],
// fourth fresh set, 13 of 15 right first time, 1 asked back, 1 missed who was ahead
["Nuggets down 15, two minutes into the 4th",15,10,''],["we blew it, up 22 at half and now up 3 with 90 seconds left",3,2,''],["down 17 mid third",17,18,''],["favorite up 6 late fourth",6,2,'f'],["Knicks lead by 13 with 7:20 remaining in the third quarter",13,19,''],["tie game, 4 minutes left",0,4,''],["trailing 65 to 80 heading into the 4th",15,12,''],["how safe is a 10 point lead with 5 left?",10,5,''],["down 9 at the end of three quarters",9,12,''],["18 point game at the half",18,24,''],["Boston up 11 with six and a half minutes left in the 4th",11,7,''],["the dog is up 8 at halftime",8,24,'u'],["up 24 nine minutes into the second quarter",24,27,''],["down five, 0:40 left",5,1,''],["115-104 with 2 left",11,2,''],
// as dictation writes them (heard by Whisper from spoken questions)
["Favorite up 8, 630 left.",8,7,'f'],["98-84 Q4-7-12",14,7,''],["Q3500 down 11.",11,17,''],["4th quarter, 1120 left bound by 13.",13,11,''],["Favorites trail by 6 with 2.15 left.",6,2,'u'],["Can they come back from 18 down after 3/4?",18,12,''],["115 to 1, 104 with 2 left.",11,2,''],["It is a 16. Point game with 9 minutes left in the fourth quarter.",16,9,''],["My team is behind 10 with 3 1/2 minutes left.",10,4,''],["7 minutes into the 3rd of 16.",16,17,''],// typed questions the dictation repair used to damage, and more half and quarter forms
["down 12, 10 left",12,10,''],["favorite down 12, 10 left",12,10,'u'],["up 5, 10 left",5,10,''],["Q3 101-90, 4:12 left",11,16,''],["q4 110-98 with 3 minutes to go",12,3,''],["q4 100 to 92 3 min left",8,3,''],["down 20 with 5 min left in the 2nd half",20,5,''],["up 8, 5 min left 2nd half",8,5,''],["up 8, 1st half 5 min left",8,29,''],["3Q 6:10 down 9",9,18,''],["fav down 14 10 left",14,10,'u'],
["losing 1 110 to 1 103 with 3 minutes remain",7,3,''],["Down 13 half way through the third quarter.",13,18,''],["The underdog trailed by 10 after 3/4.",10,12,'f'],["Golden State is up 12 with 8/20 left in the fourth.",12,8,'']];
const bad=['down two scores with three minutes left','were up 18, then up 4 with 9 minutes left','up 9 fourteen minutes into the third','down 3 after leading by 5, 10 left','down 2 possessions with a minute left',"they're up big with 5 minutes left",'down 14','10 minutes left','down 40 with 10 minutes left','down 3 in overtime with 2 minutes left','who wins tonight','', 'down 5 in the 4th with 14 minutes left'];
let f=0;
for(let l=1;l<=30;l++)for(let t=10;t<=47;t++)for(const [q,L,T] of [[`down ${l}, ${t} left`,l,t],[`down ${l} ${t} left`,l,t]]){const r=p(q);if(r.lead!==L||r.left!==T){f++;if(f<9)console.log('GRID',q,r)}}
for(let q=1;q<=4;q++)for(let a=100;a<=130;a+=3)for(let b=a-20;b<a;b+=3){const r=p(`q${q} ${a}-${b} 3 min left`);if(r.lead!==a-b||r.left!==(4-q)*12+3){f++;if(f<20)console.log('GRID',q,a,b,r)}}
for(const [t,l,m,w] of ok){const r=p(t);if(r.exact!=null&&(Math.abs(r.exact-r.left)>.7||Number.isInteger(r.exact))){f++;console.log('EXACT',t,r)}delete r.exact;try{a.deepEqual(r,{lead:l,left:m,who:w})}catch{f++;console.log('FAIL',t,r)}}
for(const t of bad){if(!p(t).error){f++;console.log('SHOULD FAIL',t,p(t))}}
for(const [t,x] of [['down 10 with 2:30 left in the 4th',2.5],['q3 101-90, 4:12 left',16.2],['down 10, 3 minutes left',undefined],['up 4 with 30 seconds left',.5]]){const r=p(t).exact;if(r!==x&&!(Math.abs(r-x)<1e-9)){f++;console.log('EXACT',t,r)}}
console.log(`${ok.length+bad.length-f}/${ok.length+bad.length} passed`);process.exit(f?1:0);
