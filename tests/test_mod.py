# -*- coding: utf-8 -*-
import sys
import time
import json
import urllib2
import os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'client'))
import ctm_rooms
import mod_clan_cards as mod
import ctm_roster


def grid_text(card):
    cells,_,_,_ = ctm_roster.kit_summary(mod,card,list(mod.crew_members(card.get('crew') or [])))
    return u''.join(cells)


def read(room,pid):
    room.lookup_card(pid,hover=True)
    state = room.state(pid)
    preview = ctm_roster.preview_grid(mod,state)
    return mod.preview_title(pid,state),state[3]+(u''.join(preview['cells']) if preview else u'')



for base in ('http://127.0.0.1:8787', 'https://example.org', 'https://example.org/ctm'):
    assert mod.server_base(base + '/v1/sync') == base
for url in ('http://example.org/ctm/v1/sync', 'https://example.org/../v1/sync',
            'https://example.org/ctm//v1/sync', 'https://example.org/ctm/v1/sync?x=1'):
    try:
        mod.server_base(url)
    except ValueError:
        continue
    raise AssertionError(url)


class Obj(object):
    def __init__(self, **kw):
        self.__dict__.update(kw)


def fetch(url, callback, headers, timeout, method, data):
    assert method == 'POST'
    response = urllib2.urlopen(urllib2.Request(url, data, dict(headers)), timeout=timeout)
    callback(Obj(responseCode=response.code, body=response.read()))


group = Obj(installed=Obj(getItems=lambda ignore: [Obj(userName='Тест',iconName='rammer')]))
devices = [Obj(userName='Test', isTrophy=False, isDeluxe=True),
           Obj(userName='Test', isTrophy=True, isUpgraded=False),
           Obj(userName='Test', isTrophy=True, isUpgraded=True),
           Obj(userName='Test', isTrophy=False, isModernized=True, level=3, isUpgraded=True),
           Obj(userName='Test', isTrophy=False)]
kit = mod.compact_setup(Obj(optDevices=Obj(installed=devices)))
assert [d.get('variant') for d in kit['optDevices']] == ['bond', 'trophy', 'trophyUp', 'exp3', None]
equipment = grid_text(dict(body='test', setup=kit))
assert all('ctm/' + key + '.png' in equipment for key in ('bond','trophy','trophyUp'))
assert 'ctm/exp3.png' in grid_text(dict(setup=dict(optDevices=kit['optDevices'][3:])))
assert 'ctm/optDevices.png' not in equipment
shell = Obj(itemTypeName='shell', userName='ББ', kind='ARMOR_PIERCING', count=10)
assert mod.item_info(shell)['icon'] == 'ARMOR_PIERCING'
assert 'shell/big/ARMOR_PIERCING.png' in grid_text(dict(body='test',setup=dict(shells=[mod.item_info(shell)])))
assert mod.READY in mod.quick_header('Player', True)
assert mod.WAITING in mod.quick_header('Player', False)
assert mod.MUTED in mod.quick_header('Player', None)
assert not mod.game_image('icons/artefact', '../fake', 42, 42)
preview_card = dict(body=u'ИС-7',crew=[dict(filled=True)]*5, setup=dict(shells=[mod.item_info(shell)]))
preview = grid_text(preview_card)+mod.vehicle_title(preview_card,dict(vehicle=u'ИС-7', art='R45_IS-7', level=10, type='heavyTank'))
assert all(x in preview for x in (u'ИС-7', u'X · Тяжёлый', mod.font('10', mod.WAITING, 13), mod.ACCENT))
assert '180x135/' not in preview and u'Экипаж' not in preview
shells = grid_text(dict(body=u'Танк', setup=dict(optDevices=[], consumables=[], shells=[
    dict(name='Shell', icon='ARMOR_PIERCING', count=250), dict(name='Empty', count=0)])))
assert mod.font('250', mod.WAITING, 13) in shells and 'Empty' not in shells and u'Пусто' not in shells
ammo = grid_text(dict(body=u'Танк', setup=dict(shells=[
    dict(icon='ARMOR_PIERCING', count=n) for n in (39, 9, 100)])))
assert 'ctm/digit' not in ammo
assert ammo.count('ARMOR_PIERCING.png')==3
for count in ('39', '9', '100'):
    assert mod.font(count, mod.WAITING, 13) in ammo
skills = dict(repair=Obj(userString=u'Ремонт', icon='repair.png'),
              missing=Obj(userString=u'Навык', icon=None),
              camouflage=Obj(userString=u'Маскировка', icon=None))
sys.modules['items'] = Obj(tankmen=Obj(SKILL_NAMES=skills.keys(),
                                     getSkillsConfig=lambda: Obj(getSkill=skills.get)))
sys.modules['ResMgr'] = Obj(isFile=lambda path: path.endswith(('medium/repair.png', 'medium/camouflage.png')))
def person(role,level=100,skills=()):
    return dict(filled=True,roleUserName=role,roleLevel=level,skills=[dict(userName=n,level=v) for n,v in skills])
commander=person(u'Командир',100,[(u'Ремонт',100),(u'Навык',89)])
crew_preview = grid_text(dict(body=u'Танк',crew=[commander,person(u'Механик-водитель',92)]))
assert 'medium/repair.png' in crew_preview and '100%' not in crew_preview
assert all(x in crew_preview for x in ('roles/30x30/commander.png', 'roles/30x30/driver.png', u'На', '89%'))
assert u'Без навыков' not in crew_preview
short=dict(commander,skills=commander['skills'][-1:])
aligned=[grid_text(dict(crew=[member])) for member in [commander,short]]
assert all('89%' in row for row in aligned)
assert aligned[0].count('<img')>aligned[1].count('<img')
mixed = [dict(name=k,userName=k,level=v) for k,v in [
    ('loader',42),('camouflage',100),('repair',100),('driver',100),('brotherhood',100),('fireFighting',100),('alpha',71)]]
assert [k for k,_ in list(mod.crew_members([dict(filled=True,skills=mixed)]))[0][2]]==[
    'brotherhood','repair','camouflage','fireFighting','driver','loader','alpha']
assert [x['userName'] for x in sorted(commander['skills'][::-1],key=mod.skill_order)]==[u'Ремонт',u'Навык']
assert 'medium/camouflage.png' in mod.perk_icons()[u'Маскировка'] and u'Навык' not in mod.perk_icons()
for key in ('items', 'ResMgr'):
    del sys.modules[key]
tank = Obj(intCD=700, userName='Тестовая машина', level=10, xp=100, isElite=True,
           gun=Obj(userName='Модуль'), optDevices=group, consumables=group,
           getEliteStatusProgress=lambda: (set([1]), set(), set([1])),
           crew=[(0, Obj(roleUserName='Командир', roleLevel=100,
                         skills=[Obj(userName='Навык', level=89)])), (1, None)])
names = {1:'Player', 2:'Player_2'}
players = {i:Obj(dbID=i, name=n, isVehicleSpecified=lambda: True, getVehicle=lambda: tank,
                 isReady=(lambda: True) if i==1 else False, isInvite=lambda: False) for i, n in names.items()}
entity = Obj(getID=lambda: 52, getRosters=lambda: {1: players.values()},
             getUnit=lambda: (8, Obj(getCommanderDBID=lambda: 1)), getPlayers=lambda: players,
             getVehiclesInfo=lambda pid: [Obj(vehTypeCD=tank.intCD, isEmpty=lambda: False)])
view = Obj(prbEntity=entity)
sys.modules['BigWorld'] = Obj(fetchURL=fetch, player=lambda: Obj(), callback=lambda *a: 1,
                             cancelCallback=lambda x: None)
sys.modules['CurrentVehicle'] = Obj(g_currentVehicle=Obj(item=tank))
for name in ('gui','gui.shared','gui.shared.utils','skeletons','skeletons.gui'):
    sys.modules[name] = Obj(__path__=[])
sys.modules['gui.shared.utils.requesters'] = Obj(REQ_CRITERIA=None)
sys.modules['helpers'] = Obj(dependency=None)
sys.modules['skeletons.gui.shared'] = Obj(IItemsCache=None)
mod._config = dict(key='a'*32, url=sys.argv[1])
assert not mod.allowed()
sys.modules['Keys']=Obj(KEY_F6=6,KEY_F9=9)
keys=[]
real_busy=mod.lobby_busy
mod.lobby_busy=lambda:False
toggle,export=mod.toggle_clan,mod.export_hangar
mod.toggle_clan=lambda:keys.append('players')
mod.export_hangar=lambda:keys.append('sync')
mod.key_down(Obj(key=6))
mod._running = True
for key in (6,7,9):
    mod.key_down(Obj(key=key,isRepeatedEvent=lambda:False))
mod.key_down(Obj(key=6,isRepeatedEvent=lambda:True))
mod.lobby_busy=lambda:True
mod.key_down(Obj(key=9,isRepeatedEvent=lambda:False))
mod.lobby_busy=lambda:False
mod._roster_ui=Obj(accepting_keys=lambda:False)
mod.key_down(Obj(key=6,isRepeatedEvent=lambda:False))
mod._roster_ui=None
assert keys==['players','sync']
assert 'showBrowserOverlayView' not in mod.key_down.func_code.co_names
mod.toggle_clan,mod.export_hangar=toggle,export
del sys.modules['Keys']
original_info = entity.getVehiclesInfo
entity.getVehiclesInfo = lambda pid: [Obj(vehTypeCD=311, isEmpty=lambda: True), Obj(vehTypeCD=312)] if pid==2 else []
entity.getSlotsIterator = lambda n,u: [Obj(player=players[1],vehicle=Obj(vehTypeCompDescr=111))]
assert mod.roster(view,'squad')[1]['1'][1]==111
assert mod.roster(view,'comp7')[1]['2'][1]==311
sys.modules['items']=Obj(__path__=[])
sys.modules['items.vehicles']=Obj(getVehicleTypeCompactDescr=lambda d:222 if d=='descriptor' else 0)
entity.getSlotsIterator=lambda n,u:[Obj(player=players[1],profileVehicle=Obj(vehCompDescr='descriptor'))]
assert mod.roster(view,'comp7')[1]['1'][1]==222
del entity.getSlotsIterator
entity.getVehiclesInfo=lambda pid:[]
sys.modules['account_helpers']=Obj(getAccountDatabaseID=lambda:2)
mod._active=trial=mod.Room(view,'squad')
sent_cards=[]
trial.request=lambda card,cb:sent_cards.append(card)
trial.tick()
assert trial.names['1'][1] is None and trial.names['2'][1] is None
assert sent_cards[-1]['cd']==0 and sent_cards[-1]['candidate']==tank.intCD
notify=mod.unit_vehicle_changed(lambda *args:17)
assert notify(view,2,[Obj(vehTypeCD=tank.intCD)])==17
trial.tick()
assert sent_cards[-1]['cd']==tank.intCD and 'candidate' not in sent_cards[-1]
notify(view,2,[])
trial.tick()
assert sent_cards[-1]['unselected'] and 'setup' not in sent_cards[-1]
mod._active=None
entity.getVehiclesInfo=original_info


# Minimising/reopening a stronghold is not a leave. The garage can show another tank.
class FortWindow(object):
    prbEntity=entity
    def _populate(self): pass
    def _dispose(self): self.prbEntity=None
dispatcher=Obj(current=entity)
dispatcher.getEntity=lambda:dispatcher.current
for name in ('prb_control','prb_control.entities','prb_control.entities.base','prb_control.entities.base.squad',
             'prb_control.entities.stronghold','prb_control.entities.stronghold.unit'):
    sys.modules['gui.'+name]=Obj(__path__=[])
