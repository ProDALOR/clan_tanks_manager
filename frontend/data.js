const icons = {
  grid:'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
  list:'M3 5h2m4 0h12M3 12h2m4 0h12M3 19h2m4 0h12',
  clock:'M12 2a10 10 0 1 1 0 20 10 10 0 1 1 0-20M12 6v6l4 2',
  rank:'M3 5l9 5 9-5M3 11l9 5 9-5M3 17l9 5 9-5',
  rooms:'M2 4h8v6H2zM14 14h8v6h-8zM6 10v7h8M18 14V7h-8',
  flag:'M5 22V4c4-5 10 4 15 0v11c-5 4-11-5-15 0',
  refresh:'M21 4v6h-6M3 20v-6h6M4 9a8.5 8.5 0 0 1 16-1l1 2M3 14l1 2a8.5 8.5 0 0 0 16-1',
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

const modes={train:'Тренировка',special:'Спецбой',fort:'Укреп',comp7:'Натиск',squad:'Взвод'}

export {icons,states,types,roman,paths,modes}
