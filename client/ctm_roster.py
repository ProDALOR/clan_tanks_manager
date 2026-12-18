# -*- coding: utf-8 -*-
"""Clan directory and non-modal vehicle windows."""
import re
import time

ALIAS = 'ctmRoster'
MODES = dict(train=u'Тренировка', special=u'Спецбой', fort=u'Укреп', comp7=u'Натиск', squad=u'Взвод')
if __name__.startswith('gui.mods.'):
    from gui.mods import ctm_network
    from gui.mods.ctm_models import RosterColumns, DEFAULT_COLUMNS, FILTERS, nation_key, vehicle_order, VehicleFilters, TYPES, NATIONS
else:
    import ctm_network
    from ctm_models import RosterColumns, DEFAULT_COLUMNS, FILTERS, nation_key, vehicle_order, VehicleFilters, TYPES, NATIONS

REASONS = dict(crew=u'Есть свободные места в экипаже', repair=u'Машина требует ремонта',
               busy=u'Машина участвует в бою', locked=u'Игра не допускает машину к бою',
               unknown=u'Состояние машины не передано')
STATES = dict(ready=u'Готов', crew=u'Экипаж', repair=u'Ремонт', busy=u'В бою', locked=u'Недоступен',unknown=u'Нет данных')
KIT_STRIP = 42
KIT_GROUP_GAP = 10
ROW_WIDTH = 516
TEAM_HEIGHT = 35
TANK_STEP = 26  # 15 rows between the filter strip and bottom inset.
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


_preview_room = None

def preview_room(room):
    global _preview_room
    if room is _preview_room:
        return
    if _launcher:
        try:
            _launcher.flashObject.as_previewMode(room.kind if room else '')
        except Exception:
            if room:
                return
    _preview_room = room


def close_preview(room):
    if room is _preview_room:
        preview_room(None)


def preview_ready(room):
    return _launcher is not None and _preview_room is room