sys.modules['gui.prb_control.dispatcher']=Obj(g_prbLoader=Obj(getDispatcher=lambda:dispatcher))
sys.modules['gui.prb_control.entities.base.squad.entity']=Obj(SquadEntity=type('Squad',(),{}))
sys.modules['gui.prb_control.entities.stronghold.unit.entity']=Obj(StrongholdEntity=Obj)
previous=mod._space,mod.post_sync,mod.inventory
mod._space=object()
updates=[]
mod.post_sync=lambda key,pid,card,cb:updates.append((key,card))
mod.inventory=lambda:{tank.intCD:tank}
mod.bind(FortWindow,'fort')
players[1].slotIdx=5
players[2].slotIdx=0
window=FortWindow()
window._populate()
active=mod._active
assert active.roles['1']['slot']==5 and active.roles['2']['slot']==0
del players[1].slotIdx,players[2].slotIdx
entity.getSlotsIterator=lambda n,u:[Obj(player=players[2]),Obj(player=None),Obj(player=players[1])]
original_rosters=entity.getRosters
entity.getRosters=lambda:{1:[players[2],players[1]]}
for kind in ('fort','squad','comp7','train','special'):
    positions={}
    mod.roster(view,kind,positions)
    assert positions['2']['slot']==0
    assert positions['1']['slot']==(1 if kind in ('train','special') else 2)
entity.getRosters=original_rosters
del entity.getSlotsIterator
window._dispose()
mod.watch_squads()
assert mod._active is active and len(updates)==1
sys.modules['CurrentVehicle'].g_currentVehicle.item=Obj(intCD=9999)
mod.selection_changed()
active.retry_after=0
active.tick()
assert len(updates)==2 and updates[-1][1]['cd']==tank.intCD
window=FortWindow()
window._populate()
assert mod._active is active and active.view is window and len(updates)==2
window._dispose()
dispatcher.current=object()
mod.watch_squads()
assert mod._active is None and updates[-1]==({'kind':'fort','id':'8'},None)
sys.modules['CurrentVehicle'].g_currentVehicle.item=tank
mod._space,mod.post_sync,mod.inventory=previous
mod._room_timer=None
for key in list(sys.modules):
    if key.startswith('gui.prb_control'): del sys.modules[key]


def join(i, mode):
    sys.modules['account_helpers'] = Obj(getAccountDatabaseID=lambda: i)
    mod._active = m = mod.Room(view, mode)
    m.tick()
    assert read(m,str(i))
    return m


for mode in ('train', 'special', 'fort','comp7','squad'):
    a = join(1, mode)
    b = join(2, mode)
    title,body = read(b,'1')
    assert all(x in title+body for x in (u'Готов','roles/30x30/commander.png','rammer.png','89%'))
    events=[]
    def receive_preview(pid,html,kit):
        events.append((html.decode('utf8')+u''.join(kit['cells'] if kit else [])) if html else None)
    mod._roster_ui=ctm_roster
    ctm_roster._launcher=Obj(flashObject=Obj(as_previewMode=lambda kind:None,as_preview=receive_preview))
    ctm_roster.preview_room(b)
    if mode in ('fort','train','special'):
        b.hover('1')
        b.refresh_tooltips()
        assert len(events)==1 and 'rammer.png' in events[0] and 'commander.png' in events[0]
        b.hover('')
        events[:]=[]
    if mode == 'special':
        send=mod.special_order(lambda v,t,a,rows:rows)
        raw=[dict(dbID=2),dict(dbID=1)]
        assert send(view,1,True,raw) is raw
        positions={}
        mod.roster(view,mode,positions)
        assert positions['2']['slot']==0 and positions['1']['slot']==1
        send(view,1,True,[dict(dbID=1)])
        send(view,1,False,[dict(dbID=2)])
        mod.roster(view,mode,positions)
        assert positions['2']['group']=='reserve' and positions['2']['slot']==1
        del view._ctm_order
        first=b.names.pop('1')
        b.hover('1')
        assert events.pop()==u'Загрузка данных…'
        b.names['1']=first
        b.refresh_tooltips()
        b.refresh_tooltips()
        assert len(events)==1 and 'rammer.png' in events[0]
        b.names['1']=('Player',None,False)
        b.refresh_tooltips()
        assert len(events)==2 and u'Танк не выбран' in events[-1]
        b.names['1']=first
        b.refresh_tooltips()
        assert len(events)==3 and 'rammer.png' in events[-1]
        b.hover('')
        b.refresh_tooltips()
        assert len(events)==3
    if mode in ('squad', 'comp7'):
        loaded=[]
        class Content(object):
            def __init__(self,settings): pass
            def _onShown(self): pass
            def _onHidden(self): pass
        class Window(object):
            def __init__(self,settings):
                assert settings.parent is view
                self.content=settings.content
            def load(self):
                loaded.append(self)
                self.content._onShown()
                self.text=events[-1]
        sys.modules['frameworks']=Obj(__path__=[])
        sys.modules['frameworks.wulf']=Obj(Window=Window,WindowFlags=Obj(TOOLTIP=1),WindowSettings=Obj,
            ViewModel=Obj,ViewSettings=lambda layout:Obj())
        sys.modules['gui.impl']=Obj(__path__=[])
        sys.modules['gui.impl.pub']=Obj(ViewImpl=Content)
        sys.modules['gui.impl.gen'] = Obj(R=Obj(views=Obj(
            common=Obj(tooltip_window=Obj(backport_tooltip_content=Obj(BackportTooltipContent=lambda:1))),
            lobby=Obj(platoon=Obj(WTRTooltip=lambda: 51)))))
        common = Obj(getClanTag=lambda: 'CLAN', getRating=lambda: 8100, getName=lambda: 'Player')
        slot = Obj(getSlotId=lambda: 3, getIsEmpty=lambda: False,
                   player=Obj(getAccID=lambda: '1', commonData=common))
        model = Obj(horizontal=True, short=True, getSlots=lambda: [slot])
        model.getIsHorizontal = lambda: model.horizontal
        model.getIsShort = lambda: model.short
        view_type = 'SquadMembersView' if mode=='squad' else 'Comp7MembersView'
        panel = type(view_type, (Obj,), {})(viewModel=model)
        initialize = mod.squad_layout(lambda view: 81)
        assert initialize(Obj(viewModel=model)) == 81 and model.horizontal
        for horizontal, short in [(False, False), (True, False), (True, True)]:
            model.horizontal, model.short = horizontal, short
            assert initialize(panel) == 81 and (model.horizontal, model.short) == (horizontal, short)
        panel._updateMembers = lambda: setattr(model, 'refreshed', True)
        sys.modules['gui.impl.gen'].R.views.lobby.platoon.MembersWindow = lambda: 453
        sys.modules['skeletons.gui.impl'] = Obj(IGuiLoader=Obj)
        previous = sys.modules['helpers'].dependency
        sys.modules['helpers'].dependency = Obj(instance=lambda _: Obj(windowsManager=Obj(
            getViewByLayoutID=lambda layout: panel if layout==453 else None)))
        mod.existing_squad()
        sys.modules['helpers'].dependency = previous
        assert not hasattr(model,"refreshed") and model.horizontal and model.short
        blank = Obj(getIsEmpty=lambda: True)
        slots = [slot, blank, blank]
        for scale in (1, 1.5, 2):
            def hit(x, y):
                return mod.horizontal_slot(slots, (100, 25), (820*scale,485*scale),
                                           (100+x*scale, 25+y*scale))
            assert hit(98,155) is slot and hit(100,299) is slot
            assert not any((hit(198,160),hit(240,150),hit(620,170),hit(150,88),hit(105,377)))
        assert mod.horizontal_slot([blank, slot], (870,480), (820,485), (1150,660)) is slot
        mouse = Obj(position=(980,650), visible=False, inWindow=True, inFocus=True)
        sys.modules['helpers.gui_utils'] = Obj(getMouseScreenPosition=lambda:mouse.position)
        sys.modules['GUI'] = Obj(mcursor=lambda:mouse, screenResolution=lambda:(2560,1440))
        events = []
        win = Obj(globalPosition=(870,480),size=(820,485),isFocused=True,isHidden=lambda:False)
        panel.getParentWindow = lambda:win
        model.getSlots = lambda:slots
        mod._horizontal.poll()
        mod._horizontal.poll()
        assert len(events)==1 and 'Player' in events[0] and 'rammer.png' in events[0]
        # Brief slot refresh and a changed setup must not hide/recreate the window.
        model.getSlots = lambda:[]
        mod._horizontal.poll()
        assert len(events)==1
        model.getSlots = lambda:slots
        old=b.cards['1']
        b.cards['1']=(old[0],dict(old[1],excluded=True))
        mod._horizontal.poll()
        b.refresh_tooltips()
        assert len(events)==2 and u'Не подходит' in events[-1]
        b.cards['1']=old
        mouse.position = (0.85, 0)
        mod._horizontal.poll()
        assert events[-1] is None
        mod.squad_visibility(lambda v:None, False)(panel)
        assert mod._horizontal.timer is None and mod._horizontal.view is None
        model.getSlots = lambda:[slot]
        sys.modules['helpers'].dependency = previous
        del sys.modules['GUI'], sys.modules['helpers.gui_utils']
        create = mod.squad_tooltip(lambda *args: 'original')
        panel.getParentWindow = lambda: view
        event = Obj(contentID=51, getArgument={'slotId':'3.0'}.get)
        hover = create(panel, event).text
        assert len(loaded) == 1 and hover.startswith('<font') and 'Player' in hover
        assert 'roles/30x30/commander.png' in hover and '<img' in hover and 'rammer.png' in hover
        assert 'WTR 8100' in hover and '89%' in hover and u'Модуль' not in hover
        populate = mod.enable_squad_hover(lambda *args: 7)
        common.setRating = lambda x: setattr(common, 'getRating', lambda: x)
        assert populate(panel, '1', True, {}, {}, slot) == 7
        assert common.getRating() == 8100
        common.setRating('')
        populate(panel, '1', False, {}, {}, slot)
        assert common.getRating() == ''
        model.horizontal=False
        populate(panel, '1', False, {}, {}, slot)
        assert common.getRating() == 'CTM'
        no_rating = create(panel, event).text
        assert 'WTR' not in no_rating and 'roles/30x30/commander.png' in no_rating
        slot.player.getAccID = lambda: b.player
        common.getName = lambda: 'Player_2'
        mine = create(panel, Obj(contentID=51, getArgument={'slotId':3.0}.get)).text
        assert 'Player_2' in mine and u'Не готов' in mine and 'rammer.png' in mine
        assert 'roles/30x30/' not in mine
        assert create(panel, Obj(contentID=50)) == 'original'
        assert create(panel, Obj(contentID=52, getArgument={'slotId':3}.get)).text == mine
        assert create(panel, Obj(contentID=53, getArgument={'accID':b.player}.get)).text == mine
        assert create(panel, Obj(contentID=54, getArgument={'slotId':3, 'dbID':'1'}.get)) == 'original'
        assert create(panel, Obj(contentID=51, getArgument={'slotId':4}.get)) == 'original'
        slot.getIsEmpty = lambda: True
        assert create(panel, event) == 'original' and len(loaded) == 5
        loaded[0].content._onHidden()
        assert b.hovered==b.player
        loaded[-1].content._onHidden()
        assert b.hovered is None and events[-1] is None
    ctm_roster.preview_room(None)
    ctm_roster._launcher=None
    mod._roster_ui=None
    assert u'Не готов' in read(b,'2')[0]
    players[2].isReady = True
    b.tick()
    assert u'Не готов' not in read(b,'2')[0]
    players[2].isReady = False
    stamp, card = b.cards['1']
    # Missing or partial responses must not discard a recent matching setup.
    b.receive(b.room, b.sent-1, Obj(responseCode=200, body=json.dumps({'1':dict(card,age=0,body='late')})))
    b.receive(b.room, b.sent, Obj(responseCode=200, body='{}'))
    assert b.cards['1'][1] is card
    stub = dict(cd=card['cd'], age=0, body=u'Комплектация не передана')
    b.receive(b.room, b.sent, Obj(responseCode=200, body=json.dumps({'1':stub})))
    assert b.cards['1'][1] is card
    partial=dict(card,age=0)
    partial.pop('crew')
    b.receive(b.room,b.sent,Obj(responseCode=200,body=json.dumps({'1':partial})))
    assert b.state('1')[-1]==card['crew']
    b.cards['1'][1]['_crew_at']=stamp-26
    assert b.state('1')[-1] is None
    b.cards['1'] = (stamp-26, card)
    assert '89%' not in read(b,'1')[1]
    assert u'Загрузка' in read(b,'1')[1]
    b.waiting['1'] = (b.waiting['1'][0], 0)
    assert u'Комплектация не передана' in read(b,'1')[1]
    assert 'rammer.png' not in read(b,'1')[1]
    b.receive(b.room,b.sent,Obj(responseCode=200,body=json.dumps({'1':dict(card,age=0)})))
    assert 'rammer.png' in read(b,'1')[1]
    tank.intCD += 1
    b.tick()
    assert '89%' not in read(b,'1')[1]
    a.close()
    b.retry_after = 0
    b.tick()
    assert '1' not in b.cards
    b.close()
    mod._active = None
