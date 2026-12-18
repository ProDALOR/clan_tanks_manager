import {useEffect,useState,useMemo} from 'react'
import {get} from './directory'
const previewKey=(p,t)=>p.id+':'+t.cd+'@'+(p.content??p.at)+(p.current===t.cd?'~live':'')
const knownSetup=(p,t)=>p.current===t.cd&&p.setup||t.setup||t.details?.loadout
// Debounce filtering and cache by hangar snapshot. Live slots take precedence.
const vehicleCache=new Map()
function cached(key){
  if(!vehicleCache.has(key)){
    if(vehicleCache.size>=384)vehicleCache.delete(vehicleCache.keys().next().value)
    vehicleCache.set(key,{})
  }
  return vehicleCache.get(key)
}
function loadDetails(key,url){
  const entry=cached(key)
  if(entry.promise)return entry.promise
  if(entry.details&&(!key.endsWith('~live')||Date.now()-entry.at<15000))return Promise.resolve(entry.details)
  entry.at=Date.now()
  const controller=new AbortController()
  const timer=setTimeout(()=>controller.abort(),10000)
  entry.promise=get(url,controller.signal).then(data=>{
    entry.details=data
    if(data?.details?.loadout)entry.setup=data.details.loadout
    return data
  }).finally(()=>{clearTimeout(timer);entry.promise=null})
  return entry.promise
}
function usePreviews(entries,refresh){
  const [cache,save]=useState(()=>new Map())
  const [failed,fail]=useState(false)
  const missing=new Set(),visible=new Set()
  for(const {p,vehicles} of entries)for(const t of vehicles){
    const key=previewKey(p,t)
    if(!knownSetup(p,t))visible.add(key)
    if(visible.has(key)&&!cache.has(key)&&!vehicleCache.get(key)?.setup)missing.add(key)
  }
  const request=[...missing].sort().join(',')
  const [wake,resume]=useState(0)
  useEffect(()=>{
    const visible=()=>{if(!document.hidden)resume(n=>n+1)}
    document.addEventListener('visibilitychange',visible)
    return ()=>document.removeEventListener('visibilitychange',visible)
  },[])
  useEffect(()=>{
    if(!request||document.hidden)return
    const controller=new AbortController()
    fail(false)
    const timer=setTimeout(async()=>{
      const keys=request.split(',')
      const updates=[]
      try{
        for(let i=0;i<keys.length;i+=48){
          if(document.hidden)break
          const batch=keys.slice(i,i+48)
          const ids=batch.map(k=>k.split('@')[0])
          const result=await get('./api/loadouts?items='+ids.join(','),controller.signal)
          const found=new Map(result.map(data=>[data.id+':'+data.cd,data]))
          batch.forEach((key,n)=>updates.push([key,found.get(ids[n])||null]))
        }
      }catch{if(controller.signal.aborted)return;fail(true)}
      if(controller.signal.aborted||!updates.length)return
      for(const [key,value] of updates)if(value)cached(key).setup??=value
      save(prev=>{
        const next=new Map([...prev,...updates])
        for(const key of next.keys()){
          if(next.size<=384)break
          if(!visible.has(key))next.delete(key)
        }
        return next
      })
    },140)
    return ()=>{clearTimeout(timer);controller.abort()}
  },[request,refresh,wake])
  return useMemo(()=>({cache,failed}),[cache,failed])
}
export {previewKey,knownSetup,vehicleCache,loadDetails,usePreviews}
