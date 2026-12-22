/* Dictation writes numbers its own way: "630 left", "2.15 left", "after 3/4", "a 16. Point game". Put them back first.
   Written from what Whisper base.en made of the spoken test questions (scripts/spoken.py). */
function heard(text){
 const T='(?=,? (?:left|remaining|to go|to play|on the clock|in the|in q|in a))',ok=(m,s)=>+m<=12&&+s<60;
 let t=text.toLowerCase().replace(/[?!]+/g,' ').replace(/\.\s*$/,'').replace(/(\d)\/4(?:th)? quarter/g,'$1, 4th quarter')
  .replace(/\b3\/4\b/g,'3 quarters').replace(/\b(\d{1,2}) 1\/2\b/g,'$1 and a half').replace(/\b(?:the|a) minute and a half\b/g,'a minute and a half')
  .replace(/\bq ?-?([1-4])[- ,]*(\d{1,2})[-: ]?(\d\d)\b(?! ?(?:-|–|to) ?\d)/g,(a,q,m,s)=>ok(m,s)?`q${q} ${m}:${s}`:a)
  .replace(new RegExp('(^|[^\\d.:\/-])(\\d{1,2})[ .\/-]?(\\d\\d)'+T,'g'),(a,p,m,s,i,all)=>ok(m,s)&&!/\b(?:up|down|by|of|ahead|behind|leads?|leading|trails?|trailing|losing|winning)$/.test(all.slice(0,i))?`${p}${m}:${s}`:a)
  .replace(/\b(\d{1,2})\. ?(?=point|pt|game)/g,'$1 point ').replace(/point point/g,'point').replace(/\bmid-(?=\d)/g,'mid ')
  .replace(/\bgone on\b/g,'gone in').replace(/\b(in|of|into) a (?=first|second|third|fourth|half\b)/g,'$1 the ')
  .replace(/\b(?:to )?1, (?=1\d\d\b)/g,m=>m.startsWith('to')?'to ':'').replace(/\b1 (1\d\d) to (?:1 )?(1\d\d|\d\d)\b/g,'$1 to $2').replace(/\bhalf way\b/g,'halfway').replace(/\btrailed\b/g,'trails').replace(/\ba head\b/g,'ahead').replace(/\bunder dogs?\b/g,'underdog').replace(/\bthe favou?r (?=is|was|leads?|trails?|up|down)/g,'the favorite ').replace(/\b(?:lays?|laid|leaves) by (?=\d)/g,'leads by ')
  .replace(/\b(up|down|by|ahead|behind) (\d{1,2})(?:st|nd|rd|th)\b/g,'$1 $2');
 if(!/\b(up|down|lead\w*|ahead|behind|trail\w*|by|losing|winning|points?|tied?|even|level)\b|\d ?(?:-|–|to) ?\d/.test(t))t=t.replace(/\b(?:of|had) (\d{1,2})\b(?!:)/,'up $1');
 return t}