# Simulate the observer changing selection before the owner can publish it.
mod._base = mod.server_base(sys.argv[1])
mod._active = room = mod.Room(view, 'squad')
room.room = {'kind':'squad','id':'8'}
room.sent = time.time()
room.names = {'1':('Player', 788, True)}
requests = []
sys.modules['BigWorld'].fetchURL = lambda *args: requests.append(args)
assert u'Загрузка' in read(room,'1')[1]
read(room,'1')
assert len(requests)==1 and requests[0][0].endswith('/v1/roster')
assert json.loads(requests[0][-1]) == dict(cards={'1':788},room=room.room)
room.names['1'] = ('Player', 789, True)
read(room,'1')
def answer(index, **kw):
    query=json.loads(requests[index][-1])
    if 'cards' in query:
        kw={query['cards'].keys()[0]:dict(version='v',revision='rev',card=kw)}
    elif 'vehicles' in query:
        kw={query['vehicles'][0]:dict(version='v',revision=kw.get('revision',''),vehicles=kw)}
    requests[index][1](Obj(responseCode=200,body=json.dumps(kw)))
answer(0,cd=788,age=0,body='Late\nold',snapshot=True)
assert not room.snapshots and not room.cards
answer(1,cd=789,age=80000,body='Garage\ninfo',snapshot=True,setup=card['setup'])
header, content = read(room,'1')
assert u'Снимок ангара' not in header and 'rammer.png' in content and len(requests)==2
room.receive(room.room,room.sent,Obj(responseCode=200,body=json.dumps({'1':dict(card,cd=789,age=0)})))
header, content = read(room,'1')
assert u'Снимок ангара' not in header and '89%' in content and len(requests)==2
room.cards.clear()
room.names['1'] = ('Player', None, True)
read(room,'1')
assert len(requests)==3 and requests[-1][0].endswith('/v1/roster')
answer(2,cd=789,age=0,body='Current\ninfo',setup=card['setup'])
assert 'rammer.png' in read(room,'1')[1]
room.names['1'] = ('Player', 790, True)
read(room,'1')
requests[-1][1](Obj(responseCode=404))
assert requests[-1][0].endswith('/v1/roster')
room.lookups['1',790]=(790,time.time()-5)
read(room,'1')
answer(-1,cd=790,age=0,body='Retry',snapshot=True,setup=card['setup'])
assert u'Снимок ангара' not in read(room,'1')[0] and room.state('1')[6]
room.lookups.clear()  # Start a new hover burst after the previous four requests.
room.names['1'] = ('Player', 792, True)
live_setup=dict(optDevices=[dict(icon='rammer')])
room.cards['1']=(time.time(),dict(cd=792,body='Tank',setup=live_setup))
before=len(requests)
room.lookup_card('1')
assert len(requests)==before
read(room,'1')
read(room,'1')
assert len(requests)==before+1 and json.loads(requests[-1][-1])==dict(room='hangar',cards={'1':792})
answer(-1,cd=792,age=900,body='Tank',snapshot=True,crew=[commander],setup={})
assert room.state('1')[7]==[commander] and room.state('1')[4]==live_setup
read(room,'1')
assert len(requests)==before+1
room.names['1'] = ('Player', 791, True)
read(room,'1')
mod._active = None
answer(-1,cd=791,body='Late\ninfo')
assert ('1',791) not in room.snapshots
sys.modules['BigWorld'].fetchURL = fetch
mod._base = None
# Native CTM panel: no list load until a row opens, fixed-size visible page,
# no duplicate updates on heartbeat, no write to another player's selection.
import ctm_roster
mod._base=mod.server_base(sys.argv[1])
mod._active=room=mod.Room(view,'special')
room.room={'kind':'special','id':'52'}
room.names={'1':('Player',700,True),'2':('Player_2',701,False)}
room.roles={'1':dict(commander=True,group='main'),'2':dict(group='reserve')}
room.rules=dict(levels=[10],slot=[],blocked=[])
active_team=room
mod._roster_ui=ctm_roster
room=mod._directory=mod.ClanRoom()
room.names=active_team.names
room.group_members()
room.published={'1','2'}
panel=room.panel
frames=[]
messages=[]
closed=[]
panel.view=Obj(flashObject=Obj(as_setPanel=messages.append),destroy=lambda:closed.append(True))
requests=[]
sys.modules['BigWorld'].fetchURL=lambda *args:requests.append(args)
panel.refresh()
panel.refresh()
assert len(messages)==1 and not requests
assert [r['key'] for r in messages[-1]['rows']]==['set:special:52','p:1','set:queue:special:52','p:2']
assert u'В составе: 1' in panel.rows[0]['cells'][1] and u'В очереди: 1' in panel.rows[2]['cells'][1]
root=panel
ctm_roster._registered=True
old_app=ctm_roster.app
for package in ('gui.Scaleform','gui.Scaleform.framework','gui.Scaleform.framework.managers','frameworks'):
    sys.modules.setdefault(package,Obj(__path__=[]))
sys.modules['gui.Scaleform.framework.managers.loaders']=Obj(SFViewLoadParams=lambda alias,name:name)
sys.modules['frameworks.wulf']=Obj(WindowLayer=Obj(WINDOW=7,SERVICE_LAYOUT=13,OVERLAY=11,TOP_WINDOW=10,FULLSCREEN_WINDOW=8))
views=[]
front=[]
ctm_roster.app=lambda:Obj(loadView=views.append,containerManager=Obj(as_bringToFrontS=lambda layer,name:front.append(name)))
# The guard must ignore the service view but leave rewards, dialogs and fullscreen views alone.
def check_guard():
    modules=('skeletons.gui.impl','skeletons.gui.app_loader','frameworks.wulf')
    saved=[sys.modules.get(n) for n in modules]
    prior=sys.modules['helpers'].dependency
    try:
        windows=[]
        queue=Obj(isExecuting=lambda:False,_NotificationWindowController__activeQueue=[])
        gui=Obj(windowsManager=Obj(findWindows=lambda fn:filter(fn,windows)))
        containers=Obj(isModalViewsIsExists=lambda:False)
        sys.modules['frameworks.wulf']=Obj(WindowLayer=Obj(WINDOW=7,FULLSCREEN_WINDOW=8,TOP_WINDOW=10,OVERLAY=11,WAITING=16),WindowStatus=Obj(LOADING=1,LOADED=2))
        sys.modules['skeletons.gui.impl']=Obj(IGuiLoader=gui,INotificationWindowController=queue)
        sys.modules['skeletons.gui.app_loader']=Obj(IAppLoader=Obj(getApp=lambda:Obj(containerManager=containers)))
        sys.modules['helpers'].dependency=Obj(instance=lambda val:val)
        for layer in (7,8,10,11,13,16):
            windows[:]=[Obj(layer=layer,windowStatus=2,isModal=lambda:False,isHidden=lambda:False)]
            assert real_busy()==(layer not in (7,13))
        windows[:]=[]
        queue._NotificationWindowController__activeQueue.append(1)
        assert real_busy()
        queue._NotificationWindowController__activeQueue=[]
        containers.isModalViewsIsExists=lambda:True
        assert real_busy()
    finally:
        sys.modules['helpers'].dependency=prior
        for n,val in zip(modules,saved):
            if val is None:sys.modules.pop(n,None)
            else:sys.modules[n]=val
check_guard()

def show_child(name, target):
    child=ctm_roster._pending.pop(name)
    child.view=Obj(flashObject=Obj(as_setPanel=target.append),destroy=lambda:None)
    child.fetch()
    child.refresh()
    return child
# A persistent launcher must not occupy a layer checked by the notification queue.
settings=[]
class TestView(object):
    def _populate(self):pass
    def _dispose(self):pass
    def destroy(self):self._dispose()
framework=sys.modules['gui.Scaleform.framework']
framework.ViewSettings=lambda *a,**kw:a
framework.g_entitiesFactories=Obj(addSettings=settings.append,removeSettings=lambda name:None)
framework.ScopeTemplates=Obj(DEFAULT_SCOPE=1)
sys.modules['gui.Scaleform.framework.entities']=Obj(__path__=[])
sys.modules['gui.Scaleform.framework.entities.View']=Obj(View=TestView)
ctm_roster.show_launcher(mod.toggle_clan)
assert len(views)==1 and views[0].startswith('ctmLauncher_') and settings[0][3]==13
launcher=settings[0][1]()
launcher.getUniqueName=lambda:views[0]
# A session restored by login predates both the room hooks and the launcher.
def check_early_session():
    modules={'gui.Scaleform.genConsts':Obj(__path__=[]),
             'gui.Scaleform.framework.managers.containers':Obj(VIEW_SEARCH_CRITERIA=Obj(VIEW_ALIAS='alias')),
             'gui.Scaleform.genConsts.PREBATTLE_ALIASES':Obj(PREBATTLE_ALIASES=Obj(BATTLE_SESSION_ROOM_WINDOW_PY='special'))}
    saved={k:sys.modules.get(k) for k in modules}
    previous=mod._active,mod._roster_ui,ctm_roster.app,mod.Room.tick
    events=[]
    try:
        sys.modules.update(modules)
        mod._active=None
        mod._roster_ui=ctm_roster
        def get_view(layer,criteria):
            events.append((layer,criteria))
            return view
        ctm_roster.app=lambda:Obj(containerManager=Obj(getView=get_view))
        mod.Room.tick=lambda room:ctm_roster.preview_room(room)
        mod.existing_special()
        restored=mod._active
        mod.existing_special()
        assert restored is mod._active and restored.view is view and restored.kind=='special'
        launcher.flashObject=Obj(as_previewMode=events.append,as_acceptKeys=lambda:False)
        launcher._populate()
        assert events==[(7,{'alias':'special'}),'special'],events
        restored.close()
        assert events[-1]=='' and ctm_roster._preview_room is None
    finally:
        mod._active,mod._roster_ui,ctm_roster.app,mod.Room.tick=previous
        for k,v in saved.items():
            if v is None:sys.modules.pop(k,None)
            else:sys.modules[k]=v
