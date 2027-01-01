function summarize(text) {
  const lines=text.match(/[^.!?\n]+[.!?]*/gu).map(s=>s.trim()).filter(Boolean)
  const counts=new Map()
  const words=lines.map(line=>line.toLowerCase().match(/[\p{L}\p{N}_]{3,}/gu)||[])
  for(const row of words) for(const w of row) counts.set(w,(counts.get(w)||0)+1)
  const score=row=>[...new Set(row)].reduce((sum,w)=>sum+counts.get(w),0)/Math.sqrt(row.length||1)
  return words.map((row,i)=>({i,score:score(row)})).sort((a,b)=>b.score-a.score)
    .slice(0,2).sort((a,b)=>a.i-b.i).map(x=>lines[x.i]).join(' ')
}
function operate(action,text){
  const key='orbit-studio-v1'
  const s=(action!=='reset'&&JSON.parse(localStorage.getItem(key)))||
    {credit:20,on:true,cost:0,earned:0,done:0,queue:[],log:[],next:1}
  let job_id
  s.on=true
  const balance=()=>s.credit+s.earned-s.cost
  if(action==='tick' && !s.running && Date.now()>=(s.nextRun||0) && balance()>=10){
    s.running={id:s.next++,text,start:Date.now()}
    s.cost+=10
  }
  if(action==='tick' && s.running && Date.now()-s.running.start>=2300){
    const {id,text}=s.running
    s.log.unshift({id,c:10,auto:true,output:summarize(text)})
    s.running=null;s.nextRun=Date.now()+4700
    s.done++;s.earned+=50
  }
  if(action==='queue'){
    const c=10*Math.ceil(Array.from(text.trim()).length/1000)
    if(!/[^.!?\s]/.test(text)||c>=50)throw Error('Enter up to 4,000 characters.')
    job_id=s.next++
    s.queue.push({id:job_id,c,text})
    s.queue.sort((a,b)=>a.c-b.c||a.id-b.id)
  }
  while(s.queue.length&&s.queue[0].c<=balance()){
    const {id,c,text}=s.queue.shift()
    s.log.unshift({id,c,output:summarize(text)})
    s.log.length=Math.min(s.log.length,100)
    s.done++;s.cost+=c;s.earned+=50
  }
  s.log.length=Math.min(s.log.length,100)
  if(action)localStorage.setItem(key,JSON.stringify(s))
  return {...s,balance:balance(),pending:s.queue.length,affordable:s.queue[0]?.c<=balance(),job_id}
}
