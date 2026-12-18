import React,{useEffect,useRef,useState,useMemo} from 'react'

const paths={
  reward:'M7 3h10v5a5 5 0 0 1-10 0z M7 5H3v2q0 4 5 4 M17 5h4v2q0 4-5 4 M12 13v5m-4 3h8l-1-3H9z',
  coupon:'M3 5h18v5a2 2 0 0 0 0 4v5H3v-5a2 2 0 0 0 0-4z M15 5v2m0 4v2m0 4v2',
  flag:'M5 22V3m0 1c6-5 9 4 15-1v11c-6 5-9-4-15 1',
  experience:'M12 2l3 6.5 7 .9-5.2 5 1.3 7-6.1-3.5-6.1 3.5 1.3-7-5.2-5 7-.9z',
  kills:'M20 12a8 8 0 1 1-16 0 8 8 0 1 1 16 0 M12 1v6m0 10v6M1 12h6m10 0h6',
  damage:'M14 2 4 14h7l-1 8 10-13h-7z',
  task:'M4 4h16v16H4z M8 12l3 3 5-6',
  calendar:'M3 5h18v16H3z M7 3v4m10-4v4M3 10h18',
  search:'M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0 M15 15l6 6'
}
export const TaskIcon=({icon})=><svg className="taskIcon" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
  <path d={Object.hasOwn(paths,icon)?paths[icon]:paths.task}/>