check_early_session()
mod._roster_ui=ctm_roster
sys.modules['Keys']=Obj(KEY_F6=6,KEY_F9=9)
prior_export=mod.export_hangar
mod.export_hangar=lambda:sys.exit('F9 fired during text entry')
mod.key_down(Obj(key=9,isRepeatedEvent=lambda:False))
mod.export_hangar=prior_export
del sys.modules['Keys']
ctm_roster.show_launcher(mod.toggle_clan)
assert len(views)==1
ctm_roster.hide_launcher()
assert ctm_roster._launcher is None
views[:]=[]
scheduled=[]
bw=sys.modules['BigWorld']
prior_callback=bw.callback
bw.callback=lambda delay,fn:scheduled.append(fn)
mod.lobby_busy=lambda:True
root.action('click','p:2')
assert not views and len(scheduled)==1
mod.lobby_busy=lambda:False
scheduled.pop()()
assert len(views)==1 and len(scheduled)==1
scheduled.pop()()
assert '2' not in root.children and views[0] not in ctm_roster._pending
views[:]=[]
bw.callback=prior_callback
root.action('place','500,30,508,556')
root.action('click','p:2')
root.action('click','p:2')
assert len(views)==1 and not requests
room.published.discard('1')
root.action('click','p:1')
assert len(views)==1 and '1' not in root.children
room.published.add('1')
messages=[]
panel=show_child(views[0], messages)
assert messages[-1]['anchor']==[500,30,508,556]
assert messages[-1]['rowOffset']==84
assert len(requests)==1 and requests[0][0].endswith('/v1/roster')
combined=json.loads(requests[0][-1])
assert combined['vehicles']==['2'] and combined['room']==room.room and '2' in combined['players']
tanks=[dict(name='Demo',kit=str(i),cd=1000+i,level=10 if i!=1 else 9,type='heavyTank',state='ready' if i%2 else 'repair') for i in range(24)]
tanks[0]['art']='GB12_Test'
tanks[2]['art']='G02_Test'
assert ctm_roster.nation_key(tanks[0])=='GB' and ctm_roster.nation_key(tanks[2])=='G'
ranked = [dict(tanks[0],filled=6),dict(tanks[1],filled=6),dict(tanks[3],filled=4),
          dict(tanks[5],filled=0),tanks[7],dict(tanks[9],filled=6)]
assert [t['cd'] for t in sorted(ranked,key=ctm_roster.vehicle_order)]==[1009,1001,1003,1005,1007,1000]
root.poll()
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','config','events','default.json'),'rb') as f:
    profile=json.load(f)
config=profile['columns']
for col in config['items']:
    meta=(profile['metrics'].get(col['id']) or profile['tasks'][col['id']])
    col.update(width=col.get("width",64),label=meta['label'],icon=meta['icon'],bar=col.get('bar',True),format=col.get('format','auto'),size=col.get('size',11),sortable=True,
               visible=dict(dict(roster=True,details=True,web=True),**col.get('visible',{})))
root.set_columns(dict(config,version='1'))
requests[0][1](Obj(responseCode=200,body=json.dumps({'2':dict(version='v0',revision='rev',vehicles=dict(tanks=tanks,revision='rev'),progress=dict(title='Stage',score=dict(metrics=[dict(id='coupons',role='counter',icon='coupon',label=u'Купоны',value=0),dict(role='repeatable',id='GAIN_EXP_PROGRESSIVE:3:1',label='Win',percent=20,value=1,goal=5),
    dict(role='task',id='GAIN_KILLS_PROGRESSIVE:5:1',label='Done',done=True,percent=100),dict(role='task',id='GAIN_WINS_PROGRESSIVE:1:1',label='Unknown')])))})))
assert len(requests)==1
assert root.versions['2']=='v0'
assert root.rows[-1]['bars']==[20,100,-1,-1,-1]
assert all('clock.png' not in cell for row in root.rows for cell in row['cells'])
assert sum(root.rows[-1]['widths'])==516 and not any('shop/vehicles' in c for c in root.rows[-1]['cells'])
long_task=dict(role='task',id='GAIN_DAMAGE_PROGRESSIVE:5:1',label=u'Урон',value=45259,goal=60000,percent=75)
cells,widths,bars=root.roster_progress(dict(score=dict(metrics=[long_task])))
assert '45 259/60 000' in cells[3] and widths==[72,72,64,80,36] and bars==[-1,-1,-1,75,-1]
assert 'slot' not in messages[-1] and all(r['key'].startswith('v:') for r in panel.rows)
assert '1/5' in root.rows[-1]['cells'][2]
root.action('click','tasks:2')
assert [r['bars'] for r in root.rows[-3:]]==[[],[-1,20],[100,-1]]
assert u'Купоны' in root.rows[-2]['cells'][1] and '>0<' in root.rows[-2]['cells'][2]
assert '1 / 5' in root.rows[-2]['cells'][5]
assert u'Опыт' in root.rows[-2]['cells'][4] and u'Готово' in root.rows[-1]['cells'][2]
assert root.rows[-2]['detail']['repeats']==[False,True]
assert u'Осталось 4' in root.rows[-2]['detail']['hints'][1]
assert 'Stage' in root.rows[-3]['cells'][0] and root.rows[-1]['detail']['bottom']
assert root.amount(35126)==u'35 126'
assert root.rows[-4]['toggle'] and root.rows[-4]['opened']
assert not root.rows[1].get('toggle')
before=len(requests)
root.progress['1']=root.progress['2']
root.action('click','tasks:1')
assert root.open_events=={'1','2'}
assert sum('detail' in r for r in root.rows)==6
root.action('click','tasks:1')
assert root.open_events=={'2'} and len(requests)==before
root.action('click','tasks:1')
root.action('click','collapse')
assert not root.open_events and not any('detail' in r for r in root.rows)
root.action('click','tasks:2')
assert len(requests)==before
del root.progress['1']
root.action('click','tasks:2')
panel.last=None
panel.refresh()
assert messages[-1]['choices']['level'][1]['key']=='pick:level:10'
assert messages[-1]['labels'][0]=='X'
assert all('width="27" height="17"' in item['icon'] for item in messages[-1]['choices']['type'])
# The division arrives after an initial slot-only reply. No reopen needed.
original_rules = room.roles['2']['rules']
room.roles['2']=dict(room.roles['2'],rules={})
panel.refresh()
assert len(messages[-1]['choices']['level'])==3
room.roles['2']=dict(room.roles['2'],rules=dict(levels=[10]))
panel.refresh()
assert messages[-1]['labels'][0]=='X' and '23/23' in messages[-1]['title']
room.roles['2']=dict(room.roles['2'],rules=dict(levels=[9]))
panel.refresh()
assert messages[-1]['labels'][0]=='IX' and '1/1' in messages[-1]['title']
room.roles['2']=dict(room.roles['2'],rules=original_rules)
panel.refresh()
assert messages[-1]['choices']['ready'][1]['text']==u'Готовы · 11'
assert any('uk.png' in choice['icon'] for choice in messages[-1]['choices']['nation'])
panel.action('click','pick:type:1')
assert not panel.kinds
panel.action('click','pick:type:0')
panel.action('click','pick:nation:GB')
assert panel.nation=='GB' and messages[-1]['reset'] and '1/23' in messages[-1]['title']
assert [row['key'] for row in panel.rows if row['key']]==['v:2:1000']
panel.action('click','reset')
assert not panel.nation and not messages[-1]['reset']
assert len(messages[-1]['choices']['level'])==2 and len(messages[-1]['choices']['type'])==5
assert len(panel.rows)==15 and u'23/23' in messages[-1]['title']
panel.action('click','pick:ready:ready')
assert u'11/23' in messages[-1]['title'] and not messages[-1]['limit']
assert len(panel.rows)==11
panel.action('click','reset')
panel.action('scroll','8')
assert panel.offset>0
panel.action('scroll','0')
panel.action('click','pick:level:10')
assert panel.level==10
panel.action('click','pick:type:0')
assert panel.kinds=={0}
root.action('click','p:2')
assert front==views and panel.level==10 and panel.kinds=={0}
assert len(requests)==1
panel.action('click','v:2:1005')
def expanded():
    rows = panel.rows
    for full,delta in zip(rows,messages[-1]['rows']):
        assert delta['dirty'] is ('cells' in delta)
        assert delta==full or delta==dict(key=full['key'],height=full['height'],dirty=False)
    for r in rows:
        if r['rects']:
            assert len(r['rects'])==len(r['cells'])
            assert all(x>=0 and x+w<=516 and y>=0 and y+h<=r['height'] for x,y,w,h in r['rects'])
        else:
            assert len(r['widths'])==len(r['cells']) and sum(r['widths'])==516
    keys = [r['key'] for r in rows]
    return rows[keys.index('v:2:1005')+1]
assert u'Загрузка' in expanded()['cells'][0]
demo_crew=[commander,person(u'Наводчик',100,[(u'Маскировка',75)]),person(u'Механик-водитель'),person(u'Заряжающий',100,[(u'Ремонт',100)]),dict(filled=False)]
def answer_kits(codes):
    root.poll()
    assert json.loads(requests[-1][-1])['kits']=={'2':codes}
    cards={str(cd):dict(cd=cd,age=0,body='Demo',crew=demo_crew,snapshot=True,setup=card['setup']) for cd in codes}
    answer(-1,**{'2':dict(version='v0',revision='rev',kits=cards)})
answer_kits([1005])
assert root.rows[-1]['bars']==[20,100,-1,-1,-1]
assert any(r.get('dirty')==False for r in messages[-1]['rows'])
assert expanded()['height']==142 and sum(r['height']+1 for r in messages[-1]['rows'])<=390
assert any('width="34" height="34"' in cell for cell in expanded()['cells'])
assert expanded()['key']=='kit:2:1005' and len(expanded()['slots'])==10
text=u''.join(expanded()['cells'])
for fragment in ['roles/30x30/commander.png','medium/repair.png','89%']:
    assert fragment in text
for fragment in [u'Экипаж','4/5',u'Командир',u'Наводчик',u'Место 5 свободно',u'Без навыков']:
    assert fragment not in text
assert expanded()['filled']==[True,True,True,True,False] and '100%' not in text
for i,cell in enumerate(expanded()['cells']):
    if '89%' in cell or '75%' in cell:
        icon,label=expanded()['rects'][i-1:i+1]
        assert icon[0]+icon[2]==label[0] and icon[1]==label[1]
assert 'tips' not in expanded() and panel.level==10
before=len(requests)
panel.action('pointer','in')
assert panel.pointer_inside
panel.action('pointer','out')
assert not panel.pointer_inside and len(requests)==before
panel.action('click','v:2:1005')
assert not any(r['key'].startswith('kit:') for r in messages[-1]['rows'])
assert 1005 in panel.kits and room.names['2'][1]==701
# Two simultaneous expansions share a single request.
assert all(u'Готов' in row['cells'][-1] for row in panel.rows if int(row['key'].split(':')[-1])%2)
collapsed_height=messages[-1]['totalHeight']
pair=[r['key'] for r in panel.rows][3:5]
num=len(requests)
for key in pair:
    panel.action('click',key)
answer_kits([int(k.split(':')[-1]) for k in pair])
assert len(requests)==num+1
root.poll()
assert len(requests)==num+1
assert len([r for r in panel.rows if r['key'].startswith('kit:') and r['rects']])==2, (pair, panel.details,panel.offset,[(r['key'],r['height']) for r in panel.rows])
assert sum(r['height']+1 for r in panel.rows)<=390
assert messages[-1]['totalHeight']==collapsed_height+2*(142+1)
panel.action('scroll','0')
assert messages[-1]['totalHeight']==collapsed_height+286
panel.action('click','collapse')
assert not panel.details and messages[-1]['totalHeight']==collapsed_height
for key in pair:
    panel.action('click',key)
