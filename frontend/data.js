const icons = {
  grid:'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
  list:'M3 5h2m4 0h12M3 12h2m4 0h12M3 19h2m4 0h12',
  clock:'M12 2a10 10 0 1 1 0 20 10 10 0 1 1 0-20M12 6v6l4 2',
  rank:'M3 5l9 5 9-5M3 11l9 5 9-5M3 17l9 5 9-5',
  rooms:'M2 4h8v6H2zM14 14h8v6h-8zM6 10v7h8M18 14V7h-8',
  flag:'M5 22V4c4-5 10 4 15 0v11c-5 4-11-5-15 0',
  help:'M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0 M9 9a3 3 0 1 1 4 3c-1 .5-1 1-1 2 M12 17v.2',
  shield:'M12 2 3 6v5q1 7 9 11 8-4 9-11V6Z',
  search:'M18 10a8 8 0 1 1-16 0 8 8 0 1 1 16 0M16 16l6 6',
  reset:'M3 4v6h6M3 10a9 9 0 1 1 2 8',
  close:'M5 5l14 14M19 5 5 19', right:'m9 6 6 6-6 6',left:'m15 6-6 6 6 6',
  up:'M12 20V4m-6 6 6-6 6 6',down:'M12 4v16m-6-6 6 6 6-6',sort:'M7 19V5L3 9m14-4v14l4-4',
  users:'M14 7a4 4 0 1 1-8 0 4 4 0 1 1 8 0M2 21v-2q0-5 8-5t8 5v2M17 4q6 3 0 7m2 4q4 1 3 6',
  tank:'M5 13h14a4 4 0 0 1 0 8H5a4 4 0 0 1 0-8ZM5 13l1-6h10l2 6M16 8l7-3M5 17h.1m4.5 0h.1m4.5 0h.1m4.5 0h.1M9 7V4',
  check:'M21 11v1a9 9 0 1 1-6-8M8 11l4 4L22 4',
  eye:'M1 12Q12-4 23 12 12 28 1 12ZM15 12a3 3 0 1 1-6 0 3 3 0 1 1 6 0'
}

const states = {ready:'Готов',crew:'Недокомплект',repair:'Ремонт',busy:'В бою',locked:'Недоступен',unknown:'Нет данных',stale:'Устарело'}
const types = new Map([['heavyTank','Тяжёлый'],['mediumTank','Средний'],['lightTank','Лёгкий'],['AT-SPG','ПТ-САУ'],['SPG','САУ']])
const roman = n => ['','I','II','III','IV','V','VI','VII','VIII','IX','X','XI','XII'][n]||n
const paths = ['M12 1 21 10 12 19 3 10Z M3 14l9 9 9-9 M3 18l9 9 9-9','M12 2 22 12 12 22 2 12Z M6 16 16 6','M12 2 22 12 12 22 2 12Z','M2 5h20L12 21Z','M4 4h16v16H4Z']

function sample(){
  const models=[['ИС-7',10,0],['Объект 140',10,1],['AMX 13 105',10,2],['Jagdpanzer E 100',10,3],['Т-44',8,1],['Leopard 1',10,1],['ИС-3',8,0],['AMX 13 90',9,2],['Объект 277',10,0],['СУ-130ПМ',8,3],['Т-34-85',6,1],['M53/M55',9,4]]
  return ['SteelWolf','Vortex_77','Nordwind','Granit','RedFox_21','Falcon_9','Sokol','IronBear','Tuman','Storm_42','Pilot_X','Maverick','Vega','Kvant','Orion','Hunter_5','Raven','Taiga'].map((name,i)=>{
    const clan=['STORM','BARS','STORM','NORD','BARS','NORD'][i%6]
    const tanks=Array.from({length:10+i%3},(_,j)=>{
      const k=(i+j*5)%models.length
      const [model,level,t]=models[k],type=[...types.keys()][t]
      const state=['ready','ready','crew','ready','repair','ready','busy','ready','locked'][(i+j*2)%9]
      const size=[5,4,3,6,5][t], crew=(state==='crew'?size-2:size)+'/'+size
      const roles=[['commander','Командир','commander_tutor','Наставник'],['gunner','Наводчик','gunner_sniper','Снайпер'],['driver','Механик-водитель','driver_smoothDriving','Плавный ход'],['loader','Заряжающий','loader_intuition','Интуиция'],['radioman','Радист','radioman_finder','Радиоперехват'],['loader','Заряжающий','loader_pedant','Бесконтактная боеукладка']]
      const members=roles.slice(0,size).map(([role,roleUserName,name,userName],slot)=>{
        if(state==='crew'&&slot>=size-2)return {slot,filled:false}
        return {slot,filled:true,role,roleUserName,roleLevel:100,skills:[
          {name:'brotherhood',userName:'Боевое братство',level:100},{name,userName,level:100},
          {name:'repair',userName:'Ремонт',level:slot===2?93:100},
          ...(slot===2?[]:[{name:'camouflage',userName:'Маскировка',level:85-slot*7}])
        ]}
      })
      return {art:codes[k],name:model,level,type,cd:k+1,state,crew,details:{crew:members}}
    })
    const kind=['special','train','comp7','fort','squad','squad'][Math.floor(i/3)]
    const room={kind:i<9?'special':kind,id:i<15?'4812':'4813'}
    const gear=[['rammer','Экспериментальная система заряжания','bond'],['improvedVentilation','Трофейная вентиляция','trophyUp'],['modernizedAimDrivesAimingStabilizer','Система управления огнём Т2','exp2'],['turbocharger','Турбонагнетатель'],['coatedOptics','Оптика'],['extraHealthReserve','Закалка']]
    const items=a=>a.map(([icon,name,variant])=>({name,icon,variant}))
    const setup={optDevices:items([gear[i%6],gear[(i+2)%6],gear[(i+1)%6]]),consumables:items([['largeRepairkit','Ремкомплект'],['largeMedkit','Аптечка'],i%2?['autoExtinguishers','Огнетушитель']:['ration','Доппаёк']]),shells:[{name:'ББ',count:18},{name:'БП',count:12},{name:'ОФ',count:3}],battleBoosters:items([['rammer','Рациональная боеукладка']])}
    for(const t of tanks)t.setup=setup
    const rules={levels:i<9?[9,10]:[8,9,10],slot:i===10?[3,5,7]:[],blocked:[]}
    return {id:String(i+1),name,clan,tanks,rules,rooms:[room],seen:i<9?{group:i>5?'reserve':'main',commander:i===0}:undefined,current:i===7?null:tanks[0].cd,ready:i===6?null:i%3!==1,setup,at:Date.now()-i*5000}
  })
}

const codes=['R45_IS-7','R97_Object_140','F88_AMX_13_105','G72_JagdPz_E100','R20_T-44','G89_Leopard1','R19_IS-3','F17_AMX_13_90','R155_Object_277','R159_SU_130PM','R07_T-34-85','A88_M53_55']
const modes={train:'Тренировка',special:'Спецбой',fort:'Укреп',comp7:'Натиск',squad:'Взвод'}

export {icons,states,types,roman,paths,sample,modes}