</svg>
const num=n=>n.toLocaleString('ru')
const stamp=at=>new Date(at).toLocaleString('ru',{day:'2-digit',month:'2-digit',hour:'2-digit',minute:'2-digit'})
const percent=t=>t?.percent??(t?.done?100:t?.goal&&t.value!=null?Math.min(100,100*t.value/t.goal):null)
function overall(score){
  const values=score?.metrics.filter(t=>t.role==='task').map(percent).filter(v=>v!=null)
  if(values?.length)return values.reduce((a,b)=>a+b,0)/values.length
  const other=score?.metrics.filter(t=>t.role!=='repeatable').map(percent).filter(v=>v!=null)
  return other?.length?other.reduce((a,b)=>a+b,0)/other.length:null
}
function sample(players){
  const event={id:'demo',title:'Лучи надежды',season:'Сила времени · Этап 5',dates:'18.12.2026 – 28.12.2026'}
  const scores={}
  const lastByGroup=new Map(players.map(p=>[p.seen?.group||'main',p.id]))
  players.forEach(({id,name,seen},i)=>{
    if(i>0&&lastByGroup.get(seen?.group||'main')===id)return
    const tasks=['Чистый опыт','Уничтожено','Победы','Урон'].map((label,j)=>{
      const goal=[5000,15,20,60000][j]
      return {id:String(j),role:j?'task':'repeatable',order:10+j,label,goal,value:i===0?goal:Math.floor(goal*((i*3+j*5)%11)/10),percent:i===0?100:((i*3+j*5)%11)*10}
    })
    scores[id]={name,at:Date.now()-i*60000,metrics:[
      {role:'summary',id:'rewards',order:0,label:'Награды',icon:'reward',value:Math.max(0,6-i),goal:6},
      {role:'counter',id:'coupons',order:1,label:'Купоны',icon:'coupon',value:i*3},...tasks]}
  })
  return {events:[event],event,scores}
}
function summary(score){
  const tasks=score?.metrics.filter(m=>m.role==='task')||[]
  const done=tasks.filter(m=>percent(m)===100).length
  const state=!score?'unknown':score.locked?'locked':tasks.length&&done===tasks.length?'done':'active'
  return {tasks,done,state}
}
function applyColumns(layout){
  const rules=new Map(layout?.items.map((item,rank)=>[item.id,{...item,rank}]))
  return score=>{
    if(!score||!rules.size)return score
    const metrics=[]
    for(const metric of score.metrics){
      const col=rules.get(metric.id)||rules.get(metric.id.split(':',1)[0])
      if(col?.visible.web===false)continue
      metrics.push(col?{...metric,col,label:col.label,icon:col.icon}:metric)
    }
    return {...score,metrics}
  }
}
function counter(t){
  if(t.col?.format==='percent')return percent(t)==null?'—':Math.round(percent(t))+'%'
  if(t.value==null)return t.done&&t.col?.format!=='value'?'✓':'—'
  return t.goal&&t.col?.format!=='value'?num(t.value)+' / '+num(t.goal):num(t.value)
}
function Gauge({task,locked}){
  if(!task)return <span className="evUnknown" title="Нет данных">—</span>
  const pct=percent(task),complete=pct>=100
  const style=!complete&&!locked&&task.col?.color?{color:task.col.color}:undefined
  if(pct==null||task.col?.bar===false)return <span className="evValue" style={style}>{counter(task)}</span>
  const hint=task.value!=null&&task.goal?task.label+' · '+(complete?'Выполнено':'Осталось '+num(Math.max(0,task.goal-task.value))):task.label
  return <div className={'evGauge '+(locked?'locked':complete?'finished':'')} title={hint}>
    <span style={style}>{counter(task)}{complete&&!locked&&task.value!=null&&<b>✓</b>}</span>
    <div><i style={{width:pct+'%'}}/></div>
  </div>
}
// The order, goals and even the set of objectives can differ across players.
function matrix(players,scores,layout){
  const present=applyColumns(layout)
  const columns=new Map(), people=new Map(players.map(p=>[p.id,p.name]))
  for(const [id,s] of Object.entries(scores))if(!people.has(id))people.set(id,s.name)
  const rows=Array.from(people,([id,name])=>{
    const score=present(scores[id]), cells=new Map()
    for(const task of score?.metrics||[]){
      const label=task.label
      let key='metric:'+(task.col?.id??task.id)
      while(cells.has(key))key+='*'
      cells.set(key,task)
      if(!columns.has(key))columns.set(key,{label,key,icon:task.icon,repeat:task.role==='repeatable',order:task.col?.rank??(100+task.order),role:task.role,sortable:task.col?.sortable!==false})
    }
    const {state}=summary(score)
    return {id,name,score,cells,state,total:overall(score)}
  })
  return {rows,columns:[...columns.values()].sort((a,b)=>a.order-b.order)}
}
function useProgress(clan,eventId,refresh,demo,live,players,memory){
  const saved=memory?.snapshot
  const cache=useRef(saved?.clan===clan&&(!eventId||saved.event?.id===eventId)?saved:null)
  const [data,setData]=useState(cache.current), [error,setError]=useState(false)
  const team=!!players
  const signal=team?JSON.stringify(Object.fromEntries(players.filter(p=>/^[a-f0-9]{16}$/i.test(p.id))
    .map(p=>[p.id,live?.progress?.[p.id]||0]).sort(([a],[b])=>a.localeCompare(b)))):live?.events
  useEffect(()=>{
    if(demo)return
    if(cache.current?.clan!==clan){cache.current=null;setData(null)}
    const versions=team?JSON.parse(signal):{}
    let pending=false,disposed=false,controller,timer
    async function load(force=false){
      if(document.hidden||pending||disposed)return
      clearTimeout(timer)
      pending=true
      controller=new AbortController()
      const timeout=setTimeout(()=>controller.abort(),12000)
      try{
        const q=new URLSearchParams({clan})
        const last=cache.current
        const ids=Object.keys(versions)
        const changed=ids.filter(id=>force||!last||last.refresh!==refresh||last.versions[id]!==versions[id])
        if(team)q.set('players',changed.join(','))
        if(eventId)q.set('event',eventId)
        if(last?.event&&(!eventId||last.event.id===eventId))q.set('since',last.event.revision)
        let json={}
        if(!team||changed.length){
          const res=await fetch('./api/progress?'+q,{signal:controller.signal,cache:'no-store'})
          if(!res.ok)throw Error()
          json=await res.json()
        }
        if(disposed)return
        if(team)json={versions,refresh,team:Object.fromEntries(ids.map(id=>[id,changed.includes(id)?json.team[id]:last.team[id]]))}
        else if(json.unchanged)json={...last,events:json.events}
        else if(json.ids){json.columns??=last.columns;json.scores=Object.fromEntries(json.ids.map(id=>[id,json.scores[id]||last.scores[id]]))}
        cache.current={...json,clan,signal,refresh,received:Date.now()}
        if(memory)memory.snapshot=cache.current
        setData(cache.current);setError(false)
        timer=setTimeout(()=>load(true),180000)
      }catch{
        if(!disposed){setError(true);timer=setTimeout(()=>load(true),10000)}
      }finally{clearTimeout(timeout);pending=false}
    }
    const resume=()=>{
      if(document.hidden)return
      const cached=cache.current
      if(!cached||cached.signal!==signal||cached.refresh!==refresh||Date.now()-cached.received>=180000||signal==null)load(true)
    }
    const last=cache.current
    const remaining=last?180000-(Date.now()-last.received):0
    if(remaining>0&&signal!=null&&last.signal===signal&&last.refresh===refresh&&(!eventId||eventId===last.event?.id))
      timer=setTimeout(()=>load(true),remaining)
    else if(signal==null)timer=setTimeout(load,500)
    else load(!!last&&remaining<=0)
    document.addEventListener('visibilitychange',resume)
    return ()=>{disposed=true;clearTimeout(timer);controller?.abort();document.removeEventListener('visibilitychange',resume)}
  },[clan,eventId,refresh,demo,signal,team,memory])
  return {data,error,clear:()=>{setData(null);cache.current=null;if(memory)memory.snapshot=null;setError(false)}}
}

