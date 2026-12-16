# -*- coding: utf-8 -*-
"""Lazy, non-modal lobby window. Only one room owns the view at a time."""
import json
import time
import traceback

ALIAS = 'ctmRoster'
MODES = dict(train=u'Тренировка', special=u'Спецбой', fort=u'Укреп', comp7=u'Натиск', squad=u'Взвод')
TYPES = [('heavyTank', u'ТТ'), ('mediumTank', u'СТ'), ('lightTank', u'ЛТ'), ('AT-SPG', u'ПТ'), ('SPG', u'САУ')]
STATES = dict(ready=u'Готов', crew=u'Экипаж', repair=u'Ремонт', busy=u'В бою', locked=u'Недоступен',unknown=u'Нет данных')
RED = '#FF7565'
OPTIONS = ('', 'ready', 'crew', 'repair', 'busy', 'locked', 'unknown')
PAGE = 10
_registered = False
_pending = None


def app():
    from helpers import dependency
    from skeletons.gui.app_loader import IAppLoader
    return dependency.instance(IAppLoader).getApp()


def register():
    global _registered
    if _registered:
        return
    from frameworks.wulf import WindowLayer
    from gui.Scaleform.framework import ViewSettings, ScopeTemplates, g_entitiesFactories
    from gui.Scaleform.framework.entities.abstract.AbstractWindowView import AbstractWindowView

    class RosterWindow(AbstractWindowView):
        owner = None

        def _populate(self):
            global _pending
            super(RosterWindow, self)._populate()
            self.owner, _pending = _pending, None
            if not self.owner or not self.owner.active():
                self.destroy()
                return
            self.owner.view = self
            self.owner.refresh()
            print '[Clan Tanks Manager] Scaleform roster opened'

        def ctmAction(self, action, key):
            try:
                if self.owner and self.owner.active():
                    self.owner.action(action, key)
            except Exception:
                traceback.print_exc()

        def onWindowClose(self):
            self.destroy()

        def _dispose(self):
            if self.owner:
                self.owner.detach()
                self.owner = None
            super(RosterWindow, self)._dispose()

    settings = ViewSettings(ALIAS, RosterWindow, 'ctmRoster.swf', WindowLayer.WINDOW,
                            None, ScopeTemplates.DEFAULT_SCOPE, canDrag=True, canClose=True,
                            isModal=False, isCentered=False)
    g_entitiesFactories.addSettings(settings)
    _registered = True


def unregister():
    global _registered, _pending
    _pending = None
    if _registered:
        from gui.Scaleform.framework import g_entitiesFactories
        g_entitiesFactories.removeSettings(ALIAS)
        _registered = False


