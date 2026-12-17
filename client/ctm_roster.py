# -*- coding: utf-8 -*-
"""Clan directory and non-modal vehicle windows."""
import hashlib
import json
import re
import time

ALIAS = 'ctmRoster'
MODES = dict(train=u'Тренировка', special=u'Спецбой', fort=u'Укреп', comp7=u'Натиск', squad=u'Взвод')
if __name__.startswith('gui.mods.'):
    from gui.mods.ctm_models import FILTERS, nation_key, vehicle_order, VehicleFilters, TYPES, NATIONS
else:
    from ctm_models import FILTERS, nation_key, vehicle_order, VehicleFilters, TYPES, NATIONS

STATES = dict(ready=u'Готов', crew=u'Экипаж', repair=u'Ремонт', busy=u'В бою', locked=u'Недоступен',unknown=u'Нет данных')
RED = '#FF7565'
TASK_ICONS = {u'Чистый опыт': 'experience', u'Уничтожено': 'destroyed', u'Урон':'damage'}
_registered = False
_pending = {}
_serial = 0
_last_position = []


def app():
    from helpers import dependency
    from skeletons.gui.app_loader import IAppLoader
    return dependency.instance(IAppLoader).getApp()


LAUNCHER = 'ctmLauncher'
_launcher = _launcher_callback = None
_launcher_registered = _launcher_pending = False


def show_launcher(callback):
    global _launcher_registered, _launcher_callback, _launcher_pending
    _launcher_callback = callback
    if _launcher or _launcher_pending:
        return
    try:
        from gui.Scaleform.framework.managers.loaders import SFViewLoadParams
        if not _launcher_registered:
            from frameworks.wulf import WindowLayer
            from gui.Scaleform.framework import ViewSettings, ScopeTemplates, g_entitiesFactories
            from gui.Scaleform.framework.entities.View import View

            class Launcher(View):
                def _populate(self):
                    global _launcher, _launcher_pending
                    super(Launcher,self)._populate()
                    _launcher_pending = False
                    if not _launcher_callback or _launcher:
                        self.destroy()
                        return
                    _launcher = self

                def ctmOpen(self):
                    if self is _launcher and _launcher_callback:
                        _launcher_callback()

                def _dispose(self):
                    global _launcher
                    if self is _launcher:
                        _launcher = None
                    super(Launcher,self)._dispose()

            g_entitiesFactories.addSettings(ViewSettings(LAUNCHER,Launcher,'ctmLauncher.swf',
                WindowLayer.OVERLAY,None,ScopeTemplates.DEFAULT_SCOPE,canDrag=False,
                canClose=False,isModal=False,isCentered=False))
            _launcher_registered = True
        _launcher_pending = True
        app().loadView(SFViewLoadParams(LAUNCHER,LAUNCHER))
    except Exception:
        _launcher_pending = False


def hide_launcher():
    global _launcher, _launcher_callback, _launcher_pending
    view = _launcher
    _launcher = _launcher_callback = None
    _launcher_pending = False
    if view:
        try:
            view.destroy()
        except Exception:
            pass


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
            elif self.owner.directory:
                self.owner.room.tick()
            if self.owner:
                self.owner.refresh()

        def ctmAction(self, action, key):
            try:
                if self.owner and self.owner.active():
                    self.owner.action(action, key)
            except Exception:
                pass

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
    global _registered, _launcher_registered
    hide_launcher()
    if _launcher_registered:
        from gui.Scaleform.framework import g_entitiesFactories
        g_entitiesFactories.removeSettings(LAUNCHER)
        _launcher_registered = False
    _pending.clear()
    if _registered:
        from gui.Scaleform.framework import g_entitiesFactories
        g_entitiesFactories.removeSettings(ALIAS)
        _registered = False


