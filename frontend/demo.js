import {types} from './data'
export const demo=CTM_DEMO&&location.pathname.endsWith('/demo')
export const sample=CTM_DEMO?samplePlayers:null
function samplePlayers(){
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
          {name:'brotherhood',userName:'Боевое братство',level:100},
          ...(slot===2?[]:[{name:'repair',userName:'Ремонт',level:100}]),
          {name,userName,level:100},
          slot===2?{name:'repair',userName:'Ремонт',level:93}:{name:'camouflage',userName:'Маскировка',level:85-slot*7}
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
