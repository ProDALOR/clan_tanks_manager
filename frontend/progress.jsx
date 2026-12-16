import React,{useEffect,useRef,useState} from 'react'

const num=n=>n.toLocaleString('ru')
const stamp=at=>new Date(at).toLocaleString('ru',{day:'2-digit',month:'2-digit',hour:'2-digit',minute:'2-digit'})
const percent=t=>t?.done?100:t?.value!=null&&t.goal?Math.min(100,t.value*100/t.goal):null
const shortLabel=label=>{
  if(/чистого|чист.*опыта/i.test(label))return 'Чистый опыт'
  if(/уничтожить.*машин/i.test(label))return 'Уничтожено'
  if(/победить в/i.test(label))return 'Победы'
  if(/нанести.*урона/i.test(label))return 'Урон'
  return label
}
function sample(players){
  const event={id:'demo',title:'Лучи надежды',season:'Сила времени · Этап 5',dates:'18.12.2026 – 28.12.2026'}
  const scores={}
  players.slice(0,-1).forEach(({id,name},i)=>{
    const tasks=['Чистый опыт','Уничтожено','Победы','Урон'].map((label,j)=>{
      const goal=[5000,15,20,60000][j]
      return {label,goal,value:i===0?goal:Math.floor(goal*((i*3+j*5)%11)/10),repeat:!j}
    })
    scores[id]={tasks,name,coupons:i*3,level:{value:Math.max(0,6-i),goal:6},at:Date.now()-i*60000}
  })
  return {events:[event],event,scores}
}
function Gauge({task,locked}){
  const pct=percent(task)
  if(pct==null)return <span className="evUnknown" title="Нет данных">—</span>
  const complete=pct===100
  return <div className={'evGauge '+(locked?'locked':complete?'finished':'')} title={shortLabel(task.label||'')}>
    <span>{task.value!=null?<>{num(task.value)} <small>/ {num(task.goal)}</small></>:'Выполнено'}{complete&&!locked&&<b>✓</b>}</span>
    {(!complete||locked)&&<div><i style={{width:pct+'%'}}/></div>}
  </div>
}
// The order, goals and even the set of objectives can differ across players.
function matrix(players,scores){
  const columns=new Map(), people=new Map(players.map(p=>[p.id,p.name]))
  for(const [id,s] of Object.entries(scores))if(!people.has(id))people.set(id,s.name)
  const rows=Array.from(people,([id,name])=>{
    const score=scores[id], cells=new Map()
    for(const task of score?.tasks||[]){
      const label=task.label.replace(/\s+/g,' ').trim()
      let key='task:'+label.toLocaleLowerCase('ru')
      while(cells.has(key))key+='*'
      cells.set(key,task)
      if(!columns.has(key))columns.set(key,{label,key,repeat:task.repeat})
    }
    const todo=[...cells.values()].filter(t=>!t.repeat)
    const done=todo.filter(t=>percent(t)===100).length
    const state=!score?'unknown':score.locked?'locked':todo.length&&done===todo.length?'done':'active'
    return {id,name,score,cells,state,done,total:todo.length}
  })
  return {rows,columns:[...columns.values()]}
}
function useProgress(clan,eventId,refresh,demo){
  const [data,setData]=useState(null), [error,setError]=useState(false)
  const cache=useRef(null)
  useEffect(()=>{
    if(demo)return
    if(cache.current?.clan!==clan){cache.current=null;setData(null)}
    const controller=new AbortController()
    let pending=false
    async function load(){
      if(document.hidden||pending)return
      pending=true
      try{
        const q=new URLSearchParams({clan})
        const last=cache.current
        if(eventId)q.set('event',eventId)
        if(last?.event&&(!eventId||last.event.id===eventId)){
          q.set('event',last.event.id)
          q.set('since',last.event.revision)
        }
        const res=await fetch('./api/progress?'+q,{signal:controller.signal,cache:'no-store'})
        if(!res.ok)throw Error()
        let json=await res.json()
        if(!eventId&&last?.event&&json.events[0]&&json.events[0].id!==last.event.id){
          const latest=await fetch('./api/progress?'+new URLSearchParams({clan}),{signal:controller.signal,cache:'no-store'})
          if(!latest.ok)throw Error()
          json=await latest.json()
        }
        if(controller.signal.aborted)return
        cache.current=json.unchanged?{...last,events:json.events}:{...json,clan}
        setData(cache.current);setError(false)
      }catch{if(!controller.signal.aborted)setError(true)}
      finally{pending=false}
    }
    load()
    const timer=setInterval(load,30000)
    document.addEventListener('visibilitychange',load)
    return ()=>{clearInterval(timer);controller.abort();document.removeEventListener('visibilitychange',load)}
  },[clan,eventId,refresh,demo])
  return {data,error,clear:()=>{setData(null);cache.current=null;setError(false)}}
}

