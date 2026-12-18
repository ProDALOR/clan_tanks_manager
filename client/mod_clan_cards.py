# -*- coding: utf-8 -*-
import json
import re
import time

CONFIG = 'mods/configs/clan_cards.json'
_hooks = []
_active = None
_directory = None
_config = None
_exporting = False
_timer = None
_base = None
_publishing = False
_room_timer = None
_roster_ui = None


def notice(message):
    try:
        from gui import SystemMessages
        SystemMessages.pushMessage(message.encode('utf8'))
    except Exception:
        pass


_started = 0
_skipped = 0
_sequence = 0
_selection_timer = None
_last_selection = None
_last_sent = 0
_running = False
_epoch = 0
_after_battle = False
_pending_battles = []
_result_fallback = 0
_result_events = []
_result_due = _result_timer = None
_space = None
_start_timer = _batch_timer = None
_events = []
_last_upload = None
_compress_upload = True
VERSION = '0.7.2'
_export_due = {}
_room_signal = None
_visit = 0


def allowed():
    if not _running:
        return False
    import BigWorld
    player = BigWorld.player()
    return player is not None and getattr(player, 'arena', None) is None


def next_sequence():
    global _sequence
    _sequence = max(_sequence + 1, long(time.time() * 1000000))
    return _sequence


def finish_export(manual, result):
    global _exporting
    _exporting = False
    if manual:
        elapsed = max(0, time.time() - _started)
        notice(u'%s • %s • %.1f с • пропущено %d' %
               (time.strftime('%H:%M:%S'), result, elapsed, _skipped))


def fields(obj, keys):
    """Only public game properties from our schema, never an object graph."""
    result = {}
    for key in keys.split():
        try:
            value = getattr(obj, key)
            if isinstance(value, basestring):
                result[key] = clean(value)
            elif isinstance(value, (int, long, bool)):
                result[key] = value
            elif isinstance(value, float) and abs(value) < 1e30:
                result[key] = round(value, 4)
        except Exception:
            pass
    return result


VARIANTS = ('bond', 'trophy', 'trophyUp', 'exp1', 'exp2', 'exp3')


def equipment_variant(item, data):
    flags = fields(item, 'isDeluxe isModernized isUpgradable')
    if flags.get('isDeluxe'):
        return 'bond'
    if flags.get('isModernized') or data.get('icon', '').startswith('modernized'):
        level = data.get('level')
        return 'exp%d' % level if level in (1, 2, 3) else None
    if data.get('isTrophy') or flags.get('isUpgradable'):
        return 'trophyUp' if data.get('isUpgraded') else 'trophy'


def item_info(item):
    if item is None:
        return None
    data = fields(item, 'userName level itemTypeName count isTrophy isUpgraded')
    data['name'] = data.pop('userName', u'')
    props = ('kind', 'iconName', 'icon') if data.get('itemTypeName') == 'shell' else ('iconName', 'icon')
    for prop in props:
        try:
            icon = clean(getattr(item, prop)).split('/')[-1].split('.')[0]
            if icon != 'None' and re.match(r'^[a-zA-Z0-9_-]{1,70}$', icon):
                data['icon'] = icon
                break
        except Exception:
            continue
    if 'isTrophy' in data or data.get('itemTypeName') == 'optionalDevice':
        variant = equipment_variant(item, data)
        if variant:
            data['variant'] = variant
    return data


def loadout_info(group):
    try:
        items = group.getItems(True) if hasattr(group, 'getItems') else list(group)
        return [item_info(item) for item in items if item is not None]
    except Exception:
        return []


GROUPS = (('optDevices',3),('battleBoosters',1),('shells',3),('consumables',3))


def compact_setup(vehicle):
    setup = {}
    for key, _ in GROUPS:
        try:
            items = loadout_info(getattr(vehicle, key).installed)
            setup[key] = []
            for item in items[:6]:
                if not item or not item['name']:
                    continue
                slot = dict(name=item['name'][:60], icon=item.get('icon', ''))
                if key == 'shells':
                    slot['count'] = item.get('count')
                if key == 'optDevices' and item.get('variant'):
                    slot['variant'] = item['variant']
                setup[key].append(slot)
        except Exception:
            pass
    return setup


ACCENT = '#FF895F'
MUTED = '#ABB5C4'
BRIGHT = '#F3F5F8'
READY = '#79E2AC'
WAITING = '#FFB36B'
LEVELS = ('', 'I', 'II', 'III', 'IV', 'V', 'VI', 'VII', 'VIII', 'IX', 'X', 'XI', 'XII')
CLASSES = {'heavyTank': u'Тяжёлый', 'mediumTank': u'Средний', 'lightTank': u'Лёгкий',
           'AT-SPG': u'ПТ-САУ', 'SPG': u'САУ'}


def font(text, color, size=14):
    return u'<font color="%s" size="%d">%s</font>' % (color, size, clean(text))


def game_image(folder, code, width, height):
    if not isinstance(code, basestring) or not re.match(r'^[A-Za-z0-9_-]{1,100}\Z', code):
        return u''
    return u'<img src="img://gui/maps/%s/%s.png" width="%d" height="%d"/>' % (folder, code, width, height)


def ready_style(ready):
    if ready is True:
        return u'Готов', READY
    if ready is False:
        return u'Не готов', WAITING
    return u'Нет данных', MUTED


def complex_text(card):
    return (u'{HEADER}%s{/HEADER}{BODY}%s{/BODY}' % card).encode('utf8')


def quick_header(name, ready):
    state, color = ready_style(ready)
    return font(name, BRIGHT, 16) + u'  ' + font(state, color, 12)


SHELL_LABELS = {'ARMOR_PIERCING': u'ББ', 'ARMOR_PIERCING_CR': u'БП',
                'HOLLOW_CHARGE': u'КС', 'HIGH_EXPLOSIVE': u'ОФ'}


# Equal-height transparent canvases keep the Scaleform image baselines aligned.
ROLES = {u'командир': 'commander', u'наводчик': 'gunner', u'механик-водитель': 'driver',
         u'радист': 'radioman', u'заряжающий': 'loader'}


def tile(key, width, height=42):
    return game_image('ctm', key, width, height)


def stat_value(value):
    return font(value, WAITING, 13)


def directive_image(code, size):
    if not isinstance(code, basestring) or not code:
        return u''
    code = re.sub(r'^(commander|gunner|driver|radioman|loader)_', '', code)
    code = {'naturalCover':'camouflage', 'additionalInvisibilityDevice':'additInvisibilityDevice'}.get(code, code)
    if not code.endswith('BattleBooster'):
        code += 'BattleBooster'
    return game_image('icons/quests/bonuses/big', code, size, size)


