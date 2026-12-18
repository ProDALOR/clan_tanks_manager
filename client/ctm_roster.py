# -*- coding: utf-8 -*-
"""Clan directory and non-modal vehicle windows."""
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
KIT_STRIP = 42
KIT_GROUP_GAP = 10
ROW_WIDTH = 516
TASK_WIDTH = 72
CREW_ROW = 20
RED = '#FF7565'
TASK_ICONS = {'experience':'experience', 'kills':'destroyed', 'damage':'damage'}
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
_launcher_registered = False
_launcher_pending = None


def accepting_keys():
    return _launcher is None or bool(_launcher.flashObject.as_acceptKeys())


_special_listener = None

def special_listener(callback):
    global _special_listener
    if callback == _special_listener:
        return
    if _launcher:
        try:
            _launcher.flashObject.as_specialEnabled(bool(callback))
        except Exception:
            if callback:
                return
    _special_listener = callback


def special_tip(pid, html):
    if _launcher and _special_listener:
        try:
            _launcher.flashObject.as_specialTip(pid, html.encode('utf-8'))
            return True
        except Exception:
            pass
    return False


def expire_launcher(name):
    global _launcher_pending
    if _launcher_pending == name:
        _launcher_pending = None



def show_launcher(callback):
    global _launcher_registered, _launcher_callback, _launcher_pending, _serial
    _launcher_callback = callback
    if _launcher or _launcher_pending:
        return True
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
                    if self.getUniqueName() != _launcher_pending:
                        self.destroy()
                        return
                    _launcher_pending = None
                    if not _launcher_callback or _launcher:
                        self.destroy()
                        return
                    _launcher = self
                    if _special_listener:
                        self.flashObject.as_specialEnabled(True)

                def ctmHover(self, pid):
                    if self is _launcher and _special_listener:
                        try:
                            _special_listener(str(pid))
                        except Exception:
                            pass

                def ctmOpen(self):
                    if self is _launcher and _launcher_callback:
                        _launcher_callback()

                def _dispose(self):
                    global _launcher
                    if self is _launcher:
                        _launcher = None
                    super(Launcher,self)._dispose()

            # A persistent OVERLAY blocks the game notification queue, even when invisible.
            g_entitiesFactories.addSettings(ViewSettings(LAUNCHER,Launcher,'ctmLauncher.swf',
                WindowLayer.SERVICE_LAYOUT,None,ScopeTemplates.DEFAULT_SCOPE,canDrag=False,
                canClose=False,isModal=False,isCentered=False))
            _launcher_registered = True
        import BigWorld
        _serial += 1
        name = _launcher_pending = '%s_%d' % (LAUNCHER,_serial)
        BigWorld.callback(8.0,lambda:expire_launcher(name))
        app().loadView(SFViewLoadParams(LAUNCHER,name))
        return True
    except Exception:
        _launcher_pending = None
        return False


def reload_icons():
    if _launcher:
        try:
            _launcher.flashObject.as_reloadIcon()
        except Exception:
            pass


def hide_launcher():
    special_listener(None)
    global _launcher, _launcher_callback, _launcher_pending
    view = _launcher
    _launcher = _launcher_callback = None
    _launcher_pending = None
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
            self.owner.rows = []
            self.owner.last = None
            self.owner.view = self
            if self.owner.parent:
                self.owner.fetch()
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
                owner,self.owner = self.owner,None
                owner.detach()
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


def load_panel(name, retries=8):
    # Only retain a unique name in scheduled callbacks, never the room or Flash view.
    import BigWorld
    panel = _pending.get(name)
    if panel is None:
        return
    try:
        if panel.active() and retries:
            if panel.mod.lobby_busy():
                BigWorld.callback(0.25,lambda:load_panel(name,retries-1))
            else:
                from gui.Scaleform.framework.managers.loaders import SFViewLoadParams
                BigWorld.callback(8.0,lambda:load_panel(name,0))
                app().loadView(SFViewLoadParams(ALIAS,name))
            return
    except Exception:
        pass
    if _pending.get(name) is panel:
        panel.detach()


