# -*- coding: utf-8 -*-
"""Lazy, non-modal lobby window. Only one room owns the view at a time."""
import hashlib
import json
import re
import time
import traceback

ALIAS = 'ctmRoster'
MODES = dict(train=u'Тренировка', special=u'Спецбой', fort=u'Укреп', comp7=u'Натиск', squad=u'Взвод')
TYPES = [('heavyTank', u'ТТ'), ('mediumTank', u'СТ'), ('lightTank', u'ЛТ'), ('AT-SPG', u'ПТ'), ('SPG', u'САУ')]
NATIONS = {
    'A': ('usa',u'США'), 'R': ('ussr',u'СССР'), 'G': ('germany',u'Германия'),
    'GB': ('uk',u'Великобритания'), 'F': ('france',u'Франция'), 'Ch': ('china',u'Китай'),
    'J': ('japan',u'Япония'), 'S': ('sweden',u'Швеция'), 'Cz': ('czech',u'Чехословакия'),
    'It': ('italy',u'Италия'), 'Pl': ('poland',u'Польша'), 'Un': ('intunion',u'Международный союз'),
    'other': ('all',u'Прочие'), '': ('all',u'Все нации')
}


def nation_key(tank):
    prefix = re.match(r'^([A-Za-z]+)(?=\d)', tank.get('art') or '')
    return prefix.group(1) if prefix and prefix.group(1) in NATIONS else 'other'


STATES = dict(ready=u'Готов', crew=u'Экипаж', repair=u'Ремонт', busy=u'В бою', locked=u'Недоступен',unknown=u'Нет данных')
RED = '#FF7565'
FILTERS = {'':u'Все', 'ready':u'Готовы', 'issues':u'Проблемы'}
TASK_ICONS = {u'Чистый опыт': 'experience', u'Уничтожено': 'destroyed', u'Урон':'damage'}
PAGE = 15
_registered = False
_pending = {}
_serial = 0


