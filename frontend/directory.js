import {demo,sample} from './demo'
import {roomKey,memberRules} from './rooms'
import {useEffect,useMemo,useState,useRef} from 'react'

export const get=async (url,signal)=>{
  const res=await fetch(url,{cache:'no-store',signal})
  if(!res.ok)throw Error(res.status)
  return res.json()
}
export function useDirectory(clan,rosterOnly){
  const [players,setPlayers]=useState(()=>demo?sample():[])
  const [clock,tick]=useState(0)
  const [live,setLive]=useState(null)
  const [connection,setConnection]=useState(demo?'Демоданные':'Подключение…')
  const [reload,setReload]=useState(0)
  // Start with just the roster on lightweight pages. Upgrade once per session.
  const full=useRef(!rosterOnly)
  const upgrade=useRef(null)
  useEffect(()=>{
    if(!rosterOnly&&!full.current){
      full.current=true
      upgrade.current?.()
    }
  },[rosterOnly])
  useEffect(()=>{
    if(demo)return
    let revision=-1,latest=null,retry,attempt=0,request,disposed=false
    let streamState=null,members='',lastEvent=0,pollRequest,nextPoll=Date.now()+1500
    const tag=encodeURIComponent(clan)
    let source,hiddenTimer,fallback,failures=0
    const streaming=()=>Date.now()-lastEvent<22000
    let needsFull=false
    const pending=()=>needsFull||latest&&(revision!==latest.revision||members!==latest.ids.join(','))
    function publish(){
      if(!latest)return
      setLive(latest)
      setConnection(streaming()?'На связи':'Обновление каждые 5 с')
    }
    async function sync(){
      if(disposed||request||retry||document.hidden)return
      if(revision>=0&&!pending()){publish();return}
      const before=latest,brief=!full.current
      const current=request=new AbortController()
      const timeout=setTimeout(()=>current.abort(),10000)
      try{
        const known=new Set(members.split(','))
        const added=latest?.ids.filter(id=>!known.has(id))||[]
        const partial=!needsFull&&revision>=0&&latest&&added.length<=80
        const changes=partial?'&meta=1&since='+revision+(added.length?'&include='+added.join(','):''):''
        const list=await get('./api/hangars?teams=1&clan='+tag+(brief?'&roster=1':'')+changes,current.signal)
        if(disposed)return
        if(!brief)needsFull=false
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
        if((brief&&needsFull)||before!==latest&&pending())sync()
      }
    }
    function schedulePoll(){
      clearTimeout(fallback)
      if(disposed||document.hidden||pollRequest)return
      const due=Math.max(lastEvent+22000,nextPoll)
      fallback=setTimeout(poll,Math.max(1,due-Date.now()))
    }
    async function poll(){
      if(disposed||document.hidden||pollRequest)return
      if(streaming()||Date.now()<nextPoll)return schedulePoll()
      const current=pollRequest=new AbortController()
      const timeout=setTimeout(()=>current.abort(),8000)
      nextPoll=Date.now()+5000
      try{
        const snapshot=await get('./api/presence?clan='+tag,current.signal)
        if(disposed||current.signal.aborted||streaming())return
        failures=0
        latest=snapshot
        sync()
      }catch{
        if(!disposed&&!streaming()){
          nextPoll=Date.now()+Math.min(60000,5000*2**failures++)
          setConnection('Переподключение…')
        }
      }finally{
        clearTimeout(timeout)
        pollRequest=null
        schedulePoll()
      }
    }
    function connect(){
      if(source||disposed||document.hidden||!window.EventSource)return
      source=new EventSource('./api/events?clan='+tag+'&delta=1')
      source.onerror=()=>{
        if(lastEvent)nextPoll=Date.now()
        if(!latest||lastEvent)setConnection('Переподключение…')
        lastEvent=0
        schedulePoll()
      }
      source.onmessage=e=>{
        let msg
        try{msg=JSON.parse(e.data)}catch{return}
        if(msg.delta&&!streamState)return
        failures=0
        lastEvent=Date.now()
        pollRequest?.abort()
        schedulePoll()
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
          const progress=msg.progress||msg.ids?{...streamState.progress,...msg.progress}:streamState.progress
          if(msg.ids&&progress)for(const id of Object.keys(progress))if(!msg.ids.includes(id))delete progress[id]
          streamState={columns:msg.columns??streamState.columns,revision:msg.revision,now:msg.now,ids:msg.ids||streamState.ids,rooms,players,progress,events:msg.events??streamState.events}
        }
        if(latest&&streamState?.now<latest.now)return
        latest=streamState
        sync()
      }
    }
    function resume(){
      clearTimeout(hiddenTimer)
      if(document.hidden){
        clearTimeout(fallback)
        hiddenTimer=setTimeout(()=>{
          source?.close()
          source=null
          lastEvent=0
          streamState=null
        },30000)
        return
      }
      if(!source)nextPoll=Date.now()+1500
      connect()
      tick(n=>n+1)
      sync()
      poll()
    }
    upgrade.current=()=>{needsFull=true;sync()}
    resume()
    document.addEventListener('visibilitychange',resume)
    return ()=>{
      disposed=true
      upgrade.current=null
      clearTimeout(hiddenTimer)
      source?.close()
      request?.abort()
      pollRequest?.abort()
      clearTimeout(retry)
      clearTimeout(fallback)
      document.removeEventListener('visibilitychange',resume)
    }
  },[reload,clan,demo])
  useEffect(()=>{
    if(demo||rosterOnly)return
    const now=Date.now()
    const delay=players.reduce((d,p)=>p.at+320001>now?Math.min(d,p.at+320001-now):d,30000)
    const timer=setTimeout(()=>{if(!document.hidden)tick(n=>n+1)},delay)
    return ()=>clearTimeout(timer)
  },[players,rosterOnly,clock])
  const directory=useMemo(()=>{
    const rooms=new Map()
    const rows=players.map(p=>{
      const slot=live?.players[p.id]
      return {...p,liveAt:demo?Date.now()-2000:slot?.at,unselected:slot?.unselected,candidate:slot?.candidate,indirect:slot?.indirect,room:demo?p.rooms[0]:slot?.room,current:demo?p.current:slot?.cd,ready:demo?p.ready:slot?.ready,setup:demo?p.setup:slot?.setup,rules:demo?p.rules:slot?.rules,excluded:slot?.excluded}
    })
    const byId=new Map(rows.map(p=>[p.id,p]))
    function add(group,player){
      const {kind,id}=group,key=roomKey(group)
      if(!rooms.has(key))rooms.set(key,{kind,id,key,description:group.description,people:[]})
      rooms.get(key).people.push({...player,rules:memberRules(group,player.rules)})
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
          add(group,{id,name:seen.name,clan:published?.clan||'',at:published?.at,content:published?.content,tanks:published?.tanks||[],seen,current:seen.cd,unselected:seen.unselected,ready:seen.ready,guest:true})
        }
      }
    }
    return {rows,rooms:[...rooms.values()].sort((a,b)=>a.key.localeCompare(b.key))}
  },[players,live,clock])
  return {...directory,connection,live,refresh:()=>{if(demo)setPlayers(sample());else{setConnection('Подключение…');setReload(n=>n+1)}}}
}