assert len(requests)==num+1
panel.action('scroll','0')
panel.action('click','down')
assert panel.offset==1
panel.action('click','up')
assert panel.offset==0
panel.action('click','pick:ready:ready')
assert panel.details=={int(k.split(':')[-1]) for k in pair}
panel.action('click','pick:ready:')
panel.action('click',pair[0])
assert panel.details=={int(pair[1].split(':')[-1])}
panel.action('click',pair[1])
bottom=messages[-1]['rows'][-1]['key']
assert bottom.startswith('v:')
panel.action('click',bottom)
assert messages[-1]['rows'][-2]['key']==bottom
assert messages[-1]['rows'][-1]['key']=='kit:'+bottom[2:]
panel.action('click','pick:ready:issues')
bottom_cd=int(bottom.rsplit(':',1)[1])
assert panel.details==({bottom_cd} if bottom_cd%2==0 else set())
root.action('click','p:1')
second=[]
another=show_child(views[-1],second)
answer(3,tanks=tanks,revision='other')
assert len(requests)==4 and len(root.children)==2 and views[0]!=views[1]
assert 'slot' not in second[-1] and another.status=='' and panel.status=='issues'
room.roles['2']=dict(room.roles['2'],cd=1000,rules=dict(levels=[10],slot=[1000,1001,1002],blocked=[1002]))
root.refresh()
vehicle_rows=[r['key'] for r in panel.rows if r['key'].startswith('v:')]
assert vehicle_rows==['v:2:1000'] and panel.rows[0]['chosen']
# No background loadout requests. Equipment and supplies appear only on demand.
root.next_check=0
root.poll()
assert len(requests)==5 and requests[4][0].endswith('/v1/roster')
assert set(json.loads(requests[4][-1])['players'])=={'1','2'}
root.poll()
assert len(requests)==5
assert u'Ремонт' in panel.rows[0]['cells'][-1]
assert 'tips' not in panel.rows[0] and 'userStatus/small/' in panel.rows[0]['cells'][1]
cells,rects,slots,filled=ctm_roster.kit_summary(mod,dict(setup=dict(
    optDevices=[dict(name='Rammer',icon='rammer',variant='exp3')],
    shells=[dict(name='AP',icon='ARMOR_PIERCING',count=39)],
    battleBoosters=[dict(name='Cover',icon='naturalCover')],
    consumables=[dict(name='Repair',icon='repairkit')])),[])
wins=dict(score=dict(metrics=[dict(role='task',icon='flag',label=u'Победы',percent=15,value=3,goal=20)]))
saved_columns=root.columns
custom=dict(config,version='abc',items=[
    dict(config['items'][4],width=100,format='percent'),
    dict(config['items'][0],id='coupons',label=u'Купоны',icon='coupon',width=100,format='value',bar=False),
    dict(config['items'][3],width=124)])
root.columns=ctm_roster.RosterColumns(custom)
labels,icons=root.sort_headers()
assert labels==[u'Игрок',u'Награды',u'Купоны',u'Урон'] and 'buttons/Players.png' in icons[0]
assert 'outline/reward.png' in icons[1] and 'frontline_coupon.png' in icons[2]
task_cells,task_widths,task_bars=root.roster_progress(dict(score=dict(metrics=[
    long_task,dict(id='coupons',value=0),dict(id='rewards',percent=83,value=5,goal=6)])))
assert '83%' in task_cells[0] and '>0<' in task_cells[1] and '45 259/60 000' in task_cells[2]
assert task_widths==[100,100,124] and task_bars==[83,-1,75]
assert root.columns.flash['bars']==[True,False,True] and root.columns.flash['auto']==[False,False,True]
root.columns=saved_columns
assert 'missions/icons/icon_flag.png' in root.sort_headers()[1][3]
assert 'missions/icons/icon_flag.png' in panel.event_rows(wins)[1][1][0][0]

def check_kit_spacing(slots):
    assert slots[0][0]==2 and slots[-1][0]+slots[-1][1]==514
    for i in range(1,len(slots)):
        x,w=slots[i-1]
        assert slots[i][0]-x-w==(10 if i in (3,4,len(slots)-3) else 0)
assert len(slots)==10
check_kit_spacing(slots)
assert 'rammer.png' in cells[0] and 'exp3.png' in cells[1] and u'—' in cells[2]
for pos,icon in [(3,'camouflageBattleBooster.png'),(4,'ARMOR_PIERCING.png'),(7,'repairkit.png')]:
    assert any(icon in c and r[0]==slots[pos][0] for c,r in zip(cells,rects))
assert '39' in cells[6] and not filled
assert rects[0]==[slots[0][0],1,slots[0][1],40]
assert rects[1]==[slots[0][0]+3,0,18,18]
for variant in mod.VARIANTS:
    for count in (3,6):
        normal=dict(icon='rammer')
        setup=dict(optDevices=[normal,dict(normal,variant=variant),normal],
                   shells=[dict(icon='ARMOR_PIERCING',count=1)]*count)
        icons,boxes,positions,_=ctm_roster.kit_summary(mod,dict(setup=setup),[])
        assert icons[0]==icons[1]==icons[3] and variant+'.png' in icons[2]
        assert boxes[2]==[positions[1][0]+3,0,18,18]
        for i,k in enumerate((0,1,3)):
            x,w=positions[i]
            assert boxes[k]==[x,1,w,40]
large_card=dict(body='Demo',crew=[person(u'Заряжающий',100,[(u'Ремонт',100)]*12)]*8,setup=dict(shells=[dict(name='AP',icon='ARMOR_PIERCING',count=25)]*6))
preview_grid=ctm_roster.preview_grid(mod,('Test',1,True,'Tank',large_card['setup'],False,False,large_card['crew']))
height,members=panel.kit_data(large_card)
cells,rects,slots,filled=ctm_roster.kit_summary(mod,large_card,members)
for ready,crew in [(False,large_card['crew']),(True,None)]:
    compact=ctm_roster.preview_grid(mod,('Test',1,ready,'Tank',large_card['setup'],False,False,crew))
    assert compact['height']==ctm_roster.KIT_STRIP and not compact['filled']
    assert compact['slots']==slots
assert ctm_roster.preview_grid(mod,('Test',None,False,'Empty',None,False,False,None)) is None
assert preview_grid['height']==height and preview_grid['cells']==cells and preview_grid['rects']==rects
assert preview_grid['filled']==filled and preview_grid['slots']==slots
assert len(slots)==13 and height+26<=390
check_kit_spacing(slots)
assert all(x>=0 and x+w<=516 and y>=0 and y+h<=height for x,y,w,h in rects)
answer(4,**{'2':dict(version='v1',revision='rev',progress=dict(dates='18.12.2026',score=dict(locked=True,metrics=[dict(role='summary',id='rewards',percent=83,value=5,goal=6,label='Rewards')])))})
assert panel.rows[0]['key'].startswith('v:') and root.rows[-1]['bars'][-1]==83 and '5/6' in root.rows[-1]['cells'][-2]
assert len(requests)==5
root.next_check=0
root.poll()
assert json.loads(requests[-1][-1])['players']['2']=='v1'
answer(-1,**{'2':dict(version='v2',revision='updated')})
assert requests[-1][0].endswith('/v1/roster') and len(requests)==7
assert json.loads(requests[-1][-1])['vehicles']==['2']
# A slow garage reply cannot overwrite a more recent roster or event.
old=len(requests)-1
root.next_check=0
root.poll()
answer(-1,**{'2':dict(version='v3',revision='new',progress=dict(score=dict(metrics=[dict(role='counter',value=6,label='Balance')])))})
answer(old,tanks=tanks,revision='updated')
assert panel.revision=='rev' and panel.loading
answer(-1,tanks=[dict(t,kit='new') if t['cd']==1005 else t for t in tanks],revision='new')
assert root.progress['2']['score']['metrics'][0]['value']==6 and panel.revision=='new'
assert 1005 not in panel.kits and all(int(k.split(':')[-1]) in panel.kits for k in pair)
panel.store_kits([1000],None)
assert u'Ошибка загрузки' in panel.kits[1000][1]
panel.store_kits([1000],{})
assert u'Комплектация не передана' in panel.kits[1000][1]
# A single callback merges visible kits across independent garage windows.
panel.kits.pop(1000)
callbacks=[]
sys.modules['BigWorld'].callback=lambda delay,f:callbacks.append(f)
root.queued=False
before=len(requests)
panel.action('click','v:2:1000')
another.action('click','v:1:1005')
assert len(callbacks)==1 and len(requests)==before
callbacks.pop()()
assert len(requests)==before+1 and json.loads(requests[-1][-1])['kits']=={'1':[1005],'2':[1000]}
def kit_result(version,rev,cd):
    return dict(version=version,revision=rev,kits={str(cd):dict(cd=cd,age=0,body='Demo',crew=demo_crew,setup=card['setup'])})
answer(-1,**{'1':kit_result('other-v','other',1005),'2':kit_result('v3','new',1000)})
assert panel.kits[1000][1]['cd']==1000 and another.kits[1005][1]['cd']==1005
assert root.progress['2']['score']['metrics'][0]['value']==6
for window,cd in ((panel,1000),(another,1005)):
    expires,detail=window.kits[cd]
    window.kits[cd]=(expires-30,detail)
root.poll()
assert len(requests)==before+1
sys.modules['BigWorld'].callback=lambda *a:1
panel.action('click','v:2:1000')
panel.action('click','reset')
panel.kinds={0,1}
assert len(panel.filtered(tanks[:1]+[dict(tanks[1],type='mediumTank'),dict(tanks[2],type='lightTank')]))==2
root.close()
assert not root.children and not another.view and not panel.view
room=active_team
mod._roster_ui=ctm_roster
def member(pid,name,online):
    return Obj(getID=lambda:pid,getName=lambda:name,isOnline=lambda:online)
sys.modules.setdefault('gui.clans',Obj(__path__=[]))
sys.modules['gui.clans.clan_cache']=Obj(g_clanCache=Obj(clanAbbrev='[DEMO]',clanMembers=[
    member(1,'Alpha',True),member(2,'Alpha2',True),member(3,'Beta',True),member(4,'Gamma',False),member(5,'Delta',True)]))