def kit_summary(m, card, members):
    setup = card.get('setup') or {}
    cells, rects, slots, filled = [], [], [], []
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

    icons = m.perk_icons(19) if any(perks for _,_,perks in members) else {}
    for row,(role,level,perks) in enumerate(members):
        y = KIT_STRIP+row*CREW_ROW
        filled.append(level is not None)
        add(m.game_image('icons/tankmen/roles/30x30',role,17,17),2,y,42,CREW_ROW)
        x = 46
        if not perks:
            add(m.font(u'—',RED if level is None else m.MUTED,13),x,y,43,CREW_ROW)
            continue
        partial = sum(percent!='100%' for _,percent in perks)
        label_width = min(32,(ROW_WIDTH-x-20*len(perks))//max(1,partial))
        width = min(43,(ROW_WIDTH-x-label_width*partial)//len(perks))
        for name,percent in perks:
            add(icons.get(name) or m.font(name[:2],m.MUTED,11),x,y,width,CREW_ROW)
            x += width
            if percent!='100%':
                add(m.font(percent,m.WAITING,min(12,label_width//2)),x,y,label_width,CREW_ROW)
                x += label_width
    return cells,rects,slots,filled

def preview_grid(m,state):
    if not state:
        return None
    _,_,_,_,setup,_,_,crew = state
    if not (setup or crew):
        return None
    members = list(m.crew_members(crew or []))
    cells,rects,slots,filled = kit_summary(m,dict(setup=setup),members)
    if not members:
        cells.append(m.font(u'Нет данных об экипаже',m.MUTED,12))
        rects.append([0,KIT_STRIP,ROW_WIDTH,CREW_ROW])
    return dict(cells=cells,rects=rects,slots=slots,filled=filled,
                height=KIT_STRIP+CREW_ROW*max(1,len(members)),left=-1,bars=[],signal=0)


def show_preview(room,pid,html,m,state):
    if preview_ready(room):
        try:
            _launcher.flashObject.as_preview(pid,html.encode('utf-8'),preview_grid(m,state))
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
                    if _preview_room:
                        self.flashObject.as_previewMode(_preview_room.kind)

                def ctmHover(self, pid):
                    if self is _launcher and _preview_room and _preview_room.kind in ('train','fort','special'):
                        try:
                            _preview_room.hover(str(pid))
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
    preview_room(None)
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
            self.owner.sent_columns = None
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
        self.indexes = {}
        self.columns = DEFAULT_COLUMNS
        self.sent_columns = None
        self.sort_key = None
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
        self.open_events = set()
        self.retry_delay = 3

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
        if self.parent and self.parent.view and self.tanks is not None and self.revision and not self.loading:
            if len(self.cache)>=8:
                del self.cache[min(self.cache,key=lambda k:self.cache[k][0])]
            self.cache[self.expanded] = (time.time(),self.revision,self.tanks,self.kits)
        if self.directory:
            self.cache.clear()
        self.details.clear()
        self.open_events.clear()
        self.progress.clear()
        self.indexes.clear()
        self.queued = False
        self.sort_members.clear()
        self.anchor_key = None
        self.sort_key = None
        self.columns = DEFAULT_COLUMNS
        self.sent_columns = None
        self.versions.clear()
        self.changed_scores.clear()
        self.watch = None
        self.next_check = 0
        self.retry_delay = 3
        self.bounds = None
        self.last = None
        self.tanks = self.loading = None
        self.kits = {}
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
        token = self.queued = object()
        def flush():
            if self.queued is not token:
                return
            self.queued = False
            self.poll()
        BigWorld.callback(0.08,flush)

    def poll(self, vehicles=None):
        if not self.view or not self.active() or self.watch is not None:
            return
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
        people = sorted(members, key=lambda pid:(pid not in kits,pid not in self.changed_scores,pid not in self.children))[:64-len(vehicles or {})]
        self.changed_scores = members-set(people)
        known = {pid:self.versions.get(pid,'') for pid in people}
        for pid in set(self.progress)-set(self.room.names):
            self.progress.pop(pid,None)
            self.indexes.pop(pid,None)
            self.versions.pop(pid,None)
        payload = dict(room=self.key,players=known)
        if vehicles:
            payload['vehicles'] = vehicles.keys()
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
                if vehicles:
                    for callback in vehicles.values():
                        callback(None)
                if self.retry_delay==3:
                    self.last = None
                self.retry_delay = min(60,self.retry_delay*2)
                self.next_check = time.time()+self.retry_delay
                for pid,codes in kits.iteritems():
                    if self.children.get(pid) is requested[pid]:
                        requested[pid].store_kits(codes,None)
                if kits or self.last is None:
                    self.refresh()
                return
            if self.retry_delay>3:
                self.last = None
            self.retry_delay = 3
            reloads = {}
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
                            child.fetch(True,reloads)
                if pid in kits and child is requested[pid] and child.view and not child.loading:
                    cards = update.get('kits') if update else None
                    child.store_kits(kits[pid],cards)
            if vehicles:
                for callback in vehicles.values():
                    callback(changes)
            if reloads:
                self.fetch_group(reloads)
            if changes or kits or self.last is None:
                self.refresh()

        ctm_network.roster(self.mod._base,self.mod._config['key'],payload,complete,limit=4194304*(1+len(vehicles or {})))
        return True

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

    def fetch(self, force=False, batch=None):
        pid = self.expanded
        if self.loading or (self.tanks is not None and not force):
            return
        cached = self.cache.pop(pid,None)
        if cached and not force and time.time()-cached[0]<60:
            _,self.revision,self.tanks,self.kits = cached
            self.parent.changed_scores.add(pid)
            self.last = None
            self.refresh()
            return
        token = self.loading = object()
        self.error = None
        expected = self.expected

        def receive(changes):
            if not self.view or not self.active() or self.loading is not token:
                return
            self.loading = None
            try:
                data = changes[pid].get('vehicles')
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
                self.parent.next_check = min(self.parent.next_check,time.time()+5)
            self.last = None
            self.refresh()

        if batch is not None:
            batch[pid] = receive
        else:
            self.parent.fetch_group({pid:receive})

    def fetch_group(self,batch):
        def send(group):
            if (self.queued or self.changed_scores or time.time()>=self.next_check) and self.poll(group):
                return
            def received(changes):
                for callback in group.values():
                    callback(changes)
            ctm_network.roster(self.mod._base,self.mod._config['key'],dict(room=self.key,vehicles=group.keys()),received,limit=4194304*len(group))
        pairs = batch.items()
        for i in range(0,len(pairs),4):
            send(dict(pairs[i:i+4]))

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
        if self.directory and re.match(r'^sort:[0-9]{1,2}$',key):
            column = int(key[5:])
            if column>len(self.columns.items):
                return
            selected = self.columns.sort_keys[column]
            if selected is None:
                return
            if selected != self.sort_key:
                self.sort_key = selected
                self.reverse_sort = column!=0
            elif self.reverse_sort == (column!=0):
                self.reverse_sort = not self.reverse_sort
            else:
                self.sort_key = None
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
        elif key=='collapse':
            self.details.clear()
            self.open_events.clear()
            self.focus_cd = None
        elif key.startswith('set:') and self.directory:
            self.collapsed.symmetric_difference_update([key[4:]])
        elif key.startswith('tasks:') and not self.parent and key[6:] in self.room.names:
            pid = key[6:]
            if not self.progress.get(pid,{}).get('score'):
                return
            self.open_events.symmetric_difference_update([pid])
            self.last_click = pid if pid in self.open_events else False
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
            step = 3 if self.directory and not self.open_events else 1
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

    def metric_icon(self, icon):
        if icon in TASK_ICONS:
            image = self.mod.game_image('icons/achievements/summary/kpi/small',TASK_ICONS[icon],14,14)
        elif icon=='reward':
            image = self.mod.game_image('icons/library/outline','reward',16,16)
        elif icon=='coupon':
            image = self.mod.game_image('shop/rewards/48x48','frontline_coupon',16,16)
        elif icon=='flag':
            image = self.mod.game_image('icons/missions/icons','icon_flag',16,16)
        else:
            image = self.mod.game_image('icons/library','icon_button_list',16,16)
        return image

    def set_columns(self, data):
        layout = RosterColumns(data)
        if layout.version==self.columns.version:
            return
        if self.sort_key not in layout.sort_keys:
            self.sort_key = None
        self.columns = layout
        self.last = None

    @property
    def sort_column(self):
        return self.columns.sort_keys.index(self.sort_key) if self.sort_key is not None else -1

    def metric_index(self, pid, score):
        cached = self.indexes.get(pid)
        if cached and cached[0] is score:
            return cached[1]
        index = {}
        for metric in score.get('metrics',()):
            key = metric.get('id','')
            index[key] = metric
            index.setdefault(key.partition(':')[0],metric)
        if pid is not None and score:
            self.indexes[pid] = score,index
        return index

    def sort_headers(self):
        items = self.columns.items
        return ([u'Игрок']+[c['label'] for c in items],
                [self.mod.game_image('icons/buttons','Players',20,20)]+[self.metric_icon(c['icon']) for c in items])

    def sort_value(self, pid):
        if self.sort_key=='':
            return self.room.names[pid][0].lower()
        score = self.progress.get(pid,{}).get('score') or {}
        metric = self.metric_index(pid,score).get(self.sort_key)
        if metric:
            mode = self.columns.rules[self.sort_key]['format']
            if mode=='percent':
                return metric.get('percent')
            value,goal = metric.get('value'),metric.get('goal')
            if mode=='value':
                return value
            if value is None:
                return 1.0 if metric.get('done') else None
            return float(value)/goal if goal else value

    def roster_progress(self, event, pid=None):
        cols = self.columns
        score = event.get('score') or {}
        if not score or not cols.items:
            return [u''],[496-cols.widths[0]],[]
        index = self.metric_index(pid,score)
        metrics = [index.get(key) for key in cols.ids]
        if not any(metrics):
            label = u'Нет данных'
            if score.get('locked'):
                date = re.match(ur'(\d\d\.\d\d)',event.get('dates') or '')
                label = u'Старт '+date.group(1) if date else u'До старта'
            return [self.mod.font(label,cols.colors['empty'],12)],[496-cols.widths[0]],[]
        cells,bars = [],[]
        for col,metric in zip(cols.items,metrics):
            metric = metric or {}
            pct = metric.get('percent')
            bars.append(pct if pct is not None else -1)
            text = self.metric_text(metric,col.get('format'))
            color = cols.colors['empty']
            if text!=u'—':
                if pct==100:
                    color = cols.colors['complete']
                elif col.get('color') or pct or not metric.get('goal'):
                    color = col.get('color') or cols.colors['progress']
            cells.append(self.mod.font(text,color,col['size']))
        return cells,cols.widths[1:],bars

    def metric_text(self, item, mode='auto', compact=True):
        n,goal,pct = item.get('value'),item.get('goal'),item.get('percent')
        if mode=='percent' or (n is None and pct is not None and not item.get('done')):
            return u'%d%%'%pct if pct is not None else u'—'
        if n is None:
            return u'Готово' if item.get('done') and mode!='value' else u'—'
        if mode=='value' or not goal:
            return self.amount(n)
        return self.amount(n)+(u'/' if compact else u' / ')+self.amount(goal)

    @staticmethod
    def amount(n):
        return u'{:,}'.format(n).replace(',',u' ')

    def event_rows(self, event):
        m = self.mod
        score = event['score']
        header = event.get('title') or u'Боевые задачи'
        if score.get('locked'):
            date = re.match(ur'(\d\d\.\d\d)',event.get('dates') or '')
            header += u' · '+(u'Старт '+date.group(1) if date else u'До старта')
        rows = [('tasks',([m.font(header,'#E8C587',13)],[ROW_WIDTH],[],dict(header=True)))]
        tasks = list(self.columns.details(score.get('metrics',())))
        for i in range(0,len(tasks),2):
            cells,widths,bars,hints,repeats = [],[],[],[],[]
            pair = tasks[i:i+2]
            for task,rule in pair:
                pct = task.get('percent')
                if pct is None:
                    pct = -1
                image = self.metric_icon(rule.get('icon') or task.get('icon'))
                label = rule.get('label') or task.get('label') or u'Задача'
                value,goal = task.get('value'),task.get('goal')
                counter = self.metric_text(task,rule.get('format','auto'),False)
                hint = label
                if goal and value is not None and value<goal:
                    hint += u' · Осталось '+self.amount(goal-value)
                if task.get('done'):
                    pct = 100
                repeat = task.get('role')=='repeatable'
                hints.append((u'Повторяемая · ' if repeat else u'')+hint)
                repeats.append(repeat)
                cells.extend([image,m.font(label,m.BRIGHT,12),m.font(counter,m.READY if pct==100 else rule.get('color') or (m.WAITING if pct>0 else m.MUTED),rule.get('size',12))])
                widths.extend([26,ROW_WIDTH//len(pair)-138,112])
                bars.append(pct if rule.get('bar',True) else -1)
            rows.append(('progress',(cells,widths,bars,dict(hints=hints,repeats=repeats))))
        rows[-1][1][3]['bottom'] = True
        return rows

    def kit_data(self, card):
        if not isinstance(card,dict):
            return 24,[]
        members = list(self.mod.crew_members(card.get('crew') or []))
        return KIT_STRIP+CREW_ROW*len(members),members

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

    def team_header(self, team, count):
        m = self.mod
        data = getattr(self.room,'descriptions',{}).get(team,{})
        mode = MODES[team[0]]
        number = u'№'+team[1]
        cells,rects = [],[]
        def column(x,w,label,value,color='#D6CEB7'):
            cells.extend((m.font(label,'#B3AD99',11),m.font(value,color,13)))
            rects.extend(([x,0,w,17],[x,17,w,18]))

        main,reserve = count
        summary = u'В составе: %d'%main
        if reserve and '%s:%s'%team in self.collapsed:
            summary += u' + %d'%reserve
        cells.extend((m.font(mode,'#E9E2C7',14),m.font(summary,'#D6CEB7',11)))
        if not data:
            return [cells[0],cells[1],m.font(number,m.MUTED,12)],[[22,0,78,20],[100,0,108,20],[408,0,104,20]],mode+u' '+number
        rects.extend(([22,0,78,18],[22,17,78,18]))
        title = data.get('title')

        fields = []
        side = data.get('side')
        if side in ('attack','defence'):
            fields.append((u'Сторона',u'Атака','#FF9567') if side=='attack' else (u'Сторона',u'Оборона','#98C8E6'))
        if data.get('map'):
            fields.append((u'Карта',data['map']))
        if data.get('opponent'):
            fields.append((u'Противник',u'[%s]'%data['opponent'],'#E1B49C'))
        level = data.get('level')
        if level and 0<level<len(m.LEVELS):
            fields.append((u'Уровень',m.LEVELS[level]))
        if data.get('startTime'):
            fields.append((u'Время',time.strftime('%H:%M',time.localtime(data['startTime'])),'#FFCA78'))
        start = 174 if len(fields)>=4 else ROW_WIDTH-92*len(fields)
        column(100,start-101,(u'Провинция' if team[0]=='special' else u'Режим') if title else u'Комната',title or number)
        x = start
        for i,field in enumerate(fields):
            end = start+(ROW_WIDTH-start)*(i+1)//len(fields)
            column(x,end-x,*field)
            x = end
        hint = u' · '.join(v for v in (mode+u' '+number,title,data.get('map'),data.get('opponent')) if v)
        return cells,rects,hint

    def directory_entries(self, order):
        room = self.room
        groups,labels = {}, {'online':u'В сети','offline':u'Не в сети'}
        for pid in order:
            name,_,online = room.names[pid]
            team = room.roles.get(pid,{}).get('team')
            if team:
                key = '%s:%s'%team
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
            if expanded and self.sort_key is not None:
                if self.sort_key:
                    sorting.update(members)
                values = {pid:self.sort_value(pid) for pid in members}
                ranked = [pid for pid in members if values[pid] is not None]
                ranked.sort(key=values.get,reverse=self.reverse_sort)
                members = ranked+[pid for pid in members if values[pid] is None]
            if key in labels:
                result.append(('set:'+key,u'%s  (%d)'%(labels[key],len(members))))
                if expanded:
                    result.extend(('p:'+pid,pid) for pid in members)
                continue
            main,queue = [],[]
            for pid in members:
                (queue if room.roles.get(pid,{}).get('group')=='reserve' else main).append(pid)
            result.append(('set:'+key,(len(main),len(queue))))
            if expanded:
                result.extend(('p:'+pid,pid) for pid in main)
                if queue:
                    subgroup = 'queue:'+key
                    result.append(('set:'+subgroup,u'В очереди: %d'%len(queue)))
                    if subgroup not in self.collapsed:
                        result.extend(('p:'+pid,pid) for pid in queue)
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
        cols = self.columns
        tasks,spans,bars = self.roster_progress(event,value)
        reserve = roles.get(value,{}).get('group')=='reserve'
        status = 'offline' if not ready else 'busy' if value in room.busy else 'online'
        color = cols.colors['name' if value in room.signals else 'neutral']
        cells = [m.game_image('icons/library/userStatus/small',status,24,24),
                 m.font(players[value][0],color,cols.player_size)]
        widths = [22,cols.widths[0]-22]
        if not event.get('score'):
            tasks = [u'' if value in room.published or not room.updated else m.font(u'Нет ангара',m.MUTED,11)]
        widths += spans+[20]
        cells += tasks+[u'']
        return cells,widths,bars,marked,reserve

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
        task_end = None
        event_blocks = {}
        if self.open_events:
            self.open_events.intersection_update(pid for pid in players if self.progress.get(pid,{}).get('score'))
            expanded = []
            for key,pid in entries:
                expanded.append((key,pid))
                if key.startswith('p:') and pid in self.open_events and self.progress.get(pid,{}).get('score'):
                    detail = self.event_rows(self.progress[pid])
                    first = len(expanded)-1
                    # Keep a player and their task grid together. Very long
                    # events still allow every additional line to scroll.
                    event_blocks[key] = detail[:18]
                    expanded.extend(('event:%s:%d'%(pid,i),row) for i,(_,row) in enumerate(detail[18:]))
                    if self.last_click==pid:
                        task_end = first
            entries = expanded
        if self.anchor_key and self.offset and not self.last_click:
            positions = {k:i for i,(k,_) in enumerate(entries)}
            self.offset = next((positions[r['key']] for r in self.rows if r['key'] in positions),self.offset)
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
        step_height = TANK_STEP if self.parent else 21
        budget = (15 if self.parent else 19)*step_height
        extra = {'v:%s:%d'%(self.expanded,cd):h+1 for cd,(h,_) in kits.iteritems()} if self.parent else {
            key:TEAM_HEIGHT-20 for key,value in entries if key.startswith('set:') and isinstance(value,tuple) and getattr(room,'descriptions',{}).get(tuple(key.split(':')[1:]))}
        for key,detail in event_blocks.iteritems():
            extra[key] = len(detail)*step_height
        total_height = len(entries)*step_height+sum(extra.values())
        def fit(start, step):
            remaining = budget
            cursor = start
            while 0 <= cursor < len(entries):
                size = step_height+extra.get(entries[cursor][0],0)
                if size>remaining:
                    break
                remaining -= size
                cursor += step
            return cursor
        last = fit(len(entries)-1,-1)+1
        if task_end is not None:
            self.offset = max(self.offset,fit(task_end,-1)+1)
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
            if key in event_blocks:
                page.extend(('event:%s:%d'%(value,i),row) for i,(_,row) in enumerate(event_blocks[key],18))
            if key.startswith('v:') and value['cd'] in self.details:
                page.append(('kit:'+key[2:],previews[value['cd']]))
        self.scroll_max = last
        self.anchor_key = page[0][0] if page and self.offset else None
        rows = []
        for key,value in page:
            bars = []
            left = -1
            rects,slots = [],[]
            height = TANK_STEP-1 if key.startswith('v:') else 20
            filled = []
            marked = chosen = reserve = False
            signal = 0
            hint = None
            if key.startswith('set:'):
                left = 1
                kind,_,number = key[4:].partition(':')
                if kind=='queue':
                    cells,widths = [u'',m.font(value,'#D6CEB7',12)],[22,ROW_WIDTH-22]
                    reserve = True
                elif number:
                    height = 20+extra.get(key,0)
                    cells,rects,hint = self.team_header((kind,number),value)
                    widths = []
                else:
                    cells,widths = [u'',m.font(value,'#8C8C7E',14)],[20,ROW_WIDTH-20]
            elif key.startswith('p:'):
                signal = left = 1
                cells,widths,bars,marked,reserve = self.player_cells(value,players,roles)
            elif key.startswith('kit:'):
                if isinstance(value,dict):
                    height,members = kits[int(key.rsplit(':',1)[1])]
                    cells,rects,slots,filled = kit_summary(m,value,members)
                    widths = []
                else:
                    height = 24
                    cells,widths = [value],[ROW_WIDTH]
            elif key.startswith('event:'):
                cells,widths,bars,detail = value
            elif key:
                cells,widths,left,marked,chosen = self.vehicle_cells(value,role,show_level,show_kind)
            else:
                cells = [m.font(value,m.MUTED if value.startswith(u'Событие') else m.ACCENT if value in (u'РЕЗЕРВ',u'Загрузка ангара…') else RED,13)]
                widths = [ROW_WIDTH]
            rows.append(dict(key=key,dirty=True,own=signal==1 and value==room.player,reserve=reserve,filled=filled,rects=rects,slots=slots,chosen=chosen,cells=cells,widths=widths,bars=bars,opened=key.startswith("set:") and key[4:] not in self.collapsed,left=left,marked=marked,signal=signal,height=height))
            if key.startswith('v:'):
                reason = REASONS.get(value.get('state','unknown'))
                if reason:
                    rows[-1]['reason'] = reason
            elif key.startswith('event:'):
                rows[-1]['detail'] = detail
            elif signal and self.progress.get(value,{}).get('score'):
                rows[-1]['toggle'] = True
                rows[-1]['opened'] = value in self.open_events
            if hint:
                rows[-1]['hint'] = hint
        if self.parent:
            title = u'Техника  ·  '+players[self.expanded][0]+count
            tier = self.single_level or self.level
            if len(allowed)==1:
                tier = allowed[0]
            level_label = m.LEVELS[tier] if 0<tier<len(m.LEVELS) else u'Ур.'
            labels = [level_label,FILTERS[self.status],u'Сброс']
        else:
            title = u'Игроки' + (u'  ·  '+room.clan if room.clan else u'')
            if self.retry_delay>3 or getattr(room,'stale',False):
                title += u'  ·  Нет связи'
            labels,icons = self.sort_headers() if reload_icons or self.sent_columns is not self.columns else (None,None)
        if self.directory:
            old = {r['key'] for r in self.rows}
            if any(r['key'].startswith('p:') and r['key'] not in old for r in rows):
                self.next_check = min(self.next_check,time.time()+0.4)
        # Keep dirty explicit on both paths: GFx can coerce a missing flag to false.
        # A retained clip only needs its height to position the following rows.
        changed_columns = self.directory and self.sent_columns is not self.columns
        patch = [dict(key=row['key'],height=row['height'],dirty=False)
                 if not changed_columns and not reload_icons and i<len(self.rows) and self.rows[i]==row else row
                 for i,row in enumerate(rows)]
        self.rows = rows
        if self.parent and any(r['key'].startswith('kit:') and int(r['key'].rsplit(':',1)[1]) not in self.kits for r in rows):
            self.parent.queue_kits()
        occupied = [p.bounds for p in self.parent.children.values() if p.bounds] if self.parent and self.bounds is None else []
        self.view.flashObject.as_setPanel(dict(title=title,directory=self.directory,labels=labels,rows=patch,reloadIcons=reload_icons,
            columns=self.columns.flash if changed_columns else None,headerIcons=icons if self.directory else None,
            sortColumn=self.sort_column,descending=self.reverse_sort,
            anchor=(self.parent.bounds or []) if self.parent else [],rowOffset=self.row_offset,
            position=_last_position if self.directory else [],offset=self.offset,limit=last,totalHeight=total_height,choices=self.filters,occupied=occupied,
            collapse=len(self.details if self.parent else self.open_events)>1,
            reset=bool(self.level or self.kinds or self.nation or self.status)))
        self.sent_columns = self.columns