export function useTeamEvents(clan,players,demo,refresh,live,memory){
  const {data,error}=useProgress(clan,'',refresh,demo,live,players,memory)
  const demoPlayers=CTM_DEMO&&demo?players:null
  return useMemo(()=>teamScores(data,error,demoPlayers,live?.columns),[data,error,demoPlayers,live?.columns])
}
function teamScores(data,error,demoPlayers,layout){
  const present=applyColumns(layout)
  const snapshot=demoPlayers?sample(demoPlayers):null
  const records=snapshot?Object.entries(snapshot.scores).map(([id,score])=>[id,{...snapshot.event,score}]):Object.entries(data?.team||{})
  const fallback=error?{label:'Нет связи',title:'Не удалось получить данные события'}:
    !snapshot&&!data?{label:'Загрузка…'}:{label:'Нет отчёта',title:'Для обновления нажмите F9 в ангаре'}
  const scores={fallback}
  for(const [id,event] of records){
      if(!event)continue
      const score=present(event.score)
      const {tasks,done,state:current}=summary(score)
      const state=error?'stale':current
      const status={stale:'Нет связи',locked:'Закрыто',done:'Выполнено',active:tasks.length?'В процессе':'Активно'}[state]
      const featured=score.metrics.find(t=>t.col?.featured)
      const label=[status,featured?counter(featured).replace(' / ','/'):tasks.length?done+'/'+tasks.length:''].filter(Boolean).join(' · ')
      const lines=[event.season,event.title,event.dates,status,
        ...score.metrics.map(t=>t.label+' · '+counter(t)),
        stamp(score.at),error?'Нет связи':''].filter(Boolean)
      const bars=score.metrics.filter(t=>t.col?.bar!==false&&(t.role==='task'||t.role==='repeatable')).map(t=>({
        icon:t.icon,title:t.label,name:t.label+(t.role==='repeatable'?' ↻':''),pct:percent(t),counter:counter(t)
      }))
      const pending=tasks.map(percent).filter(v=>v!=null&&v<100)
      const priorities=error||score.locked||!tasks.length||tasks.every(t=>percent(t)==null)?null:{
        done, complete:done===tasks.length, nearest:pending.length?Math.max(...pending):null
      }
      scores[id]={state,priorities,label,title:lines.join('\n'),bars,stale:error,locked:score.locked}
  }
  return scores
}
export default function Progress({clan,players,demo,refresh,live,memory}){
  const [eventId,select]=useState(()=>new URLSearchParams(location.search).get('event')||'')
  const {data,error,clear}=useProgress(clan,eventId,refresh,demo,live,null,memory)
  const [query,search]=useState(memory.query||''), [filter,show]=useState(memory.filter||'all')
  const [requestedSort,order]=useState(memory.sort||{key:'name',dir:1})
  let sort=requestedSort
  useEffect(()=>{Object.assign(memory,{query,filter,sort:requestedSort,eventId})},[memory,query,filter,requestedSort,eventId])
  const {events=[],event,scores={}}=(CTM_DEMO&&demo?sample(players):data)||{}
  function switchEvent(id){
    const url=new URL(location.href)
    url.searchParams.set('event',id);history.replaceState(null,'',url)
    select(id);show('all');search('');order({key:'name',dir:1});clear()
  }
  if(!event)return <section className="evEmpty"><h2>{error?'Не удалось загрузить события':!demo&&!data?'Загружаем события…':'Пока нет данных о событиях'}</h2>
    {!error&&data&&<p>Нажмите F9 в ангаре для синхронизации.</p>}</section>
  const {rows,columns}=matrix(players,scores,data?.columns)
  if(sort.key!=='name'&&sort.key!=='overall'&&!columns.some(c=>c.key===sort.key&&c.sortable))sort={key:'name',dir:1}
  const groups=[['all','Все'],['active','В процессе'],['done','Выполнено'],['locked','До старта'],['unknown','Нет данных']]
  const count=state=>state==='all'?rows.length:rows.filter(r=>r.state===state).length
  const mixed=count('locked')>0&&count('locked')<rows.length-count('unknown')
  const metric=r=>{
    if(sort.key==='overall')return r.total
    const item=r.cells.get(sort.key)
    if(item?.col?.format==='value')return item.value
    if(item?.col?.format==='percent')return percent(item)
    return item?.goal&&item.value!=null?item.value/item.goal:item?.done?1:item?.value
  }
  const visible=rows.filter(r=>(filter==='all'||filter===r.state)&&r.name.toLowerCase().includes(query.trim().toLowerCase())).sort((a,b)=>{
    const names=a.name.localeCompare(b.name,'ru')
    if(sort.key==='name')return names*sort.dir
    const x=metric(a),y=metric(b)
    if(x==null||y==null)return (x==null)-(y==null)||names
    return (x-y)*sort.dir||names
  })
  function heading(key,title,desc,sortable=true){
    if(!sortable)return <th key={key} scope="col" title={desc}>{title}</th>
    const active=sort.key===key
    return <th key={key} scope="col" aria-sort={active?(sort.dir===1?'ascending':'descending'):'none'}>
      <button title={desc||title} onClick={()=>order({key,dir:active?-sort.dir:key==='name'?1:-1})}>
        <span>{title}</span><b aria-hidden="true">{active?(sort.dir===1?'↑':'↓'):'↕'}</b>
      </button></th>
  }
  return <section className="evBoard">
    <div className="evHead">
      <div className="evTitle"><h2>{event.title}</h2>
        {event.season&&event.season!==event.title&&<span>{event.season}</span>}
      </div>
      {event.dates&&<span className="evDates"><TaskIcon icon="calendar"/>{event.dates}</span>}
      {events.length>1&&<select value={event.id} aria-label="Событие" onChange={e=>switchEvent(e.target.value)}>
        {events.map(e=><option key={e.id} value={e.id}>{[e.season,e.title,e.dates].filter(Boolean).join(' · ')}</option>)}
      </select>}
    </div>
    {error&&<p role="alert">Сервер недоступен. Показаны последние данные.</p>}
    <div className="evTools">
      <select className="mobileSort" aria-label="Сортировка событий" value={sort.key} onChange={e=>order({key:e.target.value,dir:e.target.value==='name'?1:-1})}>
        <option value="name">Игрок</option>
        <option value="overall">Прогресс</option>
        {columns.filter(t=>t.sortable).map(t=><option key={t.key} value={t.key}>{t.label}</option>)}
      </select>
      <button className="mobileSort" aria-label="Направление сортировки" onClick={()=>order({...sort,dir:-sort.dir})}>{sort.dir===1?'↑':'↓'}</button>
      {groups.map(([key,title])=>(count(key)>0||filter===key)&&<button key={key} aria-pressed={filter===key} onClick={()=>show(key)}>{title} <b>{count(key)}</b></button>)}
      {rows.some(r=>r.total!=null)&&<button className="sortProgress" aria-pressed={sort.key==='overall'}
        title="Средний прогресс основных задач. Если их нет, учитываются другие показатели с целью."
        onClick={()=>order({key:'overall',dir:sort.key==='overall'?-sort.dir:-1})}>
        Прогресс {sort.key==='overall'&&sort.dir===1?'↑':'↓'}</button>}
      <label className="evSearch"><TaskIcon icon="search"/><input type="search" aria-label="Поиск игрока" placeholder="Поиск по нику" value={query} onChange={e=>search(e.target.value)}/></label>
    </div>
    {!columns.length&&<p>Нет данных по задачам</p>}
    <div className="evScroll">
      <table aria-label="Прогресс клана"><thead><tr>
        {heading('name','Игрок')}
        {columns.map(t=>heading(t.key,<><TaskIcon icon={t.icon}/>{t.label}{t.repeat?' ↻':''}</>,t.repeat?t.label+' · Возобновляемая задача':t.label,t.sortable))}

      </tr></thead>
      <tbody>{visible.map(r=><tr key={r.id} className={r.state}>
        <th scope="row" title={r.score?'Обновлено '+stamp(r.score.at):'Нет отчёта'}>{r.name}{sort.key==='overall'&&r.total!=null&&<small className="evPercent">{Math.round(r.total)}%</small>}{mixed&&r.state==='locked'&&<small className="evState">До старта</small>}</th>
        {columns.map(t=><td key={t.key} className={t.role} data-label={t.label+(t.repeat?" ↻":"")}><Gauge task={r.cells.get(t.key)} locked={(t.role==='task'||t.repeat)&&r.score?.locked}/></td>)}

      </tr>)}</tbody></table>
      {!visible.length&&<p>Нет подходящих игроков</p>}
    </div>
  </section>
}