def check_room_description():
    mocks = {
        'gui.prb_control.settings':Obj(PREBATTLE_SETTING_NAME=Obj(ARENA_TYPE_ID='arena',EXTRA_DATA='extra',START_TIME='start',SWITCH_TEAMS='switchBattleTeams',WINNER_IF_DRAW='winnerIfDraw')),
        'gui.shared.utils.functions':Obj(getArenaShortName=lambda arena:u'Прохоровка'),
        'gui.prb_control':Obj(formatters=Obj(getPrebattleSessionName=lambda d:u'Бой за провинцию Солёная',
            getPrebattleOpponents=lambda d:('[DEMO] test','[TEST] test'))),
        'constants':Obj(QUEUE_TYPE=Obj(RANDOMS=1))}
    saved = dict(sys.modules)
    sys.modules.update(mocks)
    try:
        settings=dict(arena=1,extra=dict(front_level=10),start=1797619518,switchBattleTeams=True)
        props=Obj(teamsPositions=(2,1,2))
        entity=Obj(getSettings=lambda:settings,getProps=lambda:props,
                   getQueueType=lambda:1,getPlayerTeam=lambda:1)
        assert mod.room_description(entity,'special',())==dict(title=u'Солёная',opponent='TEST',map=u'Прохоровка',
                level=10,startTime=1797619518,side='attack')
        assert mod.room_description(entity,'train',())==dict(map=u'Прохоровка')
        assert mod.room_description(entity,'squad',())==dict(title=u'Случайный бой')
        assert mod.room_description(entity,'fort',(8,))==dict(level=8)
        # No window, description formatter, map or localized session data.
        settings.clear()
        settings['switchBattleTeams']=True
        for positions,team,expected in [((2,2,1),1,'defence'),((2,2,1),2,'attack'),
                ((1,1,2),1,'defence'),({0:1,1:2,2:1},1,'attack'),((0,1,2),1,None),
                ((1,0,2),1,None),((1,1,2),0,None),((2,),1,None),(None,1,None)]:
            props.teamsPositions=positions
            entity.getPlayerTeam=lambda:team
            assert mod.room_description(entity,'special',()).get('side')==expected
        props.teamsPositions=(1,1,2)
        settings.update(switchBattleTeams=False,winnerIfDraw=1)
        assert mod.room_description(entity,'special',())=={}
        settings['extra']=dict(front_level=10,opponents={'1':dict(id=11),'2':dict(id=22)})
        assert ctm_rooms.special_side(entity,settings)=='defence'
        entity.getPlayerTeam=lambda:0
        sys.modules['gui.clans.clan_cache']=Obj(g_clanCache=Obj(clanDBID=22))
        assert ctm_rooms.special_side(entity,settings)=='attack'
        settings['winnerIfDraw']=2
        assert ctm_rooms.special_side(entity,settings)=='defence'
        settings['winnerIfDraw']=0
        assert ctm_rooms.special_side(entity,settings)=='attack'
        sys.modules['gui.clans.clan_cache'].g_clanCache.clanDBID=11
        assert ctm_rooms.special_side(entity,settings)=='defence'
        sys.modules['gui.clans.clan_cache'].g_clanCache.clanDBID=22
        settings.update(winnerIfDraw=1,switchBattleTeams=True)
        props.teamsPositions=(1,2,1)
        assert ctm_rooms.special_side(entity,settings)=='defence'
        props.teamsPositions=None
        assert ctm_rooms.special_side(entity,settings)=='attack'
        settings['extra']['opponents'].pop('1')
        assert ctm_rooms.special_side(entity,settings) is None
        sys.modules['gui.clans.clan_cache']=saved['gui.clans.clan_cache']
    finally:
        for name in mocks:
            sys.modules.pop(name,None)
            if name in saved:
                sys.modules[name]=saved[name]
check_room_description()
directory=mod._directory=mod.ClanRoom()
directory.members()
contacts=directory.panel
contacts.view=Obj(flashObject=Obj(as_setPanel=frames.append),destroy=lambda:None)
public=next(k for k,v in directory.public.items() if v=='5')
directory.presence=dict(rooms=[dict(kind='squad',id='84',members=[public,'foreign'])],ids=[public])
directory.group_members()
contacts.refresh()
assert frames[-1]['directory'] and contacts.active()
assert all(row['dirty'] is True and row['cells'] for row in frames[-1]['rows'])
assert frames[-1]['title']==u'Игроки  ·  DEMO'
assert [r['key'] for r in contacts.rows]==['set:special:52','p:1','set:queue:special:52','p:2','set:squad:84','p:5','set:online','set:offline']
assert [r['opened'] for r in contacts.rows if r['key'].startswith('set:')]==[True,True,True,False,False]
saved_roles=room.roles
room.roles={'1':dict(group='main',slot=4,commander=True),'2':dict(group='main',slot=0)}
directory.group_members()
contacts.refresh()
assert [r['key'] for r in contacts.rows][1:3]==['p:2','p:1']
contacts.columns=ctm_roster.RosterColumns(dict(config,version='1'))
contacts.progress['2']=dict(score=dict(metrics=[dict(id='GAIN_EXP_PROGRESSIVE:1:1',role='task',label=u'Опыт',value=20,goal=100)]))
contacts.progress['1']=dict(score=dict(metrics=[dict(id='GAIN_EXP_PROGRESSIVE:2:1',role='task',label=u'Опыт',value=40,goal=500)]))
normal=[r['key'] for r in contacts.rows]
for expected in (['p:2','p:1'],['p:1','p:2'],normal[1:3]):
    contacts.action('click','sort:1')
    assert [r['key'] for r in contacts.rows][1:3]==expected
assert contacts.sort_column==-1
room.roles=saved_roles
directory.group_members()
contacts.action('click','sort:1')
assert [r['key'] for r in contacts.rows][1:4]==['p:1','set:queue:special:52','p:2']
contacts.action('click','set:queue:special:52')
assert 'p:2' not in [r['key'] for r in contacts.rows] and contacts.rows[1]['key']=='p:1'
contacts.action('click','set:queue:special:52')
contacts.action('click','sort:1')
contacts.action('click','sort:1')
contacts.progress.clear()
directory.roles['3']=dict(team=('fort','12'))
assert [key for key,_ in contacts.directory_entries(sorted(directory.names))][:4]==['set:special:52','p:1','set:queue:special:52','p:2']
directory.group_members()
directory.presence['rooms'][0]['description']=dict(title=u'Случайный бой',level=10)
directory.group_members()
contacts.action('click','set:online')
squad_header=next(row for row in contacts.rows if row['key']=='set:squad:84')
assert u'Случайный бой' in squad_header['hint'] and u'№84' in squad_header['hint']
assert '>X<' in squad_header['cells'][-1]
team=('special','16944171')
directory.descriptions[team]=dict(title=u'Жешарт',map=u'Редшир',side='defence',opponent='_SV_R',level=10,startTime=1797625816)
cells,boxes,hint=contacts.team_header(team,(7,3))
assert len(cells)==len(boxes)==14 and all(x+w<=516 and y+h<=35 for x,y,w,h in boxes)
assert all(word in u''.join(cells) for word in (u'Оборона',u'Жешарт',u'Редшир','[_SV_R]',u'В составе: 7',u'Провинция'))
assert u'№16944171' in hint and u'№' not in u''.join(cells)
del directory.descriptions[team]
cells,boxes,hint=contacts.team_header(team,(7,0))
assert u'№16944171' in cells[-1]
def contact(pid):
    return next(row for row in contacts.rows if row['key']=='p:'+pid)
assert contacts.rows[0]['opened'] and not contacts.rows[-1]['opened']
assert 'small/online.png' in contact('5')['cells'][0]
assert all('tankSand.png' not in cell for row in contacts.rows for cell in row['cells'])
assert [r['key'] for r in contacts.rows if r['own']]==['p:'+directory.player]
assert all(u'›' not in row['cells'][1] for row in contacts.rows)
contacts.refresh(reload_icons=True)
assert frames[-1]['reloadIcons'] and all(row['dirty'] is True for row in frames[-1]['rows'])
assert contact('5')['widths'][:2]==[22,150] and contact('5')['left']==1
assert mod.BRIGHT in contact('5')['cells'][1] and mod.BRIGHT in contact('3')['cells'][1]
assert '#87B580' in contact('2')['cells'][1]
directory.presence['rooms'][0]['roster']={public:dict(group='reserve')}
directory.group_members()
contacts.refresh()
assert contact('5')['reserve'] and not contacts.rows[0]['reserve']
assert contact('5')['widths'][:2]==[22,150]
assert all('clock.png' not in cell for cell in contact('5')['cells'])
directory.presence['rooms'][0]['roster'][public]['group']='main'
directory.group_members()
contacts.refresh()
assert not contact('5')['reserve']
directory.busy.add('5')
directory.presence['players']={public:{}}
directory.group_members()
contacts.refresh()
assert 'small/busy.png' in contact('5')['cells'][0] and '#87B580' in contact('5')['cells'][1]
directory.presence['players']={}
directory.group_members()
contacts.refresh()
assert mod.BRIGHT in contact('5')['cells'][1]
assert [r['key'] for r in contacts.rows]==['set:special:52','p:1','set:queue:special:52','p:2','set:squad:84','p:5','set:online','p:3','set:offline'],[r['key'] for r in contacts.rows]
contacts.action('click','set:squad:84')
assert 'p:5' not in [r['key'] for r in contacts.rows]
contacts.action('click','set:offline')
assert contacts.rows[-1]['key']=='p:4' and 'small/offline.png' in contacts.rows[-1]['cells'][0]
contacts.action('click','set:offline')
assert 'p:4' not in [r['key'] for r in contacts.rows]
contacts.action('click','set:squad:84')
# Check separate dimensions for the wide directory and the garage.
original_names = directory.names
directory.names = dict(original_names)
directory.names.update({str(i):('Player_%03d'%i,None,True) for i in range(10,110)})
contacts.refresh()
def check_frame(rows,wide=True):
    assert len(rows)<=(19 if wide else 15)
    assert 8+(27 if wide else 36)+sum(r['height']+1 for r in rows)+32<=466
    assert all(len(r['rects'])==len(r['cells']) if r['rects'] else sum(r['widths'])==516 and len(r['widths'])==len(r['cells']) for r in rows)
