// Only inspect the rendered personal progression view of the in-game event site.
(function () {
  'use strict'
  if (location.origin !== 'https://shevents-ru-static.lstprod.net' || window.__ctmProgress) return
  window.__ctmProgress = true
  const send = data => console.info('CTM_PROGRESS:' + JSON.stringify(data))
  const clean = s => (s || '').replace(/\s+/g,' ').trim()
  const text = node => clean(node && node.textContent)
  const selector = part => ['--','__','_'].map(sep=>'[class*="'+part+sep+'"]').join(',')+',.'+part
  const find = (root, part) => root.querySelector(selector(part))
  const all = (root, part) => Array.from(root.querySelectorAll(selector(part)))
  const has = (node, part) => node.matches(selector(part)) || !!find(node,part)
  function ratio(s) {
    const m = clean(s).match(/(\d{1,3}(?: \d{3})+|\d+)\s*\/\s*(\d{1,3}(?: \d{3})+|\d+)/)
    if (!m) return null
    const [value,goal] = m.slice(1).map(n=>Number(n.replace(/ /g,'')))
    return goal && value<=1e9 && goal<=1e9 ? {value,goal} : null
  }
  function task(node) {
    const content = find(node,'TaskCard_content') || find(node,'QuestCard_task') || node
    const progress = find(node,'TaskCard_progress') || find(node,'QuestCard_taskProgress')
    const numbers = ratio(text(progress)) || ratio(text(node))
    const repeat = has(node,'TaskCard_inProgressRepeated') || has(node,'TaskCard_completedRepeated') ||
      /возобновляем|повторяем/i.test(text(node))
    const done = !!(numbers && numbers.value>=numbers.goal) || has(node,'TaskCard_completed') || has(node,'QuestCard_completed')
    const clone = content.cloneNode(true)
    clone.querySelectorAll('[class*="TaskCard_progress"],[class*="TaskCard_reward"],[class*="TaskCard_types"],[class*="QuestCard_taskProgress"],[class*="TaskReward_"]').forEach(el=>el.remove())
    const label = clean(text(clone).replace(/(?:возобновляемая|повторяемая) задача/ig,'')
      .replace(/[\d ]+\s*\/\s*[\d ]+/g,'').replace(/^(выполнено|получено)\s*/i,''))
    if (!label || label.length>240 || /[<>{}&]/.test(label)) return null
    return {label,repeat,done,value:numbers?numbers.value:null,goal:numbers?numbers.goal:null}
  }
  function parse() {
    const page = find(document,'PersonalProgressionPage_base') || document
    if (!/^\/personal-progression(?:\/|$)/.test(location.pathname) && page===document) return
    const field = key=>text(find(page,'HeaderSubTitle_'+key) || find(document,'HeaderSubTitle_'+key))
    const season = field('seasonText'), title = field('stage'), dates = field('stageDate') || field('eventDate')
    if (!title && !season) return
    let nodes = all(page,'TaskCard_base')
    if (!nodes.length) nodes = all(page,'QuestCard_base')
    const tasks = nodes.map(task).filter(Boolean)
    const levels = all(page,'ProgressionLevel_base')
    const level = levels.reverse().map(node=>ratio(text(find(node,'ProgressionLevel_token') || node))).find(Boolean)
    const locked = !!find(page,'ProgressionHeader_lockIcon') || /станет доступно/i.test(text(find(page,'ProgressionHeader_base')))
    if (!tasks.length || tasks.length>32 || (!locked && !tasks.some(t=>t.goal || t.done))) return
    return {season,title:title||season,dates,locked,level:level||null,tasks}
  }
  send('ready')
  // Only counts, never HTML, URLs, credentials or other page text.
  setTimeout(function () {
    if (/^\/personal-progression(?:\/|$)/.test(location.pathname)) {
      send({probe:['HeaderSubTitle_seasonText','HeaderSubTitle_stage','TaskCard_base','QuestCard_base','ProgressionLevel_base'].map(key=>all(document,key).length)})
    }
  },3000)
  let previous='', timer=0
  function read() {
    timer=0
    const data=parse()
    if (!data) return
    const signature=JSON.stringify(data)
    if (signature!==previous) {previous=signature;send(data)}
  }
  function schedule() {
    if (!timer && !document.hidden) timer=setTimeout(read,600)
  }
  new MutationObserver(schedule).observe(document.documentElement,{subtree:true,childList:true,characterData:true,attributes:true,attributeFilter:['class']})
  document.addEventListener('visibilitychange',schedule)
  schedule()
  setTimeout(schedule,2500)
})()