def kit_slots(setup, width, gap, icon_size):
    # Both renderers use the same positions, empty slots, badges and ammunition.
    shells = [a for a in (setup.get('shells') or []) if a and a.get('count')!=0][:6]
    n = 7+max(3,len(shells))
    available = width-4-(len(GROUPS)-1)*gap
    size = min(available//n-4,icon_size)
    index = 0
    for section,(group,count) in enumerate(GROUPS):
        ammo = group=='shells'
        items = shells if ammo else setup.get(group) or []
        for j in xrange(max(count,len(shells)) if ammo else count):
            x = 2+section*gap+available*index//n
            w = available*(index+1)//n-available*index//n
            index += 1
            item = (items[j] or {}) if j<len(items) else {}
            code = item.get('icon')
            name = item.get('name')
            variant = item.get('variant') if group=='optDevices' else None
            if ammo:
                size_px = min(24,size)
                icon = game_image('icons/shell/big',code,size_px,size_px)
                name = SHELL_LABELS.get(code,name)
            else:
                size_px = size
                icon = directive_image(code,size) if group=='battleBoosters' else game_image('icons/artefact',code,size,size)
            yield (x,w,icon,size_px,(name or u'—')[:3],variant if variant in VARIANTS else None,
                   item.get('count') if ammo else None)


def centered(content, size, width):
    pad = max(0,width-size)
    return ((tile('blank',pad//2,1) if pad>1 else u'') + content +
            (tile('blank',(pad+1)//2,1) if pad else u''))


def setup_rows(setup):
    # The native tooltip accepts inline HTML only. Keep counters in a second band.
    strip,counts = [],[]
    has_counts = False
    end = 0
    for x,w,icon,size,name,badge,amount in kit_slots(setup,360,7,30):
        if x>end:
            strip.append(tile('blank',x-end,1))
            counts.append(tile('blank',x-end,1))
        end = x+w
        strip.append(centered(icon or font(name,MUTED,11),size if icon else len(name)*7,w))
        if amount is not None:
            has_counts = True
            counts.append(centered(stat_value(str(amount)),len(str(amount))*7,w))
        elif badge:
            has_counts = True
            counts.append(centered(tile(badge,21,17),21,w))
        else:
            counts.append(tile('blank',w,1))
    yield u''.join(strip)
    if has_counts:
        yield u''.join(counts)


_perk_icons = None
_reconnecting = False


def perk_icons(size=28):
    # Resolve localized skill names in room snapshots.
    global _perk_icons
    if _perk_icons is None:
        icons = {}
        try:
            import ResMgr
            from items import tankmen
            config = tankmen.getSkillsConfig()
            for key in tankmen.SKILL_NAMES:
                try:
                    skill = config.getSkill(key)
                    # Some entries have no icon. The client's localized icon
                    # accessor attempts to UTF-8 decode None and logs an error.
                    if not skill or not skill.userString:
                        continue
                    code = clean(skill.icon or key).split('/')[-1].split('.')[0]
                    if not re.match(r'^[A-Za-z0-9_-]{1,70}\Z', code):
                        continue
                    for resolution in ('medium', 'big', '22x22'):
                        folder = 'icons/tankmen/skills/' + resolution
                        if ResMgr.isFile('gui/maps/%s/%s.png' % (folder, code.encode('ascii'))):
                            icons[clean(skill.userString)] = (folder,code)
                            break
                except Exception:
                    continue
        except (ImportError, AttributeError, TypeError):
            pass
        if not icons:
            return {}
        _perk_icons = {0:icons}
    if size not in _perk_icons:
        _perk_icons[size] = {name:game_image(folder,code,size,size)
                            for name,(folder,code) in _perk_icons[0].iteritems()}
    return _perk_icons[size]


SKILL_IDS = {'repair':1,'camouflage':2,'fireFighting':3}
SKILL_LABELS = {u'Ремонт':1,u'Маскировка':2,u'Пожаротушение':3}


def skill_order(skill):
    if (skill.get('level') or 0)<100:
        return (5,u'')
    key = skill.get('name') or u''
    label = skill.get('userName') or u''
    if key=='brotherhood' or key.endswith('_brotherhood') or label==u'Боевое братство':
        return (0,key)
    rank = SKILL_IDS.get(key) or SKILL_LABELS.get(label,4)
    return (rank,key or label)


def crew_members(rows):
    for member in rows[:8]:
        if not member.get('filled'):
            yield 'common', None, []
            continue
        role = member.get('role') or ROLES.get((member.get('roleUserName') or u'').lower(),'common')
        skills = sorted(member.get('skills') or [],key=skill_order)
        perks = [(skill.get('userName') or skill.get('name') or u'?',u'%d%%'%(skill.get('level') or 0))
                 for skill in skills[:12]]
        level = member.get('roleLevel')
        yield role, str(int(level)) if level is not None else '', perks


def training_percent(perks):
    return next((v for _,v in perks if v!='100%'),u'100%' if perks else None)


def crew_rows(rows):
    icons = perk_icons(21) if any(row.get("skills") for row in rows) else {}
    for role,level,perks in crew_members(rows):
        parts = [game_image('icons/tankmen/roles/30x30',role,18,18),tile('blank',12,1)]
        for name,_ in perks:
            icon = icons.get(name)
            parts.append(centered(icon or font(name[:5],MUTED,10),21 if icon else min(len(name),5)*5,25))
        if not perks:
            parts.append(font(u'—',WAITING if level is None else MUTED,12))
        progress = training_percent(perks)
        if progress and progress!='100%':
            parts.append(u' '+stat_value(progress))
        if level and level!='100':
            parts.append(u' '+font(u'Роль '+level+u'%',MUTED,11))
        yield u''.join(parts)


def vehicle_title(card, model):
    vehicle = model.get('vehicle') or (card.get('body') if usable_card(card) else None)
    if not vehicle:
        return u''
    level = model.get('level',0)
    tier = LEVELS[level] if isinstance(level,(int,long)) and 0<level<len(LEVELS) else u''
    info = u' · '.join(x for x in (tier,CLASSES.get(model.get('type'))) if x)
    return font(vehicle,BRIGHT,17)+(u'  '+font(info,ACCENT,13) if info else u'')


def quick_text(card, model=None, age=None):
    lines = []
    if model:
        lines.append(vehicle_title(card,model))
    if card.get('excluded'):
        lines.append(font(u'Не подходит по условиям команды',WAITING,13))
    if card.get('setup'):
        lines.extend(setup_rows(card['setup']))
    elif not card.get('crew'):
        lines.append(font(card.get('body',u''),MUTED,13))
    if card.get('crew'):
        lines.extend(crew_rows(card['crew']))
    if age is not None:
        lines.append(font(u'Обновлено %d с назад'%age,MUTED,11))
    return u'\n'.join(lines)


def post_sync(room, player, card, callback, battle=False):
    import BigWorld
    global _room_signal, _visit
    if not battle and not allowed():
        return
    epoch = _epoch
    if not _visit:
        _visit = next_sequence()
    if not battle:
        _room_signal = (room, player, time.time()) if card and room != 'hangar' else None
    if _publishing and card:
        card['checkHangar'] = True
    def received(response):
        if battle:
            return
        if epoch != _epoch or not allowed():
            return
        try:
            if _publishing and getattr(response, 'responseCode', None) == 200 and '_needHangar' in response.body:
                import account_helpers
                if (json.loads(response.body).get('_needHangar') and not _exporting and
                        time.time() - _started >= 30 and str(account_helpers.getAccountDatabaseID()) == player):
                    _export_due.pop(account_helpers.getAccountDatabaseID(), None)
                    schedule_export(1.0)
        except Exception:
            pass
        callback(response)
    headers = [('Authorization', 'Bearer ' + str(_config['key'])), ('Content-Type', 'application/json')]
    body = json.dumps(dict(room=room, player=player, card=card, seq=next_sequence(), visit=_visit, battle=battle), ensure_ascii=False, separators=(',', ':')).encode('utf8')
    BigWorld.fetchURL(str(_config['url']), received, headers, 4.0, 'POST', body)


def selection_changed(*args, **kwargs):
    if not allowed():
        return
    import BigWorld
    import account_helpers
    from CurrentVehicle import g_currentVehicle
    global _last_selection, _last_sent
    if getattr(BigWorld.player(), 'arena', None) is not None:
        return
    if _active:
        _active.wake()
    elif _publishing:
        owner = account_helpers.getAccountDatabaseID()
        item = g_currentVehicle.item
        if not owner or not item:
            return
        key = (owner, item.intCD)
        if _last_selection != key or time.time() - _last_sent >= 10:
            _last_selection, _last_sent = key, time.time()
            def ack(response):
                global _last_selection
                if _last_selection == key and getattr(response, 'responseCode', 0) != 200:
                    _last_selection = None
            post_sync('hangar', str(owner), snapshot(item, False), ack)


def selection_heartbeat():
    import BigWorld
    global _selection_timer
    _selection_timer = None
    if not allowed():
        pause()
        return
    _selection_timer = BigWorld.callback(5.0, selection_heartbeat)
    if not _active:
        try:
            selection_changed()
        except Exception:
            pass


def safe_changed(*args, **kwargs):
    try:
        selection_changed()
    except Exception:
        pass



def clean(value):
    if isinstance(value, str):
        value = value.decode('utf8', 'replace')
    return re.sub(ur'[<>{}&\x00-\x1f]', u' ', unicode(value)).strip()[:100]


def compact_json(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(',', ':')).encode('utf8')


def snapshot(vehicle, selected, setup=None, encoded=None):
    rows = []
    for _,member in vehicle.crew:
        row = dict(filled=member is not None)
        if member is not None:
            row.update(fields(member, 'role roleUserName roleLevel'))
            row['skills'] = sorted((fields(skill, 'name userName level') for skill in member.skills),key=skill_order)
        rows.append(row)
    card = dict(cd=int(vehicle.intCD))
    name = clean(vehicle.userName)
    if selected is not None:
        card.update(body=name,crew=rows,setup=setup if setup is not None else compact_setup(vehicle))
    else:
        card.update(name=name,level=int(vehicle.level),state=readiness(vehicle),
                    crew='%d/%d'%(sum(row['filled'] for row in rows),len(rows)),
                    type=clean(getattr(vehicle, 'type', ''))[:30],
                    art=clean(getattr(vehicle, 'name', '')).split(':')[-1])
        try:
            card['details'] = dict(loadout=compact_setup(vehicle), crew=rows)
            raw = compact_json(card)
        except Exception:
            card['details'] = dict(partial=True)
            raw = compact_json(card)
        if encoded is not None:
            encoded[card['cd']] = raw
    return card


def readiness(vehicle):
    if getattr(vehicle, 'isInBattle', False):
        return 'busy'
    if getattr(vehicle, 'isBroken', False):
        return 'repair'
    if any(t is None for _, t in vehicle.crew):
        return 'crew'
    try:
        return 'ready' if vehicle.isReadyToPrebattle() else 'locked'
    except Exception:
        return 'unknown'


def upload_body(data, encoded=None):
    if encoded is None:
        raw = compact_json(data)
    else:
        # Each batch already encoded and validated its cards. Join only the changed ones.
        meta = dict(data)
        tanks = meta.pop('tanks')
        raw = compact_json(meta)[:-1] + ',"tanks":[' + ','.join(encoded[t['cd']] for t in tanks) + ']}'
    return raw


def post_snapshot(route, raw, callback, timeout):
    import BigWorld
    epoch = _epoch
    def send(payload, compressed):
        if epoch!=_epoch or not allowed():
            return
        headers = [('Authorization','Bearer '+str(_config['key'])),
                   ('Content-Type','application/x-ctm-zlib-base64' if compressed else 'application/json')]
        def received(response):
            global _compress_upload
            if epoch!=_epoch or not allowed():
                return
            if compressed and getattr(response,'responseCode',None) in (400,415):
                _compress_upload = False
                post_snapshot(route,raw,callback,timeout)
            else:
                callback(response)
        try:
            BigWorld.fetchURL(str(_base+route),received,headers,timeout,'POST',payload)
        except Exception:
            received(None)
    if not _compress_upload or len(raw)<2048:
        return send(raw,False)
    try:
        import zlib
        compressor = zlib.compressobj(1)
    except ImportError:
        return send(raw,False)
    compress_step(epoch, raw, 0, compressor, [], send)


def compress_step(epoch, raw, start, compressor, chunks, send):
    # Yield between blocks, and keep no self-referencing closure holding the garage.
    if epoch!=_epoch or not allowed():
        return
    import BigWorld
    end = start+98304
    try:
        chunks.append(compressor.compress(raw[start:end]))
        if end<len(raw):
            BigWorld.callback(0.0,lambda:compress_step(epoch,raw,end,compressor,chunks,send))
            return
        import base64
        chunks.append(compressor.flush())
        packed = base64.b64encode(''.join(chunks))
    except Exception:
        return send(raw,False)
    if len(packed)<len(raw):
        send(packed,True)
    else:
        send(raw,False)


def send_hangar(owner, cards, full=False, encoded=None, manual=False):
    if not allowed():
        return
    epoch = _epoch
    started = _started
    # Hold the timer across a space reload while this request is in flight.
    _export_due[owner] = time.time() + 21.0
    import BigWorld
    from gui.clans.clan_cache import g_clanCache
    current = dict((c['cd'], c) for c in cards)
    data = dict(player=str(owner), version=VERSION, name=clean(BigWorld.player().name),
                clan=clean(g_clanCache.clanAbbrev or '').strip('[]'), tanks=cards,
                timing=dict(start=long(_started*1000), finish=long(time.time()*1000), skipped=_skipped))
    if not full and _last_upload and _last_upload[0] == owner:
        _, base, old = _last_upload
        data.update(base=base, removed=list(set(old) - set(current)),
                    tanks=[c for c in cards if old.get(c['cd']) != c])
    def received(response):
        global _last_upload
        code = getattr(response, 'responseCode', '?')
        if code == 200:
            _export_due[owner] = max(_export_due.get(owner, 0), started + 300.0)
        if epoch != _epoch or not allowed():
            return
        if code == 409 and 'base' in data:
            _last_upload = None
            send_hangar(owner, cards, True, encoded, manual)
            return
        if code == 200:
            _last_upload = None
            try:
                base = json.loads(response.body).get('base')
                if base:
                    _last_upload = (owner, base, current)
            except Exception:
                pass
            # A due garage export can finish before a delayed battle result.
            # Keep the regular five-minute refresh as a fallback for missed events.
            if manual or not _pending_battles or time.time() >= _result_fallback:
                sync_progress(force=manual)
            finish_export(manual, u'Clan Tanks Manager • Проверено машин — %d, отправлено — %d' % (len(cards), len(data['tanks'])))
        else:
            if _publishing and (not isinstance(code, (int, long)) or code <= 0 or code >= 500 or code in (408, 429)):
                finish_export(manual, u'Clan Tanks Manager • Сбой отправки (HTTP %s). Повтор через 30 с' % code)
                schedule_export(30.0)
            else:
                finish_export(manual, u'Clan Tanks Manager • Сбой отправки (HTTP %s). Повторить — F9' % code)
    post_snapshot('/v1/hangars',upload_body(data,encoded),received,20.0)


def schedule_export(delay):
    if not allowed():
        return
    import BigWorld
    global _timer
    if _timer is not None:
        BigWorld.cancelCallback(_timer)
    _timer = BigWorld.callback(delay, auto_export)


def remaining_delay():
    import account_helpers
    owner = account_helpers.getAccountDatabaseID()
    return max(0.1, min(300.0, _export_due.get(owner, 0) - time.time()))


def auto_export():
    global _timer
    _timer = None
    delay = remaining_delay()
    if delay > 0.1:
        schedule_export(delay)
        return
    delay = 15.0
    try:
        if export_hangar(False):
            delay = 300.0
    except Exception:
        pass
    if _timer is None:
        schedule_export(delay)


def inventory():
    from gui.shared.utils.requesters import REQ_CRITERIA
    from helpers import dependency
    from skeletons.gui.shared import IItemsCache
    return dependency.instance(IItemsCache).items.getVehicles(REQ_CRITERIA.INVENTORY)


def export_hangar(local=True):
    if not allowed():
        return
    epoch = _epoch
    import BigWorld
    import account_helpers
    from CurrentVehicle import g_currentVehicle
    global _exporting, _started, _skipped
    owner = account_helpers.getAccountDatabaseID()
    if _exporting or not owner or getattr(BigWorld.player(), 'arena', None) is not None or not g_currentVehicle.item:
        return
    pending = list(inventory().itervalues())
    if not pending:
        return False
    total = len(pending)
    encoded = {}
    cards = []

    def batch():
        global _skipped, _batch_timer
        if epoch != _epoch:
            return
        _batch_timer = None
        if not allowed():
            pause()
            return
        try:
            if owner != account_helpers.getAccountDatabaseID() or getattr(BigWorld.player(), 'arena', None) is not None:
                finish_export(local, u'Clan Tanks Manager • Сбор прерван')
                if _publishing:
                    schedule_export(15.0)
                return
            for _ in xrange(min(4, len(pending))):
                vehicle = pending.pop()
                try:
                    cards.append(snapshot(vehicle, None, encoded=encoded))
                except Exception:
                    _skipped += 1
                    cards.append(dict(cd=vehicle.intCD, body=u'Ошибка чтения машины'))
            if pending:
                _batch_timer = BigWorld.callback(0.1, batch)
                return
            if local:
                with open('mods/configs/clan_cards_hangar.json', 'wb') as output:
                    output.write('['+','.join(encoded.get(c['cd']) or compact_json(c) for c in cards)+']')
            if _publishing:
                valid = [card for card in cards if 'state' in card]
                if valid:
                    send_hangar(owner, valid, encoded=encoded, manual=local)
                    return
                finish_export(local, u'Clan Tanks Manager • Нет данных для отправки')
                return
            finish_export(local, u'Clan Tanks Manager • Сохранено машин — %d' % total)
        except Exception:
            finish_export(local, u'Clan Tanks Manager • Ошибка обновления')
    _started, _skipped = time.time(), 0
    _exporting = True
    if local:
        notice(u'%s • Clan Tanks Manager • Начало сбора • машин %d' % (time.strftime('%H:%M:%S'), total))
    batch()
    return True


def ready_flag(player):
    try:
        value = player.isReady
        value = value() if callable(value) else value
        return bool(value) if value in (True, False) else None
    except Exception:
        return None


def player_flag(p, attr):
    try:
        value = getattr(p, attr)
        return bool(value() if callable(value) else value)
    except Exception:
        return None


def vehicle_code(info):
    for field in ('vehTypeCompDescr', 'vehTypeCD'):
        cd = getattr(info, field, None)
        if isinstance(cd, (int, long)) and cd > 0:
            return cd


def squad_vehicle(slot, player):
    cd = vehicle_code(getattr(slot, 'vehicle', None))
    if cd:
        return cd
    profile = getattr(slot, 'profileVehicle', None)
    descr = getattr(profile, 'vehCompDescr', None)
    if descr and ready_flag(player) and not player_flag(player, 'isInArena'):
        try:
            from items.vehicles import getVehicleTypeCompactDescr
            return getVehicleTypeCompactDescr(descr)
        except Exception:
            pass


def roster(view, kind, roles=None):
    entity = view.prbEntity
    result = {}
    if kind in ('fort', 'comp7', 'squad'):
        number, unit = entity.getUnit()
        squad = kind in ('comp7', 'squad')
        slots, positions = {}, {}
        players = entity.getPlayers()
        if squad or (roles is not None and any(getattr(p,'slotIdx',None) is None and
                                               player_flag(p,'isInSlot') is not False for p in players.itervalues())):
            try:
                for index, slot in enumerate(entity.getSlotsIterator(number, unit)):
                    if slot.player:
                        key = str(slot.player.dbID)
                        slots[key] = slot
                        positions[key] = index
            except (AttributeError, TypeError, KeyError):
                pass
        number = number or entity.getID()
        for pid, p in players.iteritems():
            if p.isInvite():
                continue
            cd = squad_vehicle(slots.get(str(pid)), p) if squad else None
            if not cd:
                choices = [vehicle_code(x) for x in (entity.getVehiclesInfo(pid) or ()) if squad or not x.isEmpty()]
                if squad:
                    cd = next((x for x in choices if x), None)
                elif len(choices) == 1:
                    cd = choices[0]
            result[str(pid)] = (clean(p.name), cd, ready_flag(p))
            if roles is not None:
                assigned = player_flag(p, 'isInSlot')
                slot = getattr(p, 'slotIdx', None)
                if assigned is False:
                    slot = None
                elif not isinstance(slot, (int, long)) or not 0 <= slot < 64:
                    slot = positions.get(str(pid))
                roles[str(pid)] = dict(commander=player_flag(p, 'isCommander'), slot=slot,
                                       group=None if assigned is None else 'main' if assigned else 'reserve')
    else:
        number = entity.getID()
        for key, group in sorted(entity.getRosters().iteritems()):
            for p in group:
                vehicle = p.getVehicle() if p.isVehicleSpecified() else None
                cd = vehicle.intCD if vehicle else None
                result[str(p.dbID)] = (clean(p.name), cd, ready_flag(p))
                if roles is not None:
                    role = None
                    try:
                        from gui.prb_control.settings import PREBATTLE_ROSTER as R
                        if key in (R.UNASSIGNED, R.UNASSIGNED_IN_TEAM1, R.UNASSIGNED_IN_TEAM2):
                            role = 'reserve'
                        elif key in (R.ASSIGNED_IN_TEAM1, R.ASSIGNED_IN_TEAM2):
                            role = 'main'
                    except (ImportError, AttributeError):
                        pass
                    if vehicle and player_flag(vehicle, 'isObserver'):
                        role = 'observer'
                    roles[str(p.dbID)] = dict(commander=player_flag(p, 'isCommander'), group=role, slot=len(result)-1)
        if kind == 'special' and roles is not None:
            # The game's comparator is applied only when it builds the Flash rows.
            shown = getattr(view, '_ctm_order', {})
            ordered = []
            for assigned in (True, False):
                for pid in shown.get(assigned, ()):
                    if pid in roles and pid not in ordered:
                        if roles[pid]['group'] != 'observer':
                            roles[pid]['group'] = 'main' if assigned else 'reserve'
                        ordered.append(pid)
            if ordered:
                ordered.extend(sorted(set(roles)-set(ordered), key=lambda pid:roles[pid]['slot']))
                for index,pid in enumerate(ordered):
                    roles[pid]['slot'] = index
    if not number:
        return None, {}
    return dict(kind=kind, id=str(number)), result


def room_description(view, kind, levels):
    # Read lobby state only. Never forward raw settings, invites or free-form comments.
    data = {}
    if len(levels) == 1 and levels[0] in range(1,len(LEVELS)):
        data['level'] = levels[0]
    try:
        entity = view.prbEntity
        if kind == 'squad':
            from constants import QUEUE_TYPE
            queue = entity.getQueueType()
            for code,label in (('RANDOMS',u'Случайный бой'),('EPIC',u'Линия фронта'),
                               ('EVENT_BATTLES',u'Событие'),('RANKED',u'Ранговый бой'),('MAPBOX',u'Разведка боем')):
                if queue is not None and queue == getattr(QUEUE_TYPE,code,None):
                    data['title'] = label
                    break
        if kind not in ('special','train'):
            return data
        from gui.prb_control.settings import PREBATTLE_SETTING_NAME as S
        settings = entity.getSettings()
        arena = settings[S.ARENA_TYPE_ID]
        if arena:
            try:
                from gui.shared.utils.functions import getArenaShortName
                name = getArenaShortName(arena)
                if name:
                    data['map'] = clean(name)[:64]
            except Exception:
                pass
        if kind == 'special':
            from gui.prb_control import formatters
            extra = settings[S.EXTRA_DATA] or {}
            start = settings[S.START_TIME]
            if isinstance(start,(int,long,float)) and 1000000000 <= start < 4102444800:
                data['startTime'] = int(start)
            level = extra.get('front_level')
            if level in range(1,len(LEVELS)):
                data['level'] = int(level)
            title = formatters.getPrebattleSessionName(extra)
            if title:
                data['title'] = re.sub(ur'^Бой за провинцию\s+',u'',clean(title))[:64]
            from gui.clans.clan_cache import g_clanCache
            own = clean(g_clanCache.clanAbbrev or '').strip('[]')
            tags = [re.match(ur'^\[([\w-]{1,10})\]',clean(name or ''))
                    for name in formatters.getPrebattleOpponents(extra)]
            if len(tags)==2 and all(tags):
                first,second = (tag.group(1) for tag in tags)
                if own in (first,second) and first != second:
                    data['opponent'] = second if first == own else first
            # The game's draw indicator is meaningful only for defensive victories.
            if u'победа команды обороны' in clean(formatters.getPrebattleDescription(extra)).lower():
                winner = view._BattleSessionWindow__getWinnerIfDraw()
                team = entity.getPlayerTeam()
                if team in (1,2) and winner in (1,2):
                    data['side'] = 'defence' if winner == team else 'attack'
    except Exception:
        # Settings may not be populated on the first frame.
        pass
    return data


def team_levels(limits):
    # TeamLimits resolves team-specific and shared values via __getitem__.
    if not limits:
        return []
    bounds = limits['level']
    try:
        by_class = limits['classLevel'] or {}
    except KeyError:
        by_class = {}
    # Class overrides can allow tiers outside the default range.
    levels = set()
    for pair in [bounds] + by_class.values():
        if pair and 0 < pair[0] <= pair[1] <= 20:
            levels.update(range(pair[0],pair[1]+1))
    return sorted(levels)


def room_rules(entity, kind):
    # Evaluate each player's own team and slot. Missing rules never ban a vehicle.
    levels, slot, checks = [], [], []
    if kind in ('train', 'special'):
        limits = entity.getTeamLimits()
        if not limits:
            return None
        levels = team_levels(limits)
        from prebattle_shared import isVehicleValid
        def team_check(v):
            ammo = []
            for item in v.shells.installed.getItems():
                ammo.extend([item.intCD, item.count])
            return isVehicleValid(v.descriptor, ammo, limits)[0]
        checks.append(team_check)
    elif kind == 'comp7':
        from helpers import dependency
        from skeletons.gui.game_control import IComp7Controller
        settings = dependency.instance(IComp7Controller).getModeSettings()
        levels = list(settings.levels or ())
        checks.append(lambda v: v.type not in (settings.forbiddenClassTags or ()) and
                      v.intCD not in (settings.forbiddenVehTypes or ()))
    elif kind == 'fort':
        levels = list(entity.getRosterSettings().getLevelsRange())
        try:
            idx = entity.getPlayerInfo().slotIdx
            slot = list(entity.getSlotFilters().get(idx, {}).get('vehicle_cds') or ())
        except Exception:
            pass
    elif kind == 'squad':
        if getattr(entity, '_isBalancedSquad', False):
            levels = list(entity.getRosterSettings().getLevelsRange())
        if hasattr(entity, '_vehicleStateCondition'):
            checks.append(entity._vehicleStateCondition)
    try:
        from gui.shared.gui_items.Vehicle import Vehicle
        excluded = Vehicle.VEHICLE_STATE.UNSUITABLE_TO_QUEUE
        checks.append(lambda v: v.getCustomState() != excluded)
    except (ImportError, AttributeError):
        pass
    levels = sorted(set(int(x) for x in levels if 1 <= int(x) <= 20))
    slot = sorted(set(int(x) for x in slot if int(x) > 0))
    blocked = set()
    checked = False
    if checks:
        try:
            vehicles = inventory().itervalues()
        except Exception:
            vehicles = ()
        for v in vehicles:
            if levels and v.level not in levels or slot and v.intCD not in slot:
                continue
            for check in checks:
                try:
                    accepted = check(v)
                    if accepted is False:
                        blocked.add(v.intCD)
                        break
                    if accepted is True:
                        checked = True
                except Exception:
                    continue
    if levels or slot or blocked or checked:
        return dict(levels=levels, slot=slot, blocked=sorted(blocked))


def visible_members(names):
    rows = []
    try:
        from helpers import dependency
        from skeletons.gui.shared import IItemsCache
        cache = dependency.instance(IItemsCache).items
    except Exception:
        cache = None
    for pid, (name, cd, ready) in sorted(names.iteritems()):
        if not pid.isdigit() or not int(pid) or not name:
            continue
        row = dict(player=pid, name=name, cd=cd, ready=ready)
        if cache and cd:
            try:
                v = cache.getItemByCD(cd)
                row.update(vehicle=clean(v.userName), art=clean(v.name).split(':')[-1],
                           level=int(v.level), type=clean(v.type))
            except Exception:
                pass
        rows.append(row)
    return rows


class UnitView(object):
    def __init__(self, entity):
        self.prbEntity = entity


def watch_squads():
    global _active, _room_timer
    _room_timer = None
    if not allowed():
        return
    import BigWorld
    from gui.prb_control.dispatcher import g_prbLoader
    from gui.prb_control.entities.base.squad.entity import SquadEntity
    _room_timer = BigWorld.callback(4.0, watch_squads)
    dispatcher = g_prbLoader.getDispatcher()
    if not dispatcher:
        return
    entity = dispatcher.getEntity()
    if _active:
        if not isinstance(_active.view, UnitView) or _active.view.prbEntity is entity:
            return
        old, _active = _active, None
        old.close()
    if getattr(BigWorld.player(), 'arena', None):
        return
    if isinstance(entity, SquadEntity):
        kind = 'comp7' if 'comp7' in type(entity).__module__ else 'squad'
    else:
        from gui.prb_control.entities.stronghold.unit.entity import StrongholdEntity
        if not isinstance(entity, StrongholdEntity):
            return
        kind = 'fort'
    _active = Room(UnitView(entity), kind)
    _active.tick()


def lookup(text, names):
    plain = re.sub(ur'<[^>]+>|\{[^}]+\}', u' ', text)
    words = set(re.findall(ur'[\w]+', plain))
    matches = [pid for pid, (name, _, _) in names.iteritems() if name and name in words]
    return matches[0] if len(matches) == 1 else None


def usable_card(card):
    return card.get('setup') or card.get('crew')


def valid_card(card):
    if not isinstance(card, dict):
        return False
    body = card.get('body')
    return (isinstance(body, basestring) and len(body) <= 2400 and
            not re.search(ur'[<>{}&]', body) and
            isinstance(card.get('age'), (int, long, float)) and
            (card.get('setup') is None or isinstance(card['setup'], dict)))


class Room(object):
    def __init__(self, view, kind):
        import account_helpers
        self.view, self.kind = view, kind
        self.player = str(account_helpers.getAccountDatabaseID())
        self.room = self.timer = None
        self.names, self.cards = {}, {}
        self.warned = False
        self.last = None
        self.description = {}
        self.description_version = self.description_ack = None
        self.sent = 0
        self.rules = self.rules_key = None
        self.rules_at = 0
        self.vehicle_events = {}
        self.tooltip_state = ()
        self.waiting = {}
        self.lookups = {}
        self.snapshots = {}
        self.roles = {}
        self.retry_after = 0
        self.roster_missing = None
        self.hovered = None

    def special_hover(self, pid):
        if self is not _active or self.kind != 'special':
            return
        # A visible Flash row can precede the first complete roster.
        self.hovered = pid if pid and pid.isdigit() else None
        self.tooltip_state = ()
        if self.hovered:
            self.refresh_tooltips()

    def wake(self):
        import BigWorld
        if self.timer is not None:
            BigWorld.cancelCallback(self.timer)
        self.timer = BigWorld.callback(0.1, self.tick)

    def request(self, card, callback):
        post_sync(self.room, self.player, card, callback)

    def close(self):
        import BigWorld
        if self.timer is not None:
            BigWorld.cancelCallback(self.timer)
        if self.kind == 'special' and _roster_ui:
            _roster_ui.special_listener(None)
        if self.room:
            self.request(None, lambda response: None)

    def tick(self):
        import BigWorld
        self.timer = None
        if self is not _active or not allowed():
            return
        self.timer = BigWorld.callback(1.0, self.tick)
        try:
            from CurrentVehicle import g_currentVehicle
            if getattr(BigWorld.player(), 'arena', None) is not None:
                self.cards.clear()
                return
            if self.kind == 'fort' and isinstance(self.view, UnitView):
                from gui.prb_control.dispatcher import g_prbLoader
                dispatcher = g_prbLoader.getDispatcher()
                if not dispatcher or dispatcher.getEntity() is not self.view.prbEntity or not self.view.prbEntity:
                    return
            roles = {}
            room, names = roster(self.view, self.kind, roles)
            if self.kind == 'special' and _roster_ui:
                _roster_ui.special_listener(self.special_hover)
            if not room or self.player not in names:
                # A roster can be empty for a frame when the game rebuilds slots.
                self.last = None
                if self.roster_missing is None:
                    self.roster_missing = time.time()
                elif time.time() - self.roster_missing >= 2:
                    self.cards.clear()
                    self.names = {}
                    self.lookups.clear()
                    self.snapshots.clear()
                    self.waiting.clear()
                    self.tooltip_state = ()
                return
            self.roster_missing = None
            if room != self.room:
                self.description = {}
                self.description_version = self.description_ack = None
                self.rules = self.rules_key = None
                self.cards.clear()
                self.vehicle_events.clear()
                self.lookups.clear()
                self.snapshots.clear()
                self.waiting.clear()
                self.tooltip_state = ()
            for pid, (event_cd, stamp) in self.vehicle_events.items():
                if pid not in names or time.time()-stamp > 8:
                    del self.vehicle_events[pid]
                else:
                    name, known, ready = names[pid]
                    if not known or time.time()-stamp < 1:
                        names[pid] = name, event_cd, ready
            previous_names = self.names
            self.room, self.names, self.roles = room, names, roles
            for key in list(self.lookups):
                if key[0] not in names:
                    del self.lookups[key]
            for pid in set(self.cards) | set(self.waiting):
                if pid not in names:
                    self.cards.pop(pid, None)
                    self.waiting.pop(pid, None)
                elif pid in self.cards and names[pid][1] and names[pid][1] != self.cards[pid][1].get('cd'):
                    del self.cards[pid]
            cd = names[self.player][1]
            vehicle = g_currentVehicle.item
            squad = self.kind in ('comp7', 'squad')
            empty = not cd and (not squad or self.player in self.vehicle_events)
            candidate = vehicle.intCD if squad and not cd and not empty and vehicle else None
            if cd and (not vehicle or vehicle.intCD != cd):
                try:
                    vehicle = inventory().get(cd)
                except Exception:
                    # A rebuilding inventory must not interrupt the team heartbeat.
                    vehicle = None
            sent = time.time()
            current_setup = compact_setup(vehicle) if cd and vehicle and vehicle.intCD == cd else None
            # Division settings can arrive after the initial roster, even
            # without a vehicle change. Only read the cheap level range here.
            division = ()
            if self.kind in ('fort','special','train'):
                try:
                    entity = self.view.prbEntity
                    if self.kind == 'fort':
                        division = tuple(sorted(set(entity.getRosterSettings().getLevelsRange())))
                    else:
                        division = tuple(team_levels(entity.getTeamLimits()))
                except Exception:
                    pass
                if not division:
                    division = tuple((self.rules or {}).get('levels', ()))
            key = (room, tuple(sorted(names.items())), current_setup, roles, candidate, empty, division)
            if self.last == key and sent < self.retry_after:
                self.refresh_tooltips()
                return
            if cd and vehicle and vehicle.intCD == cd:
                card = snapshot(vehicle, True, current_setup)
            else:
                card = dict(cd=cd or 0, body=u'Комплектация недоступна' if cd else u'Танк не выбран' if empty else u'Выбор неизвестен')
                if candidate:
                    card['candidate'] = candidate
                if empty:
                    card['unselected'] = True
            card['ready'] = names[self.player][2]
            if division and list(division)!=(self.rules or {}).get('levels'):
                self.rules = dict(levels=list(division),slot=[],blocked=[])
            if _publishing:
                card['roster'] = visible_members(names)
                for row in card['roster']:
                    if not row['cd'] and (not squad or row['player'] in self.vehicle_events):
                        row['unselected'] = True
                    row.update(roles.get(row['player'], {}))
                try:
                    rules_key = (room, cd, current_setup, division)
                    if self.rules_key != rules_key or sent - self.rules_at >= 5:
                        rules = room_rules(self.view.prbEntity, self.kind)
                        if division and not (rules or {}).get('levels'):
                            rules = dict(rules or dict(slot=[],blocked=[]),levels=list(division))
                        self.rules = rules
                        self.rules_key, self.rules_at = rules_key, sent
                    rules = self.rules
                    if rules:
                        card['rules'] = rules
                        card['excluded'] = bool(cd and (cd in rules['blocked'] or
                            (rules['slot'] and cd not in rules['slot']) or
                            (vehicle and rules['levels'] and vehicle.level not in rules['levels'])))
                except Exception:
                    pass
                # Piggyback on roster updates rather than polling session metadata separately.
                levels = division or (self.rules or {}).get('levels') or ()
                description = room_description(self.view,self.kind,levels)
                if description != self.description:
                    self.description = description
                    self.description_version = next_sequence()
                if self.description_version:
                    card['descriptionVersion'] = self.description_version
                    if self.description_ack!=self.description_version:
                        card['description'] = description
            self.last, self.sent = key, sent
            self.retry_after = sent + 6.0
            # A squad may report no local selection while a peer sees it.
            if not squad or cd or empty or self.player not in self.cards:
                self.cards[self.player] = (sent, card)
            self.request(card, lambda resp: self.receive(room, sent, resp, card.get("descriptionVersion")))
            # The observer's report can arrive before the owner's new selection.
            # Prefetch a change, never fan out on first entering a large room.
            for pid, (_, selected, _) in names.iteritems():
                if selected and pid in previous_names and previous_names[pid][1] != selected:
                    self.lookup_card(pid)
            self.refresh_tooltips()
        except Exception:
            if not self.warned:
                self.warned = True

    def receive(self, room, sent, response, version=None):
        if self is not _active or room != self.room or sent != self.sent:
            return
        try:
            if response.responseCode != 200:
                raise ValueError('HTTP %s' % response.responseCode)
            cards = json.loads(response.body)
            if version:
                self.description_ack = None if cards.pop('_needDescription',False) else version
            for pid, card in cards.iteritems():
                if pid not in self.names or not isinstance(card, dict):
                    continue
                if not valid_card(card):
                    continue
                age = card['age']
                known = self.names[pid][1]
                if (known or pid in self.vehicle_events) and (known or 0) != card.get('cd'):
                    continue
                if pid == self.player and (known or self.kind not in ('squad', 'comp7')):
                    continue
                previous, old = self.cards.get(pid, (0, {}))
                stamp = sent - max(0, age) / 1000.
                if old.get('cd') == card.get('cd') and old.get('setup') and (
                        not card.get('setup') or stamp < previous):
                    continue
                self.cards[pid] = (stamp, card)
            # Omission is not a departure. The local roster and TTL bound the cache.
            for pid, (stamp, card) in self.cards.items():
                if pid not in self.names or time.time()-stamp >= 25:
                    del self.cards[pid]
            self.refresh_tooltips()
            self.warned = False
        except Exception:
            if not self.warned:
                self.warned = True
            self.retry_after = time.time() + 3

    def lookup_card(self, pid):
        if not _base or not self.room or pid not in self.names or self is not _active or not allowed():
            return
        import BigWorld
        room, cd = self.room, self.names[pid][1] or 0
        if not cd and (self.kind not in ('squad', 'comp7') or pid in self.vehicle_events):
            return
        now = time.time()
        stamp, live = self.cards.get(pid, (0, {}))
        if now-stamp < 25 and (not cd or live.get('cd') == cd) and usable_card(live):
            return
        cached = self.snapshots.get((pid, cd))
        if cached and now-cached[0] < 25:
            return
        key = (pid,cd)
        last = self.lookups.get(key)
        if last and now-last[1] < 4:
            return
        if sum(1 for _, start in self.lookups.values() if now-start < .25) >= 4:
            return
        if len(self.lookups)>=64:
            self.lookups = {k:v for k,v in self.lookups.iteritems() if now-v[1]<4}
        token = self.lookups[key] = (cd, now)
        self.waiting[pid] = token

        def current():
            return (self is _active and self.room == room and allowed() and
                    self.lookups.get(key) is token and pid in self.names and
                    (self.names[pid][1] or 0) == cd and (cd or pid not in self.vehicle_events))

        def received(response):
            if not current():
                return
            try:
                code = response.responseCode
                card = json.loads(response.body) if code == 200 and len(response.body) <= 131072 else None
                if valid_card(card) and card.get('cd') and (not cd or card['cd'] == cd) and usable_card(card):
                    if card.get('snapshot') and cd:
                        if len(self.snapshots) >= 32:
                            del self.snapshots[min(self.snapshots, key=lambda k:self.snapshots[k][0])]
                        self.snapshots[pid, cd] = (now, card)
                    elif not card.get('snapshot'):
                        stamp = now - max(0, card['age']) / 1000.
                        previous, old = self.cards.get(pid, (0, {}))
                        if stamp >= previous or not usable_card(old):
                            self.cards[pid] = (stamp, card)
                else:
                    self.waiting[pid] = (cd, 0)
                self.refresh_tooltips()
            except Exception:
                pass

        try:
            data = dict(room=room, player=pid)
            if cd:
                data['cd'] = cd
            url = _base + '/v1/tank'
            headers = [('Authorization', 'Bearer ' + str(_config['key'])), ('Content-Type', 'application/json')]
            BigWorld.fetchURL(str(url), received, headers, 2.0, 'POST', json.dumps(data))
        except Exception:
            pass

    def state(self, pid):
        name, cd, ready = self.names[pid]
        stamp, card = self.cards.get(pid, (0, {}))
        now = time.time()
        if not 0 <= now-stamp < 25:
            card = {}
        infer = self.kind in ('squad', 'comp7') and pid not in self.vehicle_events
        if not cd and infer:
            cd = card.get('cd')
        if not cd or cd != card.get('cd'):
            card = {}
        if usable_card(card):
            self.waiting.pop(pid, None)
            if ready is None:
                ready = card.get('ready')
            return (name, cd, ready, card.get('body'), card.get('setup'), bool(card.get('excluded')), False, card.get('crew'))
        snapshot_at, snapshot = self.snapshots.get((pid, cd), (0, None))
        if snapshot and now-snapshot_at < 25:
            return (name, cd, ready, snapshot['body'], snapshot.get('setup'), False, True, snapshot.get('crew'))
        if cd or infer:
            if self.waiting.get(pid, (None,))[0] != (cd or 0):
                self.waiting[pid] = (cd or 0, now)
            loading = now - self.waiting[pid][1] < 2
            message = u'Загрузка данных…' if loading else u'Комплектация не передана' if cd else u'Выбор неизвестен'
        else:
            self.waiting.pop(pid, None)
            message = u'Танк не выбран'
        return (name, cd, ready, message, None, False, False, None)

    def refresh_tooltips(self):
        if self is not _active:
            return
        if self.kind == 'special':
            pid = self.hovered
            if pid and _roster_ui:
                state = self.state(pid) if pid in self.names else None
                if state != self.tooltip_state:
                    first = not self.tooltip_state
                    card = self.read(pid, persistent=True) if state else None
                    html = u'\n'.join(card) if card else (u'Загрузка данных…' if first else u'')
                    if _roster_ui.special_tip(pid, html):
                        self.tooltip_state = state
                        if first and state:
                            self.lookup_card(pid)
            return
        renderer = {'train': '_showRosters', 'fort': '_updateMembersData'}.get(self.kind)
        if not renderer or not hasattr(self.view, renderer):
            return
        state = {pid: self.state(pid) for pid in self.names}
        if state == self.tooltip_state:
            return
        self.tooltip_state = state
        try:
            if self.kind == 'train':
                entity = self.view.prbEntity
                self.view._showRosters(entity, entity.getRosters())
            else:
                self.view._updateMembersData()
        except Exception:
            pass

    def read(self, pid, full_name=None, persistent=False):
        if pid not in self.names:
            return
        if not persistent:
            self.lookup_card(pid)
        name, cd, ready, body, setup, excluded, snapshot, crew = self.state(pid)
        fresh = not snapshot and (setup or crew)
        age = int(time.time()-self.cards[pid][0]) if fresh else None
        rows = visible_members({pid: (name, cd, ready)})
        card = dict(cd=cd, body=body, setup=setup, excluded=excluded, crew=crew)
        vehicle = vehicle_title(card,rows[0] if rows else {})
        header = quick_header(full_name or name, ready)
        if vehicle:
            header += u'    '+vehicle
        if snapshot:
            header += u'   ' + font(u'Снимок ангара', MUTED, 12)
        return header, quick_text(card, age=None if persistent else age)


def hook(cls, name, wrap):
    original = getattr(cls, name)
    replacement = wrap(original)
    setattr(cls, name, replacement)
    _hooks.append((cls, name, original, replacement))


def unit_vehicle_changed(original):
    def on_change(controller, dbID, vInfos):
        result = original(controller, dbID, vInfos)
        try:
            active = _active
            if (allowed() and active and active.kind in ('squad', 'comp7') and
                    active.view.prbEntity is controller.prbEntity and str(dbID) in active.names):
                cd = vehicle_code(vInfos[0]) if vInfos else None
                if cd or not vInfos:
                    active.vehicle_events[str(dbID)] = (cd, time.time())
                active.wake()
        except Exception:
            pass
        return result
    return on_change


def existing_special():
    # Login can restore a battle session before HANGAR_READY installs our hooks.
    # Only inspect the live window layer, never open or refresh the game window.
    global _active
    if _active or not _roster_ui:
        return
    try:
        from frameworks.wulf import WindowLayer
        from gui.Scaleform.framework.managers.containers import VIEW_SEARCH_CRITERIA
        from gui.Scaleform.genConsts.PREBATTLE_ALIASES import PREBATTLE_ALIASES
        view = _roster_ui.app().containerManager.getView(WindowLayer.WINDOW, criteria={
            VIEW_SEARCH_CRITERIA.VIEW_ALIAS: PREBATTLE_ALIASES.BATTLE_SESSION_ROOM_WINDOW_PY})
        if view is not None:
            _active = Room(view, 'special')
            _active.tick()
    except Exception:
        pass


def bind(cls, kind):
    def enter(original):
        def populate(view, *args, **kwargs):
            global _active
            result = original(view, *args, **kwargs)
            if _space is None:
                return result
            try:
                if _active and _active.view is view:
                    _active.wake()
                    return result
                if (_active and kind == 'fort' and _active.kind == kind and
                        getattr(_active.view, 'prbEntity', None) is view.prbEntity):
                    _active.view = view
                    _active.tooltip_state = ()
                    _active.wake()
                    return result
                if _active:
                    _active.close()
                _active = Room(view, kind)
                _active.tick()
            except Exception:
                pass
            return result
        return populate

    def leave(original):
        def dispose(view, *args, **kwargs):
            global _active
            if _active and _active.view is view:
                try:
                    # Minimising a stronghold destroys the window, not the unit.
                    # Keep no Flash references. The dispatcher detects actual departure.
                    if kind == 'fort':
                        _active.view = UnitView(getattr(view, 'prbEntity', None))
                    else:
                        room, _active = _active, None
                        room.close()
                except Exception:
                    pass
            return original(view, *args, **kwargs)
        return dispose
    hook(cls, '_populate', enter)
    hook(cls, '_dispose', leave)


def over_garage():
    return bool(_directory and _directory.panel and
                (_directory.panel.pointer_inside or any(p.pointer_inside for p in _directory.panel.children.itervalues())))


HOVER_MARK = 'CTM'


def tooltip_row(room, row):
    # Work on a copy: the game also uses the original user data in chat and menus.
    if not isinstance(row, dict):
        return row
    pid = str(row.get('dbID'))
    if pid not in room.names:
        return row
    name, cd, ready = room.names[pid]
    if row.get('userName') and clean(row['userName']) != name:
        return row
    card = room.read(pid, clean(row.get('fullName') or name), persistent=True)
    if not card:
        return row
    header, body = card
    return dict(row, fullName=(header + u'\n' + body).encode('utf-8'))


def special_order(original):
    def send(view, team, assigned, rosters):
        result = original(view, team, assigned, rosters)
        try:
            order = tuple(str(row['dbID']) for row in rosters if row.get('dbID'))
            if not hasattr(view, '_ctm_order'):
                view._ctm_order = {}
            view._ctm_order[bool(assigned)] = order
        except Exception:
            pass
        return result
    return send


def account_tooltips(original):
    # TrainingPlayerItemRendererBase calls the local Flash show(fullName)
    # directly, bypassing both Python tooltip creation callbacks.
    def make(view, *args, **kwargs):
        result = original(view, *args, **kwargs)
        room = _active
        if room and room.view is view and room.kind == 'train':
            try:
                if isinstance(result,list):
                    return [tooltip_row(room,row) for row in result]
                return dict(result, listData=[tooltip_row(room, row) for row in result['listData']])
            except Exception:
                pass
        return result
    return make


def fort_tooltips(original):
    def send(view, hasRestrictions, slots):
        room = _active
        if room and room.kind == 'fort' and room.view is view:
            try:
                slots = [dict(slot, player=tooltip_row(room, slot['player']))
                         if slot.get('player') else slot for slot in slots]
            except Exception:
                pass
        return original(view, hasRestrictions, slots)
    return send


def squad_card(room, slot):
    player = slot.player
    data = player.commonData
    pid = str(player.getAccID())
    if pid not in room.names:
        pid = lookup(clean(data.getName()), room.names)
    if pid not in room.names:
        return None
    name = room.names[pid][0]
    tag = clean(data.getClanTag() or '').strip('[]')
    title, body = room.read(pid, name + (u' [%s]' % tag if tag else u''))
    rating = data.getRating()
    if rating and rating != HOVER_MARK:
        body += u'    ' + font(u'WTR %s' % rating, MUTED, 12)
    return complex_text((title, body))


def horizontal_slot(slots, origin, size, point):
    # Client 1.47 uses 160x200 cards with a 12-unit gutter and a right chat pane.
    # Work in window coordinates so dragging or scaling the window moves the hit area.
    width, height = size
    count = len(slots)
    if count not in (1, 2, 3) or height <= 0 or width <= 0:
        return None
    scale = height / 485.0
    x = (point[0] - origin[0]) / scale - 33
    y = (point[1] - origin[1]) / scale
    index = int(x // 172)
    if not (133 <= y < 333 and 0 <= index < count and x % 172 < 160):
        return None
    slot = slots[index]
    return None if slot.getIsEmpty() else slot


class HorizontalHover(object):
    def __init__(self):
        self.timer = self.view = self.owner = self.target = None
        self.misses = 0
        self.failures = 0

    def clear(self):
        owner, self.owner, self.target = self.owner, None, None
        if owner is not None:
            try:
                owner.destroy()
            except Exception:
                pass

    def stop(self):
        import BigWorld
        if self.timer is not None:
            BigWorld.cancelCallback(self.timer)
        self.timer = self.view = None
        self.clear()

    def start(self, view):
        import BigWorld
        if self.view is view or not allowed() or not view.viewModel.getIsHorizontal():
            return
        self.stop()
        self.view = view
        self.failures = self.misses = 0
        self.timer = BigWorld.callback(0.1, self.poll)

    def poll(self):
        import BigWorld
        self.timer = None
        view, room = self.view, _active
        if not view or not allowed():
            self.stop()
            return
        try:
            window = view.getParentWindow()
            if not window or window.isHidden() or not view.viewModel.getIsHorizontal():
                self.stop()
                return
            if over_garage() or not window.isFocused:
                self.clear()
            elif room and room.kind in ('squad', 'comp7'):
                self.update(view, room, window)
            else:
                self.clear()
            self.failures = 0
            self.timer = BigWorld.callback(0.1, self.poll)
        except Exception:
            # A transient view-model error should not disable hover until reopening.
            self.failures += 1
            if self.failures >= 3:
                self.stop()
            else:
                self.timer = BigWorld.callback(1.0, self.poll)

    def update(self, view, room, window):
        import GUI
        width, height = window.size
        left, top = window.globalPosition
        if not width or not height:
            self.clear()
            return
        from helpers.gui_utils import getMouseScreenPosition
        # The game draws its own cursor even while GUI.mcursor().visible
        # is false. Use the same focus flags as native hangar hover.
        cursor = GUI.mcursor()
        if not cursor.inWindow or not cursor.inFocus:
            self.clear()
            return
        point = getMouseScreenPosition()
        if not (left <= point[0] < left + width and top <= point[1] < top + height):
            self.clear()
            return
        slots = list(view.viewModel.getSlots())
        slot = horizontal_slot(slots, (left, top), (width, height), point)
        if slot is None:
            self.misses += 1
            if self.misses >= 2:
                self.clear()
            return
        self.misses = 0
        pid = str(slot.player.getAccID())
        if pid not in room.names:
            pid = lookup(clean(slot.player.commonData.getName()), room.names)
        if pid not in room.names:
            self.clear()
            return
        target = (pid, room.state(pid))
        if self.target == target:
            return
        if lobby_busy():
            self.clear()
            return
        text = squad_card(room, slot)
        if not text:
            return
        self.clear()
        self.owner = squad_tip_window(text,window)
        self.target = target


def squad_tip_window(text,parent):
    from gui.impl import backport
    info = backport.createTooltipData(tooltip=text,isSpecial=False,specialAlias=None,specialArgs=())
    tip = backport.BackportTooltipWindow(info,parent)
    tip.load()
    return tip


_horizontal = HorizontalHover()


def squad_visibility(original, shown):
    def change(view, *args, **kwargs):
        if not shown and _horizontal.view is view:
            _horizontal.stop()
        result = original(view, *args, **kwargs)
        if shown:
            try:
                _horizontal.start(view)
            except Exception:
                pass
        return result
    return change


def existing_squad():
    # A restored platoon can be visible before hangar readiness.
    try:
        from helpers import dependency
        from skeletons.gui.impl import IGuiLoader
        from gui.impl.gen import R
        windows = dependency.instance(IGuiLoader).windowsManager
        view = windows.getViewByLayoutID(R.views.lobby.platoon.MembersWindow())
        if view is not None:
            _horizontal.start(view)
    except Exception:
        pass


def squad_layout(original):
    def initialize(view, *args, **kwargs):
        global _room_timer
        result = original(view, *args, **kwargs)
        if _room_timer is not None and allowed():
            import BigWorld
            BigWorld.cancelCallback(_room_timer)
            _room_timer = BigWorld.callback(0.1, watch_squads)
        return result
    return initialize


def enable_squad_hover(original):
    # MembersWindow enables the slot tooltip only for a non-empty display string.
    # Do not touch server stats, account data or an existing rating.
    def populate(self, accID, isWTREnabled, slotData, playerData, slotModel):
        result = original(self, accID, isWTREnabled, slotData, playerData, slotModel)
        try:
            data = slotModel.player.commonData
            if (_active and _active.kind in ('squad','comp7') and str(accID) in _active.names
                    and not self.viewModel.getIsHorizontal() and data.getName() and not data.getRating() and allowed()):
                data.setRating(HOVER_MARK)
        except Exception:
            pass
        return result
    return populate


def squad_target(view, event, rating_tip):
    # Several platoon layouts share the same view. Only use an explicit
    # member target, never the visual index or an inferred cursor position.
    def argument(key):
        try:
            return event.getArgument(key)
        except (AttributeError, KeyError, TypeError, ValueError, RuntimeError):
            return None

    slot_id = argument('slotId')
    account = None if rating_tip else (argument('accountDBID') or argument('accID') or argument('dbID'))
    if slot_id in (None, '') and not account:
        return None
    slots = [slot for slot in view.viewModel.getSlots() if not slot.getIsEmpty()]
    if slot_id not in (None, ''):
        number = float(slot_id)
        slots = [slot for slot in slots if float(slot.getSlotId()) == number]
    if account:
        slots = [slot for slot in slots if str(slot.player.getAccID()) == str(account)]
    return slots[0] if len(slots) == 1 else None


def squad_tooltip(original):
    def create(view, event):
        room = _active
        if room and room.kind in ('squad', 'comp7'):
            try:
                from gui.impl.gen import R
                rating_tip = event.contentID == R.views.lobby.platoon.WTRTooltip()
                slot = squad_target(view, event, rating_tip)
                if slot is not None:
                    text = squad_card(room, slot)
                    if text:
                        _horizontal.clear()
                        return squad_tip_window(text,view.getParentWindow())
            except Exception:
                pass
        return original(view, event)
    return create


class ClanRoom(object):
    """Read-only contacts. Never joins or publishes a synthetic team."""
    def __init__(self):
        import sys
        self.player = account_id()
        self.timer = None
        self.names, self.roles = {},{}
        self.warned = False
        self.room = 'hangar'
        self.clan = u''
        self.presence = {}
        self.public = {}
        self.published = set()
        self.signals = set()
        self.busy = set()
        self.next_presence = self.next_members = self.updated = 0
        self.arrivals = {}
        self.pending = False
        self.listeners = []
        self.local_state = None
        self.panel = _roster_ui.Panel(sys.modules[__name__],self)

    def close(self):
        global _directory
        if _directory is self:
            _directory = None
        for event in self.listeners:
            try:
                event -= self.invalidate
            except Exception:
                pass
        self.listeners = []
        if self.timer is not None:
            import BigWorld
            BigWorld.cancelCallback(self.timer)
            self.timer = None

        if self.panel:
            panel,self.panel = self.panel,None
            panel.close()

    def invalidate(self, *args, **kwargs):
        self.next_members = 0

    def members(self):
        from gui.clans.clan_cache import g_clanCache
        if not self.listeners:
            try:
                from messenger.proto.events import g_messengerEvents
                users = g_messengerEvents.users
                for event in (users.onUserStatusUpdated, users.onClanMembersListChanged, g_clanCache.onSyncCompleted):
                    event += self.invalidate
                    self.listeners.append(event)
            except (ImportError,AttributeError,TypeError):
                pass
        clan = clean(g_clanCache.clanAbbrev or '').strip('[]')
        if self.clan and self.clan!=clan:
            self.close()
            return
        self.clan = clan
        names,busy = {},set()
        try:
            from messenger.m_constants import USER_TAG
            dnd = USER_TAG.PRESENCE_DND
        except (ImportError,AttributeError):
            dnd = None
        for user in g_clanCache.clanMembers if clan else ():
            try:
                pid = str(user.getID())
                if pid.isdigit():
                    names[pid] = (clean(user.getName()) or pid,None,pid==self.player or bool(user.isOnline()))
                    if dnd is not None and dnd in user.getTags():
                        busy.add(pid)
            except Exception:
                continue
        if clan and self.player not in names:
            import BigWorld
            names[self.player] = (clean(getattr(BigWorld.player(),'name','')) or self.player,None,True)
        if busy!=self.busy:
            self.busy = busy
            self.panel.last = None
        if names!=self.names:
            import hashlib
            # The game can announce a login before the peer reaches the hangar.
            if self.names:
                for pid, row in names.iteritems():
                    if row[2] and pid not in self.signals and (pid not in self.names or not self.names[pid][2]):
                        self.arrivals[pid] = time.time() + 12
                        self.next_presence = 0
            self.public = {hashlib.sha256(pid).hexdigest()[:16]:pid for pid in names}
            self.names = names
            self.group_members()

    def group_members(self):
        # Only show the selected clan, even when the reported platoon is mixed.
        groups, assignments, descriptions = {}, {}, {}
        for team in self.presence.get('rooms',()):
            kind,number = team.get('kind'),team.get('id')
            if kind not in _roster_ui.MODES or not str(number).isdigit():
                continue
            if team.get('description'):
                descriptions[(kind,str(number))] = team['description']
            for key in team.get('members',()):
                pid = self.public.get(key)
                if pid:
                    groups[pid] = (kind,str(number))
                    member = (team.get('roster') or {}).get(key) or {}
                    assignments[(pid, groups[pid])] = member
        for key,status in self.presence.get('players',{}).iteritems():
            pid = self.public.get(key)
            team = status.get('room') or {}
            if pid and team.get('kind') in _roster_ui.MODES and str(team.get('id')).isdigit():
                groups[pid] = (team['kind'],str(team['id']))
                if 'cd' in status:
                    member = assignments.get((pid,groups[pid]),{})
                    assignments[(pid,groups[pid])] = dict(member,cd=status['cd'])
        if _active and _active.room:
            for pid in _active.names:
                if pid in self.names:
                    groups[pid] = (_active.kind,str(_active.room['id']))
                    if pid in _active.roles:
                        assignments[(pid, groups[pid])] = _active.roles[pid]
            if getattr(_active,'description',None):
                key = (_active.kind,str(_active.room['id']))
                descriptions[key] = dict(_active.description,**descriptions.get(key,{}))
        if descriptions != getattr(self,'descriptions',None):
            self.descriptions = descriptions
            self.panel.last = None
        published = {self.public[k] for k in self.presence.get('ids',()) if k in self.public}
        signals = {self.public[k] for k in self.presence.get('players',{}) if k in self.public}
        signals.add(self.player)
        if signals!=self.signals:
            if signals - self.signals:
                self.panel.next_check = 0
            self.signals = signals
            self.panel.last = None
        if published!=self.published:
            self.published = published
            self.panel.last = None
            self.panel.next_check = 0
        # Keep slot filters and exclusions personal. Share level limits
        # only when reports for this room agree.
        personal,divisions = {},{}
        for key,status in self.presence.get('players',{}).iteritems():
            pid = self.public.get(key)
            reported = status.get('room') or {}
            team = (reported.get('kind'),str(reported.get('id')))
            rules = status.get('rules') or {}
            if team[0] in _roster_ui.MODES and rules.get('levels'):
                levels = sorted(rules['levels'])
                if divisions.setdefault(team,levels)!=levels:
                    divisions[team] = None
            if pid and groups.get(pid)==team:
                personal[pid] = rules
        for team,description in descriptions.iteritems():
            level = description.get('level')
            if team[0] in ('fort','special','train','comp7') and level and 0<level<len(LEVELS):
                divisions.setdefault(team,[level])
        if _active and _active.room and _active.rules:
            team = (_active.kind,str(_active.room['id']))
            if _active.rules.get('levels'):
                divisions[team] = _active.rules['levels']
            if groups.get(self.player)==team:
                personal[self.player] = _active.rules
        roles = {}
        for pid,team in groups.iteritems():
            rules = dict(personal.get(pid,{}))
            if divisions.get(team) and (team[0]=='fort' or not rules.get('levels')):
                rules['levels'] = divisions[team]
            member = assignments.get((pid,team),{})
            cd = member.get('cd')
            if _active and _active.room and team==(_active.kind,str(_active.room['id'])) and pid in _active.names:
                cd = _active.names[pid][1]
            roles[pid] = dict(team=team,rules=rules,group=member.get('group'),slot=member.get('slot'),cd=cd)
        self.roles = roles

    def request_presence(self):
        import BigWorld
        from urllib import quote
        self.pending = True
        def received(response):
            self.pending = False
            if self is not _directory or not allowed():
                return
            try:
                if response.responseCode!=200 or len(response.body)>2097152:
                    return
                data = json.loads(response.body)
                if not isinstance(data,dict):
                    return
                changed_scores = data.pop('progress',None)
                merged = dict(self.presence,**data)
                if not isinstance(merged.get('rooms'),list) or not isinstance(merged.get('players'),dict):
                    return
                self.updated = time.time()
                if merged != self.presence:
                    if merged.get('revision') != self.presence.get('revision'):
                        self.panel.next_check = 0
                    self.presence = merged
                    self.group_members()
                    self.panel.refresh()
                if isinstance(changed_scores,list):
                    if changed_scores:
                        self.panel.changed_scores.update(self.public[k] for k in changed_scores if k in self.public)
                    else:
                        self.panel.next_check = 0
                    self.panel.poll()
            except Exception:
                pass
        try:
            url = _base+'/api/presence?clan='+quote(self.clan.encode('utf8'))+'&since='+quote(str(self.presence.get('cursor','0')))
            BigWorld.fetchURL(str(url),received,[],4.0,'GET')
        except Exception:
            self.pending = False

    def tick(self):
        import BigWorld
        self.timer = None
        if self is not _directory or not allowed() or not self.panel or not self.panel.view:
            self.close()
            return
        self.timer = BigWorld.callback(1.0,self.tick)
        now = time.time()
        try:
            local = (_active.room,_active.names,_active.roles,_active.rules,getattr(_active,"description",None)) if _active else None
            changed = local != self.local_state
            self.local_state = local
            if now>=self.next_members:
                self.members()
                if self is not _directory:
                    return
                self.next_members = now+(30 if self.listeners else 5)
                changed = True
            if self.updated and now-self.updated>25:
                self.presence = {}
                self.updated = 0
                self.panel.last = None
                changed = True
            if changed:
                self.group_members()
                self.panel.refresh()
            if self.clan and not self.pending and now>=self.next_presence:
                self.arrivals = {pid:end for pid,end in self.arrivals.iteritems()
                                 if end>now and pid not in self.signals and pid in self.names and self.names[pid][2]}
                self.next_presence = now + (2 if self.arrivals else 6)
                self.request_presence()
            self.panel.poll()
        except Exception:
            if not self.warned:
                self.warned = True


def toggle_clan():
    global _directory
    if not allowed() or not _roster_ui:
        return
    if _directory:
        _directory.close()
        return
    try:
        _directory = ClanRoom()
        _directory.panel.toggle()
    except Exception:
        if _directory:
            _directory.close()


def lobby_busy():
    # WINDOW loads can postpone notifications and close fullscreen views in 1.47.
    # Inspect the queue only at user request. Never change its contents or locks.
    try:
        from helpers import dependency
        from skeletons.gui.impl import IGuiLoader, INotificationWindowController
        from skeletons.gui.app_loader import IAppLoader
        from frameworks.wulf import WindowLayer, WindowStatus
        queue = dependency.instance(INotificationWindowController)
        if queue.isExecuting() or getattr(queue,'_NotificationWindowController__activeQueue',None):
            return True
        if dependency.instance(IAppLoader).getApp().containerManager.isModalViewsIsExists():
            return True
        layers = (WindowLayer.TOP_WINDOW,WindowLayer.FULLSCREEN_WINDOW,WindowLayer.OVERLAY,WindowLayer.WAITING)
        def blocks(w):
            if w.windowStatus not in (WindowStatus.LOADING,WindowStatus.LOADED):
                return False
            if w.layer in layers:
                return w.windowStatus==WindowStatus.LOADING or w.layer==WindowLayer.FULLSCREEN_WINDOW or not w.isHidden()
            return w.layer==WindowLayer.WINDOW and w.isModal() and not w.isHidden()
        return bool(dependency.instance(IGuiLoader).windowsManager.findWindows(blocks))
    except Exception:
        return True


def key_down(event):
    import Keys
    if event.key not in (Keys.KEY_F6,Keys.KEY_F9) or not allowed():
        return
    try:
        if event.isRepeatedEvent() or (_roster_ui and not _roster_ui.accepting_keys()) or lobby_busy():
            return
    except Exception:
        return
    if event.key == Keys.KEY_F6:
        toggle_clan()
    elif event.key == Keys.KEY_F9:
        try:
            export_hangar()
        except Exception:
            pass


def listen(event, handler):
    event += handler
    _events.append((event, handler))


def schedule_result():
    global _result_timer
    import BigWorld
    if _result_due is None or not _publishing or not allowed():
        return
    if _result_timer is not None:
        BigWorld.cancelCallback(_result_timer)
    epoch, due = _epoch, _result_due

    def refresh():
        global _result_due, _result_timer
        if epoch != _epoch or due != _result_due:
            return
        _result_timer = None
        if not allowed():
            return
        _result_due = None
        sync_progress()

    _result_timer = BigWorld.callback(max(0.0, due-time.time()), refresh)


def battle_result(arena_id):
    global _result_due, _progress_request
    try:
        # Only consume battles entered in this session, once per arena. The same
        # result may arrive via the avatar, the service channel and the report.
        if not isinstance(arena_id, (int, long, basestring)) or not _pending_battles:
            return
        arena_id = str(arena_id)
        if arena_id not in _pending_battles:
            return
        _pending_battles.remove(arena_id)
        # Drop stale responses and bypass the previous read's 12-second cooldown.
        _progress_request = None
        _result_due = time.time() + 5.0
        schedule_result()
    except Exception:
        pass


def avatar_result(active, results, *args):
    if active and isinstance(results, dict):
        battle_result(results.get('arenaUniqueID'))


def posted_result(info, *args):
    battle_result(getattr(info, 'arenaUniqueID', None))


def result_message(client_id, formatted, *args):
    if _pending_battles and isinstance(formatted, dict):
        message = formatted.get('message', formatted)
        if isinstance(message, dict):
            battle_result(message.get('savedData'))


def listen_results(*args):
    # Lobby services reset their events when the account leaves the lobby.
    if not _pending_battles:
        return
    subscribed = set(handler for _,handler in _result_events)
    if posted_result not in subscribed:
        try:
            from helpers import dependency
            from skeletons.gui.battle_results import IBattleResultsService
            event = dependency.instance(IBattleResultsService).onResultPosted
            event += posted_result
            _result_events.append((event, posted_result))
        except Exception:
            pass
    if result_message not in subscribed:
        try:
            from messenger.proto.events import g_messengerEvents
            event = g_messengerEvents.serviceChannel.onServerMessageReceived
            event += result_message
            _result_events.append((event, result_message))
        except Exception:
            pass


def stop_results():
    while _result_events:
        event, handler = _result_events.pop()
        try:
            event -= handler
        except Exception:
            pass


def battle_start(*args, **kwargs):
    global _room_signal, _visit, _after_battle
    _after_battle = True
    if _publishing:
        import BigWorld
        arena_id = getattr(BigWorld.player(), 'arenaUniqueID', None)
        if arena_id and str(arena_id) not in _pending_battles:
            _pending_battles.append(str(arena_id))
            del _pending_battles[:-32]
    signal, _room_signal = _room_signal, None
    try:
        if signal and time.time() - signal[2] < 25:
            # One asynchronous control message. No hangar or roster data.
            post_sync(signal[0], signal[1], None, None, battle=True)
    except Exception:
        pass
    finally:
        _visit = 0
        pause()


def reload_icons(epoch):
    # The new lobby may initially see only part of the game resources.
    global _perk_icons
    if epoch != _epoch or not _running:
        return
    _perk_icons = None
    if _roster_ui:
        _roster_ui.reload_icons()
    if _directory and _directory.panel:
        _directory.panel.refresh(reload_icons=True)


def disconnected(*args, **kwargs):
    global _perk_icons, _reconnecting
    _perk_icons = None
    _reconnecting = True
    global _room_signal, _visit, _after_battle, _result_due
    _result_due = None
    _pending_battles[:] = []
    _after_battle = False
    _room_signal, _visit = None, 0
    pause()


def arena_failed(*args, **kwargs):
    try:
        from gui.game_loading.resources.consts import Milestones
        milestone(Milestones.HANGAR_READY)
    except Exception:
        pass


def init():
    try:
        from PlayerEvents import g_playerEvents
        listen(g_playerEvents.onLoadingMilestoneReached, milestone)
        listen(g_playerEvents.onAccountBecomeNonPlayer, pause)
        listen(g_playerEvents.onArenaCreated, battle_start)
        listen(g_playerEvents.onAvatarBecomePlayer, battle_start)
        listen(g_playerEvents.onDisconnected, disconnected)
        listen(g_playerEvents.onArenaJoinFailure, arena_failed)
        listen(g_playerEvents.onAccountBecomePlayer, listen_results)
        listen(g_playerEvents.onBattleResultsReceived, avatar_result)
    except Exception:
        pass


def milestone(milestoneName, *args, **kwargs):
    global _space
    try:
        from gui.game_loading.resources.consts import Milestones
        if milestoneName != Milestones.HANGAR_READY:
            return
        if _space is None:
            from helpers import dependency
            from skeletons.gui.shared.utils import IHangarSpace
            _space = dependency.instance(IHangarSpace)
            _space.onVehicleChanged += model_ready
            _space.onSpaceDestroy += space_destroyed
        model_ready()
    except Exception:
        pass


def loaded():
    return _space is not None and player_flag(_space, 'spaceInited') and player_flag(_space, 'isModelLoaded')


def model_ready(*args, **kwargs):
    global _start_timer
    if _running or _start_timer is not None or not loaded():
        return
    import BigWorld
    epoch = _epoch
    _start_timer = BigWorld.callback(0.0, lambda: activate(epoch))


def activate(epoch):
    global _reconnecting
    import BigWorld
    global _running, _start_timer, _selection_timer, _after_battle, _result_fallback
    if epoch != _epoch:
        return
    _start_timer = None
    if not loaded() or _running:
        return
    _running = True
    if not allowed():
        pause()
        return
    if _config is None:
        configure()
    if not _config:
        return
    if _publishing:
        listen_results()
        if _after_battle and _pending_battles:
            _result_fallback = time.time() + 300.0
        schedule_export(remaining_delay())
        if _result_due is not None:
            schedule_result()
        elif not _after_battle and not _pending_battles:
            BigWorld.callback(4.0, lambda: sync_progress() if epoch == _epoch else None)
    _after_battle = False
    if _publishing or _config.get('enabled') is True:
        _selection_timer = BigWorld.callback(5.0, selection_heartbeat)
    if _config.get('enabled') is True:
        if _roster_ui:
            if _reconnecting:
                _reconnecting = False
                BigWorld.callback(4.0,lambda:reload_icons(epoch))
            if _roster_ui.show_launcher(toggle_clan) is False:
                # Retry only if the lobby loader was not ready on the first frame.
                def retry_launcher():
                    if epoch == _epoch and allowed() and _roster_ui:
                        _roster_ui.show_launcher(toggle_clan)
                BigWorld.callback(0.25, retry_launcher)
        if _active:
            _active.wake()
        else:
            existing_special()
        try:
            watch_squads()
            existing_squad()
        except Exception:
            pass
    if _publishing and not _active:
        safe_changed()


def server_base(url):
    if not re.match(r'^(https://[a-zA-Z0-9.-]+|http://127\.0\.0\.1)(:\d+)?(?:/[a-zA-Z0-9_-]+)*/v1/sync\Z', url):
        raise ValueError('invalid URL')
    return str(url)[:-len('/v1/sync')]


# The native stronghold widget reads these same quest and token caches.
_progress_sent = None
_progress_request = None
_progress_stamp = 0


# Only send counters and enum codes from quest lists. Never forward the account response.
def quest_fields(data, depth=0):
    if depth>7:
        return None
    if isinstance(data, list):
        return [quest_fields(item,depth+1) for item in data[:32] if isinstance(item,dict)]
    if not isinstance(data, dict):
        return None
    result = {}
    for key,value in data.iteritems():
        if not isinstance(key,basestring) or not re.match(r'^[a-zA-Z0-9_]{1,64}\Z',key):
            continue
        if not depth and not re.search('quest|task|mission|objective|group',key,re.I):
            continue
        if depth==4 and key in ('id','task_id','quest_id') and (type(value) in (int,long) or isinstance(value,basestring) and re.match(r'^[A-Za-z0-9_]{1,64}\Z',value)):
            result[key]=value
            continue
        if re.search('account|player|token|secret|auth|cookie|session|password|email|profile|reward|description|condition_text|nickname|(^|_)id$',key,re.I):
            continue
        if isinstance(value,(list,dict)):
            item=quest_fields(value,depth+1)
            if item:
                result[key]=item
        elif depth and type(value) in (int,long,float,bool) and 0<=value<=10**9:
            result[key]=value
        elif depth and isinstance(value,basestring) and re.search('type|kind|code|status|state',key,re.I) and re.match(r'^[A-Z][A-Z0-9_]{0,95}\Z',value):
            result[key]=value
    return result


def request_progress(event, source, force=False):
    import BigWorld
    global _progress_request, _progress_stamp
    epoch, player = _epoch, account_id()
    if _result_due is not None:
        return
    if not force and _progress_request and _progress_request[0] == epoch and time.time()-_progress_request[1] < 12:
        return
    token = _progress_request = (epoch, time.time())
    captured = _progress_stamp = max(_progress_stamp+1,long(token[1]*1000))
    pending = set(('quests', 'stats'))

    def finish():
        if token is not _progress_request or epoch != _epoch or not allowed() or not _publishing or account_id() != player:
            return
        pending.clear()
        publish_progress(event,captured,force)

    def receive(key, data, status, *unused):
        if token is not _progress_request or key not in pending or epoch != _epoch:
            return
        pending.remove(key)
        try:
            if status == 200 and isinstance(data, dict):
                if key == 'quests':
                    fields = quest_fields(data)
                    if fields:
                        event[key] = fields
                else:
                    balances = {k:v for k,v in data.iteritems() if isinstance(k,basestring)
                                and re.match(r'^(?:coupons?|coupon_balance|coupon_count|clan_coupons|event_(?:points|tickets|medals|tokens|wins|battles))$',k,re.I)
                                and type(v) in (int,long) and 0<=v<=10**9}
                    if balances:
                        event[key] = balances
        except Exception:
            pass
        if not pending:
            finish()

    BigWorld.callback(10.0, lambda: finish() if pending else None)
    # Use the same game-managed gateway as the stronghold settings request.
    for key, path in (('quests', '/wgshevents/personal_progress/quests'), ('stats', '/wgshevents/account/stats')):
        try:
            from functools import partial
            source._request_data(partial(receive, key), path, get_data={}, method='GET')
        except Exception as error:
            receive(key, None, type(error).__name__)


def clan_event(quests, settings, helpers, now):
    number = settings.getSprintNumber()
    def timestamp(value):
        stamp = long(value or 0)
        return stamp//1000 if stamp>10**11 else stamp
    start,end = timestamp(settings.getVisibleStartDate()),timestamp(settings.getVisibleEndDate())
    if not number and not (start and end):
        return
    if end and now>=end:
        return
    rewards = [q for q in quests if helpers.isClanSeasonProgressQuest(q.getID())]
    level = None
    if rewards:
        value = helpers.getClanSeasonProgressLevel()
        if isinstance(value,(int,long)) and 0<=value<=len(rewards):
            level = dict(value=value,goal=len(rewards))
    return dict(season=clean(helpers.CLAN_SEASON_PROGRESS_PREFIX),stage=int(number or 0),
                start=start,end=end,level=level)


def sync_progress(attempt=0,force=False):
    if _result_due is not None or not _publishing or not allowed() or not _base:
        return
    try:
        import BigWorld
        from helpers import dependency,time_utils
        from gui.clans.clan_cache import g_clanCache
        from gui.impl.lobby.stronghold import stronghold_helpers as helpers
        from skeletons.gui.web import IWebController
        from skeletons.gui.server_events import IEventsCache
        if not g_clanCache.clanAbbrev:
            return
        settings = g_clanCache.strongholdEventProvider.getSettings()
        if settings is not None:
            cache = dependency.instance(IEventsCache)
            quests = cache.getAllQuests(lambda q:helpers.isClanSeasonProgressQuest(q.getID()))
            event = clan_event(quests.values(),settings,helpers,time_utils.getServerUTCTime())
            if event:
                requester = dependency.instance(IWebController).getWebRequester()
                if requester is not None:
                    request_progress(event,requester.data_source,force)
                    return
        if not attempt:
            epoch = _epoch
            BigWorld.callback(8.0,lambda:sync_progress(1,force) if epoch==_epoch else None)
    except Exception:
        pass


def account_id():
    import account_helpers
    return str(account_helpers.getAccountDatabaseID())


def publish_progress(data,captured=None,force=False):
    import BigWorld
    import hashlib
    from gui.clans.clan_cache import g_clanCache
    clan = clean(g_clanCache.clanAbbrev or '').strip('[]')
    if not clan or not (data.get('quests') or data.get('stats') or data.get('level') or data.get('start')):
        return
    try:
        body = json.dumps(dict(player=account_id(),clan=clan,name=clean(BigWorld.player().name),event=data),
                          ensure_ascii=False,allow_nan=False,sort_keys=True,separators=(',',':')).encode('utf8')
    except (TypeError, ValueError, UnicodeError):
        return
    digest = hashlib.sha256(body).digest()
    if not force and _progress_sent==digest:
        return
    stamp = captured or long(time.time()*1000)
    payload = body[:-1]+',"captured":'+str(stamp)+'}'
    if len(payload)>32768:
        return
    epoch = _epoch
    def send(attempt=1):
        if _result_due is not None or epoch!=_epoch or not _publishing or not allowed() or stamp<_progress_stamp:
            return
        def received(response):
            global _progress_sent
            if epoch!=_epoch or stamp<_progress_stamp:
                return
            code = getattr(response,'responseCode',None)
            if code==200:
                _progress_sent=digest
            elif attempt<3 and (not code or code<0 or code>=500 or code in (408,429)):
                BigWorld.callback(2.0*attempt,lambda:send(attempt+1))
        post_snapshot('/v1/progress',payload,received,8.0)
    send()


def configure():
    global _config, _base, _publishing, _roster_ui
    try:
        with open(CONFIG, 'rb') as f:
            config = json.loads(f.read().decode('utf-8-sig'))
        from gui import InputHandler
        import BigWorld
        _base = server_base(config['url'])
        if config.get('enabled') is not True and config.get('publishHangar') is not True:
            listen(InputHandler.g_instance.onKeyDown, key_down)
            _config = config
            return
        if not re.match(r'^[A-Za-z0-9_-]{32,100}\Z', config['key']):
            raise ValueError('invalid key')
        from CurrentVehicle import g_currentVehicle
        listen(InputHandler.g_instance.onKeyDown, key_down)
        listen(g_currentVehicle.onChanged, safe_changed)
        _config = config
        if config.get('publishHangar') is True:
            _publishing = True
        if config.get('enabled') is not True:
            return
        from gui.Scaleform.daapi.view.lobby.trainings.TrainingRoomBase import TrainingRoomBase
        from gui.Scaleform.daapi.view.lobby.prb_windows.BattleSessionWindow import BattleSessionWindow
        from gui.Scaleform.daapi.view.lobby.fortifications.stronghold_battle_room import StrongholdBattleRoom
        try:
            from gui.mods import ctm_roster
            _roster_ui = ctm_roster
        except ImportError:
            pass
        bind(TrainingRoomBase, 'train')
        if hasattr(TrainingRoomBase, '_makeAccountsData'):
            hook(TrainingRoomBase, '_makeAccountsData', account_tooltips)
        if hasattr(BattleSessionWindow, 'as_setRosterListS'):
            hook(BattleSessionWindow, 'as_setRosterListS', special_order)
        bind(BattleSessionWindow, 'special')
        bind(StrongholdBattleRoom, 'fort')
        if hasattr(StrongholdBattleRoom, 'as_setMembersS'):
            hook(StrongholdBattleRoom, 'as_setMembersS', fort_tooltips)
        try:
            from gui.impl.lobby.platoon.view.platoon_members_view import SquadMembersView
            hook(SquadMembersView, 'createToolTip', squad_tooltip)
            hook(SquadMembersView, '_onShown', lambda fn: squad_visibility(fn, True))
            hook(SquadMembersView, '_onHidden', lambda fn: squad_visibility(fn, False))
            hook(SquadMembersView, '_setPlayerData', enable_squad_hover)
            hook(SquadMembersView, '_initWindowData', squad_layout)
        except (ImportError, AttributeError):
            pass
        try:
            from gui.game_control.platoon_controller import PlatoonController
            hook(PlatoonController, 'onUnitVehiclesChanged', unit_vehicle_changed)
        except (ImportError, AttributeError):
            pass
    except IOError:
        pass
    except Exception:
        pass


def space_destroyed(*args, **kwargs):
    # Armory Yard replaces the 3D space, but the messenger bar belongs to the lobby.
    pause(keep_launcher=True)


def pause(*args, **kwargs):
    global _running, _epoch, _space, _exporting, _active, _last_selection
    global _start_timer, _batch_timer, _timer, _selection_timer, _room_timer
    import BigWorld
    global _result_timer
    _epoch += 1
    if not kwargs.get('keep_launcher'):
        stop_results()
    if _result_timer is not None:
        BigWorld.cancelCallback(_result_timer)
        _result_timer = None
    _horizontal.stop()
    if _directory:
        _directory.close()
    if _roster_ui and not kwargs.get('keep_launcher'):
        _roster_ui.hide_launcher()
    _running = _exporting = False
    _last_selection = None
    timers = (_start_timer, _batch_timer, _timer, _selection_timer, _room_timer)
    _start_timer = _batch_timer = _timer = _selection_timer = _room_timer = None
    for timer in timers:
        if timer is not None:
            BigWorld.cancelCallback(timer)
    if _active:
        room, _active = _active, None
        room.close()
    if _space is not None:
        space, _space = _space, None
        space.onVehicleChanged -= model_ready
        space.onSpaceDestroy -= space_destroyed


def fini():
    global _publishing, _config, _roster_ui
    disconnected()
    if _roster_ui:
        _roster_ui.unregister()
        _roster_ui = None
    _publishing, _config = False, None
    while _events:
        event, handler = _events.pop()
        event -= handler
    while _hooks:
        cls, name, original, replacement = _hooks.pop()
        if getattr(cls, name) is replacement:
            setattr(cls, name, original)