def vehicle_order(tank):
    # Sort once, before pagination. Asynchronous icon batches never reorder rows.
    filled = tank.get('filled')
    if not isinstance(filled,(int,long)) or not 0<=filled<=6:
        filled = -1
    return (tank.get('state')!='ready', -filled, -tank['level'],
            (tank.get('name') or u'').lower(), tank['cd'])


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
                parent = self.owner.parent
                self.owner.detach()
                self.owner = None
                if parent:
                    parent.refresh()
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
        self.public_id = hashlib.sha256(str(pid)).hexdigest()[:16] if parent else None
        self.children = {}
        self.window_name = None
        self.touched = False
        self.last_click = False
        self.offset = self.level = 0
        self.kinds = set()
        self.nation = ''
        self.previous = 0
        self.page_size = PAGE
        self.revision = None
        self.versions = {}
        self.previews = {}
        self.next_check = self.next_icons = 0
        self.watch = self.icons_request = None
        self.legacy = False
        self.status = ''
        self.progress = {}
        self.garages, self.errors, self.loading = {}, {}, {}
        self.detail_card = None
        self.rows = []
        self.hover = self.timer = self.manager = self.tip = None
        self.drawing = False
        self.group = 0
        self.filters = {}
        self.single_level = 0
        self.bounds = None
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
        child.toggle()
        self.last = None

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
        self.versions.clear()
        self.previews.clear()
        self.watch = self.icons_request = None
        self.next_check = self.next_icons = 0
        self.bounds = None
        self.view = self.last = None
        self.loading.clear()
        self.garages.clear()
        self.errors.clear()
        self.offset = 0

    def poll(self):
        # Called from the existing room heartbeat. No background timers per player.
        if not self.view or not self.active():
            return
        now = time.time()
        if self.children and now>=self.next_icons and self.icons_request is None:
            self.fetch_icons()
        if now<self.next_check or self.watch is not None:
            return
        self.next_check = now + (90 if self.legacy else 25)
        if self.legacy:
            for pid, child in self.children.items():
                if child.view:
                    child.fetch(pid)
            return
        import BigWorld
        people = sorted(self.room.names, key=lambda pid:pid not in self.children)[:64]
        if not people:
            return
        known = {pid:self.versions.get(pid,'') for pid in people}
        self.versions = known.copy()
        for pid in list(self.progress):
            if pid not in known:
                self.progress.pop(pid,None)
        token = self.watch = object()
        def receive(response):
            if self.watch is not token:
                return
            self.watch = None
            if not self.view or not self.active():
                return
            if response.responseCode in (404,405):
                self.legacy = True
                return
            if response.responseCode!=200 or len(response.body)>1048576:
                return
            try:
                changes = json.loads(response.body)
                for pid, update in changes.iteritems():
                    if pid not in known or pid not in self.room.names:
                        continue
                    self.versions[pid] = update['version']
                    self.progress[pid] = update.get('progress') or {}
                    self.last = None
                    child = self.children.get(pid)
                    if child and child.view:
                        child.progress[pid] = self.progress[pid]
                        child.last = None
                        if child.revision!=update['revision']:
                            if pid in child.loading:
                                self.versions.pop(pid,None)
                            else:
                                child.fetch(pid, True)
                if changes:
                    self.refresh()
            except Exception:
                traceback.print_exc()
        headers = [('Authorization','Bearer '+str(self.mod._config['key'])),('Content-Type','application/json')]
        try:
            BigWorld.fetchURL(str(self.mod._base+'/v1/roster'),receive,headers,4.0,'POST',
                              json.dumps(dict(room=self.key,players=known)))
        except Exception:
            self.watch = None

    def fetch_icons(self):
        import BigWorld
        wanted = {}
        for pid, child in self.children.iteritems():
            if not child.view:
                continue
            public = child.public_id
            for row in child.rows:
                if row['key'].startswith('v:'):
                    cd = int(row['key'].rsplit(':',1)[1])
                    if cd not in child.previews:
                        wanted[(public,cd)] = (child,child.revision)
                if len(wanted)>=48:
                    break
            if len(wanted)>=48:
                break
        if not wanted:
            return
        token = self.icons_request = object()
        def receive(response):
            if self.icons_request is not token:
                return
            self.icons_request = None
            if not self.view or not self.active():
                return
            try:
                if response.responseCode!=200 or len(response.body)>524288:
                    self.next_icons = time.time()+15
                    return
                found = {(item['id'],int(item['cd'])):item.get('optDevices') for item in json.loads(response.body)}
                for key,(child,revision) in wanted.iteritems():
                    if child.view and child.revision==revision and child.active():
                        child.previews[key[1]] = found.get(key)
                        child.last = None
                self.refresh()
            except Exception:
                self.next_icons = time.time()+15
        try:
            items = ','.join('%s:%d'%key for key in wanted)
            BigWorld.fetchURL(str(self.mod._base+'/api/loadouts?items='+items),receive,[],4.0,'GET')
        except Exception:
            self.next_icons = time.time()+15
            self.icons_request = None

    def fetch(self, pid, force=False):
        import BigWorld
        mod = self.mod
        if pid in self.loading or not force and time.time()-self.garages.get(pid,(0,))[0] < 30:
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
            # The last accepted local export also works with servers predating filled.
            upload = getattr(mod,'_last_upload',None)
            local = upload[2] if upload and str(upload[0])==player else {}
            for tank in tanks:
                tank['nation'] = nation_key(tank)
                if local:
                    setup = local.get(tank['cd'],{}).get('details',{}).get('loadout',{})
                    groups = [setup.get(k) for k in ('optDevices','consumables')]
                    if all(isinstance(items,list) for items in groups):
                        tank['filled'] = sum(min(3,len(items)) for items in groups)
            tanks.sort(key=vehicle_order)
            progress = data.get('progress') or {}
            self.progress[player] = progress if isinstance(progress,dict) else {}
            if self.parent and player==pid:
                self.parent.progress[pid] = self.progress[pid]
                self.parent.last = None
                self.revision = data.get('revision')
                self.previews.clear()
                if force:
                    self.detail_card = None
                    for k in list(self.room.snapshots):
                        if k[0]==pid:
                            self.room.snapshots.pop(k,None)
                    if self.detail:
                        self.room.lookup_card(pid,self.detail)
            self.garages[player] = (time.time(), tanks, bool(data.get('restricted')))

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
                if not web and not data:
                    self.garages.pop(pid,None)
                    self.revision = ''
                    self.previews.clear()
                if pid not in self.garages:
                    self.errors[pid] = u'Ангар не передан'
            except Exception:
                if pid not in self.garages:
                    self.errors[pid] = u'Ошибка загрузки · откройте повторно'
                if self.parent:
                    self.parent.versions.pop(pid,None)
            self.loading.pop(pid,None)
            self.last = None
            (self.parent or self).refresh()

        try:
            if self.web:
                fallback()
            else:
                headers = [('Authorization','Bearer '+str(mod._config['key'])),('Content-Type','application/json')]
                BigWorld.fetchURL(str(mod._base+'/v1/vehicles'), receive, headers, 4.0, 'POST',
                                  json.dumps(dict(room=self.key,player=pid)))
        except Exception:
            self.loading.pop(pid,None)
            if self.parent:
                self.parent.versions.pop(pid,None)
            if pid not in self.garages:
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
        if action=='place':
            coords = key.split(',')
            if len(coords)==3 and all(c.lstrip('-').isdigit() for c in coords):
                self.bounds = map(int,coords)
            return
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
        if key.startswith(('v:','kit:')):
            if not any(row['key']==key for row in self.rows):
                return
            _,pid,code = key.split(':')
            self.detail = None if self.detail==int(code) else int(code)
            self.detail_card = None
            self.last_click = bool(self.detail)
            if self.detail:
                self.room.lookup_card(pid,self.detail)
        elif key.startswith('group:') and not self.parent:
            self.group = int(key[6:])
            self.offset = 0
        elif key.startswith('pick:') and self.parent:
            _,field,option = key.split(':')
            if not any(o['key']==key and o.get('available',True) for o in self.filters.get(field,())):
                return
            if field=='level':
                self.level = int(option)
            elif field=='type':
                self.kinds.symmetric_difference_update([int(option)])
            elif field=='nation':
                self.nation = option
            elif field=='ready':
                self.status = option
        elif key.startswith('p:') and not self.parent and key[2:] in self.room.names:
            self.open_player(key[2:])
        elif key == 'reset' and self.parent:
            self.level = 0
            self.kinds.clear()
            self.nation = ''
            self.status = ''
            self.offset = 0
        elif key in ('prev','next','up','down'):
            self.offset += dict(prev=self.previous-self.offset,next=self.page_size,up=-3,down=3)[key]
        else:
            return
        self.last = None
        if key.startswith('pick:') or key=='reset':
            self.offset = 0
            self.detail = self.detail_card = None
        self.refresh()

    def filtered(self, tanks):
        from collections import Counter
        m = self.mod
        def option(field, key, label, n, selected):
            return dict(key='pick:%s:%s'%(field,key),text=u'%s · %d'%(label,n),selected=selected)
        levels = Counter(t['level'] for t in tanks)
        self.single_level = next(iter(levels)) if len(levels)==1 else 0
        if levels and self.level not in levels:
            self.level = 0
        self.filters['level'] = [option('level',0,u'Все',len(tanks),not self.level)]+[
            option('level',i,m.LEVELS[i],levels[i],self.level==i) for i in sorted(levels,reverse=True)]
        if self.level:
            tanks = [t for t in tanks if t['level']==self.level]
        classes = Counter(t.get('type') for t in tanks)
        if classes:
            self.kinds.intersection_update(i for i,(name,_) in enumerate(TYPES) if classes[name])
        self.filters['type'] = [
            dict(key='pick:type:%d'%i,icon=m.game_image('icons/filters/tanks',name,27,17),
                 available=bool(classes[name]),selected=i in self.kinds)
            for i,(name,_) in enumerate(TYPES)]
        if self.kinds:
            names = set(TYPES[i][0] for i in self.kinds)
            tanks = [t for t in tanks if t.get('type') in names]
        nations = Counter(t.get('nation','other') for t in tanks)
        if nations and self.nation not in nations:
            self.nation = ''
        menu = []
        for key in ['']+sorted(nations,key=lambda k:NATIONS[k][1]):
            flag,label = NATIONS[key]
            item = option('nation',key,label,nations[key] if key else len(tanks),key==self.nation)
            item['icon'] = m.game_image('icons/filters/nations',flag,26,16)
            menu.append(item)
        self.filters['nation'] = menu
        if self.nation:
            tanks = [t for t in tanks if t.get('nation','other')==self.nation]
        ready = sum(t.get('state')=='ready' for t in tanks)
        self.filters['ready'] = [option('ready',key,FILTERS[key],n,self.status==key)
            for key,n in (('',len(tanks)),('ready',ready),('issues',len(tanks)-ready))]
        if self.status:
            tanks = [t for t in tanks if (t.get('state')=='ready')==(self.status=='ready')]
        return tanks

    def task_indicator(self, task):
        n,goal = task.get('value'),task.get('goal')
        pct = 100 if task.get('done') else max(0,min(100,100*n//goal)) if n is not None and goal else -1
        label = task.get('label','')
        image = self.mod.game_image('icons/awards','victory',14,14) if label==u'Победы' else self.mod.game_image(
            'icons/achievements/summary/kpi/small',TASK_ICONS.get(label),14,14)
        return pct,image

    def roster_progress(self, event):
        # Four 54px task cells between the name and the rewards column.
        m = self.mod
        score = event.get('score') or {}
        tasks = score.get('tasks') or []
        if not tasks or score.get('locked'):
            label = u'Нет данных' if not score else u'Нет задач'
            if score.get('locked'):
                date = re.match(ur'(\d\d\.\d\d)', event.get('dates') or '')
                label = u'Старт '+date.group(1) if date else u'До старта'
            return [m.font(label,m.MUTED,12)],[216],[]
        cells,widths,bars = [],[],[]
        for task in tasks[:3 if len(tasks)>4 else 4]:
            pct,image = self.task_indicator(task)
            icon = image or m.font((task.get('label') or u'?')[:2],m.MUTED,11)
            text = u'%d%%'%pct if pct>=0 else u'—'
            cells.extend([icon,m.font(text,m.READY if pct==100 else m.WAITING if pct>0 else m.MUTED,11)])
            widths.extend([19,35])
            bars.append(pct)
        if len(tasks)>4:
            cells.append(m.font(u'+%d'%(len(tasks)-3),m.MUTED,12))
            widths.append(54)
        elif len(tasks)<4:
            cells.append(u'')
            widths.append(54*(4-len(tasks)))
        return cells,widths,bars

    def event_rows(self, event):
        m = self.mod
        score = event.get('score') or {}
        if not score:
            return [('',u'Событие · нет отчёта')]
        header = u'Задачи'
        if score.get('locked'):
            date = re.match(ur'(\d\d\.\d\d)', event.get('dates') or '')
            header = u'Старт '+date.group(1) if date else u'До старта'
        level = score.get('level')
        rewards = u'%d/%d'%(level['value'],level['goal']) if level else u'—'
        coupons = score.get('coupons')
        cells = [m.font(header,m.ACCENT,13),m.game_image('icons/library/outline','reward',16,16),
                 m.font(u'Награды '+rewards,m.BRIGHT,13),m.game_image('shop/rewards/48x48','frontline_coupon',16,16),
                 m.font(u'Купоны '+(unicode(coupons) if coupons is not None else u'—'),m.WAITING,13)]
        rows = [('tasks',(cells,[140,22,112,22,112],[]))]
        tasks = score.get('tasks') or []
        for i in range(0,len(tasks),2):
            cells,widths,bars = [],[],[]
            for task in tasks[i:i+2]:
                n,goal = task.get('value'),task.get('goal')
                pct,image = self.task_indicator(task)
                label = task.get('label','')
                if label==u'Чистый опыт':
                    label = u'Опыт'
                if len(label)>11:
                    label = label[:10]+u'…'
                counter = u'%d / %d'%(n,goal) if n is not None and goal else u'—'
                if pct==100:
                    counter = u'✓ '+(counter if goal and n is not None else u'Готово')
                cells.extend([image,m.font(label,m.BRIGHT,12),m.font(counter,m.READY if pct==100 else m.WAITING if pct>0 else m.MUTED,12)])
                widths.extend([22,86,96] if i+1<len(tasks) else [22,182,204])
                bars.append(pct)
            rows.append(('progress',(cells,widths,bars)))
        return rows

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
        fixed = []
        matches = []
        show_level = show_kind = True
        allowed = (room.rules or {}).get('levels') or []
        reserve = False
        info = count = u''
        groups = {pid:3 if roles.get(pid,{}).get('group')=='reserve' else 1 if selected[pid][1] is True else 2 for pid in players}
        if self.group and self.group not in groups.values():
            self.group = self.offset = 0
        for pid in order:
            if not self.parent:
                if self.group and groups[pid]!=self.group:
                    continue
                if not self.group and not reserve and groups[pid]==3:
                    reserve = True
                    entries.append(('',u'РЕЗЕРВ'))
                entries.append(('p:'+pid,pid))
                continue
            if (pid in self.loading and pid not in self.garages) or pid in self.errors:
                entries.append(('',self.errors.get(pid,u'Загрузка ангара…')))
                continue
            _, tanks, restricted = self.garages.get(pid,(0,[],False))
            # The server filters by the inspected player's own slot. Local bans
            # belong only to the current account, never another participant.
            rules = (room.rules or {}) if pid == room.player else {}
            # A server-side restriction may only describe a slot. The
            # division still applies to every participant, even on first sync.
            levels = allowed if room.kind=='fort' or pid==room.player or not restricted else []
            permitted = set(rules.get('slot') or ())
            blocked = set(rules.get('blocked') or ())
            tanks = [t for t in tanks if (not levels or t['level'] in levels)
                     and (not permitted or t['cd'] in permitted) and t['cd'] not in blocked]
            event = self.event_rows(self.progress.get(pid,{}))
            fixed = event if len(event)<=8 else event[:1]
            entries.extend(event[len(fixed):])
            matches = self.filtered(tanks)
            show_level = len(set(t['level'] for t in matches))>1
            show_kind = len(set(t.get('type') for t in matches))>1
            for t in matches:
                entries.append(('v:%s:%d'%(pid,t['cd']),t))
                if self.detail==t['cd']:
                    kit = len(entries)
                    entries.append(('kit:%s:%d'%(pid,self.detail),preview))
            if not matches:
                entries.append(('',u'Нет подходящих машин'))
            count = u'  ·  %d/%d'%(len(matches),len(tanks))
        # Reserve space for the task summary. The page range counts only
        # vehicles or players, never the expanded kit or the reserve divider.
        budget = 315-21*len(fixed)
        def fit(start, step):
            remaining = budget
            cursor = start
            while 0 <= cursor < len(entries):
                size = 39 if cursor==kit else 25 if self.parent else 21
                if size>remaining:
                    break
                remaining -= size
                cursor += step
            return cursor
        last = fit(len(entries)-1,-1)+1
        if kit is not None and self.last_click:
            self.offset = max(self.offset,fit(kit,-1)+1)
        self.last_click = False
        self.offset = max(0,min(self.offset,last))
        if self.offset==kit:
            self.offset -= 1
        end = fit(self.offset,1)
        if kit is not None and end==kit:
            end -= 1
        self.page_size = end-self.offset
        self.previous = fit(self.offset-1,-1)+1
        page = entries[self.offset:end]
        rows = []
        for key,value in fixed+page:
            bars = []
            left = -1
            empty = []
            marked = False
            meter = -1
            ready_dot = False
            signal = 0
            if key.startswith('p:'):
                ready = selected[value][1]
                signal = 0x65d9a5 if ready is True else 0xff7565 if ready is False else 0x959da9
                badge = m.game_image('icons/platoon/members_window','commander',14,14) if roles.get(value,{}).get('commander') else u''
                marked = value in self.children
                event = self.progress.get(value,{})
                level = (event.get('score') or {}).get('level')
                meter = min(100,100*level['value']//level['goal']) if level and level.get('goal') else -1
                totals = u'%d/%d'%(level['value'],level['goal']) if meter>=0 else u'—'
                tasks,spans,bars = self.roster_progress(event)
                left = 2
                widths = [19,10,109]+spans+[54]
                cells = [badge,u'',m.font(players[value][0],m.ACCENT if marked else m.BRIGHT,13)]+tasks+[
                    m.font(totals,m.READY if meter>=100 else m.ACCENT if meter>=0 else m.MUTED,12)]
                bg = 0x4c3824 if value in self.children else 0x25231d
            elif key.startswith('kit:'):
                if isinstance(value,dict):
                    cells,widths = self.summary(value)
                    setup = value.get('setup') or {}
                    for group,x,step in (('optDevices',2,59),('consumables',181,42)):
                        if isinstance(setup.get(group),list):
                            empty.extend(x+i*step for i in range(len(setup[group]),3))
                else:
                    cells,widths = [value],[408]
                bg = 0x332a1d
            elif key in ('tasks','progress'):
                key = ''
                cells,widths,bars = value
                bg = 0x212324 if bars else 0x392e20
            elif key:
                t = value
                status = t.get('state','unknown')
                opened = t['cd']==self.detail
                ready_dot = status=='ready'
                cells = [m.game_image('shop/vehicles/180x135',t.get('art'),32,21)]
                widths = [44]
                if show_level:
                    cells.append(m.font(m.LEVELS[t['level']],m.MUTED,12))
                    widths.append(29)
                if show_kind:
                    cells.append(m.font(dict(TYPES).get(t.get('type'),u''),m.MUTED,12))
                    widths.append(31)
                left = len(cells)
                name_width = 408-sum(widths)-3*39-74
                cells.append(m.font(t['name'],m.ACCENT if opened else m.BRIGHT,13))
                widths.append(name_width)
                gear = self.previews.get(t['cd'])
                if opened and self.detail_card:
                    gear = (self.detail_card.get('setup') or {}).get('optDevices',gear)
                for i in range(3):
                    item = (gear[i] or {}) if gear and i<len(gear) else {}
                    if gear is not None and i>=len(gear):
                        empty.append(sum(widths)+2)
                    cells.append(m.game_image('icons/artefact',item.get('icon'),20,20) or m.font(item.get('name','')[:2],m.MUTED,11))
                    variant = item.get('variant')
                    cells.append(m.tile(variant,15,18) if variant in m.VARIANTS else u'')
                    widths.extend([22,17])
                cells.append(u'' if ready_dot else m.font(STATES.get(status,u'—'),RED,11))
                widths.append(74)
                bg = 0x47351f if opened else 0x171816
            else:
                cells = [m.font(value,m.MUTED if value.startswith(u'Событие') else m.ACCENT if value in (u'РЕЗЕРВ',u'Загрузка ангара…') else RED,13)]
                widths = [408]
                bg = 0x312c22
            rows.append(dict(key=key,cells=cells,widths=widths,color=bg,bars=bars,left=left,empty=empty,marked=marked,meter=meter,signal=signal,readyDot=ready_dot,height=38 if key.startswith('kit:') else 24 if key.startswith('v:') else 20))
        if self.parent:
            title = players[self.expanded][0]+count
            tier = self.single_level or self.level
            if len(allowed)==1 and (room.kind=='fort' or self.expanded==room.player):
                tier = allowed[0]
            level_label = m.LEVELS[tier] if 0<tier<len(m.LEVELS) else u'Уровень'
            labels = [level_label,u'',FILTERS[self.status],u'Сброс']
        else:
            ready = groups.values().count(1)
            title = u'CTM  ·  %s  ·  %d/%d готовы'%(MODES[room.kind],ready,ready+groups.values().count(2))
            labels = [u'%s  %d'%(name,len(players) if not i else groups.values().count(i))
                      for i,name in enumerate((u'Все',u'Готовы',u'Не готовы',u'Резерв'))]
        labels.extend([u'‹',u'›'])
        if self.offset or end<len(entries):
            prefix = 'v:' if self.parent else 'p:'
            total = len(matches) if self.parent else sum(k.startswith(prefix) for k,_ in entries)
            visible = sum(k.startswith(prefix) for k,_ in page)
            before = sum(k.startswith(prefix) for k,_ in entries[:self.offset])
            info = u'%d–%d / %d'%(before+1,before+visible,total) if visible else u'Задачи события'
        if self.hover and not any(r['key']==self.hover for r in rows):
            self.hide()
        self.rows = rows
        occupied = []
        if self.parent and self.bounds is None:
            occupied = [p.bounds for p in [self.parent]+self.parent.children.values() if p.bounds]
        self.view.flashObject.as_setPanel(dict(title=title,slot=self.slot,labels=labels,rows=rows,
            info=info,choices=self.filters,group=self.group,occupied=occupied,
            enabled=[True]+[i in groups.values() for i in (1,2,3)],
            reset=bool(self.level or self.kinds or self.nation or self.status)))