class Panel(VehicleFilters):
    def __init__(self, mod, room, parent=None, pid=None, slot=0):
        self.mod, self.room, self.key = mod, room, room.room
        self.view = self.last = self.detail = None
        self.parent, self.expanded, self.slot = parent, pid, slot
        self.public_id = hashlib.sha256(str(pid)).hexdigest()[:16] if parent else None
        self.children = {}
        self.window_name = None
        self.last_click = False
        self.offset = self.level = 0
        self.kinds = set()
        self.nation = ''
        self.revision = None
        self.versions = {}
        self.previews = {}
        self.next_check = self.next_icons = 0
        self.watch = self.icons_request = None
        self.status = ''
        self.progress = {}
        self.garages, self.errors, self.loading = {}, {}, {}
        self.detail_card = None
        self.rows = []
        self.hover = self.timer = self.manager = self.tip = None
        self.drawing = False
        self.filters = {}
        self.single_level = 0
        self.bounds = None
        self.row_offset = 0
        self.directory = parent is None
        self.cache = {} if self.directory else parent.cache
        self.scroll_max = 0
        self.slot_tip = ''
        self.anchor_key = None
        self.collapsed = {'online','offline'}
        self.tasks_for = None

    def active(self):
        return self.room is self.mod._directory and self.mod.allowed()

    def toggle(self):
        global _serial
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

    def open_player(self, pid):
        child = self.children.get(pid)
        if child:
            if child.view:
                from frameworks.wulf import WindowLayer
                app().containerManager.as_bringToFrontS(WindowLayer.WINDOW, child.window_name)
                if pid in child.errors:
                    child.fetch(pid,True)
            return
        occupied = set(p.slot for p in self.children.values())
        slot = next(i for i in range(1, len(occupied)+2) if i not in occupied)
        child = self.children[pid] = Panel(self.mod, self.room, self, pid, slot)
        for row in self.rows:
            if row['key']=='p:'+pid:
                break
            child.row_offset += row['height']+1
        child.toggle()
        self.last = None

    def close(self):
        view = self.view
        self.detach()
        if view:
            try:
                view.destroy()
            except Exception:
                pass

    def detach(self):
        _pending.pop(self.window_name, None)
        for child in list(self.children.values()):
            child.close()
        if self.parent and self.parent.children.get(self.expanded) is self:
            del self.parent.children[self.expanded]
            self.parent.last = None
        if self.parent and self.expanded in self.garages and self.revision:
            if len(self.cache)>=8:
                del self.cache[min(self.cache,key=lambda k:self.cache[k][0])]
            self.cache[self.expanded] = (time.time(),self.revision,self.garages[self.expanded],self.previews)
            self.previews = {}
        if self.directory:
            self.cache.clear()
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

        if self.directory and self.room is self.mod._directory:
            self.room.panel = None
            self.room.close()

    def poll(self):
        # Called from the existing room heartbeat. No background timers per player.
        if not self.view or not self.active():
            return
        now = time.time()
        for child in list(self.children.values()):
            if child.hover and child.timer is None:
                child.show_tip()
            if child.detail and not child.detail_card:
                self.room.lookup_card(child.expanded,child.detail)
                child.refresh()
        if self.children and now>=self.next_icons and self.icons_request is None:
            self.fetch_icons()
        if now<self.next_check or self.watch is not None:
            return
        self.next_check = now + 60
        import BigWorld
        visible = {r['key'][2:] for r in self.rows if r['key'].startswith('p:')}
        members = ((visible & self.room.published) | set(self.children)) & set(self.room.names)
        if not members:
            return
        people = sorted(members, key=lambda pid:pid not in self.children)[:64]
        known = {pid:self.versions.get(pid,'') for pid in people}
        for pid in list(self.progress):
            if pid not in self.room.names:
                self.progress.pop(pid,None)
        token = self.watch = object()
        def receive(response):
            if self.watch is not token:
                return
            self.watch = None
            if not self.view or not self.active():
                return
            if response.responseCode!=200 or len(response.body)>1048576:
                self.next_check=time.time()+6
                return
            try:
                changes = json.loads(response.body)
                for pid, update in changes.iteritems():
                    if pid not in known or pid not in self.room.names:
                        continue
                    self.versions[pid] = update['version']
                    self.progress[pid] = update.get('progress') or {}
                    self.last = None
                    if pid in self.cache and self.cache[pid][1]!=update['revision']:
                        del self.cache[pid]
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
                pass
        headers = [('Authorization','Bearer '+str(self.mod._config['key'])),('Content-Type','application/json')]
        try:
            BigWorld.fetchURL(str(self.mod._base+'/v1/roster'),receive,headers,4.0,'POST',
                              json.dumps(dict(room=self.key,players=known)))
        except Exception:
            self.watch = None
            self.next_check=time.time()+6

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
            self.next_icons = float("inf")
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
                found = {(item['id'],int(item['cd'])):item for item in json.loads(response.body)}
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
        if pid in self.loading:
            return
        cached = self.cache.pop(pid,None)
        if cached and not force and time.time()-cached[0]<60:
            _,self.revision,self.garages[pid],self.previews = cached
            self.parent.next_check = 0
            self.last = None
            self.refresh()
            return
        if not force and pid in self.garages:
            return
        token = self.loading[pid] = object()
        self.errors.pop(pid,None)

        def store(player, data):
            tanks = data.get('tanks', [])
            if not isinstance(tanks, list) or len(tanks)>2000:
                return
            tanks = [t for t in tanks if isinstance(t,dict) and isinstance(t.get('cd'),(int,long))
                     and isinstance(t.get('level'),(int,long)) and 0<t['level']<len(mod.LEVELS)]
            for tank in tanks:
                tank['nation'] = nation_key(tank)
            tanks.sort(key=vehicle_order)
            progress = data.get('progress') or {}
            self.progress[player] = progress if isinstance(progress,dict) else {}
            if self.parent and player==pid:
                self.parent.progress[pid] = self.progress[pid]
                self.parent.last = None
                self.revision = data.get('revision')
                self.previews = {int(k):v for k,v in (data.get('previews') or {}).iteritems() if k.isdigit() and isinstance(v,dict)}
                if force:
                    self.detail_card = None
                    for k in list(self.room.snapshots):
                        if k[0]==pid:
                            self.room.snapshots.pop(k,None)
                    if self.detail:
                        self.room.lookup_card(pid,self.detail)
            self.garages[player] = (time.time(), tanks, bool(data.get('restricted')))

        def receive(response):
            if not self.active() or not self.view or self.loading.get(pid) is not token:
                return
            try:
                if response.responseCode != 200 or len(response.body)>4194304:
                    raise ValueError('response')
                data = json.loads(response.body)
                if data:
                    store(pid,data)
                else:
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
            headers = [('Authorization','Bearer '+str(mod._config['key'])),('Content-Type','application/json')]
            levels = (self.room.roles.get(pid,{}).get('rules') or {}).get('levels',[])
            BigWorld.fetchURL(str(mod._base+'/v1/vehicles'), receive, headers, 4.0, 'POST',
                              json.dumps(dict(room=self.key,player=pid,levels=levels)))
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
        self.slot_tip = ''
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
            if self.slot_tip:
                self.drawing = True
                if self.tip != self.slot_tip:
                    self.manager = app().getToolTipMgr()
                    self.manager.onCreateComplexTooltip(m.complex_text(tuple(m.clean(part) for part in self.slot_tip)),'INFO')
                    self.tip = self.slot_tip
                return
            if self.tip is None or not self.card(cd):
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
            if m._active:
                m._active.hover = None
            if self.manager:
                m.redraw(self.manager,text,'INFO')
            else:
                self.manager = app().getToolTipMgr()
                self.manager.onCreateComplexTooltip(text,'INFO')
            self.tip = token
        except Exception:
            self.hide()
        finally:
            self.drawing = False

    def action(self, action, key):
        global _last_position
        if action=='scroll':
            if key.isdigit():
                if self.hover:
                    self.hide()
                self.offset = min(self.scroll_max,int(key))
                self.anchor_key = None
                self.last = None
                self.refresh()
            return
        if action=='place':
            coords = key.split(',')
            if len(coords) in (3,4) and all(c.lstrip('-').isdigit() for c in coords):
                self.bounds = map(int,coords)
                if self.directory:
                    _last_position = self.bounds[:2]
            return
        if action=='leave':
            if self.hover==key:
                self.hide()
            return
        if action=='enter':
            import BigWorld
            self.hide()
            key,_,index = key.partition('|')
            if index.isdigit():
                row = next((r for r in self.rows if r['key']==key),{})
                self.slot_tip = (row.get('tips') or {}).get(index,'')
            if key.startswith(('v:','kit:')) and any(r['key']==key for r in self.rows):
                self.hover = key
                self.timer = BigWorld.callback(.18,self.show_tip)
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
        elif key.startswith('set:') and self.directory:
            self.collapsed.symmetric_difference_update([key[4:]])
        elif key.startswith('tasks:') and not self.parent and key[6:] in self.room.names:
            self.tasks_for = None if self.tasks_for==key[6:] else key[6:]
            self.last_click = bool(self.tasks_for)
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
        elif key in ('up','down'):
            self.offset += -3 if key=='up' else 3
            self.anchor_key = None
        else:
            return
        self.last = None
        if key.startswith('pick:') or key=='reset':
            self.offset = 0
            self.anchor_key = None
            self.detail = self.detail_card = None
        self.refresh()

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
        if not tasks:
            label = u'Нет данных' if not score else u'Нет задач'
            if score.get('locked'):
                date = re.match(ur'(\d\d\.\d\d)', event.get('dates') or '')
                label = u'Старт '+date.group(1) if date else u'До старта'
            return [m.font(label,m.MUTED,12)],[216],[]
        cells,widths,bars = [],[],[]
        for task in tasks[:3 if len(tasks)>4 else 4]:
            pct,image = self.task_indicator(task)
            icon = image or m.font((task.get('label') or u'?')[:2],m.MUTED,11)
            n,goal = task.get('value'),task.get('goal')
            text = u'%d/%d'%(n,goal) if n is not None and goal else u'✓' if pct==100 else u'—'
            if len(text)>9:
                text = u'%d%%'%pct
            cells.extend([icon,m.font(text,m.READY if pct==100 else m.WAITING if pct>0 else m.MUTED,11 if len(text)<8 else 10)])
            widths.extend([18,36])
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

    def slot_icon(self, items, index, directive=False):
        m = self.mod
        if items is None:
            return u''
        item = items[index] if index < len(items) else None
        if not item:
            return m.font(u'—','#8C8C7E',13)
        code = item.get('icon')
        image = m.directive_image(code,20) if directive else m.game_image('icons/artefact',code,20,20)
        return image or m.font((item.get('name') or u'—')[:2],m.MUTED,11)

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
                if key=='optDevices':
                    variant = item.get('variant')
                    cells.append(m.tile(variant,17,20) if variant in m.VARIANTS else u'')
                    widths.extend([38,21] if cells[-1] else [59,0])
                else:
                    widths.append(42)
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
            self.close()

    def directory_entries(self, order):
        room = self.room
        groups,labels = {}, {'online':u'В сети','offline':u'Не в сети'}
        for pid in order:
            name,_,online = room.names[pid]
            team = room.roles.get(pid,{}).get('team')
            if team:
                key = '%s:%s'%team
                labels[key] = u'%s №%s'%(MODES[team[0]],team[1])
            else:
                key = 'online' if online else 'offline'
            groups.setdefault(key,[]).append(pid)
        result = []
        def group_order(key):
            kind,_,number = key.partition(':')
            active = self.mod._active
            if active and active.room and kind==active.kind and number==str(active.room['id']):
                return -1,u'',0
            priority = {'fort':0,'special':1,'online':3,'offline':4}.get(kind,2)
            return priority,MODES.get(kind,u''),int(number or 0)
        for key in sorted(groups,key=group_order):
            members = groups[key]
            if key in ('online','offline'):
                members.sort(key=lambda pid:pid not in room.published)
            expanded = key not in self.collapsed
            reserve = sum(room.roles.get(pid,{}).get('group')=='reserve' for pid in members)
            count = u'%d + %d резерв'%(len(members)-reserve,reserve) if reserve else unicode(len(members))
            result.append(('set:'+key,u'%s  (%s)'%(labels[key],count)))
            if expanded:
                result.extend(('p:'+pid,pid) for pid in members)
        if not result:
            message = u'Список загружается…' if room.clan else u'Нет клана'
            result.append(('',message))
        return result

    def render(self):
        room, m = self.room, self.mod
        players = room.names
        if self.parent and self.expanded not in players:
            self.close()
            return
        roles = room.roles
        if self.parent:
            players = {self.expanded: players[self.expanded]}
            roles = {self.expanded:roles.get(self.expanded,{})}
        self.detail_card = self.card(self.detail) if self.detail else None
        preview = self.detail_card or (self.message(self.detail) if self.detail else None)
        state = (players,roles,preview)
        if self.last == state:
            return
        self.last = state
        def member_order(pid):
            role = roles.get(pid,{})
            slot = role.get('slot')
            return (role.get('group')=='reserve', slot if isinstance(slot,(int,long)) else 64,
                    not role.get('commander'), players[pid][0].lower())
        order = sorted(players,key=member_order)
        entries = []
        kit = None
        matches = []
        show_level = show_kind = True
        role = roles.get(self.expanded,{})
        rules = role.get('rules') or {}
        allowed = rules.get('levels') or []
        count = u''
        if self.directory:
            entries = self.directory_entries(order)
        for pid in (() if self.directory else order):
            if (pid in self.loading and pid not in self.garages) or pid in self.errors:
                entries.append(('',self.errors.get(pid,u'Загрузка ангара…')))
                continue
            _, tanks, restricted = self.garages.get(pid,(0,[],False))
            levels = allowed
            permitted = set(rules.get('slot') or ())
            blocked = set(rules.get('blocked') or ())
            tanks = [t for t in tanks if (not levels or t['level'] in levels)
                     and (not permitted or t['cd'] in permitted) and t['cd'] not in blocked]
            matches = self.filtered(tanks)
            if self.detail and not any(t["cd"]==self.detail for t in matches):
                self.detail = self.detail_card = None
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
        capacity = 20 if self.directory else 15
        if self.tasks_for:
            token = 'p:'+self.tasks_for
            for index,(key,_) in enumerate(entries):
                if key==token:
                    detail = self.event_rows(self.progress.get(self.tasks_for,{}))
                    entries[index+1:index+1] = detail
                    if self.last_click and self.offset<=index:
                        self.offset = max(self.offset,index+min(capacity-1,len(detail))-capacity+1)
                    break
        if self.anchor_key and self.offset and not self.last_click:
            self.offset = next((i for i,(k,_) in enumerate(entries) if k==self.anchor_key),self.offset)
        # Reserve the filter strip and bottom inset.
        budget = 432-38-6 if self.parent else capacity*21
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
        page = entries[self.offset:end]
        self.scroll_max = last
        self.anchor_key = page[0][0] if page and self.offset else None
        rows = []
        for key,value in page:
            bars = []
            left = -1
            tips = {}
            marked = chosen = False
            meter = -1
            signal = 0
            if key.startswith('set:'):
                left = 1
                cells,widths = [u'',m.font(value,'#8C8C7E',14)],[20,388]
            elif key.startswith('p:'):
                ready = players[value][2]
                signal = 1
                marked = value in self.children
                event = self.progress.get(value,{})
                level = (event.get('score') or {}).get('level')
                meter = min(100,100*level['value']//level['goal']) if level and level.get('goal') else -1
                totals = u'%d/%d'%(level['value'],level['goal']) if meter>=0 else u'—'
                tasks,spans,bars = self.roster_progress(event)
                waiting = m.game_image('icons/library','clock',12,12) if roles.get(value,{}).get('group')=='reserve' else u''
                status = 'offline' if not ready else 'busy' if value in room.busy else 'online'
                color = '#87B580' if value in room.signals else m.BRIGHT
                left = 1
                cells = [m.game_image('icons/library/userStatus/small',status,24,24),
                         m.font(players[value][0],color,14),waiting]
                widths = [22,134,18]
                spans = [{18:20,36:52}.get(w,w*4//3) for w in spans]
                if not event.get('score'):
                    tasks = [u'']
                    totals = u''
                widths += spans+[54]
                cells += tasks+[m.font(totals,m.READY if meter>=100 else m.ACCENT if meter>=0 else m.MUTED,12) if totals else u'']
            elif key.startswith('kit:'):
                if isinstance(value,dict):
                    cells,widths = self.summary(value)
                    for key_group,start,step,label in (('optDevices',0,2,u'Оборудование'),('consumables',6,1,u'Снаряжение')):
                        for j,item in enumerate(((value.get('setup') or {}).get(key_group) or [])[:3]):
                            if item and item.get('name'):
                                for col in range(step):
                                    tips[str(start+j*step+col)] = [label,item['name']]
                else:
                    cells,widths = [value],[408]
            elif key in ('tasks','progress'):
                key = ''
                cells,widths,bars = value
            elif key:
                t = value
                status = t.get('state','unknown')
                opened = t['cd']==self.detail
                ready = status=='ready'
                lamp = 'online' if ready else 'offline' if status=='unknown' else 'busy'
                marked = opened
                chosen = role.get('cd')==t['cd'] and bool(role.get('team'))
                cells = [m.game_image('icons/library/userStatus/small',lamp,24,24),
                         m.game_image('shop/vehicles/180x135',t.get('art'),32,21)]
                widths = [21,40]
                if show_level:
                    cells.append(m.font(m.LEVELS[t['level']],'#8C8C7E',13))
                    widths.append(23)
                if show_kind:
                    kind = t.get('type')
                    cells.append(m.game_image('icons/filters/tanks',kind,22,14) if kind in dict(TYPES) else u'')
                    widths.append(26)
                left = len(cells)
                status_width = 0 if ready else 61
                name_width = 408-sum(widths)-3*36-25-status_width
                color = '#E9E2BF' if opened else '#87B580' if ready else '#A19F91'
                cells.append(m.font(t['name'],color,14))
                widths.append(name_width)
                preview = self.previews.get(t['cd']) or {}
                live = (self.detail_card.get('setup') or {}) if opened and self.detail_card else {}
                gear = live.get('optDevices',preview.get('optDevices'))
                boosters = live.get('battleBoosters',preview.get('battleBoosters'))
                for i in range(3):
                    item = (gear[i] or {}) if gear and i<len(gear) else {}
                    if item.get('name'):
                        tips[str(len(cells))] = tips[str(len(cells)+1)] = [u'Оборудование',item['name']]
                    cells.append(self.slot_icon(gear,i))
                    variant = item.get('variant')
                    cells.append(m.tile(variant,15,18) if variant in m.VARIANTS else u'')
                    widths.extend([20,16] if cells[-1] else [36,0])
                if boosters and boosters[0].get('name'):
                    tips[str(len(cells))] = [u'Инструкция',boosters[0]['name']]
                cells.append(self.slot_icon(boosters,0,True))
                widths.append(25)
                if not ready:
                    cells.append(m.font(STATES.get(status,u'—'),'#E67E66',12))
                    widths.append(status_width)
            else:
                cells = [m.font(value,m.MUTED if value.startswith(u'Событие') else m.ACCENT if value in (u'РЕЗЕРВ',u'Загрузка ангара…') else RED,13)]
                widths = [408]
            if self.directory and not key.startswith('p:'):
                if len(widths)==6:
                    widths[2] += 54
                    widths[5] += 54
                else:
                    widths[-1] += 108
            rows.append(dict(key=key,tips=tips,chosen=chosen,cells=cells,widths=widths,bars=bars,opened=key.startswith("set:") and key[4:] not in self.collapsed,left=left,marked=marked,meter=meter,signal=signal,height=38 if key.startswith('kit:') else 24 if key.startswith('v:') else 20))
        if self.parent:
            if self.parent.next_icons == float("inf"):
                self.parent.next_icons = 0
            title = u'Техника  ·  '+players[self.expanded][0]+count
            tier = self.single_level or self.level
            if len(allowed)==1:
                tier = allowed[0]
            level_label = m.LEVELS[tier] if 0<tier<len(m.LEVELS) else u'Ур.'
            labels = [level_label,u'',FILTERS[self.status],u'Сброс']
        else:
            title = u'Игроки' + (u'  ·  '+room.clan if room.clan else u'')
            labels = []
        if self.hover and not any(r['key']==self.hover for r in rows):
            self.hide()
        if self.directory:
            old = {r['key'] for r in self.rows}
            if any(r['key'].startswith('p:') and r['key'] not in old for r in rows):
                self.next_check = min(self.next_check,time.time()+0.4)
        for i,row in enumerate(rows):
            row['dirty'] = i>=len(self.rows) or any(row[k]!=self.rows[i].get(k) for k in row)
        self.rows = rows
        occupied = [p.bounds for p in self.parent.children.values() if p.bounds] if self.parent and self.bounds is None else []
        self.view.flashObject.as_setPanel(dict(title=title,directory=self.directory,paired=bool(self.parent or self.children),slot=self.slot,labels=labels,rows=rows,
            anchor=(self.parent.bounds or []) if self.parent else [],rowOffset=self.row_offset,
            position=_last_position if self.directory else [],offset=self.offset,limit=last,choices=self.filters,occupied=occupied,
            reset=bool(self.level or self.kinds or self.nation or self.status)))