// One subscription per clan, even when several reserves share the same event.
export function TeamEvents({clan,players,demo,refresh,publish}){
  const {data,error}=useProgress(clan,'',refresh,demo)
  const ids=players.map(p=>p.id).join(',')
  useEffect(()=>{
    const snapshot=CTM_DEMO&&demo?sample(players):data
    const fallback=error?{label:'Нет связи',title:'Не удалось получить данные события'}:
      !snapshot?{label:'Загрузка…'}:snapshot.event?{label:'Нет отчёта',title:snapshot.event.title+' · Для обновления нажмите F9 в ангаре'}:
      {label:'Нет отчётов',title:'Игроки клана ещё не передали данные события. Для обновления нажмите F9 в ангаре.'}
    const scores={fallback}
    for(const [id,score] of Object.entries(snapshot?.scores||{})){
      const tasks=score.tasks.filter(t=>!t.repeat)
      const done=tasks.filter(t=>percent(t)===100).length
      const level=score.level
      const state=error?'stale':score.locked?'locked':tasks.length&&done===tasks.length?'done':'active'
      const status={stale:'Нет связи',locked:'Закрыто',done:'Выполнено',active:tasks.length?'В процессе':'Активно'}[state]
      const label=[status,level?level.value+'/'+level.goal:tasks.length?done+'/'+tasks.length:''].filter(Boolean).join(' · ')
      const lines=[snapshot.event.season,snapshot.event.title,snapshot.event.dates,status,level?'Прогресс '+level.value+'/'+level.goal:'',
        score.coupons!=null?'Купоны · '+num(score.coupons):'',
        ...score.tasks.map(t=>shortLabel(t.label)+' · '+(t.done?'✓':t.value==null?'—':num(t.value)+' / '+num(t.goal))),
        stamp(score.at),error?'Нет связи':''].filter(Boolean)
      const bars=score.tasks.map(t=>({
        title:shortLabel(t.label),name:shortLabel(t.label).replace('Чистый опыт','Опыт')+(t.repeat?' ↻':''),pct:percent(t),
        counter:t.done?'✓':t.value==null||!t.goal?'—':num(t.value)+' / '+num(t.goal)
      }))
      const pending=tasks.map(percent).filter(v=>v!=null&&v<100)
      const priorities=error||score.locked||!tasks.length||tasks.every(t=>percent(t)==null)?null:{
        done, complete:done===tasks.length, nearest:pending.length?Math.max(...pending):null
      }
      scores[id]={state,priorities,label,title:lines.join('\n'),bars,stale:error,locked:score.locked}
    }
    publish(prev=>({...prev,[clan]:scores}))
  },[data,error,demo,clan,publish,ids])
  return null
}
export default function Progress({clan,players,demo,refresh}){
  const [eventId,select]=useState(()=>new URLSearchParams(location.search).get('event')||'')
  const {data,error,clear}=useProgress(clan,eventId,refresh,demo)
  const [query,search]=useState(''), [filter,show]=useState('all')
  const [sort,order]=useState({key:'name',dir:1})
  const {events=[],event,scores={}}=(CTM_DEMO&&demo?sample(players):data)||{}
  function switchEvent(id){
    const url=new URL(location.href)
    url.searchParams.set('event',id);history.replaceState(null,'',url)
    select(id);show('all');search('');order({key:'name',dir:1});clear()
  }
  if(!event)return <section className="evEmpty"><h2>{error?'Не удалось загрузить события':!demo&&!data?'Загружаем события…':'Пока нет данных о событиях'}</h2>
    {error?<p>Проверьте соединение и обновите список.</p>:data&&<p>Данные кланового сезона передаются при синхронизации ангара с модом 0.6.35 или новее. Для обновления нажмите F9 в ангаре.</p>}
    {!!players.length&&<p>Игроков клана · {players.length}</p>}</section>
  const {rows,columns}=matrix(players,scores)
  const groups=[['all','Все'],['active','В процессе'],['done','Выполнено'],['locked','Недоступно'],['unknown','Нет данных']]
  const count=state=>state==='all'?rows.length:rows.filter(r=>r.state===state).length
  const hasLevel=rows.some(r=>r.score?.level)
  const hasCoupons=rows.some(r=>r.score?.coupons!=null)
  const metric=r=>sort.key==='coupons'?r.score?.coupons:sort.key==='level'?percent(r.score?.level):percent(r.cells.get(sort.key))
  const visible=rows.filter(r=>(filter==='all'||filter===r.state)&&r.name.toLowerCase().includes(query.trim().toLowerCase())).sort((a,b)=>{
    const names=a.name.localeCompare(b.name,'ru')
    if(sort.key==='name')return names*sort.dir
    const x=metric(a),y=metric(b)
    if(x==null||y==null)return (x==null)-(y==null)||names
    return (x-y)*sort.dir||names
  })
  function heading(key,title,desc){
    const active=sort.key===key
    return <th key={key} scope="col" aria-sort={active?(sort.dir===1?'ascending':'descending'):'none'}>
      <button title={desc||title} onClick={()=>order({key,dir:active?-sort.dir:key==='name'?1:-1})}>
        <span>{({'Чистый опыт':'★','Урон':'✦','Уничтожено':'⊗','Победы':'⚑'})[title.replace(' ↻','')]||''} {title}</span><b>{active?(sort.dir===1?'↑':'↓'):'↕'}</b>
      </button></th>
  }
  return <section className="evBoard">
    <div className="evHead">
      <div><div className="evSeason">{event.season} {event.dates&&<span>{event.dates}</span>}</div>
        <h2>{event.title}</h2></div>
      {events.length>1&&<select value={event.id} aria-label="Событие" onChange={e=>switchEvent(e.target.value)}>
        {events.map(e=><option key={e.id} value={e.id}>{[e.season,e.title,e.dates].filter(Boolean).join(' · ')}</option>)}
      </select>}
      <div className="evTotals"><strong>{rows.length-count('unknown')} <small>/ {rows.length}</small></strong>передали данные</div>
    </div>
    {error&&<p role="alert">Сервер недоступен. Показаны последние данные.</p>}
    <div className="evTools">
      <select className="mobileSort" aria-label="Сортировка событий" value={sort.key} onChange={e=>order({key:e.target.value,dir:e.target.value==='name'?1:-1})}>
        <option value="name">Игрок</option>{hasLevel&&<option value="level">Награды</option>}{hasCoupons&&<option value="coupons">Купоны</option>}
        {columns.map(t=><option key={t.key} value={t.key}>{shortLabel(t.label)}</option>)}
      </select>
      <button className="mobileSort" aria-label="Направление сортировки" onClick={()=>order({...sort,dir:-sort.dir})}>{sort.dir===1?'↑':'↓'}</button>
      {groups.map(([key,title])=>(count(key)>0||filter===key)&&<button key={key} aria-pressed={filter===key} onClick={()=>show(key)}>{title} <b>{count(key)}</b></button>)}
      <input type="search" aria-label="Поиск игрока" placeholder="Поиск по нику" value={query} onChange={e=>search(e.target.value)}/>
    </div>
    {!columns.length&&<p className="evGuide">Клиент пока не передал счётчики отдельных задач.</p>}
    <div className="evScroll">
      <table aria-label="Прогресс клана"><thead><tr>
        {heading('name','Игрок')}
        {hasLevel&&heading('level','Прогрессия','Общий прогресс наград')}
        {hasCoupons&&heading('coupons','Купоны','Баланс кланового магазина')}
        {columns.map(t=>heading(t.key,shortLabel(t.label)+(t.repeat?' ↻':''),shortLabel(t.label)))}

      </tr></thead>
      <tbody>{visible.map(r=><tr key={r.id}>
        <th scope="row" title={r.score?'Обновлено '+stamp(r.score.at):'Нет отчёта'}>{r.name}{r.state==='locked'&&<small className="evState">До старта</small>}</th>
        {hasLevel&&<td data-label="Награды"><Gauge task={r.score?.level}/></td>}
        {hasCoupons&&<td className="evCoupons" data-label="Купоны">{r.score?.coupons==null?'—':num(r.score.coupons)}</td>}
        {columns.map(t=><td key={t.key} data-label={shortLabel(t.label)+(t.repeat?" ↻":"")}><Gauge task={r.cells.get(t.key)} locked={r.score?.locked}/></td>)}

      </tr>)}</tbody></table>
      {!visible.length&&<p>Нет подходящих игроков</p>}
    </div>
    <div className="evGuide">
      <span>Данные обновляются при синхронизации ангара. Прочерк означает, что данных нет.</span>
      {columns.some(t=>t.repeat)&&<span>↻ Возобновляемые задачи считаются отдельно.</span>}

    </div>
  </section>
}