class Panel(object):
    def __init__(self, mod, room):
        self.mod, self.room, self.key = mod, room, room.room
        self.view = self.expanded = self.last = self.detail = None
        self.touched = False
        self.offset = self.level = self.kind = 0
        self.status = ''
        self.progress = {}
        self.garages, self.errors, self.loading = {}, {}, {}
        self.detail_model = self.detail_card = None
        self.rows = []
        self.levels = [0]
        self.web = False

    def active(self):
        return self.room is self.mod._active and self.key == self.room.room and self.mod.allowed()

    def toggle(self):
        global _pending
        self.touched = True
        if self.view or _pending is self:
            self.close()
            return
        if not self.active():
            return
        try:
            from gui.Scaleform.framework.managers.loaders import SFViewLoadParams
            register()
            _pending = self
            app().loadView(SFViewLoadParams(ALIAS))
        except Exception:
            _pending = None
            traceback.print_exc()

    def close(self):
        global _pending
        if _pending is self:
            _pending = None
        view = self.view
        self.detach()
        if view:
            try:
                view.destroy()
            except Exception:
                traceback.print_exc()

    def detach(self):
        self.detail = None
        self.detail_model = self.detail_card = None
        self.progress.clear()
        self.view = self.last = self.expanded = None
        self.loading.clear()
        self.garages.clear()
        self.errors.clear()
        self.offset = 0

    def fetch(self, pid):
        import BigWorld
        mod = self.mod
        if pid in self.loading or time.time()-self.garages.get(pid,(0,))[0] < 30:
            return
        token = self.loading[pid] = object()
        self.errors.pop(pid,None)

        def fallback():
            from gui.clans.clan_cache import g_clanCache
            from urllib import quote
            clan = mod.clean(g_clanCache.clanAbbrev or '').strip('[]')
            if not clan:
                raise ValueError('no clan')
            url = mod._base + '/api/hangars?teams=1&clan=' + quote(clan.encode('utf8'))
            BigWorld.fetchURL(str(url), lambda r: receive(r,True), [], 4.0, 'GET')

        def store(player, data):
            tanks = data.get('tanks', [])
            if not isinstance(tanks, list) or len(tanks)>2000:
                return
            tanks = [t for t in tanks if isinstance(t,dict) and isinstance(t.get('cd'),(int,long))
                     and isinstance(t.get('level'),(int,long)) and 0<t['level']<len(mod.LEVELS)]
            tanks.sort(key=lambda t:(t.get('state')!='ready', -t['level'], mod.clean(t.get('name',''))))
            progress = data.get('progress') or {}
            self.progress[player] = progress if isinstance(progress,dict) else {}
            self.garages[player] = (time.time(), tanks, data.get('restricted',False))

        def receive(response, web=False):
            if not self.active() or not self.view or self.loading.get(pid) is not token:
                return
            try:
                if not web and response.responseCode in (404,405):
                    self.web = True
                    fallback()
                    return
                if response.responseCode != 200 or len(response.body)>4194304:
                    raise ValueError('response')
                data = json.loads(response.body)
                if web:
                    import hashlib
                    ids = {hashlib.sha256(str(p)).hexdigest()[:16]:p for p in self.room.names}
                    for player in data['players']:
                        if player.get('id') in ids:
                            store(ids[player['id']],player)
                elif data:
                    store(pid,data)
                if pid not in self.garages:
                    self.errors[pid] = u'Ангар не передан'
            except Exception:
                self.errors[pid] = u'Ошибка загрузки · откройте повторно'
            self.loading.pop(pid,None)
            self.last = None
            self.refresh(self.expanded == pid)

        try:
            if self.web:
                fallback()
            else:
                headers = [('Authorization','Bearer '+str(mod._config['key'])),('Content-Type','application/json')]
                BigWorld.fetchURL(str(mod._base+'/v1/vehicles'), receive, headers, 4.0, 'POST',
                                  json.dumps(dict(room=self.key,player=pid)))
        except Exception:
            self.loading.pop(pid,None)
            self.errors[pid] = u'Список техники недоступен'

    def action(self, action, key):
        if action != 'click':
            return
        if key == 'back':
            self.detail = self.detail_card = self.detail_model = None
        elif key.startswith('v:'):
            if not any(row['key']==key for row in self.rows):
                return
            _,pid,code = key.split(':')
            self.detail = int(code)
            self.detail_card = None
            self.detail_model = next(t for t in self.garages[pid][1] if t['cd']==self.detail)
            self.room.lookup_card(pid,self.detail)
        elif key == 'tasks' and self.expanded in self.progress:
            self.detail = 'tasks'
        elif key.startswith('pick:'):
            _,field,option = key.split(':')
            if field=='level' and int(option) in self.levels:
                self.level = int(option)
            elif field=='type' and 0<=int(option)<=len(TYPES):
                self.kind = int(option)
            elif field=='ready' and option in OPTIONS:
                self.status = option
            else:
                return
        elif key.startswith('p:') and key[2:] in self.room.names:
            self.detail = None
            pid = key[2:]
            self.expanded = None if pid==self.expanded else pid
            if self.expanded:
                self.fetch(pid)
        elif key == 'reset':
            if self.expanded and not (self.level or self.kind or self.status):
                self.expanded = None
            self.level = self.kind = 0
            self.status = ''
            self.offset = 0
        elif key in ('prev','next','up','down'):
            self.offset += dict(prev=-PAGE,next=PAGE,up=-3,down=3)[key]
        else:
            return
        self.last = None
        self.refresh(key.startswith(('p:','pick:')))

    def choices(self):
        m = self.mod
        def options(field, values, active):
            return [dict(key='pick:%s:%s'%(field,k),text=text,selected=k==active) for k,text in values]
        return dict(level=options('level',[(i,m.LEVELS[i] or u'Все уровни') for i in self.levels],self.level),
                    type=options('type',[(0,u'Все классы')]+[(i+1,m.CLASSES[t]) for i,(t,_) in enumerate(TYPES)],self.kind),
                    ready=options('ready',[(k,STATES.get(k,u'Все машины')) for k in OPTIONS],self.status))

    def details(self):
        m,room,pid = self.mod,self.room,self.expanded
        if self.detail=='tasks':
            if self.last:
                return self.last
            event = self.progress[pid]
            score = event['score']
            lines = [m.font(event.get('title',''),m.BRIGHT,17)]
            if score.get('locked'):
                lines.append(m.font(u'Задачи пока закрыты',m.WAITING))
            for task in score.get('tasks',[]):
                status = u'Выполнено' if task.get('done') else u'В процессе'
                if task.get('goal'):
                    status = u'%s / %s'%(task.get('value'),task['goal'])
                if task.get('repeat'):
                    status += u'  ·  Повторяемая'
                lines.extend([m.font(task.get('label',''),m.BRIGHT),m.font(status,m.READY if task.get('done') else m.ACCENT),u''])
            return u'\n'.join(lines)
        cd = self.detail
        model = self.detail_model
        if not model:
            return m.font(u'Машина недоступна',RED)
        now = time.time()
        at,card = room.snapshots.get((pid,cd),(0,None))
        if now-at>=25:
            card = None
        live_at,live = room.cards.get(pid,(0,{}))
        if live.get('cd')==cd and now-live_at<25 and m.usable_card(live):
            card = live
        if self.last and self.detail_card and (not card or card==self.detail_card):
            return self.last
        self.detail_card = card
        loading = now-room.lookups.get(pid,(0,0))[1]<2.2
        message = u'Загрузка…' if loading else u'Комплектация не передана'
        status = model.get('state','unknown')
        header = m.font(STATES.get(status,u'Нет данных'),m.READY if status=='ready' else RED)
        if card and card.get('snapshot'):
            header += u'   '+m.font(u'Снимок ангара',m.MUTED,13)
        if not card:
            return header+u'\n'+m.font(model['name'],m.BRIGHT,19)+u'\n'+m.font(message,m.MUTED if loading else RED)
        return header+u'\n'+m.quick_text(card,dict(model,vehicle=model['name']))

    def refresh(self, anchor=False):
        if not self.view or not self.active():
            return
        try:
            self.render(anchor)
        except Exception:
            traceback.print_exc()
            self.close()

    def render(self, anchor):
        room, m = self.room, self.mod
        players = room.names
        if self.expanded not in players:
            self.expanded = self.detail = None
        if self.detail:
            text = self.details()
            if self.last!=text:
                self.last = text
                self.view.flashObject.as_setPanel(dict(title=u'CTM  ·  '+players[self.expanded][0],
                    info=u'Прокрутка колёсиком',detail=text,labels=[u'']*4+[u'‹',u'›'],rows=[]))
            return
        roles = room.roles
        selected = {pid:room.state(pid)[1:3] for pid in players}
        state = (players,roles,selected,room.rules)
        if self.last == state:
            return
        self.last = state
        order = sorted(players,key=lambda pid:(roles.get(pid,{}).get('group')=='reserve',
                        not roles.get(pid,{}).get('commander'),players[pid][0].lower()))
        entries = []
        allowed = (room.rules or {}).get('levels') or []
        self.levels = [0]+[l for l in reversed(range(1,len(m.LEVELS))) if not allowed or l in allowed]
        if self.level not in self.levels:
            self.level = 0
        reserve = False
        info = u'Нажмите на игрока для просмотра техники'
        for pid in order:
            role = roles.get(pid,{})
            if not reserve and role.get('group')=='reserve':
                reserve = True
                entries.append(('',u'РЕЗЕРВ'))
            entries.append(('p:'+pid,pid))
            if pid!=self.expanded:
                continue
            if anchor:
                self.offset = len(entries)-1
            if pid in self.loading or pid in self.errors:
                entries.append(('',self.errors.get(pid,u'Загрузка ангара…')))
                continue
            _, tanks, restricted = self.garages.get(pid,(0,[],False))
            if not restricted and allowed:
                tanks = [t for t in tanks if t['level'] in allowed]
            score = self.progress.get(pid,{}).get('score') or {}
            tasks = score.get('tasks') or []
            if tasks:
                entries.append(('tasks',score))
            matches = [t for t in tanks if (not self.level or self.level==t['level'])
                       and (not self.kind or t.get('type')==TYPES[self.kind-1][0])
                       and (not self.status or t.get('state','unknown')==self.status)]
            entries.extend(('v:%s:%d'%(pid,t['cd']),t) for t in matches)
            if not matches:
                entries.append(('',u'Нет подходящих машин'))
            info = u'%s · %d из %d'%(players[pid][0],len(matches),len(tanks))
        self.offset = max(0,min(self.offset,len(entries)-PAGE))
        rows = []
        for key,value in entries[self.offset:self.offset+PAGE]:
            if key.startswith('p:'):
                cd, ready = selected[value]
                badge = m.game_image('icons/platoon/members_window','commander',16,16) if roles.get(value,{}).get('commander') else u''
                name = (u'- ' if value==self.expanded else u'+ ') + players[value][0]
                model = m.visible_members({value:(players[value][0],cd,ready)})
                model = model[0] if model else {}
                icon = m.game_image('shop/vehicles/180x135',model.get('art'),32,23)
                label,color = m.ready_style(ready)
                if ready is False:
                    color = RED
                cells = [badge + m.font(name,m.ACCENT if value==self.expanded else m.BRIGHT,14),
                         icon + u' ' + m.font(model.get('vehicle') or (u'№%s'%cd if cd else u'—'),m.MUTED,13),m.font(label,color,13)]
                bg = 0x4c3824 if value==self.expanded else 0x25231d
            elif key=='tasks':
                tasks = value['tasks']
                done = sum(t.get('done') is True for t in tasks)
                level = value.get('level')
                stage = u'Этап %d/%d'%(level['value'],level['goal']) if level else u''
                label = u'Закрыты' if value.get('locked') else u'%d / %d'%(done,len(tasks))
                cells = [m.font(u'Задачи события',m.ACCENT),m.font(stage,m.MUTED,13),
                         m.font(label,m.READY if done==len(tasks) else m.WAITING,13)]
                bg = 0x332a1d
            elif key:
                t = value
                icon = m.game_image('shop/vehicles/180x135',t.get('art'),32,23)
                level = m.LEVELS[t['level']] + u'  '+ dict(TYPES).get(t.get('type'),u'')
                status = t.get('state')
                cells = [u'     '+icon+u'    '+m.font(level,m.MUTED,13),m.font(t['name'],m.BRIGHT,14),
                         m.font(STATES.get(status,u'—'),m.READY if status=='ready' else RED,12)]
                bg = 0x171816
            else:
                cells = [m.font(value,m.ACCENT if value in (u'РЕЗЕРВ',u'Загрузка ангара…') else RED,13),u'',u'']
                bg = 0x312c22
            rows.append(dict(key=key,cells=cells,color=bg))
        labels = [m.LEVELS[self.level] if self.level else u'Уровень', TYPES[self.kind-1][1] if self.kind else u'Класс',
                  STATES.get(self.status,u'Все машины'),u'Свернуть' if self.expanded and not (self.level or self.kind or self.status) else u'Сброс',u'‹',u'›']
        title = u'CTM  ·  %s     %d / %d готовы'%(MODES[room.kind],sum(x[1] is True for x in selected.values()),len(players))
        if len(entries)>PAGE:
            info = u'%d–%d / %d    '%(self.offset+1,self.offset+len(rows),len(entries))+info
        self.rows = rows
        self.view.flashObject.as_setPanel(dict(title=title,labels=labels,rows=rows,info=info,choices=self.choices(),detail=u''))
