import React,{useEffect,useRef,useState} from 'react'
import {zipSync,strToU8} from 'fflate'

const configName='clan_cards.json'
const existing=async(dir,name)=>{
  try{return await dir.getFileHandle(name)}
  catch(e){if(e.name!=='NotFoundError')throw e}
}
const bytes=async file=>new Uint8Array(await (await file.getFile()).arrayBuffer())
const same=(a,b)=>a.length===b.length&&a.every((v,i)=>v===b[i])
async function write(dir,name,data){
  const file=await dir.getFileHandle(name,{create:true})
  const stream=await file.createWritable()
  try{await stream.write(data);await stream.close()}
  catch(e){await stream.abort().catch(()=>{});throw e}
  if(!same(data,await bytes(file)))throw Error('Не удалось проверить файл '+name)
}
async function destination(root,game){
  let mods,folder
  try{
    if(!await existing(root,'Tanki.exe')&&!await existing(await root.getDirectoryHandle('win64'),'Tanki.exe'))throw Error()
    mods=await root.getDirectoryHandle('mods')
    folder=await mods.getDirectoryHandle(game)
  }catch{throw Error('Выберите корневую папку игры с Tanki.exe и mods/'+game+'. Проверьте версию клиента.')}
  return {mods,folder}
}
async function install({mods,folder},name,data,config,personal){
  const previous=[]
  for await(const entry of folder.values()){
    if(entry.kind==='file'&&/^clan\.cards_\d+\.\d+\.\d+\.mtmod$/.test(entry.name)){
      const old=await bytes(entry)
      if(entry.name===name&&same(old,data))continue
      previous.push({name:entry.name,data:old})
    }
  }
  const configs=await mods.getDirectoryHandle('configs',{create:true})
  const current=await existing(configs,configName)
  const replace=current&&personal&&window.confirm('Конфигурация уже есть. Заменить её новой с резервной копией? Отмена сохранит текущие настройки.')
  if(previous.length&&!window.confirm('Сохранить резервные копии и заменить эти версии мода?\n'+previous.map(f=>f.name).join('\n')))return 'Установка отменена.'
  const suffix='.'+crypto.randomUUID()+'.bak'
  const original=replace?await bytes(current):null
  for(const old of previous)await write(folder,old.name+suffix,old.data)
  if(original)await write(configs,configName+suffix,original)
  const present=await existing(folder,name)
  const update=!present||previous.some(f=>f.name===name)
  const configure=!current||replace
  try{
    if(update)await write(folder,name,data)
    if(configure)await write(configs,configName,config)
    for(const old of previous)if(old.name!==name)await folder.removeEntry(old.name)
  }catch(e){
    for(const old of previous)await write(folder,old.name,old.data)
    if(!present)await folder.removeEntry(name).catch(()=>{})
    if(original)await write(configs,configName,original)
    if(!current)await configs.removeEntry(configName).catch(()=>{})
    throw e
  }
  return 'Мод установлен. '+(!configure?'Сохранены прежние настройки. ':personal?'Синхронизация включена. ':'Включён режим просмотра. ')+'Запустите игру.'
}
export function InstallButton(){
  const direct=window.isSecureContext&&typeof window.showDirectoryPicker==='function'
  const label=direct?'Установить мод':'Скачать мод'
  const [open,show]=useState(false)
  return <><button className="installButton" title={label} aria-label={label} onClick={()=>show(true)}>
    <i><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5"/></svg></i>
    {label}</button>
    {open&&<Installer direct={direct} close={()=>show(false)}/>}</>
}
function Installer({direct,close}){
  const ref=useRef()
  const [info,setInfo]=useState(null),[busy,wait]=useState(false)
  const [message,tell]=useState(''),[error,fail]=useState('')
  useEffect(()=>{
    ref.current.showModal()
    const c=new AbortController()
    fetch('./api/mod',{cache:'no-store',signal:c.signal}).then(r=>r.json()).then(data=>{
      if(!data.available||!/^\d+\.\d+\.\d+$/.test(data.version)||!/^\d+(\.\d+)+$/.test(data.game))throw Error()
      setInfo(data)
    }).catch(()=>{if(!c.signal.aborted)fail('Файл мода на этом сервере недоступен. Обратитесь к администратору сайта.')})
    return ()=>c.abort()
  },[])
  const site=info?.site||new URL('./',location.href).href.replace(/\/$/,'')
  const valid=/^(https:\/\/[a-zA-Z0-9.-]+|http:\/\/127\.0\.0\.1)(:\d+)?(\/[a-zA-Z0-9_-]+)*$/.test(site)
  const personal=!!info?.sync
  async function run(toFolder){
    tell('');fail('');wait(true)
    try{
      const target=toFolder?await destination(await window.showDirectoryPicker({mode:'readwrite'}),info.game):null
      const opts={cache:'no-store',redirect:'error'}
      let settings={enabled:false,publishHangar:false,key:'',url:site+'/v1/sync'}
      if(personal){
        const r=await fetch('./api/mod/config',{...opts,method:'POST'})
        if(!r.ok)throw Error('Не удалось получить настройки. Проверьте адрес сайта.')
        settings=await r.json()
        if(settings.url!==site+'/v1/sync'||!settings.key)throw Error('Адрес сервера изменился. Откройте установщик заново.')
      }
      const res=await fetch('./api/mod/file',opts)
      if(!res.ok)throw Error('Файл мода пока недоступен.')
      const data=new Uint8Array(await res.arrayBuffer())
      if(data[0]!==80||data[1]!==75||res.headers.get('x-ctm-version')!==info.version)throw Error('Версия мода изменилась. Откройте установщик заново.')
      const name='clan.cards_'+info.version+'.mtmod'
      const config=strToU8(JSON.stringify(settings,null,2))
      if(target)tell(await install(target,name,data,config,personal))
      else{
        const zip=zipSync({['mods/'+info.game+'/'+name]:data,['mods/configs/'+configName]:config},{level:1})
        const a=document.createElement('a')
        a.href=URL.createObjectURL(new Blob([zip],{type:'application/zip'}))
        a.download='ClanTanksManager-'+info.version+(personal?'-sync':'-read-only')+'.zip'
        a.click()
        setTimeout(()=>URL.revokeObjectURL(a.href),30000)
        tell((personal?'Архив содержит ключ. Не передавайте его другим. ':'Архив для просмотра. ')+'Распакуйте ZIP в папку игры. При обновлении уберите старый .mtmod и сохраните нужные настройки.')
      }
    }catch(e){
      if(e.name!=='AbortError')fail(e instanceof DOMException?'Нет доступа к папке или файл занят. Закройте игру либо скачайте ZIP.':e.message)
    }finally{wait(false)}
  }
  return <dialog ref={ref} className="installer" aria-labelledby="installTitle" onCancel={e=>busy?e.preventDefault():close()} onClick={e=>{if(!busy&&e.target===ref.current)close()}}>
    <div className="inner">
      <button className="dismiss" aria-label="Закрыть" disabled={busy} onClick={close}>×</button>
      <strong>CLAN TANKS MANAGER {info&&' · '+info.version}</strong>
      <h2 id="installTitle">Установка мода</h2>
      {!info&&!error&&<p>Проверяем версию…</p>}
      {info&&!message&&<>
        <p>Закройте «Мир танков» {info.game}. {direct?'Выберите папку игры или скачайте архив для ручной установки.':'Скачайте архив для ручной установки.'}</p>
        <div className="siteTarget">{site}</div>
        {!valid&&<p>Укажите HTTPS-адрес в CLAN_SITE_URL на сервере.</p>}
        <p className="installNote">{personal?'Синхронизация включена. После входа в игру ваш ангар и данные команды будут видны всем посетителям сайта.':'На сервере доступен только просмотр. При прямой установке существующие настройки сохранятся.'}</p>
        <div className="installActions">
          {direct&&<button disabled={busy||!valid} onClick={()=>run(true)}>Выбрать папку игры</button>}
          <button disabled={busy||!valid} onClick={()=>run(false)}>Скачать ZIP</button>
        </div>
        {!direct&&<p className="installNote">Для прямой установки откройте сайт по HTTPS в Chrome или Edge на компьютере.</p>}
      </>}
      <div role="status">{busy?'Подготовка файлов…':message}</div>
      {message&&<div className="installActions"><button onClick={close}>Закрыть окно</button><button onClick={()=>tell('')}>Назад</button></div>}
      {error&&<p role="alert">{error}</p>}
    </div>
  </dialog>
}
