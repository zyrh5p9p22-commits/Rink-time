const fs=require('fs'),src=fs.readFileSync('site/index.html','utf8').split('<script>')[1].split('</script>')[0];
const dir=fs.readFileSync('site/updates.js','utf8')+'\n'+fs.readFileSync('site/directory.js','utf8')
eval(dir+'\n'+src.split('let stars=[]')[0]+`
if(RINKS.length!==Object.keys(R).length)throw Error('duplicate id')
let seen=new Set
for(let s of S){
 const k=[s.r,s.d,s.a,s.t].join()
 if(!R[s.r]||!R[s.r].url||s.a>=s.b||seen.has(k))throw Error(k)
 seen.add(k)
}
console.log(RINKS.length,new Set(S.map(s=>s.r)).size,S.length,START)
}`)

// Run the same pure filter helpers used by the session list and date picker.
const assert=require('node:assert/strict');
new Function(src);
eval(dir+'\n'+src.split('let stars=[]')[0]+`
const valley=R['ma-west-concord-valley-sports-arena'];
assert.ok(townMatches('Concord',valley));
assert.ok(townMatches('West Concord',valley));
assert.ok(!townMatches('West Concord',{town:'Concord'}));
assert.ok(!townMatches('Concord',R.burns));
const noon={d:'2026-12-22',a:'11:30',b:'13:00'};
for (const part of ['am','lunch','pm'])assert.ok(matchesTime(noon,part,true));
assert.ok(!matchesTime(noon,'eve',false));
assert.ok(!matchesTime({...noon,a:'10:00',b:'11:00'},'lunch',false));
assert.ok(!matchesTime({...noon,a:'14:00',b:'15:00'},'lunch',false));
assert.ok(!matchesTime({...noon,b:'12:00'},'pm',false));
assert.ok(!matchesTime({...noon,a:'12:00'},'am',false));
for (const d of ['2026-12-26','2026-12-27']){
 assert.ok(!matchesTime({...noon,d},'lunch',true));
 assert.ok(matchesTime({...noon,d},'lunch',false));
}
}`);
