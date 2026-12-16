# -*- coding: utf-8 -*-
"""Lazy, non-modal lobby window. Only one room owns the view at a time."""
import json
import re
import time
import traceback

ALIAS = 'ctmRoster'
MODES = dict(train=u'Тренировка', special=u'Спецбой', fort=u'Укреп', comp7=u'Натиск', squad=u'Взвод')
TYPES = [('heavyTank', u'ТТ'), ('mediumTank', u'СТ'), ('lightTank', u'ЛТ'), ('AT-SPG', u'ПТ'), ('SPG', u'САУ')]
STATES = dict(ready=u'Готов', crew=u'Экипаж', repair=u'Ремонт', busy=u'В бою', locked=u'Недоступен',unknown=u'Нет данных')
RED = '#FF7565'
OPTIONS = ('', 'ready', 'crew', 'repair', 'busy', 'locked', 'unknown')
PAGE = 15
_registered = False
_pending = {}
_serial = 0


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
            super(RosterWindow, self)._populate()
            self.owner = _pending.pop(self.getUniqueName(), None)
            if not self.owner or not self.owner.active() or (self.owner.parent and self.owner.expanded not in self.owner.room.names):
                if self.owner:
                    self.owner.detach()
                self.destroy()
                return
            self.owner.view = self
            if self.owner.parent:
                self.owner.fetch(self.owner.expanded)
            self.owner.refresh()
            if self.owner and self.owner.view is self:
                print '[Clan Tanks Manager] Scaleform roster opened', self.owner.room.kind, 'rows', len(self.owner.rows)

        def ctmAction(self, action, key):
            try:
                if self.owner and self.owner.active():
                    self.owner.action(action, key)
            except Exception:
                traceback.print_exc()

        def onWindowClose(self):
            self.destroy()

        def _dispose(self):
            if self.owner and self.owner.view is self:
                self.owner.detach()
                self.owner = None
            super(RosterWindow, self)._dispose()

    settings = ViewSettings(ALIAS, RosterWindow, 'ctmRoster.swf', WindowLayer.WINDOW,
                            None, ScopeTemplates.DEFAULT_SCOPE, canDrag=True, canClose=True,
                            isModal=False, isCentered=False)
    g_entitiesFactories.addSettings(settings)
    _registered = True


def unregister():
    global _registered
    _pending.clear()
    if _registered:
        from gui.Scaleform.framework import g_entitiesFactories
        g_entitiesFactories.removeSettings(ALIAS)
        _registered = False