/* Plain words to {lead, left, who}. left = minutes left in regulation. Returns {error} when it can't tell. */
const W={one:1,two:2,three:3,four:4,five:5,six:6,seven:7,eight:8,nine:9,ten:10,eleven:11,twelve:12,thirteen:13,fourteen:14,fifteen:15,sixteen:16,seventeen:17,eighteen:18,nineteen:19,twenty:20,thirty:30};
function parseAsk(text){const h=parseRaw(heard(text));if(!h.error)return h;const r=parseRaw(text);return r.error?h:r} // the repair must never cost a typed question
function parseRaw(text){
 let s=' '+text.toLowerCase().replace(/\b1st half\b/g,'first half').replace(/\b2nd half\b/g,'second half').replace(/\b([1-4])q\b/g,'q$1').replace(/\bfavs?\b/g,'favorite').replace(/[’']/g,"'").replace(/\b(twenty|thirty)[- ](one|two|three|four|five|six|seven|eight|nine)\b/g,(_,a,b)=>W[a]+W[b]).replace(/\b[a-z]+\b/g,w=>W[w]??w)+' ';
 s=s.replace(/\ba dozen\b/g,'12').replace(/\b(?:a|1) min(?:ute)? and a half\b/g,'1:30').replace(/\b\d ?(?:-|–|to) ?\d in the series\b/g,' ').replace(/\bhalf a quarter (?=to go|to play|left|remaining)/g,'6 minutes ').replace(/\b(?:a|1) quarter (?=to go|to play|left|remaining)/g,'12 minutes ').replace(/\b(?:under|less than|about|over) a min(?:ute)?\b|\ba min(?:ute)?\b/g,'1 minute').replace(/\bhalf an? hour\b/g,'30 minutes').replace(/\bat the break\b/g,'at halftime').replace(/\b(\d{1,2}) and a half(?: min(?:ute)?s?\b|(?= (?:to go|to play|left|remaining)\b))/g,(_,n)=>n+':30');
 let q=null,left=null,add=0,m;
 // time already played: '3 minutes into the 4th', '7 minutes gone in Q3', '2 minutes into the second half'
 const O={first:1,second:2,third:3,fourth:4,final:4,last:4};
 if((m=s.match(/\b(\d{1,2})(?: ?min(?:ute)?s?)? (?:into|gone in|gone from|deep into) (?:the )?(?:(first|second) half|q ?([1-4])|quarter ([1-4])|([1-4])(?:st|nd|rd|th)(?: quarter)?|(first|second|third|fourth|final|last)(?: quarter)?)\b/))){
  const hf=m[2],qq=+(m[3]||m[4]||m[5])||O[m[6]],len=hf?24:12;if(+m[1]>len)return{error:'That is more minutes than there are. Which minute did you mean?'};
  left=(hf?(hf=='first'?48:24):(5-qq)*12)-m[1];s=s.replace(m[0],' ')}
 else if(((m=s.match(/\b(?:(?:in|of|before|until|till|to) )?(?:the )?(first|second) half\b/))||(m=s.match(/\b(?:in|of|before|until|till|to) (?:the )?()half\b/)))&&/\d/.test(s)&&/\b(?:left|remaining|to go|to play|before|until|till)\b/.test(s)){add=m[1]=='second'?0:24;s=s.replace(m[0],' ')}
 m=left!=null||add?null:s.match(/\b(?:q|quarter )([1-4])\b|\b([1-4])(?:st|nd|rd|th)\b|\b(first|second|third|fourth|final|last) (?:quarter|q)\b|\b(?:in|into|through|of|to start|starting|entering|early|late|mid) (?:the )?(first|second|third|fourth)\b|\b(?:after|end of) (?:the )?([1-3])(?: quarters?\b|(?=[ ,.?]*$))/);
 if(m&&/\b(entering|into|to start|starting)(?: the)? ?$/.test(s.slice(0,m.index)))s+=' start ';
 if(m){const aft=m[5];if(/\bearly\b/.test(m[0]))s+=' early ';if(/\blate\b/.test(m[0]))s+=' late ';if(/\bmid\b/.test(m[0]))s+=' middle ';q=+(m[1]||m[2]||m[5])||O[m[3]||m[4]];const into=/\b(into|entering|to start|starting)\b/.test(m[0]);if(aft)s+=' after ';if(into)s+=' start ';s=s.replace(m[0],' ')}
 if(/\bovertime\b|\bot\b/.test(s))return{error:'The chart covers regulation time only.'};
 if(left!=null);
 else if((m=s.match(/\b(\d{1,2}):(\d{2})\b/))){left=+m[1]+m[2]/60;s=s.replace(m[0],' ')}
 else if((m=s.match(/\b(\d{1,2})(?:\.\d)? ?(?:min(?:ute)?s?|m)\b/))||(m=s.match(/\b(?:with|and) (?:about |only |just )?(\d{1,2}) (?:to go|to play|left|remaining)\b/))||(m=s.match(/\b(\d{1,2}) (?:to go|to play|left|remaining)\b/))){left=+m[1];s=s.replace(m[0],' ')}
 else if((m=s.match(/\b(\d{1,2}) ?sec(?:ond)?s?\b/))){left=m[1]/60;s=s.replace(m[0],' ')}
 if(left!=null&&left>12&&q)return{error:'A quarter is 12 minutes. Which minute did you mean?'};
 if(left!=null)left+=add+(q?(4-q)*12:0);
 else if(/\bhalf ?time\b|\b(?:at|by) (?:the )?half\b/.test(s))left=24;
 else if(q)left=/\b(midway|halfway|middle|mid)\b/.test(s)?(4-q)*12+6:/\b(end|after)\b/.test(s)?(4-q)*12:/\b(start|started|beginning)\b/.test(s)?(5-q)*12:/\bearly\b/.test(s)?(4-q)*12+10:/\blate\b/.test(s)?(4-q)*12+2:null;
 if(left==null)return{error:'How much time is left? Try "10 minutes left" or "Q3 4:30".'};
 const exact=Math.max(0,Math.min(47,left));if(left>47)left=47;if(left<1)left=1;
 if(/\b(possessions?|scores|buckets|baskets)\b/.test(s))return{error:'How many points is that? One score can be 2 or 3.'};
 // 'up 20 but now it's 5': only what follows 'now' counts. Two different leads and no 'now': ask.
 if((m=s.match(/\bnow\b(.*)$/))&&/\d|\b(tied|tie|level|even)\b/.test(m[1])){s=' '+m[1];if(!/\b(up|down|lead\w*|ahead|trail\w*|behind|losing|winning|by)\b|\d ?(?:-|–)|point|pts?\b/.test(s))s=s.replace(/\b(\d{1,2})\b/,'by $1')}
 else{const all=[...s.matchAll(/\b(?:up|down|ahead|behind|trail\w*|lead\w*)(?: by)? (\d{1,2})\b(?! ?[-–:])/g)].map(x=>x[1]);if(new Set(all).size>1)return{error:'I see two leads there. Which one is it now?'}}
 let lead=null;
 if(/\b(tied|tie|level|even)\b/.test(s))lead=0;
 else if((m=s.match(/\b(\d{2,3}) ?(?:-|–|to) ?(\d{2,3})\b/)))lead=Math.abs(m[1]-m[2]);
 else if((m=s.match(/\b[a-z]+ (\d{2,3}),? (?:and )?[a-z]+ (\d{2,3})\b/)))lead=Math.abs(m[1]-m[2]);
 else if((m=s.match(/\b(?:up|down|leads?|leading|ahead|trail(?:s|ing)?|behind|losing|winning)(?: by| is| of)?(?: about| like)? (\d{1,2})\b/))||(m=s.match(/\b(\d{1,2})[- ]?(?:point|pt|pts|points)\b/))||(m=s.match(/\b(?:by) (\d{1,2})\b/))||(m=s.match(/\b(\d{1,2}) (?:up|down|ahead|behind)\b/)))lead=+m[1];
 if(lead==null)return{error:'What is the score or the lead? Try "down 14" or "98-84".'};
 if(lead>30)return{error:'The chart stops at a 30 point lead. At this size it is over.'};
 // who is ahead: only when the words say favorite or underdog
 let who='';const f=s.match(/\bfavou?rites?\b|\bbetter team\b/),u=s.match(/\b(?:under)?dogs?\b|\bworse team\b/),behind=/\b(down|trail(?:s|ing)?|behind|losing)\b/.test(s),ahead=/\b(up|leads?|leading|ahead|winning)\b/.test(s);
 if(lead&&(behind!==ahead)&&(!!f!==!!u))who=f?(behind?'u':'f'):(behind?'f':'u');
 const o={lead,left:Math.round(left),who};if(exact!=o.left)o.exact=exact;return o;   // exact only when the typed time wasn't a whole minute
}
if(typeof module!='undefined')module.exports={parseAsk,parseRaw,heard};