class Panel(VehicleFilters):
    def __init__(self, mod, room, parent=None, pid=None):
        self.mod, self.room, self.key = mod, room, room.room
        self.view = self.last = None
        self.details = set()
        self.focus_cd = None
        self.parent, self.expanded = parent, pid
        self.children = {}
        self.window_name = None
        self.last_click = False
        self.offset = self.level = 0
        self.kinds = set()
        self.nation = ''
        self.revision = None
        self.versions = {}
        self.changed_scores = set()
        self.next_check = 0
        self.watch = None
        self.status = ''
        self.progress = {}
        self.sort_column = -1
        self.reverse_sort = False
        self.sort_members = set()
        self.kits = {}
        self.queued = False
        self.expected = None
        self.filter_state = None
        self.tanks = self.error = self.loading = None
        self.rows = []
        self.pointer_inside = False
        self.filters = {}
        self.single_level = 0
        self.bounds = None
        self.row_offset = 0
        self.directory = parent is None
        self.cache = {} if self.directory else parent.cache
        self.scroll_max = 0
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
            register()
            _serial += 1
            self.window_name = '%s_%d' % (ALIAS, _serial)
            _pending[self.window_name] = self
            load_panel(self.window_name)
        except Exception:
            self.detach()

    def open_player(self, pid):
        child = self.children.get(pid)
        if child:
            if child.view and not self.mod.lobby_busy():
                from frameworks.wulf import WindowLayer
                app().containerManager.as_bringToFrontS(WindowLayer.WINDOW, child.window_name)
                if child.error:
                    child.fetch(True)
            return
        child = self.children[pid] = Panel(self.mod, self.room, self, pid)
        child.row_offset = 21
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
        self.view = None
        for child in list(self.children.values()):
            child.close()
        if self.parent and self.parent.children.get(self.expanded) is self:
            del self.parent.children[self.expanded]
            self.parent.last = None
        if self.parent and self.tanks is not None and self.revision and not self.loading:
            if len(self.cache)>=8:
                del self.cache[min(self.cache,key=lambda k:self.cache[k][0])]
            self.cache[self.expanded] = (time.time(),self.revision,self.tanks)
        if self.directory:
            self.cache.clear()
        self.details.clear()
        self.progress.clear()
        self.versions.clear()
        self.changed_scores.clear()
        self.watch = None
        self.next_check = 0
        self.bounds = None
        self.last = None
        self.tanks = self.loading = None
        self.kits.clear()
        self.offset = 0

        if self.parent and self.parent.view and self.parent.active():
            self.parent.render()
        if self.directory and self.room is self.mod._directory:
            self.room.panel = None
            self.room.close()

    def queue_kits(self):
        # Coalesce clicks in all open windows into a single roster request.
        if self.queued:
            return
        import BigWorld
        self.queued = True
        def flush():
            self.queued = False
            self.poll()
        BigWorld.callback(0.08,flush)

    def poll(self):
        if not self.view or not self.active() or self.watch is not None:
            return
        import BigWorld
        now = time.time()
        regular = now >= self.next_check
        kits = {}
        remaining = 16
        for pid,child in self.children.iteritems():
            if child.loading or not child.details or not remaining:
                continue
            for row in child.rows:
                if row['key'].startswith('kit:'):
                    cd = int(row['key'].rsplit(':',1)[1])
                    if child.kits.get(cd,(0,None))[0]<=now:
                        kits.setdefault(pid,[]).append(cd)
                        remaining -= 1
                        if not remaining:
                            break
        if not (regular or self.changed_scores or kits):
            return
        visible = {r['key'][2:] for r in self.rows if r['key'].startswith('p:')}
        visible.update(self.sort_members)
        members = ((visible & self.room.published) | set(self.children)) & set(self.room.names)
        if regular:
            self.next_check = now + 60
        else:
            members &= self.changed_scores | set(kits)
        if not members:
            self.changed_scores.clear()
            return
        people = sorted(members, key=lambda pid:(pid not in kits,pid not in self.changed_scores,pid not in self.children))[:64]
        self.changed_scores = members-set(people)
        known = {pid:self.versions.get(pid,'') for pid in people}
        for pid in set(self.progress)-set(self.room.names):
            self.progress.pop(pid,None)
            self.versions.pop(pid,None)
        payload = dict(room=self.key,players=known)
        if kits:
            payload['kits'] = kits
        requested = {pid:self.children[pid] for pid in kits}
        token = self.watch = object()

        def complete(changes):
            if self.watch is not token:
                return
            self.watch = None
            if not self.view or not self.active():
                return
            if changes is None:
                self.next_check = time.time()+6
                changes = {}
            for pid in known:
                if pid not in self.room.names:
                    continue
                update = changes.get(pid)
                child = self.children.get(pid)
                if update:
                    revision = update['revision']
                    if known[pid]!=update['version']:
                        self.versions[pid] = update['version']
                        self.progress[pid] = update.get('progress') or {}
                        self.last = None
                    if pid in self.cache and self.cache[pid][1]!=revision:
                        del self.cache[pid]
                    if child and child.view:
                        child.expected = revision
                        if child.revision!=revision and not child.loading:
                            child.fetch(True)
                if pid in kits and child is requested[pid] and child.view and not child.loading:
                    cards = update.get('kits') if update else None
                    child.store_kits(kits[pid],cards)
            if changes or kits:
                self.refresh()

        def receive(response):
            try:
                changes = json.loads(response.body) if response.responseCode==200 and len(response.body)<=2097152 else None
            except Exception:
                changes = None
            if not isinstance(changes,dict) or not all(isinstance(v,dict) and 'version' in v and 'revision' in v
                                                       for v in changes.itervalues()):
                changes = None
            complete(changes)
        headers = [('Authorization','Bearer '+str(self.mod._config['key'])),('Content-Type','application/json')]
        try:
            BigWorld.fetchURL(str(self.mod._base+'/v1/roster'),receive,headers,4.0,'POST',json.dumps(payload))
        except Exception:
            complete(None)

    def store_kits(self,codes,cards):
        now = time.time()
        for cd in codes:
            card = cards.get(str(cd)) if isinstance(cards,dict) else None
            if isinstance(cards,dict) and (card is None or (self.mod.valid_card(card) and not self.mod.usable_card(card))):
                entry = (now+60,self.mod.font(u'Комплектация не передана',RED))
            elif self.mod.valid_card(card) and card.get('cd')==cd:
                entry = (now+300,card)
            else:
                old = self.kits.get(cd)
                entry = (now+15,old[1] if old else self.mod.font(u'Ошибка загрузки',RED))
            self.kits[cd] = entry
        if len(self.kits)>32:
            visible = {int(r['key'].rsplit(':',1)[1]) for r in self.rows if r['key'].startswith('kit:')}
            for cd in sorted(set(self.kits)-visible,key=lambda k:self.kits[k][0])[:len(self.kits)-32]:
                del self.kits[cd]

    def fetch(self, force=False):
        import BigWorld
        pid = self.expanded
        if self.loading or (self.tanks is not None and not force):
            return
        cached = self.cache.pop(pid,None)
        if cached and not force and time.time()-cached[0]<60:
            _,self.revision,self.tanks = cached
            self.parent.changed_scores.add(pid)
            self.last = None
            self.refresh()
            return
        token = self.loading = object()
        self.error = None
        expected = self.expected

        def receive(response):
            if not self.view or not self.active() or self.loading is not token:
                return
            self.loading = None
            try:
                if getattr(response,'responseCode',0)!=200 or len(response.body)>4194304:
                    raise ValueError('response')
                data = json.loads(response.body)
                revision = data['revision'] if data else ''
                if self.expected!=expected and revision!=self.expected:
                    # A newer roster arrived while this response was in flight.
                    self.fetch(True)
                    return
                if data and data.get('tanks')!=[]:
                    self.store_tanks(data['tanks'])
                else:
                    self.room.published.discard(pid)
                    self.close()
                    return
                self.revision = revision
            except Exception:
                if self.tanks is None:
                    self.error = u'Ошибка загрузки · откройте повторно'
                self.parent.versions.pop(pid,None)
            self.last = None
            self.refresh()

        headers = [('Authorization','Bearer '+str(self.mod._config['key'])),('Content-Type','application/json')]
        try:
            BigWorld.fetchURL(str(self.mod._base+'/v1/vehicles'), receive, headers, 4.0, 'POST',
                              json.dumps(dict(room=self.key,player=pid)))
        except Exception:
            receive(None)

    def store_tanks(self,tanks):
        if not isinstance(tanks,list) or len(tanks)>2000:
            raise ValueError('tanks')
        tanks = [t for t in tanks if isinstance(t,dict) and isinstance(t.get('cd'),(int,long))
                 and isinstance(t.get('level'),(int,long)) and 0<t['level']<len(self.mod.LEVELS)]
        for tank in tanks:
            tank['nation'] = nation_key(tank)
        tanks.sort(key=vehicle_order)
        if self.kits:
            versions = {t['cd']:t['kit'] for t in tanks}
            for t in self.tanks or ():
                if versions.get(t['cd'])!=t.get('kit'):
                    self.kits.pop(t['cd'],None)
        self.tanks = tanks
        self.filter_state = None

    def action(self, action, key):
        global _last_position
        if action=='scroll':
            if key.isdigit():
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
        if action=='pointer':
            self.pointer_inside = key=='in'
            return
        if action != 'click':
            return
        if key.startswith('tasks:') and not self.progress.get(key[6:],{}).get('score'):
            key = 'p:'+key[6:]
        if self.directory and re.match(r'^sort:[0-5]$',key):
            column = int(key[-1])
            if column != self.sort_column:
                self.sort_column = column
                self.reverse_sort = column!=0
            elif self.reverse_sort == (column!=0):
                self.reverse_sort = not self.reverse_sort
            else:
                self.sort_column = -1
            self.offset = 0
            self.anchor_key = None
        elif key.startswith(('v:','kit:')):
            if not any(row['key']==key for row in self.rows):
                return
            _,pid,code = key.split(':')
            cd = int(code)
            self.details.symmetric_difference_update([cd])
            self.last_click = cd if cd in self.details else False
            self.focus_cd = cd if self.last_click else None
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
            pid = key[2:]
            if pid not in self.room.published and pid not in self.children:
                return
            self.open_player(pid)
        elif key == 'reset' and self.parent:
            self.level = 0
            self.kinds.clear()
            self.nation = ''
            self.status = ''
            self.offset = 0
        elif key in ('up','down'):
            step = 3 if self.directory else 1
            self.offset += -step if key=='up' else step
            self.anchor_key = None
        else:
            return
        self.last = None
        if key.startswith('pick:') or key=='reset':
            self.offset = 0
            self.anchor_key = None
            self.focus_cd = None
        self.refresh()

    def task_indicator(self, task):
        pct = task.get('percent')
        if pct is None:
            pct = -1
        icon = task.get('icon')
        if icon in TASK_ICONS:
            image = self.mod.game_image('icons/achievements/summary/kpi/small',TASK_ICONS[icon],14,14)
        elif icon=='reward':
            image = self.mod.game_image('icons/library/outline','reward',16,16)
        elif icon=='coupon':
            image = self.mod.game_image('shop/rewards/48x48','frontline_coupon',16,16)
        elif icon=='flag':
            image = self.mod.game_image('icons/missions/icons','icon_flag',16,16)
        else:
            image = self.mod.font(u'◆',self.mod.MUTED,11)
        return pct,image

    @staticmethod
    def task_columns(score):
        tasks = [t for t in score.get('metrics',()) if t.get('role') in ('task','repeatable')]
        return tasks

    def sort_headers(self):
        labels = [u'Игрок',u'',u'',u'',u'',u'']
        for pid,event in self.progress.iteritems():
            if pid not in self.room.names:
                continue
            score = event.get('score') or {}
            if any(t.get('role')=='summary' for t in score.get('metrics',())):
                labels[5] = u'Итог'
            tasks = self.task_columns(score)
            for i,task in enumerate(tasks[:3 if len(tasks)>4 else 4],1):
                name = task.get('label') or u'Задача %d'%i
                if labels[i] and labels[i]!=name:
                    name = u'Задача %d'%i
                labels[i] = name
        return labels

    def sort_value(self, pid):
        if self.sort_column==0:
            return self.room.names[pid][0].lower()
        score = self.progress.get(pid,{}).get('score') or {}
        if self.sort_column==5:
            metric = next((t for t in score.get('metrics',()) if t.get('role')=='summary'),None)
        else:
            tasks = self.task_columns(score)
            metric = tasks[self.sort_column-1] if self.sort_column<=(3 if len(tasks)>4 else len(tasks)) else None
        if metric:
            value,goal = metric.get('value'),metric.get('goal')
            return float(value)/goal if goal and value is not None else value if value is not None else metric.get('percent')

    def roster_progress(self, event):
        m = self.mod
        score = event.get('score') or {}
        tasks = self.task_columns(score)
        if not tasks:
            label = u'Нет данных' if not score else u'Нет задач'
            if score.get('locked'):
                date = re.match(ur'(\d\d\.\d\d)', event.get('dates') or '')
                label = u'Старт '+date.group(1) if date else u'До старта'
            return [m.font(label,m.MUTED,12)],[4*TASK_WIDTH],[]
        cells,widths,bars = [],[],[]
        for task in tasks[:3 if len(tasks)>4 else 4]:
            pct,image = self.task_indicator(task)
            icon = image or m.font((task.get('label') or u'?')[:2],m.MUTED,11)
            text = self.metric_text(task,True)
            if len(text)>9 and pct>=0:
                text = u'%d%%'%pct
            cells.extend([icon,m.font(text,m.READY if pct==100 else m.WAITING if pct>0 else m.MUTED,11 if len(text)<8 else 10)])
            widths.extend([20,TASK_WIDTH-20])
            bars.append(pct)
        if len(tasks)>4:
            cells.append(m.font(u'+%d'%(len(tasks)-3),m.MUTED,12))
            widths.append(TASK_WIDTH)
        elif len(tasks)<4:
            cells.append(u'')
            widths.append(TASK_WIDTH*(4-len(tasks)))
        return cells,widths,bars

    @staticmethod
    def metric_text(item,compact=False):
        n,goal = item.get('value'),item.get('goal')
        if n is None:
            return u'Готово' if item.get('done') else u'—'
        return (u'%d/%d' if compact else u'%d / %d')%(n,goal) if goal else unicode(n)

    def event_rows(self, event):
        m = self.mod
        score = event.get('score') or {}
        if not score:
            return [('',u'Событие · нет отчёта')]
        header = u'Задачи'
        if score.get('locked'):
            date = re.match(ur'(\d\d\.\d\d)', event.get('dates') or '')
            header = u'Старт '+date.group(1) if date else u'До старта'
        metrics = score.get('metrics',())
        extra = [t for t in metrics if t.get('role') not in ('task','repeatable')]
        cells,widths = [m.font(header,m.ACCENT,13)],[140]
        for item in extra[:2]:
            cells.extend([self.task_indicator(item)[1],m.font(item['label']+u' '+self.metric_text(item,True),m.BRIGHT,13)])
            widths.extend([22,112])
        widths[0] = ROW_WIDTH-sum(widths[1:])
        rows = [('tasks',(cells,widths,[]))]
        tasks = extra[2:]+[t for t in metrics if t.get('role') in ('task','repeatable')]
        for i in range(0,len(tasks),2):
            cells,widths,bars = [],[],[]
            for task in tasks[i:i+2]:
                pct,image = self.task_indicator(task)
                label = (u'Повт. ' if task.get('role')=='repeatable' else u'')+task.get('label','')
                if len(label)>11:
                    label = label[:10]+u'…'
                counter = self.metric_text(task)
                cells.extend([image,m.font(label,m.MUTED if pct==100 else m.BRIGHT,12),m.font(counter,m.READY if pct==100 else m.WAITING if pct>0 else m.MUTED,12)])
                widths.extend([22,86,ROW_WIDTH//2-108] if i+1<len(tasks) else [22,182,ROW_WIDTH-204])
                bars.append(pct)
            rows.append(('progress',(cells,widths,bars)))
        return rows

    def kit_data(self, card):
        if not isinstance(card,dict):
            return 24,[]
        members = list(self.mod.crew_members(card.get('crew') or []))
        return KIT_STRIP+CREW_ROW*len(members),members

    def summary(self, card, members):
        m = self.mod
        setup = card.get('setup') or {}
        cells, rects, slots, training = [], [], [], []
        def add(text,x,y,w,h):
            cells.append(text)
            rects.append([x,y,w,h])

        for x,w,icon,_,name,badge,amount in m.kit_slots(setup,ROW_WIDTH,KIT_GROUP_GAP,34):
            slots.append([x,w])
            add(icon or m.font(name,m.MUTED,11),x,1,w,24 if amount is not None else 40)
            if amount is not None:
                add(m.stat_value(str(amount)),x,24,w,16)
            if badge:
                add(m.tile(badge,18,18),x+3,0,18,18)

        columns = max([8]+[len(perks) for _,_,perks in members])
        icons = m.perk_icons(19) if any(perks for _,_,perks in members) else {}
        for row,(role,level,perks) in enumerate(members):
            y = KIT_STRIP+row*CREW_ROW
            add(m.game_image('icons/tankmen/roles/30x30',role,17,17),2,y,42,CREW_ROW)
            for i,(name,_) in enumerate(perks):
                x = 46+344*i//columns
                width = 46+344*(i+1)//columns-x
                add(icons.get(name) or m.font(name[:2],m.MUTED,11),x,y,width,CREW_ROW)
            if perks:
                progress = m.training_percent(perks)
                training.append(min(100,int(progress[:-1])))
                add(m.font(progress,m.WAITING if progress!='100%' else '#87B580',12),
                    470,y,44,CREW_ROW)
            else:
                training.append(-1 if level is not None else -2)
                add(m.font(u'—',RED if level is None else m.MUTED,13),46,y,43,CREW_ROW)
        return cells,rects,slots,training

    def refresh(self,reload_icons=False):
        if not self.view or not self.active():
            return
        try:
            for pid, child in list(self.children.items()):
                if pid not in self.room.names:
                    child.close()
                else:
                    child.refresh(reload_icons)
            self.render(reload_icons)
        except Exception:
            self.close()

    def team_summary(self, team):
        data = getattr(self.room,'descriptions',{}).get(team,{})
        level = data.get('level')
        parts = [data.get('title'),data.get('map'),
                 {'attack':u'Атака','defence':u'Оборона'}.get(data.get('side'))]
        if data.get('opponent'):
            parts.append(u'[%s]'%data['opponent'])
        if data.get('startTime'):
            parts.append(time.strftime('%H:%M',time.localtime(data['startTime'])))
        if level and 0<level<len(self.mod.LEVELS):
            parts.append(self.mod.LEVELS[level])
        return u' · '.join(part for part in parts if part)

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
        sorting = set()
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
            if expanded and self.sort_column>=0:
                if self.sort_column:
                    sorting.update(members)
                values = {pid:self.sort_value(pid) for pid in members}
                ranked = [pid for pid in members if values[pid] is not None]
                ranked.sort(key=values.get,reverse=self.reverse_sort)
                members = ranked+[pid for pid in members if values[pid] is None]
                if key not in ('online','offline'):
                    members.sort(key=lambda pid:room.roles.get(pid,{}).get('group')=='reserve')
            reserve = sum(room.roles.get(pid,{}).get('group')=='reserve' for pid in members)
            count = u'%d + %d резерв'%(len(members)-reserve,reserve) if reserve else unicode(len(members))
            result.append(('set:'+key,u'%s  (%s)'%(labels[key],count)))
            if expanded:
                result.extend(('p:'+pid,pid) for pid in members)
        self.changed_scores.update(sorting-self.sort_members)
        self.sort_members = sorting
        if not result:
            message = u'Список загружается…' if room.clan else u'Нет клана'
            result.append(('',message))
        return result

    def player_cells(self,value,players,roles):
        m,room = self.mod,self.room
        ready = players[value][2]
        marked = value in self.children
        event = self.progress.get(value,{})
        summary = next((t for t in (event.get('score') or {}).get('metrics',()) if t.get('role')=='summary'),None)
        meter = summary['percent'] if summary and summary.get('percent') is not None else -1
        totals = self.metric_text(summary,True) if summary else u'—'
        tasks,spans,bars = self.roster_progress(event)
        reserve = roles.get(value,{}).get('group')=='reserve'
        waiting = m.game_image('icons/library','clock',12,12) if reserve else u''
        status = 'offline' if not ready else 'busy' if value in room.busy else 'online'
        color = '#87B580' if value in room.signals else m.BRIGHT
        cells = [m.game_image('icons/library/userStatus/small',status,24,24),
                 m.font(players[value][0],color,14),waiting]
        widths = [22,134,18]
        if not event.get('score'):
            tasks = [u'' if value in room.published or not room.updated else m.font(u'Нет ангара',m.MUTED,11)]
            totals = u''
        widths += spans+[54]
        cells += tasks+[m.font(totals,m.READY if meter>=100 else m.ACCENT if meter>=0 else m.MUTED,12) if totals else u'']
        return cells,widths,bars,meter,marked,reserve

    def vehicle_cells(self,value,role,show_level,show_kind):
        m = self.mod
        t = value
        status = t.get('state','unknown')
        opened = t['cd'] in self.details
        ready = status=='ready'
        lamp = 'online' if ready else 'offline' if status=='unknown' else 'busy'
        marked = opened
        chosen = role.get('cd')==t['cd'] and bool(role.get('team'))
        cells = [u'',m.game_image('icons/library/userStatus/small',lamp,24,24),
                 m.game_image('shop/vehicles/180x135',t.get('art'),32,21)]
        widths = [15,21,40]
        if show_level:
            cells.append(m.font(m.LEVELS[t['level']],'#8C8C7E',13))
            widths.append(23)
        if show_kind:
            kind = t.get('type')
            cells.append(m.game_image('icons/filters/tanks',kind,22,14) if kind in dict(TYPES) else u'')
            widths.append(26)
        left = len(cells)
        status_width = 82
        color = '#E9E2BF' if opened else m.BRIGHT
        cells.append(m.font(t['name'],color,14))
        widths.append(ROW_WIDTH-sum(widths)-status_width)
        tone = '#87B580' if ready else m.MUTED if status=='unknown' else RED
        cells.append(m.font(STATES.get(status,u'—'),tone,13))
        widths.append(status_width)
        return cells,widths,left,marked,chosen

    def render(self,reload_icons=False):
        room, m = self.room, self.mod
        players = room.names
        if self.parent and self.expanded not in players:
            self.close()
            return
        roles = room.roles
        if self.parent:
            players = {self.expanded: players[self.expanded]}
            roles = {self.expanded:roles.get(self.expanded,{})}
        previews = {cd:self.kits[cd][1] if cd in self.kits else m.font(u'Загрузка…',m.MUTED) for cd in self.details}
        state = (players,roles,previews)
        if not reload_icons and self.last == state:
            return
        self.last = state
        def member_order(pid):
            role = roles.get(pid,{})
            slot = role.get('slot')
            return (role.get('group')=='reserve', slot if isinstance(slot,(int,long)) else 64,
                    not role.get('commander'), players[pid][0].lower())
        entries = []
        kit = None
        matches = []
        show_level = show_kind = True
        role = roles.get(self.expanded,{})
        rules = role.get('rules') or {}
        allowed = rules.get('levels') or []
        count = u''
        if self.directory:
            entries = self.directory_entries(sorted(players,key=member_order))
        elif self.tanks is None:
            entries.append(('',self.error or u'Загрузка ангара…'))
        else:
            pid = self.expanded
            tanks = self.tanks
            selection = (rules,self.level,frozenset(self.kinds),self.nation,self.status)
            if selection!=self.filter_state:
                permitted = set(rules.get('slot') or ())
                blocked = set(rules.get('blocked') or ())
                self.eligible = [t for t in tanks if (not allowed or t['level'] in allowed)
                                 and (not permitted or t['cd'] in permitted) and t['cd'] not in blocked]
                self.matches = self.filtered(self.eligible)
                self.filter_state = selection
            tanks,matches = self.eligible,self.matches
            self.details.intersection_update(t['cd'] for t in matches)
            show_level = len(set(t['level'] for t in matches))>1
            show_kind = len(set(t.get('type') for t in matches))>1
            for t in matches:
                entries.append(('v:%s:%d'%(pid,t['cd']),t))
                if self.last_click==t['cd']:
                    kit = len(entries)-1
            if not matches:
                entries.append(('',u'Нет подходящих машин'))
            count = u'  ·  %d/%d'%(len(matches),len(tanks))
        capacity = 19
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
        kits = {cd:self.kit_data(previews[cd]) for cd in self.details if cd in previews}
        # A late reply can push the other open tank below the viewport.
        # Pin the bottom visible kit, unless it would hide the last click.
        focus = None
        if kits and kit is None:
            previous = {int(r['key'].rsplit(':',1)[1]):r['height'] for r in self.rows if r['key'].startswith('kit:')}
            if any(cd in kits and kits[cd][0]>h for cd,h in previous.iteritems()):
                for i,(key,tank) in enumerate(entries):
                    if key.startswith('v:') and tank['cd'] in previous and tank['cd'] in kits:
                        kit = i
                        if tank['cd']==self.focus_cd:
                            focus = i
        # Reserve the filter strip and bottom inset.
        budget = 432-38-6 if self.parent else capacity*21
        # The thumb represents the entire list, not the number of Flash
        # fields in the current viewport (a single kit adds a second field).
        total_height = len(entries)*25+sum(h+1 for h,_ in kits.itervalues()) if self.parent else len(entries)*21
        def fit(start, step):
            remaining = budget
            cursor = start
            while 0 <= cursor < len(entries):
                key, value = entries[cursor]
                size = 25 if self.parent else 21
                if key.startswith('v:') and value['cd'] in self.details:
                    size += kits[value['cd']][0]+1
                if size>remaining:
                    break
                remaining -= size
                cursor += step
            return cursor
        last = fit(len(entries)-1,-1)+1
        if kit is not None:
            first = fit(kit,-1)+1
            if focus is not None and first>focus:
                first = fit(focus,-1)+1
            self.offset = max(self.offset,first)
        self.last_click = False
        self.offset = max(0,min(self.offset,last))
        end = fit(self.offset,1)
        page = []
        for key,value in entries[self.offset:end]:
            page.append((key,value))
            if key.startswith('v:') and value['cd'] in self.details:
                page.append(('kit:'+key[2:],previews[value['cd']]))
        self.scroll_max = last
        self.anchor_key = page[0][0] if page and self.offset else None
        rows = []
        for key,value in page:
            bars = []
            left = -1
            rects,slots = [],[]
            height = 24 if key.startswith('v:') else 20
            training = []
            marked = chosen = reserve = False
            meter = -1
            signal = 0
            if key.startswith('set:'):
                left = 1
                kind,_,number = key[4:].partition(':')
                summary = self.team_summary((kind,number)) if number else u''
                label = m.font(value,'#8C8C7E',14)
                if summary:
                    label += m.font(u' · '+summary,'#C0B9A5',12)
                cells,widths = [u'',label],[20,ROW_WIDTH-20]
            elif key.startswith('p:'):
                signal = left = 1
                cells,widths,bars,meter,marked,reserve = self.player_cells(value,players,roles)
            elif key.startswith('kit:'):
                if isinstance(value,dict):
                    height,members = kits[int(key.rsplit(':',1)[1])]
                    cells,rects,slots,training = self.summary(value,members)
                    widths = []
                else:
                    height = 24
                    cells,widths = [value],[ROW_WIDTH]
            elif key in ('tasks','progress'):
                key = ''
                cells,widths,bars = value
            elif key:
                cells,widths,left,marked,chosen = self.vehicle_cells(value,role,show_level,show_kind)
            else:
                cells = [m.font(value,m.MUTED if value.startswith(u'Событие') else m.ACCENT if value in (u'РЕЗЕРВ',u'Загрузка ангара…') else RED,13)]
                widths = [ROW_WIDTH]
            rows.append(dict(key=key,own=signal==1 and value==room.player,reserve=reserve,training=training,rects=rects,slots=slots,chosen=chosen,cells=cells,widths=widths,bars=bars,opened=key.startswith("set:") and key[4:] not in self.collapsed,left=left,marked=marked,meter=meter,signal=signal,height=height))
        if self.parent:
            title = u'Техника  ·  '+players[self.expanded][0]+count
            tier = self.single_level or self.level
            if len(allowed)==1:
                tier = allowed[0]
            level_label = m.LEVELS[tier] if 0<tier<len(m.LEVELS) else u'Ур.'
            labels = [level_label,FILTERS[self.status],u'Сброс']
        else:
            title = u'Игроки' + (u'  ·  '+room.clan if room.clan else u'')
            labels = self.sort_headers()
        if self.directory:
            old = {r['key'] for r in self.rows}
            if any(r['key'].startswith('p:') and r['key'] not in old for r in rows):
                self.next_check = min(self.next_check,time.time()+0.4)
        # A retained clip only needs its height to position the following rows.
        patch = [dict(key=row['key'],height=row['height'],dirty=False)
                 if not reload_icons and i<len(self.rows) and self.rows[i]==row else row
                 for i,row in enumerate(rows)]
        self.rows = rows
        if self.parent and any(r['key'].startswith('kit:') and int(r['key'].rsplit(':',1)[1]) not in self.kits for r in rows):
            self.parent.queue_kits()
        occupied = [p.bounds for p in self.parent.children.values() if p.bounds] if self.parent and self.bounds is None else []
        self.view.flashObject.as_setPanel(dict(title=title,directory=self.directory,labels=labels,rows=patch,reloadIcons=reload_icons,
            sortColumn=self.sort_column,descending=self.reverse_sort,
            anchor=(self.parent.bounds or []) if self.parent else [],rowOffset=self.row_offset,
            position=_last_position if self.directory else [],offset=self.offset,limit=last,totalHeight=total_height,choices=self.filters,occupied=occupied,
            reset=bool(self.level or self.kinds or self.nation or self.status)))