class Panel(object):
    def __init__(self, mod, room, parent=None, pid=None, slot=0):
        self.mod, self.room, self.key = mod, room, room.room
        self.view = self.last = self.detail = None
        self.parent, self.expanded, self.slot = parent, pid, slot
        self.children = {}
        self.window_name = None
        self.touched = False
        self.last_click = False
        self.offset = self.level = self.kind = 0
        self.status = ''
        self.progress = {}
        self.garages, self.errors, self.loading = {}, {}, {}
        self.detail_card = None
        self.rows = []
        self.hover = self.timer = self.manager = self.tip = None
        self.drawing = False
        self.levels = [0]
        self.web = False

    def active(self):
        return self.room is self.mod._active and self.key == self.room.room and self.mod.allowed()

    def toggle(self):
        global _serial
        self.touched = True
        if self.view or self.window_name in _pending:
            self.close()
            return
        if not self.active():
            return
        try:
            from gui.Scaleform.framework.managers.loaders import SFViewLoadParams
            register()
            _serial += 1
            self.window_name = '%s_%d' % (ALIAS, _serial)
            _pending[self.window_name] = self
            app().loadView(SFViewLoadParams(ALIAS, self.window_name))
        except Exception:
            self.detach()
            traceback.print_exc()

    def open_player(self, pid):
        child = self.children.get(pid)
        if child:
            if child.view:
                from frameworks.wulf import WindowLayer
                app().containerManager.as_bringToFrontS(WindowLayer.WINDOW, child.window_name)
                child.fetch(pid)
            return
        occupied = set(p.slot for p in self.children.values())
        slot = next(i for i in range(1, len(occupied)+2) if i not in occupied)
        child = self.children[pid] = Panel(self.mod, self.room, self, pid, slot)
        child.level, child.kind, child.status = self.level, self.kind, self.status
        child.toggle()

    def close(self):
        view = self.view
        self.detach()
        if view:
            try:
                view.destroy()
            except Exception:
                traceback.print_exc()

    def detach(self):
        _pending.pop(self.window_name, None)
        for child in list(self.children.values()):
            child.close()
        if self.parent and self.parent.children.get(self.expanded) is self:
            del self.parent.children[self.expanded]
            self.parent.last = None
        self.hide()
        self.detail = None
        self.detail_card = None
        self.progress.clear()
        self.view = self.last = None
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
            self.refresh()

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

    def hide(self):
        import BigWorld
        if self.timer is not None:
            BigWorld.cancelCallback(self.timer)
        manager = self.manager
        self.manager = self.tip = self.timer = self.hover = None
        if manager:
            try:
                manager.hide()
            except Exception:
                pass

    def card(self, cd):
        room,pid = self.room,self.expanded
        now = time.time()
        at,live = room.cards.get(pid,(0,{}))
        if now-at<25 and live.get('cd')==cd and self.mod.usable_card(live):
            return live
        at,snapshot = room.snapshots.get((pid,cd),(0,None))
        if now-at<25 and snapshot:
            return snapshot
        if self.detail==cd:
            return self.detail_card

    def message(self, cd):
        code,start = self.room.lookups.get(self.expanded,(0,0))
        if code==cd and time.time()-start<2.2:
            return self.mod.font(u'Загрузка…',self.mod.MUTED)
        return self.mod.font(u'Комплектация не передана',RED)

    def show_tip(self):
        self.timer = None
        if not self.hover or not self.view or not self.active():
            return
        try:
            m,pid = self.mod,self.expanded
            cd = int(self.hover.split(':')[2])
            if self.tip is None:
                self.room.lookup_card(pid,cd)
            card = self.card(cd)
            token = card or self.message(cd)
            if token==self.tip:
                return
            model = next(t for t in self.garages[pid][1] if t['cd']==cd)
            title = m.font(self.room.names[pid][0],m.BRIGHT,18)
            if card and card.get('snapshot'):
                title += u'   '+m.font(u'Снимок ангара',m.MUTED,12)
            body = m.quick_text(card,dict(model,vehicle=model['name'])) if card else token
            text = m.complex_text((title,body))
            self.drawing = True
            self.room.hover = None
            if self.manager:
                m.redraw(self.manager,text,'INFO')
            else:
                self.manager = app().getToolTipMgr()
                self.manager.onCreateComplexTooltip(text,'INFO')
            self.tip = token
        except Exception:
            self.hide()
            traceback.print_exc()
        finally:
            self.drawing = False

    def action(self, action, key):
        if action=='leave':
            if self.hover==key:
                self.hide()
            return
        if action=='enter':
            import BigWorld
            self.hide()
            if key.startswith(('v:','kit:')) and any(r['key']==key for r in self.rows):
                self.hover = key
                self.timer = BigWorld.callback(.38,self.show_tip)
            return
        if action != 'click':
            return
        self.hide()
        if key.startswith(('p:','pick:')) or key in ('reset','back','tasks'):
            self.detail = self.detail_card = None
        if key == 'back':
            pass
        elif key.startswith(('v:','kit:')):
            if not any(row['key']==key for row in self.rows):
                return
            _,pid,code = key.split(':')
            self.detail = None if self.detail==int(code) else int(code)
            self.detail_card = None
            self.last_click = bool(self.detail)
            if self.detail:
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
        elif key.startswith('p:') and not self.parent and key[2:] in self.room.names:
            self.open_player(key[2:])
        elif key == 'reset':
            if self.children and not (self.level or self.kind or self.status):
                for child in list(self.children.values()):
                    child.close()
            self.level = self.kind = 0
            self.status = ''
            self.offset = 0
        elif key in ('prev','next','up','down'):
            self.offset += dict(prev=1-PAGE,next=len(self.rows),up=-3,down=3)[key]
        else:
            return
        self.last = None
        if key.startswith('pick:') or key=='reset':
            self.offset = 0
            for child in self.children.values():
                child.level, child.kind, child.status = self.level, self.kind, self.status
                child.offset = 0
                child.last = child.detail = child.detail_card = None
        self.refresh()

    def choices(self):
        m = self.mod
        def options(field, values, active):
            return [dict(key='pick:%s:%s'%(field,k),text=text,selected=k==active) for k,text in values]
        return dict(level=options('level',[(i,m.LEVELS[i] or u'Все уровни') for i in self.levels],self.level),
                    type=options('type',[(0,u'Все классы')]+[(i+1,m.CLASSES[t]) for i,(t,_) in enumerate(TYPES)],self.kind),
                    ready=options('ready',[(k,STATES.get(k,u'Все машины')) for k in OPTIONS],self.status))

    def task_details(self):
        m,pid = self.mod,self.expanded
        if self.last:
            return self.last
        event = self.progress[pid]
        score = event['score']
        lines = [m.font(event.get('title',''),m.BRIGHT,17)]
        if score.get('level'):
            lines.append(m.font(u"Награды %d/%d"%(score['level']['value'],score['level']['goal']),m.ACCENT))
        if score.get('coupons') is not None:
            lines.append(m.font(u"Купоны %d" % score['coupons'], m.ACCENT))
        if score.get('locked'):
            lines.append(m.font(u'Задачи пока закрыты',m.WAITING))
        for task in score.get('tasks',[]):
            status = u'Выполнено' if task.get('done') else u'В процессе'
            if task.get('goal') and task.get('value') is not None:
                status = u'%s / %s'%(task.get('value'),task['goal'])
            elif not task.get('done'):
                status = u'—'
            if task.get('repeat'):
                status += u'  ·  Повторяемая'
            lines.extend([m.font(task.get('label',''),m.BRIGHT),m.font(status,m.READY if task.get('done') else m.ACCENT),u''])
        return u'\n'.join(lines)
    def summary(self, card):
        m = self.mod
        setup = card.get('setup') or {}
        crew = re.search(ur'^Экипаж (\d+)/(\d+)',card.get('body',''),re.M)
        if not setup and not crew:
            return [m.font(u'Нет данных о комплектации',m.MUTED,13)],[408]
        cells,widths = [],[]
        for key in ('optDevices','consumables'):
            items = setup.get(key) or []
            for i in range(3):
                item = items[i] if i<len(items) else {}
                icon = m.game_image('icons/artefact',item.get('icon'),32,32)
                cells.append(icon or m.font(item.get('name',u'—')[:3],m.MUTED,11))
                widths.append(38 if key=='optDevices' else 42)
                if key=='optDevices':
                    variant = item.get('variant')
                    cells.append(m.tile(variant,17,20) if variant in m.VARIANTS else u'')
                    widths.append(21)
        label = u'%s/%s'%crew.groups() if crew else u'—'
        cells.append(m.font(u'Экипаж '+label,RED if crew and crew.group(1)!=crew.group(2) else m.BRIGHT,15))
        widths.append(105)
        return cells,widths

    def refresh(self):
        if not self.view or not self.active():
            return
        try:
            for pid, child in list(self.children.items()):
                if pid not in self.room.names:
                    child.close()
                else:
                    child.refresh()
            self.render()
            if self.hover and self.timer is None:
                self.show_tip()
        except Exception:
            traceback.print_exc()
            self.close()

    def render(self):
        room, m = self.room, self.mod
        players = room.names
        if self.parent and self.expanded not in players:
            self.close()
            return
        if self.detail=='tasks':
            text = self.task_details()
            if self.last!=text:
                self.last = text
                self.view.flashObject.as_setPanel(dict(title=u'CTM  ·  '+players[self.expanded][0],
                    info=u'Прокрутка колёсиком',detail=text,labels=[u'']*4+[u'‹',u'›'],rows=[]))
            return
        roles = room.roles
        if self.parent:
            players = {self.expanded: players[self.expanded]}
        selected = {pid:room.state(pid)[1:3] for pid in players}
        self.detail_card = self.card(self.detail) if self.detail else None
        preview = self.detail_card or (self.message(self.detail) if self.detail else None)
        state = (players,roles,selected,room.rules,preview)
        if self.last == state:
            return
        self.last = state
        order = sorted(players,key=lambda pid:(roles.get(pid,{}).get('group')=='reserve',
                        not roles.get(pid,{}).get('commander'),players[pid][0].lower()))
        entries = []
        kit = None
        allowed = (room.rules or {}).get('levels') or []
        self.levels = [0]+[l for l in reversed(range(1,len(m.LEVELS))) if not allowed or l in allowed]
        if self.level not in self.levels:
            self.level = 0
        reserve = False
        info = u'Нажмите на игрока для просмотра техники'
        for pid in order:
            role = roles.get(pid,{})
            if not self.parent:
                if not reserve and role.get('group')=='reserve':
                    reserve = True
                    entries.append(('',u'РЕЗЕРВ'))
                entries.append(('p:'+pid,pid))
                continue
            if pid in self.loading or pid in self.errors:
                entries.append(('',self.errors.get(pid,u'Загрузка ангара…')))
                continue
            _, tanks, restricted = self.garages.get(pid,(0,[],False))
            if not restricted and allowed:
                tanks = [t for t in tanks if t['level'] in allowed]
            score = self.progress.get(pid,{}).get('score') or {}
            entries.append(('tasks',score) if score else ('',u'Событие · нет отчёта'))
            tasks = score.get('tasks') or []
            for index in range(0,len(tasks),2):
                entries.append(('progress',tasks[index:index+2]))
            matches = [t for t in tanks if (not self.level or self.level==t['level'])
                       and (not self.kind or t.get('type')==TYPES[self.kind-1][0])
                       and (not self.status or t.get('state','unknown')==self.status)]
            for t in matches:
                entries.append(('v:%s:%d'%(pid,t['cd']),t))
                if self.detail==t['cd']:
                    kit = len(entries)
                    entries.append(('kit:%s:%d'%(pid,self.detail),preview))
                    if self.last_click:
                        self.offset = max(self.offset,len(entries)+1-PAGE)
            if not matches:
                entries.append(('',u'Нет подходящих машин'))
            info = u'%s · %d из %d'%(players[pid][0],len(matches),len(tanks))
        self.last_click = False
        # A kit uses two slots. Keep its vehicle visible when scrolling to it.
        last = len(entries)-PAGE
        if kit is not None and kit > last:
            last += 1
        self.offset = max(0,min(self.offset,last))
        if kit is not None and self.offset == kit:
            self.offset -= 1
        capacity = PAGE - int(kit is not None and self.offset <= kit < self.offset+PAGE)
        rows = []
        for key,value in entries[self.offset:self.offset+capacity]:
            bars = []
            if key.startswith('p:'):
                cd, ready = selected[value]
                badge = m.game_image('icons/platoon/members_window','commander',14,14) if roles.get(value,{}).get('commander') else u''
                name = (u'- ' if value in self.children else u'+ ') + players[value][0]
                model = m.visible_members({value:(players[value][0],cd,ready)})
                model = model[0] if model else {}
                icon = m.game_image('shop/vehicles/180x135',model.get('art'),23,17)
                label,color = m.ready_style(ready)
                if ready is False:
                    color = RED
                widths = [22,139,34,121,92]
                cells = [badge,m.font(name,m.ACCENT if value in self.children else m.BRIGHT,13),
                         icon,m.font(model.get('vehicle') or (u'№%s'%cd if cd else u'—'),m.MUTED,13),m.font(label,color,13)]
                bg = 0x4c3824 if value in self.children else 0x25231d
            elif key.startswith('kit:'):
                if isinstance(value,dict):
                    cells,widths = self.summary(value)
                else:
                    cells,widths = [value],[408]
                bg = 0x332a1d
            elif key=='tasks':
                widths = [144,134,130]
                level = value.get('level')
                stage = u'Награды %d/%d'%(level['value'],level['goal']) if level else u''
                coupons = u'Купоны %d'%value['coupons'] if value.get('coupons') is not None else u''
                cells = [m.font(u'Задачи · закрыты' if value.get('locked') else u'Задачи события',m.ACCENT,13),
                         m.font(stage,m.BRIGHT,13),m.font(coupons,m.WAITING,13)]
                bg = 0x392e20
            elif key=='progress':
                key = 'tasks'
                widths = [96,108]*len(value) if len(value)==2 else [204,204]
                cells = []
                for task in value:
                    n, goal = task.get('value'), task.get('goal')
                    pct = 100 if task.get('done') else min(100,100*n//goal) if n is not None and goal else -1
                    counter = u'%d / %d'%(n,goal) if n is not None and goal else u'Выполнено' if pct==100 else u'—'
                    label = task.get('label','')
                    if len(label)>13:
                        label = label[:12]+u'…'
                    color = m.READY if pct==100 else m.WAITING if pct>0 else m.MUTED
                    cells.extend([m.font(label,m.BRIGHT,12),m.font(counter,color,12)])
                    bars.append(pct)
                bg = 0x212324
            elif key:
                t = value
                icon = m.game_image('shop/vehicles/180x135',t.get('art'),23,17)
                level = m.LEVELS[t['level']]
                kind = dict(TYPES).get(t.get('type'),u'')
                status = t.get('state')
                widths = [56,32,34,194,92]
                opened = t['cd']==self.detail
                cells = [icon,m.font(level,m.MUTED,13),m.font(kind,m.MUTED,13),m.font(t['name'],m.ACCENT if opened else m.BRIGHT,13),
                         m.font(STATES.get(status,u'—'),m.READY if status=='ready' else RED,12)]
                bg = 0x47351f if opened else 0x171816
            else:
                cells = [m.font(value,m.MUTED if value.startswith(u'Событие') else m.ACCENT if value in (u'РЕЗЕРВ',u'Загрузка ангара…') else RED,13)]
                widths = [408]
                bg = 0x312c22
            rows.append(dict(key=key,cells=cells,widths=widths,color=bg,bars=bars,height=38 if key.startswith('kit:') else 20))
        labels = [m.LEVELS[self.level] if self.level else u'Уровень', TYPES[self.kind-1][1] if self.kind else u'Класс',
                  STATES.get(self.status,u'Все машины'),u'Закрыть все' if self.children and not (self.level or self.kind or self.status) else u'Сброс',u'‹',u'›']
        title = u'CTM  ·  %s     %d / %d готовы'%(MODES[room.kind],sum(x[1] is True for x in selected.values()),len(players))
        if self.parent:
            title = u'CTM  ·  '+players[self.expanded][0]
        if len(entries)>capacity:
            info = u'%d–%d / %d    '%(self.offset+1,self.offset+len(rows),len(entries))+info
        if self.hover and not any(r['key']==self.hover for r in rows):
            self.hide()
        self.rows = rows
        self.view.flashObject.as_setPanel(dict(title=title,slot=self.slot,labels=labels,rows=rows,info=info,choices=self.choices(),detail=u''))
