import React from 'react'
function Art({group,code}){
  return code?<img key={group+code} className="artPending" alt="" onLoad={e=>e.currentTarget.classList.remove('artPending')} src={'./art/'+group+'/'+encodeURIComponent(code)+'.png'} onError={e=>{e.currentTarget.classList.remove('artPending');e.currentTarget.hidden=true}}/>:null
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
  if(!setup||!Object.values(setup).some(v=>v?.length))return <p>Комплектация не передана.</p>
  return <div className="quick inlineKit">
    {!!setup.optDevices?.length&&<div aria-label="Оборудование"><h4>Оборудование</h4><Slots items={setup.optDevices} equipment brief={inline} labels/></div>}
    {!!setup.battleBoosters?.length&&<div className="booster"><h4>Инструкция</h4><Slots items={setup.battleBoosters} directive labels/></div>}
    {!!setup.shells?.length&&<div><h4>Боекомплект</h4>
    <div className="ammo">{setup.shells.map((s,i)=><span key={i} title={s.name}><Art group="shell" code={s.icon||({'ББ':'ARMOR_PIERCING','БП':'ARMOR_PIERCING_CR','ОФ':'HIGH_EXPLOSIVE','КС':'HOLLOW_CHARGE'})[s.name]}/><span className="ammoName">{s.name}</span> <strong>×{s.count??'—'}</strong></span>)}</div>
    </div>}
    {!!setup.consumables?.length&&<div aria-label="Снаряжение"><h4>Снаряжение</h4><Slots items={setup.consumables} labels/></div>}
  </div>
}
export {Art,Slots,QuickSetup}
