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