check_frame(contacts.rows)
assert len(contacts.rows)==18
last_player=contacts.rows[-1]['key'][2:]
contacts.progress[last_player]=dict(score=dict(metrics=[dict(role='task',label='test',percent=0,value=0,goal=60000)]*4))
contacts.action('click','tasks:'+last_player)
assert contacts.rows[-1]['bars']==[0,0]
check_frame(contacts.rows)
contacts.action('click','tasks:'+last_player)
contacts.action('scroll','20')
check_frame(contacts.rows)
check_frame(panel.rows,False)
all_nations=[dict(tanks[0],nation=k) for k in ctm_roster.NATIONS if k]
contacts.filtered(all_nations)
for opts in contacts.filters.values():
    assert 40+len(opts)*min(26,360//len(opts))+8<=408
directory.published.add('109')
contacts.offset=0
contacts.last=None
contacts.refresh()
keys=[r['key'] for r in contacts.rows]
assert keys[keys.index('set:online')+1]=='p:109'
directory.names=original_names
contacts.refresh()
contacts.action('click','sort:4')
assert contacts.sort_column==4
contacts.next_check=0
contacts.poll()
assert json.loads(requests[-1][-1])==dict(room='hangar',players={'5':''})
requests.pop()[1](Obj(responseCode=200,body=json.dumps({'5':dict(version='v1',revision='rev',progress=dict(score=dict(locked=True,metrics=[dict(id='GAIN_DAMAGE_PROGRESSIVE:2:1',role='task',percent=0,value=0,goal=60000)])))})))
contacts.set_columns(custom)
contacts.refresh()
assert contacts.columns.version=='abc' and contact('5')['widths']==[22,150,100,100,124,20]
assert contacts.sort_column==3 and contacts.reverse_sort
contacts.action('click','sort:4')
assert contacts.sort_column==3
contacts.action('click','sort:3')
contacts.action('click','sort:3')
assert any('0/60 000' in cell for r in contacts.rows for cell in r['cells'])
check_frame(contacts.rows)
directory.presence['players']={public:dict(room=dict(kind='squad',id='84'),rules=dict(levels=[10],slot=[1005],blocked=[]))}
directory.group_members()
child=contacts.children['5']=ctm_roster.Panel(mod,directory,contacts,'5')
child.view=Obj(flashObject=Obj(as_setPanel=frames.append),destroy=lambda:None)
child.tanks=tanks
contacts.refresh()
assert [r['key'] for r in child.rows]==['v:5:1005']
assert child.rows[0]['dirty'] is True and child.rows[0]['cells']
child.action('pointer','in')
assert mod.over_garage()
child.action('pointer','out')
assert not mod.over_garage()
directory.presence['players']={'foreign':dict(room=dict(kind='squad',id='84'),rules=dict(levels=[9],slot=[1005],blocked=[1000]))}
directory.group_members()
contacts.refresh()
assert len(child.rows)==1 and child.rows[0]['key'].startswith('v:5:')
assert directory.roles['5']['rules']==dict(levels=[9])
# A remote special battle can have a description before personal rules arrive.
directory.presence=dict(ids=[public],rooms=[dict(kind='special',id='301',members=[public],description=dict(level=9))])
directory.group_members()
contacts.refresh()
assert directory.roles['5']['rules']==dict(levels=[9]) and len(child.matches)==1
# A broad report must not override a fixed battle tier, even in reserve.
directory.presence['players']={public:dict(room=dict(kind='special',id='301'),rules=dict(levels=[9,10],blocked=[1000]))}
directory.group_members()
contacts.refresh()
assert directory.roles['5']['rules']==dict(levels=[9],blocked=[1000]) and len(child.matches)==1
old_player=sys.modules['BigWorld'].player
sys.modules['BigWorld'].player=lambda:Obj(prebattleAutoInvites={301:dict(isValid=True,description=dict(front_level=10))})
del directory.presence['rooms'][0]['description']
directory.group_members()
contacts.refresh()
assert len(child.matches)==22 and all(t['level']==10 for t in child.matches)
sys.modules['BigWorld'].player=old_player
directory.presence.pop('players')
directory.group_members()
contacts.refresh()
assert child.single_level==10 and len(child.matches)==23
directory.presence['rooms'][0]['id']='302'
directory.group_members()
contacts.refresh()
assert not directory.roles['5']['rules'] and len(child.matches)==24
directory.presence=dict(ids=[public])
directory.group_members()
contacts.refresh()
assert len(child.rows)==15
child.revision='same'
child.close()
count_before=len(requests)
contacts.open_player('5')
reopened=show_child(views[-1],frames)
assert len(requests)==count_before and reopened.revision=='same' and len(reopened.rows)==15
assert frames[-1]['position']==[]
reopened.close()
assert contacts.active()
# Delta replies preserve the omitted sections and only invalidate actual changes.
directory.names['5']=('Delta',None,False)
directory.next_presence=time.time()+6
directory.members()
assert '5' in directory.arrivals and directory.next_presence==0
contacts.next_check=time.time()+60
directory.presence=dict(cursor='A',ids=[public],players={},rooms=[])
directory.request_presence()
assert 'since=A' in requests[-1][0]
requests.pop()[1](Obj(responseCode=200,body=json.dumps(dict(cursor='B',players={public:dict(cd=123)}))))
assert '5' in directory.signals and contacts.next_check==0
assert '#87B580' in next(row['cells'][1] for row in contacts.rows if row['key']=='p:5')
assert directory.presence['ids']==[public] and directory.presence['players'][public]['cd']==123
count_before=len(frames)
directory.request_presence()
requests.pop()[1](Obj(responseCode=200,body=json.dumps(dict(cursor='B'))))
assert len(frames)==count_before
contacts.next_check=time.time()+60
contacts.versions['5']='before'
directory.published.add('3')
directory.request_presence()
requests.pop()[1](Obj(responseCode=200,body=json.dumps(dict(cursor='C',progress=[public]))))
assert json.loads(requests[-1][-1])==dict(room='hangar',players={'5':'before'})
contacts.sort_key='rewards'
only_damage=dict(config,version='def',items=[dict(config['items'][3],width=324)])
requests.pop()[1](Obj(responseCode=200,body=json.dumps({'5':dict(version='after',revision='rev',progress=dict(score=dict(metrics=[dict(id='GAIN_DAMAGE_PROGRESSIVE:2:1',role='task',percent=0,value=42,goal=60000)])))})))
directory.request_presence()
requests.pop()[1](Obj(responseCode=200,body=json.dumps(dict(cursor='D',columns=only_damage))))
assert contacts.sort_column==-1 and contacts.columns.ids==['GAIN_DAMAGE_PROGRESSIVE']
assert any('42/60 000' in cell for r in contacts.rows for cell in r['cells'])
assert contacts.next_check>time.time()+50
assert contacts.active()
contacts.next_check=0
contacts.poll()
requests.pop()[1](Obj(responseCode=503,body=''))
assert contacts.retry_delay==6 and u'Нет связи' in frames[-1]['title']
assert '42/60 000' in u''.join(contact('5')['cells'])
contacts.next_check=0
contacts.poll()
requests.pop()[1](Obj(responseCode=200,body='{}'))
assert contacts.retry_delay==3 and u'Нет связи' not in frames[-1]['title']
hidden=dict(only_damage['items'][0],sortable=False,visible=dict(roster=True,details=False,web=True))
contacts.set_columns(dict(only_damage,version='ef',items=[hidden]))
contacts.action('click','sort:1')
assert contacts.sort_key is None and len(contacts.event_rows(contacts.progress['5']))==1
contacts.detach()
assert mod._directory is None and directory.panel is None
mod._roster_ui=None
assert not hasattr(room,'panel')
assert not root.children and not another.view and not panel.view
ctm_roster.app=old_app
ctm_roster._registered=False
answer(-1,tanks=tanks)
assert panel.tanks is None and closed==[True]
sys.modules['BigWorld'].fetchURL=fetch
mod._active=mod._base=None
print 'Client simulation OK'
old_inventory = mod.inventory
mod.inventory = lambda: {1:Obj(intCD=1,level=10,descriptor=1,shells=Obj(installed=Obj(getItems=lambda:[]))),
                         2:Obj(intCD=2,level=9,descriptor=2,shells=Obj(installed=Obj(getItems=lambda:[])))}
sys.modules['prebattle_shared'] = Obj(isVehicleValid=lambda desc, ammo, limits:(desc!=1,None))
class TeamLimits(object):
    def __getitem__(self,key):
        return {'level':(9,10),'classLevel':{}}[key]

assert mod.team_levels(dict(level=(10,10),classLevel={'lightTank':(8,9)}))==[8,9,10]
rule_entity = Obj(getTeamLimits=TeamLimits, getRosterSettings=lambda:Obj(getLevelsRange=lambda:[10]),
                  getSlotFilters=lambda:{3:dict(vehicle_cds=[1])},getPlayerInfo=lambda:Obj(slotIdx=3),
                  _vehicleStateCondition=lambda v:v.intCD!=2)
for mode in ('train','special'):
    assert mod.room_rules(rule_entity,mode)==dict(levels=[9,10],slot=[],blocked=[1])
assert mod.room_rules(rule_entity,'fort')==dict(levels=[10],slot=[1],blocked=[])
assert mod.room_rules(rule_entity,'squad')['blocked']==[2]
sys.modules['skeletons.gui.game_control']=Obj(IComp7Controller=object)
sys.modules['helpers'].dependency=Obj(instance=lambda _:Obj(getModeSettings=lambda:Obj(levels=[10],forbiddenClassTags=[],forbiddenVehTypes=[])))
assert mod.room_rules(rule_entity,'comp7')['levels']==[10]
sys.modules['helpers'].dependency=None
mod.inventory=old_inventory


import shutil
import tempfile
cwd = os.getcwd()
sandbox = tempfile.mkdtemp()
try:
    os.chdir(sandbox)
    os.makedirs('mods/configs')
    mod.inventory = lambda: dict.fromkeys(range(8), tank)
    updates = []
    sys.modules['gui'].SystemMessages = Obj(pushMessage=lambda s: updates.append(s.decode('utf8')))
    sys.modules['BigWorld'].callback = lambda delay, f: f()
    mod._publishing=False
    mod.export_hangar()
    assert not os.path.exists('mods/configs/clan_cards_hangar.json')
    mod._base = mod.server_base(sys.argv[1])
    mod._publishing = True
    def check_chunks():
        import zlib,base64
        world=sys.modules['BigWorld']
        before=(world.callback,world.fetchURL)
        sent,work=[],[]
        try:
            world.callback=lambda delay,fn:work.append(fn)
            world.fetchURL=lambda *args:sent.append(args[-1])
            raw='data'*100000
            mod.post_snapshot('/v1/hangars',raw,lambda r:None,20)
            assert not sent and work
            while work:work.pop(0)()
            assert len(sent)==1 and zlib.decompress(base64.b64decode(sent.pop()))==raw
            mod.post_snapshot('/v1/hangars',raw,lambda r:None,20)
            mod._epoch+=1
            work.pop(0)()
            assert not work and not sent
        finally:
            world.callback,world.fetchURL=before
    check_chunks()
    sys.modules['gui.clans'] = Obj(__path__=[])
    sys.modules['gui.clans.clan_cache'] = Obj(g_clanCache=Obj(clanAbbrev='[DEMO]'))
    sys.modules['BigWorld'].player = lambda: Obj(name='Player_2')
    mod.inventory = lambda: {tank.intCD: tank}
    mod.export_hangar(False)
    helpers=Obj(CLAN_SEASON_PROGRESS_PREFIX='clan_season_progress_26_2',
        isClanSeasonProgressQuest=lambda k:k.startswith('reward'),isClanSeasonQuest=lambda k:k.startswith('task'),
        getClanSeasonProgressLevel=lambda:5)
    settings=Obj(getSprintNumber=lambda:5,getVisibleStartDate=lambda:1700000000,getVisibleEndDate=lambda:1701000000)
    rewards=[Obj(getID=lambda:'reward') for i in range(6)]
    event=mod.clan_event(rewards,settings,helpers,1699999999)
    assert event['start']==1700000000 and event['stage']==5 and event['level']==dict(value=5,goal=6)
    assert not mod.clan_event(rewards,settings,helpers,1701000000)
    planned=dict(status='PLANNED', tasks=[dict(condition_type='GAIN_WINS_PROGRESSIVE',target_value=20)])
    active=dict(status='ACTIVE', tasks=[dict(condition_type='GAIN_EXP_PROGRESSIVE', target_value=5000,
                frequency=1, progress=dict(current_value=321)), dict(condition_type='OTHER',target_value=5)])
    assert mod.quest_fields(dict(quest_set=[active],token='PRIVATE',account_id=3,other=dict(balance=1)))==dict(quest_set=[active])
    assert mod.quest_fields(dict(missions=[dict(state='ACTIVE',token='PRIVATE',profile=dict(id=5),description='WORDS',objectives=[dict(kind='CAP',limit=10,progress=dict(new_counter=4))])]))==dict(missions=[dict(state='ACTIVE',objectives=[dict(kind='CAP',limit=10,progress=dict(new_counter=4))])])
    requests={}
    callbacks=[]
    sys.modules['BigWorld'].callback=lambda delay,f:callbacks.append(f)
    def read_api(cb,path,get_data,method):
        assert method=='GET' and get_data=={}
        requests[path]=cb
    source=Obj(_request_data=read_api)
    mod.request_progress(event,source)
    requests['/wgshevents/account/stats'](dict(coupons=0),200,None,{})
    requests['/wgshevents/personal_progress/quests'](dict(quest_set=[planned,active]),200,None,{})
    callbacks[0]()
    sys.modules['BigWorld'].callback=lambda delay,f:f()
    report = json.load(urllib2.urlopen(mod._base+'/api/progress?clan=DEMO'))
    assert report['event']['title']==u'Этап 5' and len(report['scores'])==1
    score=report['scores'].values()[0]
    rewards,balance,xp,unknown=score['metrics']
    assert rewards['role']=='summary' and rewards['value']==5 and rewards['goal']==6
    assert balance['value']==0 and balance['goal'] is None and not score['locked']
    assert xp==dict(id='GAIN_EXP_PROGRESSIVE:g5000:1',role='repeatable',order=10,icon='experience',label=u'Опыт',goal=5000,value=321,percent=6,done=False)
    assert unknown['icon']=='task' and unknown['value'] is None
    original_fetch=sys.modules['BigWorld'].fetchURL
    sent=[]
    sys.modules['BigWorld'].fetchURL=lambda *args:sent.append(args)
    mod.publish_progress(event)
    assert not sent
    mod.publish_progress(event,mod._progress_stamp+1,True)
    assert len(sent)==1
    sys.modules['BigWorld'].fetchURL=original_fetch
    endpoint = mod._base + '/api/hangars?clan=DEMO'
    public = json.load(urllib2.urlopen(endpoint))['players'][0]
    assert public['clan'] == 'DEMO' and public['name'] == 'Player_2'
    assert public['tanks'][0]['state'] == 'crew'
    assert 'player' not in public and 'body' not in public['tanks'][0]
    tank.crew = tank.crew[:1]
    tank.isReadyToPrebattle = lambda: True
    mod.export_hangar(False)
    detail = json.load(urllib2.urlopen(endpoint+'&name=Player_2'))['players'][0]['tanks'][0]
    assert not updates, 'automatic exports must stay silent'
    assert detail['state'] == 'ready' and 'progress' not in detail and 'elite' not in detail
    assert 'body' not in detail and 'schema' not in detail
    assert detail['details']['crew'][0]['skills'][0]['level'] == 89
    assert set(detail['details']) == {'crew', 'loadout'}
    assert detail['details']['loadout'] == mod.compact_setup(tank)
    assert public['timing']['start'] <= public['timing']['finish']
    assert public['version'] == mod.VERSION
    outgoing = []
    def record(url, cb, headers, timeout, method, data):
        import zlib
        import base64
        assert '\0' not in data
        payload = zlib.decompress(base64.b64decode(data)) if dict(headers).get('Content-Type') == 'application/x-ctm-zlib-base64' else data
        outgoing.append(json.loads(payload))
        fetch(url, cb, headers, timeout, method, data)
    sys.modules['BigWorld'].fetchURL = record
    tank.userName = u'Новое название'
    mod.export_hangar()
    assert not os.path.exists('mods/configs/clan_cards_hangar.json')
    assert len(updates)==2 and u'Начало' in updates[0]
    assert len(outgoing[-1]['tanks']) == 1
    mod.export_hangar(False)
    assert outgoing[-1]['base'] and outgoing[-1]['tanks'] == []
    large = [dict(detail, cd=i) for i in range(1, 271)]
    before = len(outgoing)
    mod.send_hangar(2, large, True)
    assert len(outgoing) == before + 1
    assert len(json.load(urllib2.urlopen(endpoint))['players'][0]['tanks']) == 270
    # A rejected compressed request gets one plain retry, even if the retry fails.
    import zlib
    attempts = []
    def reject_body(url, cb, headers, timeout, method, data):
        import base64
        coding = dict(headers).get('Content-Type')
        attempts.append((coding, json.loads(zlib.decompress(base64.b64decode(data)) if coding != 'application/json' else data)))
        cb(Obj(responseCode=400))
    sys.modules['BigWorld'].fetchURL = reject_body
    mod.send_hangar(2, large, True)
    assert [coding for coding, payload in attempts] == ['application/x-ctm-zlib-base64', 'application/json']
    assert attempts[0][1]['tanks'] == attempts[1][1]['tanks']
    assert not mod._compress_upload
    sys.modules['BigWorld'].fetchURL = fetch
    mod.send_hangar(2, large, True)
    mod._compress_upload = True
    mod.selection_changed()
    delays = []
    sys.modules['BigWorld'].callback = lambda delay, f: delays.append(delay)
    mod.auto_export()
    assert len(delays)==1 and 295 < delays[0] <= 300
    mod._export_due[2]=time.time()+275
    mod.auto_export()
    assert 273 < delays[-1] <= 275
    sys.modules['account_helpers']=Obj(getAccountDatabaseID=lambda:3)
    assert mod.remaining_delay()==0.1
    sys.modules['account_helpers']=Obj(getAccountDatabaseID=lambda:2)
    late=[]
    sys.modules['BigWorld'].fetchURL=lambda url,cb,*args:late.append(cb)
    mod.send_hangar(2,[detail])
    mod.post_sync('hangar','2',{},lambda response:sys.exit('stale callback'))
    sys.modules['BigWorld'].player = lambda: Obj(arena=object())
    mod.selection_heartbeat()
    assert not mod.allowed()
    sys.modules['BigWorld'].fetchURL=lambda *args:sys.exit('unexpected fetch')
    mod.send_hangar(2,[detail])
    mod.post_sync('hangar','2',{},None)
    sys.modules['BigWorld'].player = lambda: Obj(name='Player_2')
    class Event(list):
        def __iadd__(self, handler):
            self.append(handler)
            return self
        def __isub__(self, handler):
            self.remove(handler)
            return self
    space=Obj(spaceInited=True,isModelLoaded=False,onVehicleChanged=Event(),onSpaceDestroy=Event())
    for package in ('gui.game_loading','gui.game_loading.resources'):
        sys.modules[package]=Obj(__path__=[])
    sys.modules['gui.game_loading.resources.consts']=Obj(Milestones=Obj(HANGAR_READY='hangar'))
    sys.modules['skeletons.gui.shared.utils']=Obj(IHangarSpace=object)
    sys.modules['helpers'].dependency=Obj(instance=lambda _:space)
    queue=[]
    def enqueue(delay, callback):
        queue.append((delay,callback))
        return len(queue)
    sys.modules['BigWorld'].callback=enqueue
    mod.milestone('hangar')
    assert not queue
    space.isModelLoaded=True
    space.onVehicleChanged[0]()
    mod.milestone('hangar')
    assert len(queue)==1 and queue[0][0]==0 and not mod.allowed()
    # A lobby scene transition keeps the service view until the account leaves.
    mod._roster_ui=ctm_roster
    ctm_roster._launcher=launcher
    space.onSpaceDestroy[0]()
    assert ctm_roster._launcher is launcher and not space.onSpaceDestroy
    mod._roster_ui=None
    queue.pop()[1]()
    assert not mod.allowed() and not queue
    initial=[]
    sys.modules['BigWorld'].fetchURL=lambda url,cb,headers,timeout,method,body:initial.append(json.loads(body))
    mod.milestone('hangar')
    queue.pop()[1]()
    assert len(initial)==1 and initial[0]['room']=='hangar'
    mod.safe_changed()
    assert len(initial)==1
    assert mod.allowed() and len(queue)==3 and 0.1 < queue[0][0] <= 300 and queue[1][0]==4.0 and queue[2][0]==5.0
    for callback in late:
        callback(Obj(responseCode=409,body='{}'))
    assert len(queue)==3
    messages=[]
    sys.modules['BigWorld'].fetchURL=lambda url,cb,headers,timeout,method,body:messages.append(json.loads(body))
    mod.post_sync(dict(kind='squad', id='4'),'2',dict(cd=1,body='x'),lambda response:None)
    # Battle entry disposes the roster, player windows and outstanding loads.
    mod._roster_ui=ctm_roster
    fort=mod._directory=mod.ClanRoom()
    parent=fort.panel
    disposed=[]
    parent.view=Obj(destroy=lambda:disposed.append('roster'))
    child=parent.children['1']=ctm_roster.Panel(mod,fort,parent,'1')
    child.view=Obj(destroy=lambda:disposed.append('player'))
    pending=parent.children['2']=ctm_roster.Panel(mod,fort,parent,'2')
    pending.window_name='ctmRoster_pending'
    ctm_roster._pending[pending.window_name]=pending
    sys.modules['BigWorld'].player=lambda:Obj(name='Player_2',arenaUniqueID=9876543210123456L)
    mod.battle_start()
    assert disposed==['player','roster'] and not ctm_roster._pending
    assert ctm_roster._launcher is None
    assert mod._active is None and mod._directory is None and fort.panel is None and not parent.children
    mod._roster_ui=None
    mod.pause()
    mod.battle_start()
    assert len(messages)==2 and messages[-1]['battle'] and messages[-1]['card'] is None
    assert messages[-1]['visit']==messages[0]['visit'] and messages[-1]['seq']>messages[0]['seq']
    assert not mod.allowed()
    mod._export_due[2]=time.time()+253
    queue[:]=[]
    mod.milestone('hangar')
    queue.pop()[1]()
    assert len(messages)==3 and messages[-1]['room']=='hangar'
    assert 250<queue[0][0]<=253 and len(queue)==2
    assert mod._pending_battles==['9876543210123456']
    checks=[]
    reads=[]
    saved_sync=mod.sync_progress
    game_api=Obj(_request_data=lambda cb,path,**kwargs:reads.append(path))
    def check_result():
        checks.append(mod._result_due)
        mod.request_progress({},game_api)
    mod.sync_progress=check_result
    mod.result_message(1,{'savedData':123},None)
    assert len(queue)==2 and not checks
    mod.result_message(2,{'message':{'savedData':9876543210123456L}},None)
    assert len(queue)==3 and 4.9<queue[-1][0]<=5
    mod.posted_result(Obj(arenaUniqueID=9876543210123456L),None,None)
    mod.avatar_result(True,dict(arenaUniqueID=9876543210123456L))
    assert len(queue)==3 and not checks
    refresh=queue[-1][1]
    # Simulate the periodic hangar upload completing on either side of the timer.
    mod.request_progress({},game_api)
    assert not reads
    refresh()
    refresh()
    mod.request_progress({},game_api)
    assert sorted(reads)==['/wgshevents/account/stats','/wgshevents/personal_progress/quests']
    assert checks==[None] and not mod._pending_battles
    # In-battle delivery starts the countdown even before the hangar is ready.
    mod.battle_start()
    queue[:]=[]
    mod.avatar_result(True,dict(arenaUniqueID=9876543210123456L))
    assert not queue and mod._result_due
    mod._result_due-=3
    mod.milestone('hangar')
    queue.pop()[1]()
    assert 1.8<queue[1][0]<=2.0
    queue[1][1]()
    assert checks==[None,None]
    mod.sync_progress=saved_sync
    sys.modules['BigWorld'].player=lambda:Obj(name='Player_2')
    mod.post_sync(dict(kind='squad', id='4'),'2',dict(cd=1,body='x'),lambda response:None)
    assert messages[-1]['visit']>messages[0]['visit']
    sys.modules['BigWorld'].callback = lambda delay, f: delays.append(delay)
    mod._started = 0
    sys.modules['BigWorld'].fetchURL = lambda url, cb, *args: cb(Obj(responseCode=200, body='{"_needHangar":true}'))
    mod.post_sync('hangar','2',dict(cd=1,body='test'),lambda response: None)
    assert delays[-1] == 1.0
    sys.modules['BigWorld'].fetchURL = lambda url, cb, *args: cb(Obj(responseCode=503, body=''))
    mod.send_hangar(2, [detail])
    assert delays[-1] == 30.0
    assert mod.roster(Obj(prbEntity=Obj(getID=lambda:0,getRosters=lambda:{})), 'train') == (None,{})
    # The button starts on the first ready frame. Only a failed load schedules a retry.
    mod.pause()
    mod._config['enabled']=True
    mod._publishing=False
    calls=[]
    mod._roster_ui=Obj(show_launcher=lambda cb:calls.append(cb) or False,hide_launcher=lambda:None)
    sys.modules['BigWorld'].callback=enqueue
    queue[:]=[]
    mod.milestone('hangar')
    queue.pop()[1]()
    assert calls==[mod.toggle_clan]
    retry,=[f for delay,f in queue if delay==0.25]
    mod.pause()
    retry()
    assert calls==[mod.toggle_clan]
    mod._progress_sent='old'
    mod._last_upload=('old',0,{})
    mod._export_due[1]=100
    mod.disconnected()
    assert mod._last_upload is None and mod._progress_sent is None and not mod._export_due
    assert mod._perk_icons is None
    mod._roster_ui.reload_icons=lambda:calls.append('icons')
    queue[:]=[]
    mod.milestone('hangar')
    queue.pop()[1]()
    restore,=[f for delay,f in queue if delay==4.0]
    mod._perk_icons={0:{}}
    restore()
    assert mod._perk_icons is None and calls[-1]=='icons'
    mod.pause()
    restore()
    assert calls.count('icons')==1
    print 'Public hangar simulation OK'
finally:
    os.chdir(cwd)
    shutil.rmtree(sandbox)



