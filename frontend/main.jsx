import Progress,{TeamEvents} from './progress'
import {InstallButton} from './installer'
import React,{useEffect,useState,useMemo,useRef} from 'react'
import {createRoot} from 'react-dom/client'
import {icons,states,types,roman,paths,sample as demoPlayers,modes} from './data'
const sample=CTM_DEMO?demoPlayers:null
const demo=CTM_DEMO&&location.pathname.endsWith('/demo')
const norm=s=>s.toLowerCase().replace(/[-.\s]/g,'').replace(/ё/g,'е')
const time=ts=>new Date(ts).toLocaleTimeString('ru')
const roomKey=r=>r.kind+':'+r.id
const roomTitle=r=>modes[r.kind]+' · '+r.id
const queryParams=()=>new URLSearchParams(location.search)
function currentView(){
  const room=queryParams().get('room')
  return !room||room.startsWith('clan:')?'players':room
}
const dev=queryParams().get('dev')==='1'
const age=at=>{
  if(!at)return 'Нет связи'
  const s=Math.max(0,Math.floor((Date.now()-at)/1000))
  return s<60?s+' с назад':s<3600?Math.floor(s/60)+' мин назад':Math.floor(s/3600)+' ч назад'
}
const status=(p,t)=>!demo&&Date.now()-p.at>320000?'stale':t.state
const blank={query:'',tier:'',type:'',state:''}
const get=async (url,signal)=>{
  const res=await fetch(url,{cache:'no-store',signal})
  if(!res.ok)throw Error(res.status)
  return res.json()
}
function useDirectory(clan,rosterOnly){
  const [players,setPlayers]=useState(()=>demo?sample():[])
  const [live,setLive]=useState(null)
  const [connection,setConnection]=useState(demo?'Демоданные':'Подключение…')
  const [reload,setReload]=useState(0)
  useEffect(()=>{
    if(demo)return
    let revision=-1,latest=null,retry,attempt=0,request,disposed=false
    let streamState=null,members='',lastEvent=0,pollRequest,nextPoll=Date.now()+1500
    const tag=encodeURIComponent(clan)
    const source=new EventSource('./api/events?clan='+tag+'&delta=1')
    const streaming=()=>Date.now()-lastEvent<22000
    const pending=()=>latest&&(revision!==latest.revision||members!==latest.ids.join(','))
    function publish(){
      if(!latest)return
      setLive(latest)
      setConnection(streaming()?'На связи':'Обновление каждые 5 с')
    }
    async function sync(){
      if(disposed||request||retry)return
      if(revision>=0&&!pending()){publish();return}
      const before=latest
      const current=request=new AbortController()
      const timeout=setTimeout(()=>current.abort(),10000)
      try{
        const known=new Set(members.split(','))
        const added=latest?.ids.filter(id=>!known.has(id))||[]
        const partial=revision>=0&&latest&&added.length<=80
        const changes=partial?'&meta=1&since='+revision+(added.length?'&include='+added.join(','):''):''
        const list=await get('./api/hangars?teams=1&clan='+tag+(rosterOnly?'&roster=1':'')+changes,current.signal)
        if(disposed)return
        setPlayers(prev=>{
          if(!partial)return list.players
          const byId=new Map([...prev,...list.players].map(p=>[p.id,p]))
          for(const [id,meta] of Object.entries(list.meta||{})){
            if(byId.has(id))byId.set(id,{...byId.get(id),...meta})
          }
          return list.ids.map(id=>byId.get(id)).filter(Boolean)
        })
        revision=list.revision
        const returned=new Set(list.players.map(p=>p.id))
        // A guest may join after the SSE event but before this HTTP response.
        members=list.ids.filter(id=>!partial||known.has(id)||returned.has(id)).sort().join(',')
        attempt=0
        publish()
      }catch{
        if(disposed)return
        const delay=Math.min(15,2**attempt++)
        setConnection('Повтор через '+delay+' с')
        retry=setTimeout(()=>{retry=null;sync()},delay*1000)
      }finally{
        clearTimeout(timeout)
        request=null
        if(before!==latest&&pending())sync()
      }
    }
    async function poll(){
      if(disposed||streaming()||pollRequest||Date.now()<nextPoll)return
      const current=pollRequest=new AbortController()
      const timeout=setTimeout(()=>current.abort(),8000)
      nextPoll=Date.now()+5000
      try{
        const snapshot=await get('./api/presence?clan='+tag,current.signal)
        if(disposed||current.signal.aborted||streaming())return
        latest=snapshot
        sync()
      }catch{
        if(!disposed&&!streaming())setConnection('Переподключение…')
      }finally{
        clearTimeout(timeout)
        pollRequest=null
      }
    }
    source.onerror=()=>{
      if(lastEvent)nextPoll=Date.now()
      if(!latest||lastEvent)setConnection('Переподключение…')
      lastEvent=0
    }
    source.onmessage=e=>{
      lastEvent=Date.now()
      pollRequest?.abort()
      const msg=JSON.parse(e.data)
      if(!msg.delta)streamState=msg
      else if(streamState){
        const players={...streamState.players}
        for(const [id,value] of Object.entries(msg.players)){
          if(value)players[id]={...players[id],...value}
          else delete players[id]
        }
        const rooms=msg.rooms||streamState.rooms.slice()
        for(const [index,id,member] of msg.rosterEdits||[]){
          const room=rooms[index]
          rooms[index]={...room,roster:{...room.roster,[id]:member}}
        }
        streamState={revision:msg.revision,now:msg.now,ids:msg.ids||streamState.ids,rooms,players}
      }
      if(latest&&streamState?.now<latest.now)return
      latest=streamState
      sync()
    }
    sync()
    const fallback=setInterval(poll,500)
    const timer=setInterval(()=>setPlayers(p=>p.slice()),5000)
    return ()=>{
      disposed=true
      source.close()
      request?.abort()
      pollRequest?.abort()
      clearTimeout(retry)
      clearInterval(fallback)
      clearInterval(timer)
    }
  },[reload,clan,rosterOnly])
  const directory=useMemo(()=>{
    const rooms=new Map()
    const rows=players.map(p=>{
      const slot=live?.players[p.id]
      return {...p,liveAt:demo?Date.now()-2000:slot?.at,unselected:slot?.unselected,candidate:slot?.candidate,indirect:slot?.indirect,room:demo?p.rooms[0]:slot?.room,current:demo?p.current:slot?.cd,ready:demo?p.ready:slot?.ready,setup:demo?p.setup:slot?.setup,rules:demo?p.rules:slot?.rules,excluded:slot?.excluded}
    })
    const byId=new Map(rows.map(p=>[p.id,p]))
    function add(group,player){
      const {kind,id}=group,key=roomKey(group)
      if(!rooms.has(key))rooms.set(key,{kind,id,key,people:[]})
      rooms.get(key).people.push(player)
    }
    if(demo)for(const p of rows)for(const group of p.rooms)add(group,p)
    for(const group of live?.rooms||[]){
      for(const id of group.members){
        const published=byId.get(id)
        const seen=group.roster?.[id]
        const own=published?.room&&roomKey(published.room)===roomKey(group)
        if(!seen&&!published)continue
        if(!seen||own){
          add(group,{...published,seen})
        }else{
          add(group,{id,name:seen.name,clan:published?.clan||'',at:published?.at,tanks:published?.tanks||[],seen,current:seen.cd,unselected:seen.unselected,ready:seen.ready,guest:true})
        }
      }
    }
    return {rows,rooms:[...rooms.values()].sort((a,b)=>a.key.localeCompare(b.key))}
  },[players,live])
  return {...directory,connection,refresh:()=>{if(demo)setPlayers(sample());else{setConnection('Подключение…');setReload(n=>n+1)}}}
}
function Icon({name}){
  return <i><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><path d={icons[name]}/></svg></i>
}
const portal=new URL('./',location.href).pathname!=='/'
function PortalHeader({children,help}){
  return <header className="portalHeader"><div className="wrap portalBar">
    <a className="portalBrand" href={location.pathname} aria-label="Clan Tanks Manager · Выбор клана">
      <b>CTM</b>
    </a>
    {portal&&<a className="portalHome" href="/">На портал</a>}
    {children}
    {!demo&&<InstallButton/>}
    {CTM_DEMO&&<a className="modeLink" href={demo?'./':'./demo'}><Icon name={demo?'tank':'eye'}/>{demo?'К игре':'Предпросмотр'}</a>}
    {help&&<button id="help" title="Справка" aria-label="Справка" onClick={help}><Icon name="help"/></button>}
  </div></header>
}
function PortalFooter(){
  return <footer className="portalFooter"><div className="wrap">
    <div><strong>Clan Tanks Manager</strong>
      <span>Неофициальный проект для игроков «Мира танков»</span></div>
    <div className="footerLinks">
      {portal&&<a href="/">На портал</a>}
      <InstallButton footer/>
    </div>
  </div></footer>
}
function ModeIcon({kind}){
  return <Icon name={({squad:'users',train:'tank',special:'flag',fort:'shield',comp7:'rank'})[kind]||'rooms'}/>
}
function Readiness({people}){
  const ready=people.filter(p=>p.ready===true).length
  const waiting=people.filter(p=>p.ready===false).length
  return <span className="readiness"><span>Готовы <b>{ready} / {people.length}</b></span>
    <span className="meter" aria-hidden="true"><i style={{width:100*ready/people.length+'%'}}/><i style={{width:100*waiting/people.length+'%'}}/></span>
  </span>
}
function Glyph({type}){return <i><svg viewBox="0 0 24 29"><path d={paths[[...types.keys()].indexOf(type)]||paths[2]} stroke="currentColor" strokeWidth="2" fill="none"/></svg></i>}
function Picture({v,big=false}){
  return v?.art?<img alt="" loading={big?'eager':'lazy'} src={'./art/'+(big?'large':'small')+'/'+encodeURIComponent(v.art)+'.png'} onError={e=>e.target.hidden=true} onLoad={e=>e.target.hidden=false}/>:null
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
function Art({group,code}){
  return code?<img key={code} alt="" src={'./art/'+group+'/'+encodeURIComponent(code)+'.png'} onError={e=>e.target.hidden=true}/>:null
}
const equipmentMarks={
  bond:['БОН','Боновое'],trophy:['ТР','Трофейное'],trophyUp:['ТР+','Улучшенное трофейное'],
  exp1:['Т1','Экспериментальное · уровень 1'],exp2:['Т2','Экспериментальное · уровень 2'],exp3:['Т3','Экспериментальное · уровень 3']
}
function equipmentType(item){
  if(Object.hasOwn(equipmentMarks,item.variant))return item.variant
}
const shortDeviceNames={
  rammer:'Досылатель',aimingStabilizer:'Стабилизатор',improvedVentilation:'Вентиляция',
  turbocharger:'Турбина',extraHealthReserve:'Закалка',improvedSights:'Прицел',
  improvedRotationMechanism:'Поворот',coatedOptics:'Оптика',enhancedAimDrives:'Приводы',
  improvedConfiguration:'Компоновка',additionalInvisibilityDevice:'Выхлоп',
  modernizedAimDrivesAimingStabilizer:'Управление огнём',modernizedTurbochargerRotationMechanism:'Мобильность',
  modernizedExtraHealthReserveAntifragmentationLining:'Выживаемость',modernizedTankRammerSights:'Каретка досылателя'
}
function directiveIcon(icon){
  if(!icon)return
  const code=icon.replace(/^(commander|gunner|driver|radioman|loader)_/,'')
  const aliases={naturalCover:'camouflage',additionalInvisibilityDevice:'additInvisibilityDevice'}
  return (Object.hasOwn(aliases,code)?aliases[code]:code)+'BattleBooster'
}
function Slots({items,labels=false,equipment=false,brief=false,directive=false}){
  if(!items)return <span className="muted">Нет данных</span>
  return <span className={'slots '+(labels?'labels':'')}>{Array.from({length:Math.max(labels?items.length:3,1)},(_,i)=>{
    const item=items[i]
    const variant=equipment&&item?equipmentType(item):undefined
    const mark=equipmentMarks[variant]
    const label=brief&&equipment&&Object.hasOwn(shortDeviceNames,item?.icon)?shortDeviceNames[item.icon]:item?.name
    const title=mark?item.name+' · '+mark[1]:item?.name||'Пустой слот'
    return <span className="slotWrap" key={i} title={title}>
      <span className={'slot '+(!item?'vacant':'')} data-variant={variant} role="img" aria-label={title}>
        <Art group="item" code={directive?directiveIcon(item?.icon):item?.icon}/>
        <span>{item?.name?.slice(0,2)||'–'}</span>
        {mark&&<b aria-hidden="true">{mark[0]}</b>}
      </span>{labels&&<small>{label||'Пусто'}</small>}
    </span>
  })}</span>
}
function QuickSetup({setup,inline=false}){
  if(!setup||!Object.keys(setup).length)return <p>Комплектация не передана.</p>
  return <div className="quick inlineKit">
    {['optDevices','consumables'].map((key,i)=><div key={key}><h4>{i?'Снаряжение':'Оборудование'}</h4><Slots items={setup[key]} equipment={!i} brief={inline} labels/></div>)}
    <div><h4>Боекомплект</h4>
    <div className="ammo">{setup.shells?.length?setup.shells.map((s,i)=><span key={i} title={s.name}><Art group="shell" code={s.icon||({'ББ':'ARMOR_PIERCING','БП':'ARMOR_PIERCING_CR','ОФ':'HIGH_EXPLOSIVE','КС':'HOLLOW_CHARGE'})[s.name]}/><span className="ammoName">{s.name}</span> <strong>×{s.count??'—'}</strong></span>):'—'}</div>
    </div><div className="booster"><h4>Инструкция</h4><Slots items={setup.battleBoosters} directive labels/></div>
  </div>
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
function roomRules(room){
  const rules=room.people.map(p=>p.rules).filter(Boolean)
  if(!rules.length)return 'Условия не переданы'
  const levels=new Set(rules.map(r=>r.levels.map(roman).join(', ')))
  const common=levels.size===1&&[...levels][0]
  return [common?'Уровни '+common:levels.size>1?'Разные уровни':'',rules.some(r=>r.slot.length)?'По местам':'',
    rules.length<room.people.length?'Данные у '+rules.length+' из '+room.people.length:''].filter(Boolean).join(' · ')||'Правила режима'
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
function matchingVehicles(p,filters){
  const q=norm(filters.query),playerMatch=q&&norm(p.name).includes(q)
  return p.tanks.filter(t=>(!q||playerMatch||norm(t.name).includes(q))
    &&(!filters.tier||+filters.tier===t.level)&&(!filters.type||filters.type===t.type)
    &&(!filters.state||filters.state===status(p,t)))
}
function VehicleFilters({people,filters,filter,reset,active,team=false,children}){
  const {levels,models}=useMemo(()=>{
    const tiers=new Set(), models=new Map()
    for(const p of people)for(const t of p.tanks){
      if(team&&restriction(p,t))continue
      tiers.add(t.level)
      if(!models.has(t.name))models.set(t.name,{owners:0,ready:0,selected:0})
      const m=models.get(t.name)
      m.owners++
      if(status(p,t)==='ready')m.ready++
      if(p.current===t.cd)m.selected++
    }
    return {levels:[...tiers].sort((a,b)=>b-a),models:[...models].sort((a,b)=>b[1].ready-a[1].ready||b[1].owners-a[1].owners)}
  },[people,team])
  return <div className="filters">
    <label className="search"><Icon name="search"/><input id="query" type="search" list="models" autoComplete="off" value={filters.query} onChange={e=>filter('query',e.target.value)} placeholder="Ник или машина" aria-label="Ник или машина"/>
    <datalist id="models">
      {people.map(p=><option key={p.id} value={p.name} label="Игрок"/>)}
      {models.map(([name,m])=><option key={'v-'+name} value={name} label={'Есть у '+m.owners+' · Исправны '+m.ready+' · Выбрали '+m.selected}/>)}
    </datalist></label>
    {!!levels.length&&<div id="tier" role="group" aria-label="Уровень">
      {levels.map(n=><button type="button" key={n} aria-pressed={filters.tier===n} onClick={()=>filter('tier',filters.tier===n?'':n)}>{roman(n)}</button>)}
    </div>}
    <div id="type" role="group" aria-label="Класс техники">
      {[...types].map(([key,title])=><button key={key} type="button" aria-label={title} title={title}
        aria-pressed={filters.type===key} onClick={()=>filter('type',filters.type===key?'':key)}><Glyph type={key}/></button>)}
    </div>
    <button id="state" type="button" title="Искать исправные машины в ангаре независимо от готовности игрока" aria-pressed={filters.state==='ready'}
      onClick={()=>filter('state',filters.state?'':'ready')}>Исправная техника</button>
    {children}
    {(active||Object.values(filters).some(Boolean))&&<button id="reset" onClick={reset} title="Сбросить фильтры" aria-label="Сбросить фильтры"><Icon name="reset"/></button>}
  </div>
}
const reserve=p=>p.seen?.group==='reserve'
const needsOptions=p=>reserve(p)||p.ready!==true||!p.current
const previewKey=(p,t)=>p.id+':'+t.cd+'@'+p.at
const knownSetup=(p,t)=>p.current===t.cd&&p.setup||t.setup||t.details?.loadout
// Debounce filtering and cache by hangar snapshot. Live slots take precedence.
function usePreviews(entries,refresh){
  const [cache,save]=useState(()=>new Map())
  const missing=[],visible=new Set()
  for(const {p,vehicles} of entries)for(const t of vehicles){
    const key=previewKey(p,t)
    if(!knownSetup(p,t))visible.add(key)
    if(visible.has(key)&&!cache.has(key))missing.push(key)
  }
  const request=missing.sort().join(',')
  useEffect(()=>{
    if(demo||!request)return
    const controller=new AbortController()
    const timer=setTimeout(async()=>{
      const keys=request.split(',')
      const updates=[]
      try{
        for(let i=0;i<keys.length;i+=48){
          const batch=keys.slice(i,i+48)
          const ids=batch.map(k=>k.split('@')[0])
          const result=await get('./api/loadouts?items='+ids.join(','),controller.signal)
          const found=new Map(result.map(data=>[data.id+':'+data.cd,data]))
          batch.forEach((key,n)=>updates.push([key,found.get(ids[n])||null]))
        }
      }catch{if(controller.signal.aborted)return}
      if(!controller.signal.aborted&&updates.length)save(prev=>{
        const next=new Map([...prev,...updates])
        for(const key of next.keys()){
          if(next.size<=384)break
          if(!visible.has(key))next.delete(key)
        }
        return next
      })
    },140)
    return ()=>{clearTimeout(timer);controller.abort()}
  },[request,refresh])
  return cache
}
function EventMark({score}){
  if(!score?.bars)return <span className="eventMark noScore" title={score?.title||'Откройте «Личную прогрессию» в игре для отправки данных'}><Icon name="flag"/>{score?.label||'Нет отчёта'}</span>
  return <span className={'eventMark '+score.state} title={score.title}><Icon name="flag"/>{score.label}</span>
}
function TaskBars({score}){
  if(!score?.bars)return null
  return <div className={'taskSummary'+(score.locked||score.stale?' paused':'')}>
    <div className="taskBars">{score.bars.map(({title,name,pct,counter},i)=><div key={i} className={'taskBar'+(pct===100?' complete':'')} title={title+' · '+counter}>
      <div><span>{name}</span><b>{pct===100?'✓':counter}</b></div>
      {pct===100?null:pct==null?<i className="unknownBar"/>:<progress max="100" value={pct} aria-label={title} aria-valuetext={counter}/>}
    </div>)}</div>
  </div>
}
function VehicleOptions({entry,open,cache,more}){
  const {p,choices,vehicles}=entry
  return <div className="alternatives expanded" aria-label={'Техника · '+p.name}>
    {vehicles.map(t=>{
      const setup=knownSetup(p,t)||cache.get(previewKey(p,t))
      return <button key={t.cd} className="optionTank" onClick={()=>open({p,t})} aria-label={t.name+' · '+states[status(p,t)]}>
        <span className="optionName" title={t.name+' · '+states[status(p,t)]}><i className={'light '+status(p,t)}/><Picture v={t}/><b>{t.name}</b></span>
        {setup?.optDevices||setup?.consumables?<span className="optionKit">
          <span aria-label="Оборудование"><Slots items={setup.optDevices} equipment/></span>
          <span aria-label="Снаряжение"><Slots items={setup.consumables}/></span>
        </span>:<small>Нет комплектации</small>}
      </button>
    })}
    {vehicles.length<choices.length&&<button className="moreChoices" onClick={more}>Ещё {Math.min(24,choices.length-vehicles.length)} из {choices.length-vehicles.length}</button>}
  </div>
}
function TeamRow({clan,sorting,entry,pin,setPeek,toggle,cache,more,open,score}){
  const {p,choices,opened}=entry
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
    {opened&&<VehicleOptions entry={entry} cache={cache} more={more} open={open}/>}
  </div>
}
function progressRank(score,sort){
  const task=score?.priorities
  if(sort==='missing')return score?.bars?1:0
  if(!task)return Infinity
  if(sort==='done')return task.complete?0:1
  if(task.complete)return 10000
  return sort==='near'?(task.nearest==null?999:100-task.nearest):task.done
}
function ClassTotals({team}){
  const counts=new Map()
  for(const {p} of team){
    if(p.seen?.group==='observer')continue
    const type=chosenTank(p)?.type
    if(type)counts.set(type,(counts.get(type)||0)+1)
  }
  return <span className="classTotals">{[...types].map(([type,title])=>counts.has(type)&&
    <span key={type} title={title} aria-label={title+' '+counts.get(type)}><Glyph type={type}/>{counts.get(type)}</span>)}</span>
}
function RoomBoard({clan,room,catalog,enter,offline,refresh,open}){
  if(offline)room={...room,people:room.people.map(p=>({...p,ready:null,stale:true,setup:null}))}
  const [peek,setPeek]=useState(null)
  const [pinned,pin]=useState(null)
  const [sort,order]=useState('')
  const [category,show]=useState('all')
  const [filters,setFilters]=useState(blank)
  const [expanded,expand]=useState(()=>new Map())
  const [events,publish]=useState({})
  const searching=Object.values(filters).some(Boolean)
  const {options,clans}=useMemo(()=>{
    const options=new Map(), clans=new Map()
    for(const p of room.people){
      if(p.clan){
        if(!clans.has(p.clan))clans.set(p.clan,[])
        clans.get(p.clan).push(p)
      }
      const allowed=p.tanks.filter(t=>!restriction(p,t))
      const matching=matchingVehicles({...p,tanks:allowed},filters)
      matching.sort((a,b)=>Number(status(p,b)==='ready')-Number(status(p,a)==='ready')||b.level-a.level)
      options.set(p.id,matching)
    }
    return {options,clans}
  },[room.people,filters])
  const groups=[['all','Все',()=>true],['yes','Готовы',p=>p.ready===true],['no','Не готовы',p=>p.ready===false],
    ['issues','Проблемы',hasProblem]]
  const roleRank=p=>({main:1,reserve:2,observer:3})[p.seen?.group]||4
  const match=groups.find(g=>g[0]===category)[2]
  const byVehicle=filters.type||filters.state||filters.tier
  const candidates=room.people.filter(p=>!searching||options.get(p.id).length||(!byVehicle&&norm(p.name).includes(norm(filters.query))))
  const rank=p=>sort?progressRank(events[p.clan]?.[p.id],sort):0
  const rows=candidates.filter(match).sort((a,b)=>rank(a)-rank(b)||roleRank(a)-roleRank(b)||Number(!!b.seen?.commander)-Number(!!a.seen?.commander))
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
  function changeList(id,count){
    expand(prev=>{
      const next=new Map(prev)
      if(count)next.set(id,count)
      else next.delete(id)
      return next
    })
  }
  const cache=usePreviews(entries,refresh)
  const columns=[['main','Состав',entries.filter(({p})=>!reserve(p))],['reserve','Резерв',entries.filter(({p})=>reserve(p))]].filter(([, ,team])=>team.length)
  const main=room.people.filter(p=>!reserve(p)&&p.seen?.group!=='observer')
  const reserveCount=room.people.filter(reserve).length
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
    {[...clans].map(([clan,players])=><TeamEvents key={clan} clan={clan} players={players} refresh={refresh} demo={demo} publish={publish}/>)}
    <div className="teamHead">
      <button className="backTeams" onClick={()=>enter('rooms')} aria-label="Все команды" title="Все команды"><Icon name="left"/></button>
      <RoomHeading room={room} catalog={catalog} enter={enter}/>
      <span className="ruleHint">{roomRules(room)}</span>
      <span className="roomSummary" title="По всей команде, без фильтров">
        В составе готовы {main.filter(p=>p.ready===true).length}/{main.length}
        {reserveCount>0&&' · Резерв '+reserveCount} · Проблемы {room.people.filter(hasProblem).length}
      </span>
      <div className="counts">{groups.filter(([id,,check])=>id===category||['all','yes','no'].includes(id)||room.people.some(check)).map(([id,title,check])=><button key={id} className={'count '+id} title={title+' · включая резерв'} aria-pressed={category===id} onClick={()=>show(category===id?'all':id)}>{title} <b>{candidates.filter(check).length}</b></button>)}</div>
    </div>
    <VehicleFilters team people={room.people} filters={filters} filter={(key,value)=>setFilters({...filters,[key]:value})} reset={reset} active={category!=='all'||!!sort}>
      <select className="taskOrder" aria-label="Сортировка по задачам" value={sort} onChange={e=>order(e.target.value)}>
        <option value="">Порядок команды</option><option value="near">Ближе к цели</option>
        <option value="few">Меньше выполнено</option><option value="done">Всё выполнено</option><option value="missing">Нет данных задач</option>
      </select>
      <button className="toggleAll" disabled={!available.length} aria-expanded={allOpen} onClick={toggleAll}
        title="Техника игроков состава и резерва с учётом фильтров">
        <Icon name="right"/>{allOpen?'Свернуть всех':'Развернуть всех'}
      </button>
    </VehicleFilters>
    <div className={'rosterColumns'+(columns.length===2?' split':'')}>
      {columns.map(([key,title,team])=><section className={'teamList '+key} aria-label={title} key={key}>
        <h2>{title} <b>{team.length}</b><ClassTotals team={team}/><small>Готовы {team.filter(({p})=>p.ready===true).length} / {team.length}</small></h2>
        {team.map(entry=><TeamRow clan={clan} sorting={!!sort} key={entry.p.id} entry={entry} score={events[entry.p.clan]?.[entry.p.id]||events[entry.p.clan]?.fallback}
          pin={pin} setPeek={setPeek} open={open} cache={cache} more={()=>changeList(entry.p.id,entry.vehicles.length+24)}
          toggle={()=>changeList(entry.p.id,entry.opened?0:24)}/>)}
      </section>)}
      {!rows.length&&<div id="empty">Нет подходящих игроков <button id="clear" onClick={reset}>Сбросить фильтры</button></div>}
    </div>
    {target&&<>{pinned&&<button className="shade" aria-label="Закрыть" onClick={()=>pin(null)}/>}
      <div className={'setupPopup '+(pinned?'fixed':'')} role={pinned?'dialog':'tooltip'} style={pinned?{}:{left:Math.max(8,Math.min(innerWidth-450,peek.rect.left+peek.rect.width*.47)),top:Math.max(8,Math.min(innerHeight-620,peek.rect.top-70))}}>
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
function CrewSkills({crew}){
  const [hint,show]=useState('')
  const members=crew.filter(m=>m&&m.filled!==false)
  const vacant=crew.length-members.length
  return <section className="crewSkills" aria-label="Навыки экипажа">
    <div className="skillHeading">Навыки экипажа <span aria-live="polite">{hint}</span></div>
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
const detailCache=new Map()
function loadDetails(key,url){
  const found=detailCache.get(key)
  if(found&&Date.now()-found.at<15000)return found.promise
  if(detailCache.size>=80)detailCache.delete(detailCache.keys().next().value)
  const promise=get(url).catch(err=>{detailCache.delete(key);throw err})
  detailCache.set(key,{at:Date.now(),promise})
  return promise
}
function Details({p,t,compact=false,inline=false}){
  const [data,update]=useState(demo?t:null)
  const installed=p.current===t.cd&&p.setup
  const needDetails=!p.guest&&!!t.cd
  useEffect(()=>{
    if(demo){update(t);return}
    if(!needDetails)return
    let active=true
    update(null)
    const key=[p.id,t.cd,p.at,p.current,p.stale].join('/')
    const timer=setTimeout(()=>loadDetails(key,'./api/tank/'+p.id+'/'+t.cd).then(v=>{if(active)update(v)}).catch(()=>{if(active)update({})}),compact?160:0)
    return ()=>{active=false;clearTimeout(timer)}
  },[p.id,t.cd,p.at,p.current,p.stale,needDetails,compact])
  const d=data?.details
  const setup=installed||d?.loadout||data?.setup
  const parts=['gun','turret','engine','chassis','radio'].filter(k=>d?.modules?.[k]?.name)
  const more=d&&(parts.length||d.maxHealth!=null||d.repairCost!=null||d.roleName||d.loadout?.battleAbilities?.length||Object.keys(d.stats||{}).length||dev)
  return <>
    {setup?<QuickSetup setup={setup} inline={inline}/>:!data&&needDetails?'Загрузка…':<p>Комплектация не передана.</p>}
    {!!d?.crew?.length&&<CrewSkills crew={d.crew}/>}
    {!compact&&!!more&&<details className="specDetails"><summary>Модули и характеристики</summary>
      {!!parts.length&&<div className="parts">{parts.map(k=><div key={k}><Art group="module" code={(k==='turret'?'tower':k)+'Big'}/>{d.modules[k].name}</div>)}</div>}
      <div className="condition">
        {d.maxHealth!=null&&<span>Прочность {d.health??'—'} / {d.maxHealth}</span>}
        {d.repairCost!=null&&<span>Ремонт {d.repairCost}</span>}
        {d.roleName&&<span>{d.roleName}</span>}
      </div>
      {d.loadout?.battleAbilities?.length>0&&<div className="part"><small>Способности</small>{d.loadout.battleAbilities.map(a=>a.name).join(', ')}</div>}
      {Object.keys(d.stats||{}).length>0&&<h3>Статистика по режимам</h3>}
      {Object.entries(d.stats||{}).map(([k,s])=><div className="part" key={k}><small>{{Random:'Случайные',Clan:'Клановые',FortBattles:'Укрепрайон',FortSorties:'Вылазки',Comp7:'Натиск',Ranked:'Ранговые'}[k]||k.replace('Comp7_', 'Натиск · сезон ')}</small><span>Боёв {s.battles} · Побед {s.WinsCount==null?'—':(100*s.WinsCount/s.battles).toFixed(1)+'%'} · Средний урон {s.AvgDamage??'—'}</span></div>)}
      {dev&&<details><summary>Все данные машины</summary><pre>{JSON.stringify(d,null,2)}</pre></details>}
    </details>}
  </>
}
function Modal({clan,data,close}){
  const ref=useRef()
  useEffect(()=>{ref.current.showModal()},[])
  const {p,t}=data
  return <dialog id="panel" ref={ref} onCancel={close} onClick={e=>{if(e.target===ref.current)close()}}><div className="inner"><button id="close" aria-label="Закрыть" onClick={close}><Icon name="close"/></button>
    {p?<><div className="tankBanner"><Picture v={t} big/><h2>{t.name}</h2><p>{p.name}{p.clan&&p.clan!==clan&&' ['+p.clan+']'}</p></div><div id="body"><Details p={p} t={t}/></div></>:<>
    <h2>Игроки и команды</h2><p>Для смены клана нажмите на его тег. В командах видны и участники из других кланов.</p><p>Наведите на игрока для быстрого просмотра. Нажмите на него для выбора ангара. В команде нажмите на игрока без выбранной машины, чтобы раскрыть список техники. Если машина выбрана, нажатие закрепит её карточку. Кнопка справа открывает подходящие машины игрока. «Готовы» показывает игроков, подтвердивших готовность. «Исправная техника» ищет машины в ангаре с учётом правил команды. Сортировка по задачам работает отдельно в составе и резерве.</p><h3>События</h3><p>Откройте «Личную прогрессию» в игре. Мод отправит данные вашего игрока автоматически. На вкладке «События» выберите этап и нажмите на заголовок задачи, чтобы отсортировать игроков.</p><h3>Оборудование</h3><p>Фиолетовая метка БОН — боновое оборудование. Розовые ТР и ТР+ — трофейное и улучшенное трофейное. Золотые Т1, Т2 и Т3 — уровни экспериментального оборудования. Старые моды могут не передавать улучшение.</p><p>В игре F6 открывает состав команды. Нажмите на ник, чтобы раскрыть список машин. Наведите на машину для просмотра комплектации. F7 — сайт, F9 — обновление ангара. Автоматический сбор проходит каждые пять минут вне боя.</p></>}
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
  const n=nations[t.art?.match(/^[A-Za-z]+(?=\d)/)?.[0]]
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
  const [present,total]=String(t.crew||'').split('/').map(Number)
  const ratio=total?Math.min(100,100*present/total):null
  return <><div id="preview" className={active?'tracking':''}>
    <div className="scene"><Picture key={t.cd} v={t} big/></div>
    <div className="info">
      <div className="player"><Icon name="users"/>{p.name}</div>
      <h1>{t.name}</h1>
      <div className="meta"><Nation t={t}/>{t.type&&<Glyph type={t.type}/>}{t.level&&roman(t.level)+' уровень'} {t.type&&<><em>·</em>{types.get(t.type)||'Другая техника'}</>}</div>
      <div className="previewBadges">{t.state&&!(active&&p.ready!=null&&status(p,t)==='ready')&&<Badge p={p} t={t}/>}{active&&p.ready!=null&&<SelectedStatus ready={p.ready}/>}</div>
      {reason&&<div className="invalid">Не подходит · {reason}</div>}
      <div className="actions">{active?<span className="currentPick"><i/>{p.stale?'Последний известный выбор':p.indirect?'Выбор через участника':'Выбор игрока'}{Date.now()-p.liveAt>15000&&<small>{age(p.liveAt)}</small>}</span>:current?<button className="follow" onClick={select}><Picture v={current}/><span>К выбору игрока<b>{current.name}</b></span> →</button>:<span className="archive"><Icon name="clock"/>Просмотр ангара · {p.liveAt?selectionLabel(p):'Нет сигнала'}</span>}</div>
    </div>
    <div className="spec">
      <div><Icon name="users"/>Экипаж<strong>{t.crew||'—'}</strong>{ratio!=null&&<span className={'meter crewMeter'+(ratio<100?' partial':'')}><i style={{width:ratio+'%'}}/>{Array.from({length:Math.min(12,total)-1},(_,i)=><b key={i} style={{left:(i+1)*100/total+'%'}}/>)}</span>}</div>
      <div><Icon name="rooms"/>Команда<strong>{p.room?roomTitle(p.room):'Ангар'}</strong></div><div title={time(p.at)}><Icon name="clock"/>Снимок ангара<strong className={status(p,t)==='stale'?'invalid':''}>{demo?'Демо':age(p.at)}</strong></div></div>
  </div><section className="inlineDetails"><Details key={p.id+'-'+t.cd} p={p} t={t} inline/></section></>
}
function RoomList({rooms,enter}){
  const used=new Set()
  const covers=rooms.map(r=>{
    const options=r.people.map(chosenTank).filter(t=>t?.art)
    const cover=options.find(t=>!used.has(t.art))||options[0]
    if(cover)used.add(cover.art)
    return cover
  })
  return <><h2 className="chooseTeam">Выберите команду</h2><section className="catalog">{!rooms.length&&<div id="empty">Сейчас нет активных команд. Когда игрок вступит в команду, она появится здесь автоматически.</div>}
    {rooms.map((r,index)=><button className="roomCard" key={r.key} data-key={r.key} onClick={()=>enter(r.key)}>
      <span className="roomCover">
        <Picture v={covers[index]} big/>
        <span className="roomName"><ModeIcon kind={r.kind}/>{modes[r.kind]}</span>
        <span className="roomNumber">{'№ '+r.id}</span>
        <span className="roomArrow"><Icon name="right"/></span>
      </span>
      <Readiness people={r.people}/>
      <span className="roomNames">{r.people.slice(0,4).map(p=>p.name).join(' · ')}{r.people.length>4&&' +'+(r.people.length-4)}</span>
    </button>)}
  </section></>
}
function ClanPicker(){
  const [text,edit]=useState('')
  const [clans,setClans]=useState(null)
  const [failed,fail]=useState(false)
  const room=queryParams().get('room')
  useEffect(()=>{
    if(demo){
      const counts=new Map()
      for(const p of sample())counts.set(p.clan,(counts.get(p.clan)||0)+1)
      setClans([...counts].map(([tag,count])=>({tag,count})))
      return
    }
    const controller=new AbortController()
    let timer
    async function load(){
      try{
        const list=await get('./api/clans',controller.signal)
        if(!controller.signal.aborted){setClans(list);fail(false)}
      }catch{if(!controller.signal.aborted)fail(true)}
      if(!controller.signal.aborted)timer=setTimeout(load,10000)
    }
    load()
    return ()=>{controller.abort();clearTimeout(timer)}
  },[])
  const term=text.trim().replace(/^\[|\]$/g,'').trim().toUpperCase()
  const all=clans||[]
  const tags=all.filter(c=>c.tag)
  const results=term?tags.filter(c=>c.tag.toUpperCase().includes(term)).sort((a,b)=>a.tag.toUpperCase().indexOf(term)-b.tag.toUpperCase().indexOf(term)).slice(0,6):demo?tags.slice(0,1):tags.length===1?tags:[]
  function link(tag){
    const q=new URLSearchParams({clan:tag})
    if(room)q.set('room',room)
    return location.pathname+'?'+q
  }
  return <><PortalHeader/><main className="entry">
    <section className="clanGate">
      <div className="gateArt"><Picture big v={{art:'R45_IS-7'}}/></div>
      <div className="gateCopy">
        {demo&&<div className="gateMode">Предпросмотр</div>}
        <h1>Выберите клан</h1>
        <p>Введите тег, чтобы увидеть игроков и команды клана.</p>
        <form onSubmit={e=>{e.preventDefault();if(results[0])location.assign(link(results[0].tag))}}>
          <label className="clanSearch"><Icon name="search"/><input type="search" autoFocus autoComplete="off" maxLength={34} id="clan" aria-label="Тег клана" placeholder="Тег клана" value={text} onChange={e=>edit(e.target.value)}/></label>
        </form>
        <div className="clanResults" aria-live="polite">
          {results.map(c=><a className="clanResult" key={c.tag} href={link(c.tag)}><Icon name="shield"/><strong>[{c.tag}]</strong><span>Игроки · {c.count}</span><Icon name="right"/></a>)}
          {failed?<p>Нет связи с сервером. Повторяем запрос…</p>:!clans?<p>Загрузка…</p>:!all.length?<p>Ожидаем первую публикацию ангара.</p>:term&&!results.length?<p>Клан не найден. Проверьте тег или дождитесь публикации ангара.</p>:null}
          {clans&&!results.length&&/^[A-Z0-9_-]+$/.test(term)&&<a className="clanResult" href={link(term)}><Icon name="shield"/><strong>[{term}]</strong><span>Ждать данные</span><Icon name="right"/></a>}
          {!term&&all.some(c=>!c.tag)&&<a href={link('')}>Игроки без клана</a>}
        </div>
        <small>В смешанных взводах виден весь состав.</small>
      </div>
    </section>
  </main></>
}
function App({clan}){
  const [rosterOnly,setRosterOnly]=useState(()=>currentView()==='progress')
  const {rows,rooms,connection,refresh}=useDirectory(clan,rosterOnly)
  const [paging,page]=useState(null)
  const offline=!demo&&connection!=='На связи'
  const [view,setView]=useState(currentView)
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
  const garageRows=view==='players'?clanRows.map(p=>offline?{...p,stale:true,ready:null,setup:null}:p):[]
  const visible=garageRows.map(p=>{
    const tanks=matchingVehicles(p,filters)
    const selected=tanks.find(t=>t.cd===p.current)
    const awaiting=!p.current&&!Object.values(filters).some(Boolean)
    return {p,tanks,first:selected||(awaiting?null:tanks[0])}
  }).filter(x=>x.tanks.length)
  const chosen=visible.find(x=>x.p.id===player)||visible.find(x=>x.first&&x.first.cd===x.p.current)||visible[0]
  const p=chosen?.p
  const following=inspect?.follow&&inspect.id===p?.id&&p?.current
  const tank=following?chosenTank(p):chosen?.tanks.find(t=>inspect?.id===p.id&&inspect?.cd===t.cd&&inspect.current===p.current)||chosen?.first
  const pageSize=72
  const pages=Math.ceil((chosen?.tanks.length||0)/pageSize)
  const pageKey=JSON.stringify([p?.id,filters,view])
  const atPage=Math.max(0,Math.min(pages-1,paging?.key===pageKey?paging.index:Math.floor((chosen?.tanks.indexOf(tank)||0)/pageSize)))
  function turn(index){page({key:pageKey,index});document.getElementById('garageTitle')?.scrollIntoView({block:'start'})}
  function reset(){setFilters(blank);setInspect(null);page(null)}
  function navigate(v){
    if(v!=='progress')setRosterOnly(false)
    page(null)
    setView(v);setHover(null);setPlayer('');setInspect(null);setFilters(blank);setModal(null)
  }
  function enter(v){
    const url=new URL(location.href)
    url.searchParams.delete('event')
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
    if(tank&&x.p.id===p?.id&&x.p.id===player){setModal({p,t:tank});return}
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
  <PortalHeader help={()=>setModal({})}>
    <div className="title"><a className="changeClan" href={location.pathname} title="Сменить клан"><Icon name="shield"/><span>{clan?'['+clan+']':'Без клана'}</span><Icon name="right"/></a>
    <span id="source" role="status">{demo?<Icon name="eye"/>:connection==='На связи'?<b className="light ready"/>:null}{connection==='На связи'?'Сервер на связи':connection}</span>
    <button id="refresh" aria-label="Обновить список" title="Обновить список" onClick={()=>{refresh();refreshProgress(n=>n+1)}}><Icon name="reset"/></button></div>
  </PortalHeader>
  <main className={'wrap '+(room?'inRoom ':'')+(offline?'offline':'')}>
    <div id="rooms"><button className={view==='players'?'on':''} onClick={()=>enter('players')}><Icon name="users"/>Игроки <small>{clanRows.length}</small></button>
    <button className={view!=='players'&&view!=='progress'?'on':''} onClick={()=>enter('rooms')}><Icon name="rooms"/>Команды <small>{catalog.length}</small></button>
    <button className={view==='progress'?'on':''} onClick={()=>enter('progress')}><Icon name="flag"/>События</button></div>
    {offline&&rows.length>0&&<div className="syncWarning">Показаны последние данные. Готовность могла измениться.</div>}
    {view==='progress'?<Progress clan={clan} players={clanRows} demo={demo} refresh={progressRefresh}/>:offline&&!rows.length?<div id="empty">Ожидаем данные сервера…</div>:room?<RoomBoard clan={clan} offline={offline} key={room.key} room={room} catalog={catalog} enter={enter} refresh={progressRefresh} open={setModal}/>:view!=='players'?<RoomList rooms={catalog} enter={enter}/>:<>
    <VehicleFilters people={clanRows} filters={filters} filter={filter} reset={reset}/>
    {!chosen?<div id="empty">{rows.length?'Нет совпадений. ':'Ожидаем данные ангара. '}<button id="clear" onClick={reset}>Сбросить фильтры</button></div>:
    <section id="board">
      <aside><div className="caption">Игроки <span>{visible.length}</span></div><div id="roster" onMouseLeave={()=>setHover(null)} onScroll={()=>setHover(null)}>
        {visible.map(x=>{
          const {p:a,first:v}=x
          const peek=e=>setHover({id:a.id,rect:e.currentTarget.getBoundingClientRect()})
          return <button key={a.id} className={'member '+(p.id===a.id?'chosen':'')} onMouseEnter={e=>{if(matchMedia('(hover:hover)').matches)peek(e)}} onFocus={e=>{if(e.target.matches(':focus-visible'))peek(e)}} onBlur={()=>setHover(null)} onClick={()=>choose(x)}>
            <span className="thumb">{a.current?<><Glyph type={chosenTank(a)?.type}/><Picture v={chosenTank(a)}/></>:<Icon name="tank"/>}</span>
            <span className="who"><strong>{a.name}</strong><small>{chosenTank(a)?.name||(a.liveAt?selectionLabel(a):'Нет сигнала')} {a.room?'· '+modes[a.room.kind]:a.clan&&a.clan!==clan?'· '+a.clan:''}</small></span>
            {a.current&&v?.cd===a.current&&<b title={states[status(a,v)]} className={'light '+status(a,v)}/>}
          </button>
        })}
      </div></aside>
      <article>{tank?<Preview p={p} t={tank} select={()=>{setInspect({id:p.id,follow:true});setPlayer(p.id);page(null)}}/>:<NoSelection p={p} open={v=>setInspect({id:p.id,cd:v.cd,current:p.current})}/>}
      {following&&!chosen.tanks.some(t=>t.cd===tank.cd)&&<button className="modelTag" onClick={()=>setInspect(null)}>Вне фильтров · Вернуться к фильтрам <Icon name="left"/></button>}
      <div className="caption" id="garageTitle">Техника игрока <span>{chosen.tanks.length}{chosen.tanks.length!==p.tanks.length&&' / '+p.tanks.length}</span>
      {pages>1&&<div className="pager"><button disabled={!atPage} aria-label="Предыдущая страница" onClick={()=>turn(atPage-1)}><Icon name="left"/></button>
        <select aria-label="Страница ангара" value={atPage} onChange={e=>turn(+e.target.value)}>{Array.from({length:pages},(_,i)=><option key={i} value={i}>{i*pageSize+1}–{Math.min(chosen.tanks.length,(i+1)*pageSize)} из {chosen.tanks.length}</option>)}</select>
        <button disabled={atPage>=pages-1} aria-label="Следующая страница" onClick={()=>turn(atPage+1)}><Icon name="right"/></button></div>}
        <div className="layout" role="group" aria-label="Вид ангара">{['grid','list'].map((m,i)=><button key={m} aria-label={i?'Список':'Плитки'} title={i?'Список':'Плитки'} aria-pressed={layout===m} onClick={()=>changeLayout(m)}><Icon name={m}/></button>)}</div>
      </div>
      <div id="garage" className={layout}>{chosen.tanks.slice(atPage*pageSize,(atPage+1)*pageSize).map(v=><button className={'tile '+(v.cd===tank?.cd?'chosen':'')} title={v.name+' · '+states[status(p,v)]} aria-label={v.name+' · '+states[status(p,v)]} aria-pressed={v.cd===tank?.cd} key={v.cd} onClick={()=>{
        if(v.cd===tank?.cd)return setModal({p,t:v})
        setInspect({id:p.id,cd:v.cd,current:p.current})
        if(document.querySelector('#preview').getBoundingClientRect().top<0||innerWidth<740)document.querySelector('#preview').scrollIntoView({block:'start'})
      }}><span className="tier"><Glyph type={v.type}/>{roman(v.level)}</span>{layout==='grid'?<b className={'light '+status(p,v)} title={states[status(p,v)]}/>:<Badge p={p} t={v}/>}<Picture v={v}/><strong>{v.name}</strong>{layout==='list'&&<span className="crewCount"><Icon name="users"/>{v.crew}</span>}</button>)}</div></article>
    </section>}</>}
  </main>
  {pointing&&!modal&&<PlayerTip p={pointing.p} t={chosenTank(pointing.p)} rect={hover.rect}/>}
  {modal&&<Modal clan={clan} data={modal} close={()=>setModal(null)}/>}
  </>
}
const chosenClan=queryParams().get('clan')
createRoot(document.getElementById('root')).render(<>{chosenClan===null||chosenClan==='*'?<ClanPicker/>:<App clan={chosenClan}/>}<PortalFooter/></>)
