import {modes,roman} from './data'
const roomKey=r=>r.kind+':'+r.id
const roomTitle=r=>modes[r.kind]+' · '+r.id
function levelLabel(values){
  const levels=[...new Set(values)].sort((a,b)=>a-b)
  if(levels.length<2)return levels.length?roman(levels[0])+' уровень':''
  const first=levels[0],last=levels[levels.length-1]
  return last-first===levels.length-1?roman(first)+'–'+roman(last):levels.map(roman).join(', ')
}
function roomSummary(room){
  const d=room.description
  const rules=room.people.some(p=>p.rules)?roomRules(room):''
  if(!d)return rules
  const time=d.startTime&&new Date(d.startTime*1000).toLocaleTimeString('ru-RU',{hour:'2-digit',minute:'2-digit'})
  const side={attack:'Атака',defence:'Оборона'}[d.side]
  const level=d.level&&levelLabel([d.level])
  return [d.title,d.map,side,d.opponent&&'['+d.opponent+']',time,level&&!rules.startsWith(level)&&level,rules].filter(Boolean).join(' · ')
}
function roomRules(room){
  const rules=room.people.map(p=>p.rules).filter(Boolean)
  if(!rules.length)return 'Условия не переданы'
  const levels=new Set(rules.map(r=>levelLabel(r.levels)))
  const common=levels.size===1&&[...levels][0]
  return [common||(levels.size>1?'Разные уровни':''),rules.some(r=>r.slot.length)?'По местам':'',
    rules.length<room.people.length?'Данные у '+rules.length+' из '+room.people.length:''].filter(Boolean).join(' · ')||'Правила режима'
}
export {roomKey,roomTitle,roomSummary}
