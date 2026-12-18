import {useDirectory} from './directory'
import header from './header.json'
import Progress,{useTeamEvents,TaskIcon} from './progress'
import {InstallButton} from './installer'
import React,{useEffect,useState,useMemo,useRef} from 'react'
import {createRoot} from 'react-dom/client'
import {icons,states,types,roman,paths,modes} from './data'
import {demo} from './demo'
import {roomTitle,roomSummary} from './rooms'
import {Art,Slots,QuickSetup} from './equipment'
import {previewKey,knownSetup,vehicleCache,loadDetails,usePreviews} from './previews'
const norm=s=>s.toLowerCase().replace(/[-.\s]/g,'').replace(/ё/g,'е')
const time=ts=>new Date(ts).toLocaleTimeString('ru')
const queryParams=()=>new URLSearchParams(location.search)
function currentView(){
  return queryParams().get('room')||'players'
}
const age=at=>{
  if(!at)return 'Нет связи'
  const s=Math.max(0,Math.floor((Date.now()-at)/1000))
  return s<60?s+' с назад':s<3600?Math.floor(s/60)+' мин назад':Math.floor(s/3600)+' ч назад'
}
const status=(p,t)=>!demo&&Date.now()-p.at>320000?'stale':t.state
const blank={query:'',tier:'',type:'',nation:'',state:''}
function Icon({name}){
  return <i><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><path d={icons[name]}/></svg></i>
}
const root=document.getElementById('root')
const settings=root.dataset
function portalLink(value){
  try{
    const url=new URL(value||'../',location.href)
    if(['https:','http:'].includes(url.protocol)){
      if(!url.pathname.endsWith('/'))url.pathname+='/'
      return url.href
    }
  }catch{}
  return new URL('../',location.href).href
}
const portal=portalLink(settings.portal)
const home=new URL(header.logo.href,portal).href
const navigation=header.links.map(link=>({
  ...link,href:link.current?'./':new URL(link.href,portal).href
}))
function PortalHeader({children}){
  return <>
    <header className="portalHeader"><div className="header__container">
      <a className="logo" href={home}><span className="logo__badge">{header.logo.badge}</span><span>{header.logo.title}</span></a>
      <nav className="nav" aria-label="Портал">
        {navigation.map(link=><a key={link.label} className="nav__link" href={link.href}
          aria-current={link.current?'page':undefined}>{link.label}</a>)}
      </nav>
      {!demo&&<InstallButton/>}
    </div></header>
    <div className="wrap portalBar">
    {children}
    {CTM_DEMO&&<a className="modeLink" href={demo?'./':'./demo'}><Icon name={demo?'tank':'eye'}/>{demo?'К игре':'Предпросмотр'}</a>}
    </div>
  </>
}
function ModeIcon({kind}){
  return <Icon name={({squad:'users',train:'tank',special:'flag',fort:'shield',comp7:'rank'})[kind]||'rooms'}/>
}
function Readiness({people}){
  if(!people.length)return <span className="readiness">Нет состава</span>
  const ready=people.filter(p=>p.ready===true).length

  return <span className="readiness"><span>Готовы <b>{ready} / {people.length}</b></span>
    <span className="readyMeter" aria-hidden="true" style={{'--step':100/people.length+'%'}}><i style={{width:100*ready/people.length+'%'}}/></span>
  </span>
}
function Glyph({type}){return <i><svg viewBox="0 0 24 29"><path d={paths[[...types.keys()].indexOf(type)]||paths[2]} stroke="currentColor" strokeWidth="2" fill="none"/></svg></i>}
function Picture({v,big=false}){
  return v?.art?<img alt="" loading="lazy" decoding="async" src={'./art/'+(big?'large':'small')+'/'+encodeURIComponent(v.art)+'.png'} onError={e=>e.target.hidden=true} onLoad={e=>e.target.hidden=false}/>:null
}
function Badge({p,t}){
  const key=status(p,t)
  return <span className={'status '+key}>{states[key]}</span>
}
function SelectedStatus({ready}){
  return <span className={'confirm '+(ready===true?'yes':ready===false?'no':'na')}>
    {ready===true?<Icon name="check"/>:<b/>}{ready===true?'Готов':ready===false?'Не готов':'Нет данных'}
  </span>
}
function selectionLabel(p){
  if(p.stale)return 'Данные устарели'
  if(!p.liveAt&&!p.guest)return 'Нет сигнала от игрока'
  if(p.unselected)return 'Танк не выбран'
  if(p.candidate)return 'Выбор не подтверждён'
  return 'Выбор неизвестен'
}
function issue(p,t=chosenTank(p)){
  if(p.seen?.group==='observer')return ''
  if(p.stale)return 'Нет связи'
  if(!t)return selectionLabel(p)
  return restriction(p,t)||({crew:'Недокомплект',repair:'Нужен ремонт',busy:'В бою',locked:'Недоступен',stale:'Снимок устарел',unknown:'Нет данных о машине'}[status(p,t)])||
    (p.ready===null||p.ready===undefined?'Готовность неизвестна':'')
}
const hasProblem=p=>!!issue(p)
function chosenTank(p){
  if(!p.current)return null
  const known=p.tanks.find(t=>t.cd===p.current)
  const seen=p.seen?.cd===p.current?p.seen:null
  if(known)return known.art||!seen?.art?known:{...known,art:seen.art}
  return {cd:p.current,name:seen?.vehicle||'Машина №'+p.current,level:seen?.level,art:seen?.art,type:seen?.type}
}
function restriction(p,t){
  if(!p.rules||!t)return ''
  const {levels,slot,blocked}=p.rules
  if(levels.length&&t.level&&!levels.includes(t.level))return 'Уровни '+levels.map(roman).join(', ')
  if(slot.length&&!slot.includes(t.cd))return 'Не подходит для места'
  if(blocked.includes(t.cd)||p.current===t.cd&&p.excluded)return 'Ограничение режима'
  return ''
}
function RoomHeading({room,catalog,enter}){
  return <h1 className="roomHeading">{roomTitle(room)}
    {catalog.length>1&&<><Icon name="right"/><select aria-label="Сменить команду" value={room.key} onChange={e=>enter(e.target.value)}>
      {catalog.map(r=><option key={r.key} value={r.key}>{roomTitle(r)} ({r.people.length})</option>)}
    </select></>}
  </h1>
}
function ChangeMark({cd}){
  const prev=useRef(cd)
  const [changed,set]=useState(false)
  useEffect(()=>{
    if(prev.current===cd)return
    prev.current=cd
    set(true)
    const timer=setTimeout(()=>set(false),3200)
    return ()=>clearTimeout(timer)
  },[cd])
  return changed?<i className="changed" title="Игрок сменил машину"/>:null
}
const origin=t=>nations[t.art?.match(/^[A-Za-z]+(?=\d)/)?.[0]]
function filled(p,t){
  const setup=knownSetup(p,t)
  return setup?.optDevices&&setup.consumables?Math.min(3,setup.optDevices.length)+Math.min(3,setup.consumables.length):t.filled??-1
}
function matchingVehicles(p,filters){
  const q=norm(filters.query),playerMatch=q&&norm(p.name).includes(q)
  return p.tanks.filter(t=>(!q||playerMatch||norm(t.name).includes(q))
    &&(!filters.tier||+filters.tier===t.level)&&(!filters.type||filters.type===t.type)
    &&(!filters.nation||filters.nation===origin(t)?.[0])
    &&(!filters.state||filters.state===status(p,t)))
    .sort((a,b)=>Number(b.state==='ready')-Number(a.state==='ready')||filled(p,b)-filled(p,a)||b.level-a.level||a.name.localeCompare(b.name,'ru'))
}
function VehicleFilters({people,filters,filter,reset,active,team=false,children}){
  const {levels,models,countries,kinds}=useMemo(()=>{
    const tiers=new Set(), models=new Map(), countries=new Map(), kinds=new Set()
    for(const p of people)for(const t of p.tanks){
      if(team&&restriction(p,t))continue
      tiers.add(t.level);kinds.add(t.type)
      const country=origin(t)
      if(country)countries.set(...country)
      if(!models.has(t.name))models.set(t.name,{owners:0,ready:0,selected:0})
      const m=models.get(t.name)
      m.owners++
      if(status(p,t)==='ready')m.ready++
      if(p.current===t.cd)m.selected++
    }
    return {countries,kinds,levels:[...tiers].sort((a,b)=>b-a),models:[...models].sort((a,b)=>b[1].ready-a[1].ready||b[1].owners-a[1].owners)}
  },[people,team])
  const [expanded,toggleFilters]=useState(false)
  const count=[filters.nation,filters.tier,filters.type,filters.state].filter(Boolean).length
  return <div className={'filters'+(expanded?' showFilters':'')}>
    <button className="filterToggle" aria-expanded={expanded} onClick={()=>toggleFilters(!expanded)}>Фильтры{count?' · '+count:''} <Icon name="right"/></button>
    <label className="search"><Icon name="search"/><input id="query" type="search" list="models" autoComplete="off" value={filters.query} onChange={e=>filter('query',e.target.value)} placeholder="Поиск" title="Поиск по нику или машине" aria-label="Ник или машина"/>
    <datalist id="models">
      {people.map(p=><option key={p.id} value={p.name} label="Игрок"/>)}
      {models.map(([name,m])=><option key={'v-'+name} value={name} label={'Есть у '+m.owners+' · Готовы '+m.ready+' · Выбрали '+m.selected}/>)}
    </datalist></label>
    {(countries.size>1||filters.nation)&&<select className="nationFilter" aria-label="Нация" value={filters.nation} onChange={e=>filter('nation',e.target.value)}>
      <option value="">Нация</option>{[...countries].sort((a,b)=>a[1].localeCompare(b[1],'ru')).map(([id,name])=><option key={id} value={id}>{name}</option>)}
    </select>}
    {(levels.length>1||filters.tier)&&<div id="tier" role="group" aria-label="Уровень">
      {levels.map(n=><button type="button" key={n} aria-pressed={filters.tier===n} onClick={()=>filter('tier',filters.tier===n?'':n)}>{roman(n)}</button>)}
    </div>}
    {(kinds.size>1||filters.type)&&<div id="type" role="group" aria-label="Класс техники">
      {[...types].filter(([key])=>kinds.has(key)||filters.type===key).map(([key,title])=><button key={key} type="button" aria-label={title} title={title}
        aria-pressed={filters.type===key} onClick={()=>filter('type',filters.type===key?'':key)}><Glyph type={key}/></button>)}
    </div>}
    <button id="state" type="button" title="Показать готовые машины независимо от статуса игрока" aria-pressed={filters.state==='ready'}
      onClick={()=>filter('state',filters.state?'':'ready')}>Готов</button>
    {children}
    {(active||Object.values(filters).some(Boolean))&&<button id="reset" onClick={reset} title="Сбросить фильтры" aria-label="Сбросить фильтры"><Icon name="reset"/></button>}
  </div>
}
const observer=p=>p.seen?.group==='observer'
const reserve=p=>p.seen?.group==='reserve'
const needsOptions=p=>reserve(p)||p.ready!==true||!p.current
function EventMark({score}){
  if(!score?.bars)return <span aria-label={score?.label||'Нет отчёта'} className="eventMark noScore" title={score?.title||'Для обновления нажмите F9 в ангаре'}><Icon name="flag"/></span>
  return <span className={'eventMark '+score.state} title={score.title}><Icon name="flag"/>{score.label}</span>
}
function TaskBars({score}){
  if(!score?.bars?.length)return null
  return <div className={'taskSummary'+(score.locked||score.stale?' paused':'')}>
    <div className="taskBars">{score.bars.map(({title,name,pct,counter,icon},i)=><div key={i} className={'taskBar'+(pct===100?' complete':'')} title={title+' · '+counter}>
      <div><span><TaskIcon icon={icon}/>{name}</span><b>{pct===100?'✓':counter}</b></div>
      {pct===100?null:pct==null?<i className="unknownBar"/>:<progress max="100" value={pct} aria-label={title} aria-valuetext={counter}/>}
    </div>)}</div>
  </div>
}
function OptionKit({setup,pending}){
  const kit=setup
  if(!kit?.optDevices&&!kit?.consumables)return pending?<span className="kitPending artPending" aria-label="Загрузка"/>:<small>Нет комплектации</small>
  return <span className="optionKit" aria-busy={pending}>
    <span aria-label="Оборудование"><Slots items={kit.optDevices} equipment/></span>
    <span aria-label="Снаряжение"><Slots items={kit.consumables}/></span>
  </span>
}
function VehicleOptions({entry,open,cache:{cache,failed},more}){
  const {p,choices,vehicles}=entry
  return <div className="alternatives expanded" aria-label={'Техника · '+p.name}>
    {vehicles.map(t=>{
      const key=previewKey(p,t)
      const setup=knownSetup(p,t)||vehicleCache.get(key)?.setup||cache.get(key)
      return <button key={t.cd} className="optionTank" onClick={()=>open({p,t})} aria-label={t.name+' · '+states[status(p,t)]}>
        <span className="optionName" title={t.name+' · '+states[status(p,t)]}><i className={'light '+status(p,t)}/><Picture v={t}/><b>{t.name}</b></span>
        <OptionKit setup={setup} pending={!setup&&!cache.has(key)&&!failed}/>
      </button>
    })}
    {vehicles.length<choices.length&&<button className="moreChoices" onClick={more}>Ещё {Math.min(24,choices.length-vehicles.length)} из {choices.length-vehicles.length}</button>}
  </div>
}
const TeamRow=React.memo(function TeamRow({clan,sorting,p,choices,count,pin,setPeek,changeList,cache,open,score}){
  const opened=count>0&&choices.length>0
  const toggle=()=>changeList(p.id,opened?0:24)
  const t=chosenTank(p)
  const reason=restriction(p,t)
  const fault=issue(p,t)
  const canExpand=!t&&choices.length>0
  const show=e=>{if(!canExpand)setPeek({id:p.id,rect:e.currentTarget.getBoundingClientRect()})}
  return <div className="rosterPlayer">
    <div className="teamEntry">
      <button className="teamRow" data-issue={reason?'blocked':p.ready===false?'waiting':undefined} data-player={p.id}
        onMouseEnter={e=>{if(matchMedia('(hover:hover)').matches)show(e)}} onMouseLeave={()=>setPeek(null)}
        onFocus={e=>{if(e.target.matches(':focus-visible'))show(e)}} onBlur={()=>setPeek(null)}
        aria-expanded={canExpand?opened:undefined} onClick={()=>{setPeek(null);if(canExpand)toggle();else pin(old=>old===p.id?null:p.id)}}>
        <span className="identity" title={p.name}><strong>{p.seen?.commander&&<b className="captain" title="Командир">★ </b>}{p.name}{p.clan!==clan&&<em className="affiliation">{p.clan?'['+p.clan+']':p.guest?'Гость':''}</em>}</strong><ChangeMark cd={p.current}/><EventMark score={score}/></span>
        <span className="selection">{t?<><Picture v={t}/><span title={t.name}>{t.name}{reason?<small className="invalid">{reason}</small>:fault?<small className="vehicleFault">{fault}</small>:null}</span></>:<span className="muted">{selectionLabel(p)}</span>}</span>
        <span className="lastSignal">{p.seen?.group==='observer'?<small>Наблюдатель</small>:<SelectedStatus ready={p.ready}/>}</span>
      </button>
      <button className="expandVehicles" disabled={!choices.length} aria-expanded={opened&&!!choices.length} aria-label={'Техника '+p.name+' · '+choices.length} title={p.tanks.length?'Подходящих машин · '+choices.length:'Нет ангара'} onClick={()=>{setPeek(null);toggle()}}><Icon name="tank"/>{p.tanks.length?choices.length:'—'}<Icon name="right"/></button>
    </div>
    {(sorting||needsOptions(p)||opened)&&<TaskBars score={score}/>}
    {opened&&<VehicleOptions entry={{p,choices,vehicles:choices.slice(0,count)}} cache={cache}
      more={()=>changeList(p.id,count+24)} open={open}/>}
  </div>
})
function progressRank(score,sort){
  const task=score?.priorities
  if(sort==='missing')return score?.bars?1:0
  if(!task)return Infinity
  if(sort==='done')return task.complete?0:1
  if(task.complete)return 10000
  return sort==='near'?(task.nearest==null?999:100-task.nearest):task.done
}
function ClassTotals({people}){
  const counts=new Map()
  for(const p of people){
    if(p.seen?.group==='observer')continue
    const type=chosenTank(p)?.type
    if(type)counts.set(type,(counts.get(type)||0)+1)
  }
  return <span className="classTotals">{[...types].map(([type,title])=>counts.has(type)&&
    <span key={type} title={title} aria-label={title+' '+counts.get(type)}><Glyph type={type}/>{counts.get(type)}</span>)}</span>
}
function RoomBoard({clan,live,room,catalog,enter,offline,refresh,open,saved}){
  if(offline)room={...room,people:room.people.map(p=>({...p,ready:null,stale:true,setup:null}))}
  const [peek,setPeek]=useState(null)
  const [pinned,pin]=useState(null)
  const [memory]=useState(()=>saved.current.get(room.key)||{})
  const [sort,order]=useState(memory.sort||'')
  const [category,show]=useState(memory.category||'all')
  const [filters,setFilters]=useState(memory.filters||blank)
  useEffect(()=>{
    Object.assign(memory,{sort,category,filters})
    saved.current.set(room.key,memory)
  },[memory,saved,room.key,sort,category,filters])
  const [expanded,expand]=useState(()=>new Map())
  const events=useTeamEvents(clan,room.people,demo,refresh,live,memory)
  const searching=Object.values(filters).some(Boolean)
  const options=useMemo(()=>{
    const options=new Map()
    for(const p of room.people){
      const allowed=p.tanks.filter(t=>!restriction(p,t))
      const matching=matchingVehicles({...p,tanks:allowed},filters)
      options.set(p.id,matching)
    }
    return options
  },[room.people,filters])
  const groups=[['all','Все',()=>true],['yes','Готовы',p=>!observer(p)&&p.ready===true],['no','Не готовы',p=>!observer(p)&&p.ready===false],
    ['issues','Требуют внимания',hasProblem]]
  const match=groups.find(g=>g[0]===category)[2]
  const byVehicle=filters.type||filters.state||filters.tier||filters.nation
  const candidates=room.people.filter(p=>!searching||options.get(p.id).length||(!byVehicle&&norm(p.name).includes(norm(filters.query))))
  const rank=p=>sort?progressRank(events[p.id],sort):0
  const rows=candidates.filter(match).sort((a,b)=>
    rank(a)-rank(b)||(a.seen?.slot??64)-(b.seen?.slot??64)||Number(!!b.seen?.commander)-Number(!!a.seen?.commander))
  const entries=rows.map(p=>{
    const choices=options.get(p.id),opened=expanded.has(p.id)&&choices.length>0
    const vehicles=opened?choices.slice(0,expanded.get(p.id)):[]
    return {p,choices,opened,vehicles}
  })
  const available=entries.filter(entry=>entry.choices.length)
  const allOpen=available.length>0&&available.every(entry=>entry.opened)
  function toggleAll(){
    setPeek(null)
    const page=available.length>8?6:24
    expand(allOpen?new Map():new Map(available.map(({p})=>[p.id,expanded.get(p.id)||page])))
  }
  const changeList=React.useCallback((id,count)=>{
    expand(prev=>{
      const next=new Map(prev)
      if(count)next.set(id,count)
      else next.delete(id)
      return next
    })
  },[])
  const cache=usePreviews(entries,refresh)
  const columns=[['main','Состав',entries.filter(({p})=>!reserve(p)&&!observer(p))],['reserve','Резерв',entries.filter(({p})=>reserve(p))],['observer','Наблюдатели',entries.filter(({p})=>observer(p))]].filter(([, ,team])=>team.length)

  const reset=()=>{setFilters(blank);show('all');order('');expand(new Map())}
  const target=rows.find(p=>p.id===(pinned||peek?.id))
  useEffect(()=>{if(pinned&&!target)pin(null)},[pinned,target])
  const vehicle=target&&chosenTank(target)
  useEffect(()=>{
    const dismiss=()=>setPeek(null)
    const escape=e=>{if(e.key==='Escape'){setPeek(null);pin(null)}}
    window.addEventListener('keydown',escape);window.addEventListener('scroll',dismiss,true)
    return ()=>{window.removeEventListener('keydown',escape);window.removeEventListener('scroll',dismiss,true)}
  },[])
  return <section className="team">

    <div className="teamHead">
      <button className="backTeams" onClick={()=>enter('rooms')} aria-label="Все команды" title="Все команды"><Icon name="left"/></button>
      <ModeIcon kind={room.kind}/><RoomHeading room={room} catalog={catalog} enter={enter}/>
      <span className="ruleHint">{roomSummary(room)}</span>
      <div className="counts">{groups.filter(([id,,check])=>id===category||id==='all'||candidates.some(check)).map(([id,title,check])=><button key={id} className={'count '+id} title={id==='issues'?candidates.filter(check).map(p=>p.name+' · '+issue(p)).join('\n')||title:title+' · включая резерв'} aria-pressed={category===id} onClick={()=>show(category===id?'all':id)}>{title} <b>{candidates.filter(check).length}</b></button>)}</div>
    </div>
    <VehicleFilters team people={room.people} filters={filters} filter={(key,value)=>setFilters({...filters,[key]:value})} reset={reset} active={category!=='all'||!!sort}>
      <select className="taskOrder" aria-label="Сортировка по задачам" value={sort} onChange={e=>order(e.target.value)}>
        <option value="">Порядок команды</option><option value="near">Ближе к цели</option>
        <option value="few">Меньше выполнено</option><option value="done">Всё выполнено</option><option value="missing">Нет данных задач</option>
      </select>
      {entries.length>1&&<button className="toggleAll" disabled={!available.length} aria-expanded={allOpen} onClick={toggleAll}
        title="Техника игроков состава и резерва с учётом фильтров">
        <Icon name="right"/>{allOpen?'Свернуть всех':'Развернуть всех'}
      </button>}
    </VehicleFilters>
    <div className={'rosterColumns'+(columns.length>1?' split':'')}>
      {columns.map(([key,title,team])=><section className={'teamList '+key} aria-label={title} key={key}>
        <h2>{title} <b>{team.length}</b>{key!=='observer'&&<><ClassTotals people={team.map(entry=>entry.p)}/><small>Готовы {team.filter(({p})=>p.ready===true).length} / {team.length}</small></>}</h2>
        {team.map(entry=><TeamRow clan={clan} sorting={!!sort} key={entry.p.id} p={entry.p} choices={entry.choices} count={expanded.get(entry.p.id)} score={events[entry.p.id]||events.fallback}
          pin={pin} setPeek={setPeek} open={open} cache={entry.opened?cache:null} changeList={changeList}/>)}
      </section>)}
      {!rows.length&&<div id="empty">Нет подходящих игроков <button id="clear" onClick={reset}>Сбросить фильтры</button></div>}
    </div>
    {target&&<>{pinned&&<button className="shade" aria-label="Закрыть" onClick={()=>pin(null)}/>}
      <div className={'setupPopup '+(pinned?'fixed':'')} role={pinned?'dialog':'tooltip'} style={pinned?{}:{left:peek.rect.right+456<=innerWidth?peek.rect.right+8:Math.max(8,peek.rect.left-448),top:Math.max(8,Math.min(innerHeight-620,peek.rect.top-70))}}>
        {pinned&&<button id="close" onClick={()=>pin(null)}><Icon name="close"/></button>}
        <h3>{target.name} {target.clan&&target.clan!==clan&&'['+target.clan+']'}</h3><SelectedStatus ready={target.ready}/>
        <div className="pulse">{target.guest||target.indirect?'Данные от участника команды':'Активность · '+age(target.liveAt)}</div>
        {vehicle?<><div className="mini"><Picture v={vehicle} big/><h3>{vehicle.name}</h3><span className="muted">{vehicle.level?roman(vehicle.level)+' уровень':''} {vehicle.crew?' · Экипаж '+vehicle.crew:''}</span></div>
        {restriction(target,vehicle)&&<p className="invalid">Машина не подходит. {restriction(target,vehicle)}</p>}
        {target.stale?<p>Последняя известная машина. Связь прервана.</p>:target.guest&&!target.setup?<p>Игрок не передаёт комплектацию.</p>:<Details key={target.id+'-'+vehicle.cd} p={target} t={vehicle} compact/>}</>:<p>{selectionLabel(target)}</p>}
      </div>
    </>}
  </section>
}
function CrewSkills({crew,folded=false}){
  const [hint,show]=useState('')
  const members=crew.filter(m=>m&&m.filled!==false)
  const vacant=crew.length-members.length
  return <section className="crewSkills" aria-label="Навыки экипажа">
    <div className="skillHeading">{!folded&&"Навыки экипажа"}<span aria-live="polite">{hint}</span></div>
    {members.map((m,i)=>{
      const role=m.roleUserName||m.role||'Танкист'
      return <div className="skillRow" key={m?.slot??i}>
        <span className="crewRole" title={role+(m?.roleLevel!=null?' · '+m.roleLevel+'%':'')}>
          <Art group="role" code={m.role}/><span>{role}</span>
          {m?.roleLevel!=null&&m.roleLevel<100&&<b>{m.roleLevel}%</b>}
        </span>
        <div className="perks">{!m.skills?.length?'Без навыков':m.skills.map((skill,j)=>{
          const name=skill.userName||skill.name||'Навык'
          const label=name+(skill.level!=null?' · '+skill.level+'%':'')
          const learning=skill.level!=null&&skill.level<100
          return <button type="button" className="perk" key={j} aria-label={label} title={label}
            onMouseEnter={()=>show(label)} onMouseLeave={()=>show('')} onFocus={()=>show(label)} onBlur={()=>show('')} onClick={()=>show(label)}>
            <Art group="skill" code={skill.name}/><span>{name}</span>
            {learning&&<b>{skill.level}%</b>}
          </button>
        })}</div>
      </div>
    })}
    {vacant>0&&<div className="skillRow muted">Свободных мест · {vacant}</div>}
  </section>
}
function Details({p,t,compact=false,inline=false}){
  const key=previewKey(p,t)
  const [loaded,update]=useState(null)
  const data=demo?t:loaded?.key===key?loaded.value:vehicleCache.get(key)?.details
  const installed=p.current===t.cd&&p.setup
  const needDetails=!p.guest&&!!t.cd
  useEffect(()=>{
    if(demo||!needDetails)return
    let active=true
    const timer=setTimeout(()=>loadDetails(key,'./api/tank/'+p.id+'/'+t.cd).then(v=>{if(active)update({key,value:v})}).catch(()=>{if(active)update({key,value:vehicleCache.get(key)?.details||{}})}),compact?160:0)
    return ()=>{active=false;clearTimeout(timer)}
  },[key,needDetails,compact])
  const d=data?.details
  const setup=installed||d?.loadout||data?.setup||vehicleCache.get(previewKey(p,t))?.setup
  return <>
    {setup?<QuickSetup setup={setup} inline={inline}/>:!data&&needDetails?'Загрузка…':<p>Комплектация не передана.</p>}
    {!!d?.crew?.length&&(inline?<details className="crewFold" open={!matchMedia('(max-width:760px)').matches}><summary>Навыки экипажа</summary><CrewSkills crew={d.crew} folded/></details>:<CrewSkills crew={d.crew}/>)}
  </>
}
function Modal({clan,data,close}){
  const ref=useRef()
  useEffect(()=>{ref.current.showModal()},[])
  const {p,t}=data
  return <dialog id="panel" ref={ref} onCancel={close} onClick={e=>{if(e.target===ref.current)close()}}><div className="inner"><button id="close" aria-label="Закрыть" onClick={close}><Icon name="close"/></button>
    <div className="tankBanner"><Picture v={t} big/><h2>{t.name}</h2><p>{p.name}{p.clan&&p.clan!==clan&&' ['+p.clan+']'}</p></div><div id="body"><Details p={p} t={t}/></div>
  </div></dialog>
}
function PlayerTip({p,t,rect}){
  const limit=Math.min(410,innerWidth-12)
  return <div id="hover" role="tooltip" style={{left:Math.max(6,Math.min(innerWidth-limit-8,rect.right+9)),top:Math.max(6,Math.min(innerHeight-830,rect.top-16))}}>
    <h3>{p.name}</h3><div className="muted">{p.room?roomTitle(p.room):'Ангар'} · Готово {p.tanks.filter(v=>status(p,v)==='ready').length} из {p.tanks.length}</div>
    {t?<><div className="mini"><Picture v={t} big/><h3>{t.name}</h3>{t.state&&<Badge p={p} t={t}/>}</div><Details key={p.id+'-'+t.cd} p={p} t={t} compact/></>:<p>{p.liveAt?selectionLabel(p):'Нет сигнала от игрока'}</p>}
  </div>
}
const nations={A:['usa','США'],R:['ussr','СССР'],G:['germany','Германия'],GB:['uk','Великобритания'],F:['france','Франция'],Ch:['china','Китай'],J:['japan','Япония'],S:['sweden','Швеция'],Cz:['czech','Чехословакия'],It:['italy','Италия'],Pl:['poland','Польша'],Un:['intunion','Международный союз']}
function Nation({t}){
  const n=origin(t)
  return n?<span className="nation" title={n[1]}><img src={'./art/nation/'+n[0]+'.png'} alt={n[1]} onError={e=>e.target.hidden=true}/>{n[1]}</span>:null
}
function NoSelection({p,open}){
  const candidate=p.tanks.find(t=>t.cd===p.candidate)
  return <section id="preview" className="noSelection">
    <div className="player"><Icon name="users"/>{p.name}</div>
    <span>{selectionLabel(p)}</span>
    {candidate&&<button className="follow" onClick={()=>open(candidate)}><Picture v={candidate}/>Открыть {candidate.name}</button>}
  </section>
}
function Preview({p,t,select,reason}){
  const current=chosenTank(p), active=current?.cd===t.cd
  return <><div id="preview" className={active?'tracking':''}>
    <div className="scene"><Picture key={t.cd} v={t} big/></div>
    <div className="info">
      <div className="player"><Icon name="users"/>{p.name}</div>
      <h1>{t.name}</h1>
      <div className="meta"><Nation t={t}/>{t.type&&<Glyph type={t.type}/>}{t.level&&roman(t.level)+' уровень'} {t.type&&<><em>·</em>{types.get(t.type)||'Другая техника'}</>}</div>
      <div className="previewBadges">{t.state&&!(active&&p.ready!=null&&status(p,t)==='ready')&&<Badge p={p} t={t}/>}{active&&p.ready!=null&&<SelectedStatus ready={p.ready}/>}</div>
      {reason&&<div className="invalid">Не подходит · {reason}</div>}
      <div className="actions">{active?(p.stale||p.indirect||Date.now()-p.liveAt>15000)&&<span className="currentPick"><i/>{p.stale?'Последний известный выбор':p.indirect?'Выбор через участника':'Выбор игрока'}{Date.now()-p.liveAt>15000&&<small>{age(p.liveAt)}</small>}</span>:current?<button className="follow" onClick={select}><Picture v={current}/><span>К выбору игрока<b>{current.name}</b></span> →</button>:<span className="archive">{p.liveAt&&selectionLabel(p)}</span>}</div>
    </div>
    <div className="spec">
      <div title="Экипаж"><Icon name="users"/>{t.crew||'—'}</div>
      {p.room&&<div><Icon name="rooms"/>{roomTitle(p.room)}</div>}
      <div title={'Снимок ангара · '+time(p.at)} className={status(p,t)==='stale'?'invalid':''}><Icon name="clock"/>{demo?'Демо':age(p.at)}</div></div>
  </div><section className="inlineDetails"><Details key={p.id+'-'+t.cd} p={p} t={t} inline/></section></>
}
function RoomList({rooms,enter}){
  const used=new Set()
  const covers=rooms.map(r=>{
    const options=r.people.map(p=>chosenTank(p)||p.seen).filter(t=>t?.art)
    const cover=options.find(t=>!used.has(t.art))||options[0]
    if(cover)used.add(cover.art)
    return cover
  })
  if(!rooms.length)return <div id="empty">Нет активных команд</div>
  return <section className="catalog" aria-label="Команды">
    {rooms.map((r,index)=>{
      const main=r.people.filter(p=>!reserve(p)&&!observer(p))
      const reserves=r.people.filter(reserve).length
      const summary=roomSummary(r)
      return <button className="roomCard" key={r.key} data-key={r.key} onClick={()=>enter(r.key)}>
        <span className={'roomCover '+r.kind}>
          <Picture v={covers[index]}/>
          <span className="roomName"><ModeIcon kind={r.kind}/>{modes[r.kind]}</span>
          <span className="roomNumber">№ {r.id}{summary&&<b title={summary}>{summary}</b>}</span>
          <span className="roomArrow"><Icon name="right"/></span>
        </span>
        <span className="roomSummary">
          <Readiness people={main}/>
          <ClassTotals people={main}/>
          {reserves>0&&<span className="reserveCount">Резерв {reserves}</span>}
        </span>
        <span className="roomNames">
          {r.people.slice(0,4).map(p=><span key={p.id} title={p.name}>
            <b className={'light '+(p.ready===true?'ready':p.ready===false?'busy':'')}/>{p.name}
          </span>)}
          {r.people.length>4&&<span>+{r.people.length-4}</span>}
        </span>
      </button>
    })}
  </section>
}
const activity=p=>p.room?2:p.liveAt?1:0
function App({clan}){
  const [view,setView]=useState(currentView)
  const eventMemory=useRef({})
  const roomMemory=useRef(new Map())
  const rosterOnly=view==='progress'||view==='rooms'
  const {rows,rooms,connection,refresh,live}=useDirectory(clan,rosterOnly)
  const [paging,page]=useState(null)
  const offline=!demo&&!['На связи','Обновление каждые 5 с'].includes(connection)
  const [progressRefresh,refreshProgress]=useState(0)
  const [layout,setLayout]=useState(()=>{try{return localStorage.getItem('garageView')==='list'?'list':'grid'}catch{return 'grid'}})
  function changeLayout(mode){
    setLayout(mode)
    try{localStorage.setItem('garageView',mode)}catch{}
  }
  const [filters,setFilters]=useState(blank)
  const [player,setPlayer]=useState('')
  const [inspect,setInspect]=useState(null)
  const [hover,setHover]=useState(null)
  const [modal,setModal]=useState(null)
  const clanRows=useMemo(()=>rows.filter(p=>p.clan===clan),[rows,clan])
  const catalog=rooms.filter(r=>r.people.some(p=>p.clan===clan&&(!p.guest||clan)))
  const room=catalog.find(r=>r.key===view)
  useEffect(()=>{
    const active=new Set(rooms.map(r=>r.key))
    for(const key of roomMemory.current.keys())if(!active.has(key))roomMemory.current.delete(key)
  },[rooms])
  const visible=useMemo(()=>view==='players'?clanRows.map(original=>{
    const p=offline?{...original,stale:true,ready:null,setup:null}:original
    const tanks=matchingVehicles(p,filters)
    const selected=tanks.find(t=>t.cd===p.current)
    const awaiting=!p.current&&!Object.values(filters).some(Boolean)
    return {p,tanks,first:selected||(awaiting?null:tanks[0])}
  }).filter(x=>x.tanks.length).sort((a,b)=>activity(b.p)-activity(a.p)):[],[clanRows,filters,offline,view])
  const chosen=visible.find(x=>x.p.id===player)||visible.find(x=>x.first&&x.first.cd===x.p.current)||visible[0]
  const p=chosen?.p
  const following=inspect?.follow&&inspect.id===p?.id&&p?.current
  const tank=following?chosenTank(p):chosen?.tanks.find(t=>inspect?.id===p.id&&inspect?.cd===t.cd&&inspect.current===p.current)||chosen?.first
  const showSelection=!!(p?.liveAt||p?.candidate||p?.stale)
  const pageSize=72
  const pages=Math.ceil((chosen?.tanks.length||0)/pageSize)
  const pageKey=JSON.stringify([p?.id,filters,view])
  const atPage=Math.max(0,Math.min(pages-1,paging?.key===pageKey?paging.index:Math.floor((chosen?.tanks.indexOf(tank)||0)/pageSize)))
  function turn(index){page({key:pageKey,index});document.getElementById('garageTitle')?.scrollIntoView({block:'start'})}
  function reset(){setFilters(blank);setInspect(null);page(null)}
  function navigate(v){
    setView(v);setHover(null);setModal(null)
  }
  function enter(v){
    const url=new URL(location.href)
    if(v==='progress'&&eventMemory.current.eventId)url.searchParams.set('event',eventMemory.current.eventId)
    else url.searchParams.delete('event')
    if(v==='players')url.searchParams.delete('room');else url.searchParams.set('room',v)
    if(location.href!==url.href)history.pushState(null,'',url)
    navigate(v)
  }
  const lastOpenRoom=useRef(null)
  useEffect(()=>{
    if(offline)return
    if(room){lastOpenRoom.current=room.key;return}
    if(lastOpenRoom.current===view){
      const url=new URL(location.href)
      url.searchParams.set('room','rooms')
      history.replaceState(null,'',url)
      navigate('rooms')
    }
    lastOpenRoom.current=null
  },[room?.key,view,offline])
  function filter(k,v){setFilters({...filters,[k]:v});setInspect(null)}
  function choose(x){
    setHover(null)
    setPlayer(x.p.id);setInspect(null)
  }
  useEffect(()=>{
    function escape(e){if(e.key==='Escape')setHover(null)}
    const back=()=>navigate(currentView())
    window.addEventListener('popstate',back)
    window.addEventListener('keydown',escape);return ()=>{window.removeEventListener('keydown',escape);window.removeEventListener('popstate',back)}
  },[])
  const pointing=visible.find(x=>x.p.id===hover?.id)
  return <>
  <PortalHeader>
    <div className="title">
    <span id="source" role="status" title={connection} aria-label={connection}><b className={'light '+(offline?'repair':'ready')}/></span>
    <button id="refresh" aria-label="Обновить" title="Обновить" onClick={()=>{refresh();refreshProgress(n=>n+1)}}><Icon name="refresh"/></button></div>
    <div id="rooms"><button className={view==='players'?'on':''} onClick={()=>enter('players')}><Icon name="users"/>Игроки <small>{clanRows.length}</small></button>
    <button className={view!=='players'&&view!=='progress'?'on':''} onClick={()=>enter('rooms')}><Icon name="rooms"/>Команды <small>{catalog.length}</small></button>
    <button className={view==='progress'?'on':''} onClick={()=>enter('progress')}><Icon name="flag"/>События</button></div>
  </PortalHeader>
  <main className={'wrap '+(room?'inRoom ':'')+(offline?'offline':'')}>
    {offline&&rows.length>0&&<div className="syncWarning">Показаны последние данные. Готовность могла измениться.</div>}
    {view==='progress'?<Progress memory={eventMemory.current} clan={clan} players={clanRows} demo={demo} live={live} refresh={progressRefresh}/>:offline&&!rows.length?<div id="empty">Ожидаем данные сервера…</div>:room?<RoomBoard saved={roomMemory} clan={clan} offline={offline} key={room.key} room={room} catalog={catalog} enter={enter} live={live} refresh={progressRefresh} open={setModal}/>:view!=='players'?<RoomList rooms={catalog} enter={enter}/>:<>
    <VehicleFilters people={clanRows} filters={filters} filter={filter} reset={reset}/>
    {!chosen?<div id="empty">{rows.length?'Нет совпадений. ':'Ожидаем данные ангара. '}<button id="clear" onClick={reset}>Сбросить фильтры</button></div>:
    <section id="board">
      <aside aria-label="Игроки"><div id="roster" onMouseLeave={()=>setHover(null)} onScroll={()=>setHover(null)}>
        {visible.map(x=>{
          const {p:a,tanks}=x
          const current=chosenTank(a)
          const context=a.room?modes[a.room.kind]:a.liveAt?'Ангар':'Нет сигнала'
          const label=current?[current.name,a.room&&context].filter(Boolean).join(' · '):context
          const peek=e=>setHover({id:a.id,rect:e.currentTarget.getBoundingClientRect()})
          return <button key={a.id} aria-pressed={p.id===a.id} className={'member '+(p.id===a.id?'chosen':'')} onMouseEnter={e=>{if(matchMedia('(hover:hover)').matches)peek(e)}} onFocus={e=>{if(e.target.matches(':focus-visible'))peek(e)}} onBlur={()=>setHover(null)} onClick={()=>choose(x)}>
            <b className={'light '+(a.liveAt&&!a.stale?'ready':'')} title={a.liveAt&&!a.stale?'На связи':'Нет сигнала'}/>
            <span className="who"><strong>{a.name}</strong><small title={label}>{label}</small></span>
            {current?.art&&<span className="thumb"><Picture v={current}/></span>}
            <span className="matchCount" title="Машин по фильтрам" aria-label={'Машин по фильтрам: '+tanks.length}><Icon name="tank"/>{tanks.length}</span>
          </button>
        })}
      </div></aside>
      <article>{tank?<Preview p={p} t={tank} select={()=>{setInspect({id:p.id,follow:true});setPlayer(p.id);page(null)}}/>:showSelection?<NoSelection p={p} open={v=>setInspect({id:p.id,cd:v.cd,current:p.current})}/>:null}
      {following&&!chosen.tanks.some(t=>t.cd===tank.cd)&&<button className="modelTag" onClick={()=>setInspect(null)}>Вне фильтров · Вернуться к фильтрам <Icon name="left"/></button>}
      <div className="caption" id="garageTitle">{tank||showSelection?'Техника':p.name} <span>{chosen.tanks.length}{chosen.tanks.length!==p.tanks.length&&' / '+p.tanks.length}</span>
      {pages>1&&<div className="pager"><button disabled={!atPage} aria-label="Предыдущая страница" onClick={()=>turn(atPage-1)}><Icon name="left"/></button>
        <select aria-label="Страница ангара" value={atPage} onChange={e=>turn(+e.target.value)}>{Array.from({length:pages},(_,i)=><option key={i} value={i}>{i*pageSize+1}–{Math.min(chosen.tanks.length,(i+1)*pageSize)} из {chosen.tanks.length}</option>)}</select>
        <button disabled={atPage>=pages-1} aria-label="Следующая страница" onClick={()=>turn(atPage+1)}><Icon name="right"/></button></div>}
        <div className="layout" role="group" aria-label="Вид ангара">{['grid','list'].map((m,i)=><button key={m} aria-label={i?'Список':'Плитки'} title={i?'Список':'Плитки'} aria-pressed={layout===m} onClick={()=>changeLayout(m)}><Icon name={m}/></button>)}</div>
      </div>
      <div id="garage" className={layout}>{chosen.tanks.slice(atPage*pageSize,(atPage+1)*pageSize).map(v=><button className={'tile '+(v.cd===tank?.cd?'chosen':'')} title={v.name+' · '+states[status(p,v)]} aria-label={v.name+' · '+states[status(p,v)]} aria-pressed={v.cd===tank?.cd} key={v.cd} onClick={()=>{
        if(v.cd===tank?.cd)return
        setInspect({id:p.id,cd:v.cd,current:p.current})
        const top=document.getElementById('preview')?.getBoundingClientRect().top
        if(top!=null&&top<document.querySelector('.portalHeader').offsetHeight)requestAnimationFrame(()=>document.querySelector('#preview')?.scrollIntoView({block:'start'}))
      }}><span className="tier"><Glyph type={v.type}/>{roman(v.level)}</span>{layout==='grid'?<b className={'light '+status(p,v)} title={states[status(p,v)]}/>:<Badge p={p} t={v}/>}<Picture v={v}/><strong>{v.name}</strong>{layout==='list'&&<span className="crewCount"><Icon name="users"/>{v.crew}</span>}</button>)}</div></article>
    </section>}</>}
  </main>
  {pointing&&!modal&&<PlayerTip p={pointing.p} t={chosenTank(pointing.p)} rect={hover.rect}/>}
  {modal&&<Modal clan={clan} data={modal} close={()=>setModal(null)}/>}
  </>
}
const clan=demo?'STORM':queryParams().get('clan')??(settings.clan||'445M3')
createRoot(root).render(<App clan={clan}/>)
