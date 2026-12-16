# -*- coding: utf-8 -*-
import json
import re
import time
import traceback

CONFIG = 'mods/configs/clan_cards.json'
_hooks = []
_active = None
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
    except ImportError:
        pass
    except Exception:
        traceback.print_exc()


_started = 0
_skipped = 0
_sequence = 0
_selection_timer = None
_last_selection = None
_last_sent = 0
_running = False
_epoch = 0
_space = None
_start_timer = _batch_timer = None
_events = []
_metrics = {}
_last_upload = None
_compress_upload = True
VERSION = '0.6.32'
_export_due = {}
_room_signal = None
_visit = 0


def allowed():
    if not _running:
        return False
    import BigWorld
    player = BigWorld.player()
    return player is not None and getattr(player, 'arena', None) is None


def measured(fn):
    def run(*args, **kwargs):
        start = time.clock()
        try:
            return fn(*args, **kwargs)
        finally:
            ms = (time.clock() - start) * 1000
            now = time.time()
            since, count, total, peak = _metrics.get(fn.__name__, (now, 0, 0, 0))
            count, total, peak = count + 1, total + ms, max(peak, ms)
            if now - since >= 60 or fn.__name__ in ('activate', 'send_hangar'):
                print '[Clan Tanks Manager] %s n=%d avg=%.2f ms max=%.2f ms' % (fn.__name__, count, total/count, peak)
                _metrics.pop(fn.__name__, None)
            else:
                _metrics[fn.__name__] = since, count, total, peak
    return run


def next_sequence():
    global _sequence
    _sequence = max(_sequence + 1, long(time.time() * 1000000))
    return _sequence


def progress(value, result=None):
    global _exporting
    if result:
        _exporting = False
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
    data = fields(item, 'intCD userName level itemTypeName count defaultCount isPremium isBuiltIn isTrophy isUpgraded')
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


GROUPS = (('optDevices', u'Оборудование'), ('consumables', u'Снаряжение'),
          ('shells', u'Боекомплект'), ('battleBoosters', u'Инструкция'))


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
    title = font(name, BRIGHT, 19) + u'     ' + font(state, color, 14)
    return title


SHELL_LABELS = {'ARMOR_PIERCING': u'ББ', 'ARMOR_PIERCING_CR': u'БП',
                'HOLLOW_CHARGE': u'КС', 'HIGH_EXPLOSIVE': u'ОФ'}


# Equal-height transparent canvases keep the Scaleform image baselines aligned.
ROLES = {u'командир': 'commander', u'наводчик': 'gunner', u'механик-водитель': 'driver',
         u'радист': 'radioman', u'заряжающий': 'loader'}


def tile(key, width, height=42):
    return game_image('ctm', key, width, height)


def stat_value(value):
    return font(value, WAITING, 13)


def setup_rows(setup):
    for key, title in GROUPS:
        items = setup.get(key)
        if not isinstance(items, list):
            continue
        parts, notes = [], []
        shell = key == 'shells'
        for item in items[:6]:
            if not isinstance(item, dict) or (shell and item.get('count') == 0):
                continue
            code = item.get('icon')
            icon = game_image('icons/shell/big' if shell else 'icons/artefact', code, 42, 42)
            variant = item.get('variant') if key == 'optDevices' else None
            if not icon:
                name = clean(item.get('name') or u'—')
                notes.append(u'%d. %s' % (len(parts) + 1, SHELL_LABELS.get(code, name) if shell else name))
                icon = tile('blank', 42)
            if shell and isinstance(item.get('count'), (int, long)):
                # Keep the number in one text run, with remaining width after it.
                count = unicode(item['count'])
                badge = u' ' + stat_value(count) + tile('blank', max(1, 31 - 6 * len(count)))
            else:
                badge = tile(variant if variant in VARIANTS else 'blank', 34)
            parts.append(icon + badge)
        for start in range(0, len(parts), 3):
            yield tile(key if not start else 'blank', 116) + u'  '.join(parts[start:start+3])
        if notes:
            yield font(u'    '.join(notes), MUTED, 13)


_perk_icons = None


def perk_icons():
    # Resolve localized names from existing room snapshots, including older mods.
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
                    for size in ('medium', 'big', '22x22'):
                        folder = 'icons/tankmen/skills/' + size
                        if ResMgr.isFile('gui/maps/%s/%s.png' % (folder, code.encode('ascii'))):
                            icons[clean(skill.userString)] = game_image(folder, code, 28, 28)
                            break
                except Exception:
                    continue
        except (ImportError, AttributeError, TypeError):
            pass
        _perk_icons = icons
        hover_log('skill icons cached: %d' % len(icons))
    return _perk_icons


def crew_rows(rows):
    for line in rows[:8]:
        match = re.match(ur'^(.{1,40}) (\d{1,3})% — (.+)$', line)
        if not match:
            continue
        role, level, skills = match.groups()
        code = ROLES.get(role.lower())
        label = tile(code, 116, 28) if code else font(role, BRIGHT, 14)
        parts = []
        width = 116
        for skill in skills.split(u', ')[:12]:
            name, sep, progress = skill.rpartition(u' ')
            if not sep or not re.match(ur'^\d{1,3}%$', progress):
                continue
            icon = perk_icons().get(name)
            item = icon or font(name, MUTED, 13)
            if progress != '100%':
                item += u' ' + stat_value(progress)
            size = (36 if icon else len(name) * 7 + 8) + (32 if progress != '100%' else 0)
            if parts and width + size > 368:
                yield label + u' '.join(parts)
                label, parts, width = tile('blank', 116, 28), [], 116
            width += size
            parts.append(item)
        if not parts:
            parts.append(font(u'Без навыков', MUTED, 13))
        if level != '100':
            parts.append(font(u'Роль %s%%' % level, WAITING, 13))
        yield label + u' '.join(parts)


def quick_text(card, model=None, age=None):
    model = model or {}
    body = card.get('body', u'').splitlines()
    setup = card.get('setup')
    lines = []
    vehicle = model.get('vehicle')
    if not vehicle and body and card.get('cd', 1) and (len(body) > 1 or setup):
        vehicle = body[0].split(u'  •  ')[0]
    level = model.get('level', 0)
    tier = LEVELS[level] if isinstance(level, (int, long)) and 0 < level < len(LEVELS) else u''
    info = u' · '.join(x for x in (tier, CLASSES.get(model.get('type'))) if x)
    if vehicle:
        image = game_image('shop/vehicles/180x135', model.get('art'), 152, 114)
        if image:
            lines.append(image)
        lines.append(font(vehicle, BRIGHT, 23) + (u'    ' + font(info, ACCENT, 16) if info else u''))
    if card.get('excluded') is True:
        warning = u'Не подходит по условиям команды'
        lines.append(font(warning, WAITING, 14))
    crew = re.search(ur'^Экипаж (\d+)/(\d+)', card.get('body', u''), re.M)
    if crew:
        color = READY if crew.group(1) == crew.group(2) else WAITING
        lines.append(font(crew.group(), color, 15))
    if isinstance(setup, dict) and setup:
        lines.extend(setup_rows(setup))
    elif len(body) == 1 and body[0] != vehicle:
        lines.append(font(body[0], MUTED, 13))
    else:
        for line in body:
            if line.startswith((u'Оборудование —', u'Снаряжение —')):
                lines.append(font(line, MUTED, 13))
    if crew:
        roles = list(crew_rows(card['body'][crew.end():].splitlines()[1:]))
        if roles:
            lines.append(font(u'Навыки экипажа', ACCENT, 16))
            lines.extend(roles)
    if age is not None:
        lines.append(font(u'Обновлено %d с назад' % age, MUTED, 12))
    return u'\n'.join(lines)


def vehicle_stats(cd):
    from helpers import dependency
    from skeletons.gui.shared import IItemsCache
    dossier = dependency.instance(IItemsCache).items.getVehicleDossier(cd)
    modes = {}
    groups = [('Random', {}), ('Clan', {}), ('FortBattles', {}), ('FortSorties', {}), ('Ranked', {})]
    try:
        from skeletons.gui.game_control import IComp7Controller
        seasons = dependency.instance(IComp7Controller).getStatsSeasonsKeys()
    except Exception:
        seasons = ('1', '2', '3', '4')  # ProfileTechniquePage in 1.47
    groups.extend(('Comp7', dict(season=s)) for s in seasons if s)
    for mode, params in groups:
        try:
            block = getattr(dossier, 'get' + mode + 'Stats')(**params)
            count = block.getBattlesCount()
            if not count:
                continue
            row = dict(battles=int(count))
            for key in ('WinsCount', 'SurvivedBattlesCount', 'AvgDamage', 'AvgXP',
                        'AvgFrags', 'AvgDamageReceived', 'AvgEnemiesSpotted'):
                try:
                    value = getattr(block, 'get' + key)()
                    if isinstance(value, (int, long, float)):
                        row[key] = round(value, 2)
                except Exception:
                    pass
            key = 'Comp7_' + str(params['season']) if params else mode
            modes[key] = row
        except Exception:
            continue
    return modes


def expanded(v):
    data = fields(v, 'xp dailyXPFactor health repairCost ammoMaxSize ammoMinSize nationID role typeUserName shortUserName chassisType '
                  'isPremium isElite isFullyElite isSpecial isCollectible isEvent isUnique isRented rentalIsOver '
                  'isInBattle isInPrebattle isInUnit isDisabled isLocked isBroken isAlive isCrewFull isAmmoFull '
                  'isPostProgressionActive isPostProgressionExists isRoleSlotActive isSetupSwitchActive '
                  'isAutoRepair isAutoEquip isAutoLoad isAutoLoadFull isAutoEquipFull isXPToTman')
    data['roleName'] = data.get('role')
    try:
        data['stats'] = vehicle_stats(v.intCD)
    except Exception:
        pass
    data['modules'], data['loadout'], data['presets'] = {}, {}, {}
    for key in ('chassis', 'turret', 'gun', 'engine', 'radio', 'fuelTank'):
        try:
            data['modules'][key] = item_info(getattr(v, key))
        except Exception:
            pass
    for key in ('optDevices', 'consumables', 'shells', 'battleBoosters', 'battleAbilities'):
        try:
            group = getattr(v, key)
            data['loadout'][key] = loadout_info(group.installed)
            layouts = group.setupLayouts
            data['presets'][key] = dict(active=layouts.layoutIndex,
                variants={str(i): loadout_info(items) for i, items in layouts.setups.iteritems()})
        except Exception:
            pass
    data['crew'] = []
    for slot, member in v.crew:
        row = dict(slot=slot, filled=member is not None)
        if member is not None:
            row.update(fields(member, 'role roleUserName roleLevel realRoleLevel efficiencyRoleLevel rankUserName '
                              'isInNativeTank isUntrained earnedSkillsCount chosenFreeSkillsCount newSkillCount'))
            row['skills'] = [fields(s, 'name userName level isActive isFree') for s in member.skills]
        data['crew'].append(row)
    try:
        data['maxHealth'] = int(v.descriptor.maxHealth)
    except Exception:
        pass
    try:
        data['research'] = dict(zip(('unlocked', 'remaining', 'total'),
                                    [sorted(map(int, ids)) for ids in v.getEliteStatusProgress()]))
    except Exception:
        pass
    try:
        steps = []
        for step in v.postProgression.iterOrderedSteps():
            entry = fields(step, 'stepID level')
            value = step.isReceived
            entry['received'] = bool(value() if callable(value) else value)
            if hasattr(step.action, 'getPurchasedID'):
                entry['choice'] = step.action.getPurchasedID()
            steps.append(entry)
        data['fieldMods'] = steps
    except Exception:
        pass
    return data


@measured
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
            print '[Clan Tanks Manager] Battle close HTTP', getattr(response, 'responseCode', '?')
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
            traceback.print_exc()
        callback(response)
    headers = [('Authorization', 'Bearer ' + str(_config['key'])), ('Content-Type', 'application/json')]
    body = json.dumps(dict(room=room, player=player, card=card, seq=next_sequence(), visit=_visit, battle=battle), ensure_ascii=False, separators=(',', ':')).encode('utf8')
    BigWorld.fetchURL(str(_config['url']), received, headers, 4.0, 'POST', body)


@measured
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
            traceback.print_exc()


def safe_changed(*args, **kwargs):
    try:
        selection_changed()
    except Exception:
        traceback.print_exc()



def clean(value):
    if isinstance(value, str):
        value = value.decode('utf8', 'replace')
    return re.sub(ur'[<>{}&\x00-\x1f]', u' ', unicode(value)).strip()[:100]


def equipment(group):
    return u', '.join(clean(x.userName) for x in group.installed.getItems(True)) or u'нет'


def compact_json(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(',', ':')).encode('utf8')


def snapshot(vehicle, selected, setup=None, encoded=None):
    status = u'в комнате' if selected else u'в ангаре, выбор не подтверждён'
    if selected is None:
        status = u'в ангаре'
    lines = [u'%s  •  %s ур.  •  %s' % (clean(vehicle.userName), vehicle.level, status)]
    for label, attr in [(u'Орудие', 'gun'), (u'Башня', 'turret'), (u'Двигатель', 'engine'),
                        (u'Ходовая', 'chassis'), (u'Радиостанция', 'radio')]:
        item = getattr(vehicle, attr, None)
        if item:
            lines.append(u'%s — %s' % (label, clean(item.userName)))
    for label, attr in [(u'Оборудование', 'optDevices'), (u'Снаряжение', 'consumables')]:
        try:
            lines.append(label + u' — ' + equipment(getattr(vehicle, attr)))
        except (AttributeError, TypeError):
            lines.append(label + u' — н/д')
    lines.append(u'Экипаж %d/%d' % (sum(t is not None for _, t in vehicle.crew), len(vehicle.crew)))
    for idx, member in vehicle.crew:
        if member is None:
            lines.append(u'Место %d свободно' % (idx + 1))
            continue
        perks = u', '.join(u'%s %s%%' % (clean(s.userName), s.level) for s in member.skills)
        lines.append(u'%s %s%% — %s' % (clean(member.roleUserName), member.roleLevel, perks or u'без навыков'))
    card = dict(cd=int(vehicle.intCD), body=u'\n'.join(lines)[:2400])
    if selected is not None:
        card['setup'] = setup if setup is not None else compact_setup(vehicle)
    if selected is None:
        percent = 100 if vehicle.isElite else None
        try:
            unlocked, _, total = vehicle.getEliteStatusProgress()
            if total:
                percent = 100 * len(unlocked) // len(total)
        except (TypeError, AttributeError, ValueError):
            pass
        crew = '%d/%d' % (sum(t is not None for _, t in vehicle.crew), len(vehicle.crew))
        card.update(schema=2, name=clean(vehicle.userName), level=int(vehicle.level), elite=bool(vehicle.isElite),
                    progress=percent, state=readiness(vehicle), crew=crew,
                    type=clean(getattr(vehicle, 'type', ''))[:30],
                    art=clean(getattr(vehicle, 'name', '')).split(':')[-1])
        try:
            card['details'] = expanded(vehicle)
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
    if _compress_upload and len(raw) >= 2048:
        try:
            import zlib
            compressed = zlib.compress(raw, 1)
            if len(compressed) < len(raw):
                return compressed, True
        except ImportError:
            pass
    return raw, False


@measured
def send_hangar(owner, cards, full=False, encoded=None):
    if not allowed():
        return
    epoch, sent = _epoch, time.clock()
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
    headers = [('Authorization', 'Bearer ' + str(_config['key'])), ('Content-Type', 'application/json')]

    body, compressed = upload_body(data, encoded)
    if compressed:
        headers.append(('Content-Encoding', 'deflate'))

    def received(response):
        global _last_upload, _compress_upload
        code = getattr(response, 'responseCode', '?')
        if code == 200:
            _export_due[owner] = max(_export_due.get(owner, 0), started + 300.0)
        if epoch != _epoch or not allowed():
            return
        print '[Clan Tanks Manager] Hangar HTTP', code, '%.1f ms' % ((time.clock()-sent)*1000)
        # A proxy can reject a binary body. Keep the same API and disable compression for this session.
        if compressed and code in (400, 415):
            _compress_upload = False
            send_hangar(owner, cards, full, encoded)
            return
        if code == 409 and 'base' in data:
            _last_upload = None
            send_hangar(owner, cards, True, encoded)
            return
        if code == 200:
            _last_upload = None
            try:
                base = json.loads(response.body).get('base')
                if base:
                    _last_upload = (owner, base, current)
            except Exception:
                pass
            progress(100, u'Clan Tanks Manager • Проверено машин — %d, отправлено — %d' % (len(cards), len(data['tanks'])))
        else:
            if _publishing and (not isinstance(code, (int, long)) or code <= 0 or code >= 500 or code in (408, 429)):
                progress(0, u'Clan Tanks Manager • Сбой отправки (HTTP %s). Повтор через 30 с' % code)
                schedule_export(30.0)
            else:
                progress(0, u'Clan Tanks Manager • Сбой отправки (HTTP %s). Повторить — F9' % code)
    print '[Clan Tanks Manager] Upload', len(data['tanks']), 'tanks,', len(body), 'bytes', 'deflate' if compressed else 'json'
    BigWorld.fetchURL(_base + '/v1/hangars', received, headers, 20.0, 'POST', body)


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
        traceback.print_exc()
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
    encoded = {} if _publishing else None
    cards = []

    @measured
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
                progress(0, u'Clan Tanks Manager • Сбор прерван')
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
                    output.write(json.dumps(cards, ensure_ascii=False, indent=2).encode('utf8'))
                print '[Clan Tanks Manager] Exported:', len(cards)
            if _publishing:
                valid = [card for card in cards if 'state' in card]
                if valid:
                    send_hangar(owner, valid, encoded=encoded)
                    return
                progress(0, u'Clan Tanks Manager • Нет данных для отправки')
                return
            progress(100, u'Clan Tanks Manager • Сохранено машин — %d' % total)
        except Exception:
            progress(0, u'Clan Tanks Manager • Ошибка обновления')
            traceback.print_exc()
    _started, _skipped = time.time(), 0
    _exporting = True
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


@measured
def roster(view, kind, roles=None):
    entity = view.prbEntity
    result = {}
    if kind in ('fort', 'comp7', 'squad'):
        number, unit = entity.getUnit()
        squad = kind in ('comp7', 'squad')
        slots = {}
        if squad:
            try:
                for slot in entity.getSlotsIterator(number, unit):
                    if slot.player:
                        slots[str(slot.player.dbID)] = slot
            except (AttributeError, TypeError, KeyError):
                pass
        number = number or entity.getID()
        for pid, p in entity.getPlayers().iteritems():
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
                roles[str(pid)] = dict(commander=player_flag(p, 'isCommander'),
                                       group=None if assigned is None else 'main' if assigned else 'reserve')
    else:
        number = entity.getID()
        for key, group in entity.getRosters().iteritems():
            for p in group:
                vehicle = p.getVehicle() if p.isVehicleSpecified() else None
                cd = vehicle.intCD if vehicle else None
                result[str(p.dbID)] = (clean(p.name), cd, ready_flag(p))
                if roles is not None:
                    role = None
                    try:
                        from gui.prb_control.settings import PREBATTLE_ROSTER as R
                        if key == R.UNASSIGNED:
                            role = 'reserve'
                        elif key in (R.ASSIGNED_IN_TEAM1, R.ASSIGNED_IN_TEAM2):
                            role = 'main'
                    except (ImportError, AttributeError):
                        pass
                    if vehicle and player_flag(vehicle, 'isObserver'):
                        role = 'observer'
                    roles[str(p.dbID)] = dict(commander=player_flag(p, 'isCommander'), group=role)
    if not number:
        return None, {}
    return dict(kind=kind, id=str(number)), result


def room_rules(entity, kind):
    # Evaluate each player's own team and slot. Missing rules never ban a vehicle.
    levels, slot, checks = [], [], []
    if kind in ('train', 'special'):
        limits = entity.getTeamLimits()
        if not limits:
            return None
        bounds = limits.get('level')
        if bounds and 0 < bounds[0] <= bounds[1] <= 20:
            levels = range(bounds[0], bounds[1] + 1)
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


class SquadView(object):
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
    entity = dispatcher.getEntity() if dispatcher else None
    if _active:
        if not isinstance(_active.view, SquadView) or _active.view.prbEntity is entity:
            return
        old, _active = _active, None
        old.close()
    if isinstance(entity, SquadEntity) and not getattr(BigWorld.player(), 'arena', None):
        kind = 'comp7' if 'comp7' in type(entity).__module__ else 'squad'
        _active = Room(SquadView(entity), kind)
        _active.tick()


def lookup(text, names):
    plain = re.sub(ur'<[^>]+>|\{[^}]+\}', u' ', text)
    words = set(re.findall(ur'[\w]+', plain))
    matches = [pid for pid, (name, _, _) in names.iteritems() if name and name in words]
    return matches[0] if len(matches) == 1 else None


def usable_card(card):
    return card.get('setup') or u'\n' in card.get('body', u'')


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
        self.sent = 0
        self.rules = self.rules_key = None
        self.rules_at = 0
        self.vehicle_events = {}
        self.tooltip_state = ()
        self.waiting = {}
        self.lookups = {}
        self.snapshots = {}
        self.web_only = False
        self.panel = None
        self.roles = {}
        self.hover = None
        self.retry_after = 0
        self.roster_missing = None

    def wake(self):
        import BigWorld
        if self.timer is not None:
            BigWorld.cancelCallback(self.timer)
        self.timer = BigWorld.callback(0.1, self.tick)

    def request(self, card, callback):
        post_sync(self.room, self.player, card, callback)

    def close_panel(self):
        if self.panel:
            self.panel.close()
            self.panel = None

    def close(self):
        import BigWorld
        self.close_panel()
        if self.timer is not None:
            BigWorld.cancelCallback(self.timer)
        self.hover = None
        if self.room:
            self.request(None, lambda response: None)

    @measured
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
            roles = {}
            room, names = roster(self.view, self.kind, roles)
            if not room or self.player not in names:
                # A roster can be empty for a frame when the game rebuilds slots.
                self.last = None
                if self.roster_missing is None:
                    self.roster_missing = time.time()
                elif time.time() - self.roster_missing >= 2:
                    self.close_panel()
                    self.cards.clear()
                    self.names.clear()
                    self.lookups.clear()
                    self.snapshots.clear()
                    self.waiting.clear()
                    self.hover = None
                    self.tooltip_state = ()
                return
            self.roster_missing = None
            if room != self.room:
                self.close_panel()
                self.cards.clear()
                self.vehicle_events.clear()
                self.lookups.clear()
                self.snapshots.clear()
                self.waiting.clear()
                self.hover = None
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
            if _roster_ui and not self.panel:
                import sys
                self.panel = _roster_ui.Panel(sys.modules[__name__], self)
                if self.kind != 'squad':
                    panel = self.panel
                    BigWorld.callback(.25, lambda: panel.toggle() if self.panel is panel and not panel.touched else None)
            for pid in set(self.cards) | set(self.waiting) | set(self.lookups):
                if pid not in names:
                    self.cards.pop(pid, None)
                    self.lookups.pop(pid, None)
                    self.waiting.pop(pid, None)
                elif pid in self.cards and names[pid][1] and names[pid][1] != self.cards[pid][1].get('cd'):
                    del self.cards[pid]
            cd = names[self.player][1]
            vehicle = g_currentVehicle.item
            squad = self.kind in ('comp7', 'squad')
            empty = not cd and (not squad or self.player in self.vehicle_events)
            candidate = vehicle.intCD if squad and not cd and not empty and vehicle else None
            if cd and (not vehicle or vehicle.intCD != cd):
                vehicle = inventory().get(cd)
            sent = time.time()
            current_setup = compact_setup(vehicle) if cd and vehicle and vehicle.intCD == cd else None
            key = (room, tuple(sorted(names.items())), current_setup, roles, candidate, empty)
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
            if _publishing:
                card['roster'] = visible_members(names)
                for row in card['roster']:
                    if not row['cd'] and (not squad or row['player'] in self.vehicle_events):
                        row['unselected'] = True
                    row.update(roles.get(row['player'], {}))
                try:
                    rules_key = (room, cd, current_setup)
                    if self.rules_key != rules_key or sent - self.rules_at >= 5:
                        self.rules = room_rules(self.view.prbEntity, self.kind)
                        self.rules_key, self.rules_at = rules_key, sent
                    rules = self.rules
                    if rules:
                        card['rules'] = rules
                        card['excluded'] = bool(cd and (cd in rules['blocked'] or
                            (rules['slot'] and cd not in rules['slot']) or
                            (vehicle and rules['levels'] and vehicle.level not in rules['levels'])))
                except Exception:
                    pass
            self.last, self.sent = key, sent
            self.retry_after = sent + 6.0
            # A squad may report no local selection while a peer sees it.
            if not squad or cd or empty or self.player not in self.cards:
                self.cards[self.player] = (sent, card)
            self.request(card, lambda resp: self.receive(room, sent, resp))
            # The observer's report can arrive before the owner's new selection.
            # Prefetch a change, never fan out on first entering a large room.
            for pid, (_, selected, _) in names.iteritems():
                if selected and pid in previous_names and previous_names[pid][1] != selected:
                    self.lookup_card(pid)
            self.refresh_tooltips()
        except Exception:
            if not self.warned:
                traceback.print_exc()
                self.warned = True

    def receive(self, room, sent, response):
        if self is not _active or room != self.room or sent != self.sent:
            return
        try:
            if response.responseCode != 200:
                raise ValueError('HTTP %s' % response.responseCode)
            cards = json.loads(response.body)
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
                print '[Clan Tanks Manager] Sync failed:', getattr(response, 'responseCode', '?')
                self.warned = True
            self.retry_after = time.time() + 3

    def lookup_card(self, pid, preview=None):
        if not _base or not self.room or pid not in self.names or self is not _active or not allowed():
            return
        import BigWorld
        room, cd = self.room, preview or self.names[pid][1] or 0
        if not cd and (self.web_only or self.kind not in ('squad', 'comp7') or pid in self.vehicle_events):
            return
        now = time.time()
        stamp, live = self.cards.get(pid, (0, {}))
        if now-stamp < 25 and (not cd or live.get('cd') == cd) and usable_card(live):
            return
        cached = self.snapshots.get((pid, cd))
        if cached and now-cached[0] < 25:
            return
        last = self.lookups.get(pid)
        if last and last[0] == cd and now-last[1] < 4:
            return
        if sum(1 for _, start in self.lookups.values() if now-start < .25) >= 4:
            return
        token = self.lookups[pid] = (cd, now)
        if not preview:
            self.waiting[pid] = token

        def current():
            return (self is _active and self.room == room and allowed() and
                    self.lookups.get(pid) is token and pid in self.names and
                    (preview or (self.names[pid][1] or 0) == cd) and (cd or pid not in self.vehicle_events))

        def fetch_snapshot():
            # The deployed website also exposes an exact single-vehicle read.
            # Never send the mod credential to a public web route.
            if not cd:
                return
            import hashlib
            public = hashlib.sha256(str(pid)).hexdigest()[:16]
            url = '%s/api/tank/%s/%d' % (_base, public, cd)
            BigWorld.fetchURL(str(url), lambda r: received(r, True), [], 2.0, 'GET')

        def received(response, web=False):
            if not current():
                return
            try:
                code = response.responseCode
                if not web and code in (404, 405):
                    self.web_only = True
                    fetch_snapshot()
                    return
                card = json.loads(response.body) if code == 200 and len(response.body) <= 131072 else None
                if web and isinstance(card, dict):
                    card = dict(cd=card.get('cd'), body=card.get('body'), age=0, snapshot=True,
                                setup=(card.get('details') or {}).get('loadout'))
                if valid_card(card) and card.get('cd') and (not cd or card['cd'] == cd) and usable_card(card):
                    if (card.get('snapshot') or preview) and cd:
                        # Keep only what the tooltip renders, including on web fallback.
                        gear = card.get('setup') or {}
                        card['setup'] = {key: [{k: item[k] for k in ('icon','name','variant','count') if k in item}
                            for item in gear[key][:6] if isinstance(item, dict)]
                            for key, _ in GROUPS if isinstance(gear.get(key), list)}
                        if len(self.snapshots) >= 32:
                            del self.snapshots[min(self.snapshots, key=lambda k:self.snapshots[k][0])]
                        self.snapshots[pid, cd] = (now, card)
                        hover_log('tank snapshot received' if web else 'compact snapshot received')
                    elif not card.get('snapshot'):
                        stamp = now - max(0, card['age']) / 1000.
                        previous, old = self.cards.get(pid, (0, {}))
                        if stamp >= previous or not usable_card(old):
                            self.cards[pid] = (stamp, card)
                            hover_log('live player card received')
                elif not preview:
                    self.waiting[pid] = (cd, 0)
                self.refresh_tooltips()
            except Exception as error:
                hover_log('lookup response: ' + type(error).__name__)

        try:
            if self.web_only:
                fetch_snapshot()
            else:
                data = dict(room=room, player=pid)
                if cd:
                    data['cd'] = cd
                url = _base + ('/v1/tank' if cd else '/v1/player')
                headers = [('Authorization', 'Bearer ' + str(_config['key'])), ('Content-Type', 'application/json')]
                BigWorld.fetchURL(str(url), received, headers, 2.0, 'POST', json.dumps(data))
        except Exception as error:
            hover_log('lookup: ' + type(error).__name__)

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
            return (name, cd, ready, card.get('body'), card.get('setup'), bool(card.get('excluded')), False)
        snapshot_at, snapshot = self.snapshots.get((pid, cd), (0, None))
        if snapshot and now-snapshot_at < 25:
            return (name, cd, ready, snapshot['body'], snapshot.get('setup'), False, True)
        if cd or infer:
            if self.waiting.get(pid, (None,))[0] != (cd or 0):
                self.waiting[pid] = (cd or 0, now)
            loading = now - self.waiting[pid][1] < 2
            message = u'Загрузка данных…' if loading else u'Комплектация не передана' if cd else u'Выбор неизвестен'
        else:
            self.waiting.pop(pid, None)
            message = u'Танк не выбран'
        return (name, cd, ready, message, None, False, False)

    def refresh_tooltips(self):
        if self is not _active:
            return
        if self.panel:
            self.panel.refresh()
        if self.hover:
            manager, pid, mode, old = self.hover
            if pid not in self.names:
                self.hover = None
            else:
                current = self.state(pid)
                if old != current:
                    self.hover = (manager, pid, mode, current)
                    try:
                        redraw(manager, complex_text(self.read(pid)), mode)
                    except Exception as error:
                        hover_log('refresh: ' + type(error).__name__)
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
        except Exception as error:
            hover_log(self.kind + ' refresh failed: ' + type(error).__name__)

    def read(self, pid, full_name=None, persistent=False):
        if pid not in self.names:
            return
        if not persistent:
            self.lookup_card(pid)
        name, cd, ready, body, setup, excluded, snapshot = self.state(pid)
        fresh = not snapshot and (setup or u'\n' in body)
        age = int(time.time()-self.cards[pid][0]) if fresh else None
        rows = visible_members({pid: (name, cd, ready)})
        card = dict(cd=cd, body=body, setup=setup, excluded=excluded)
        header = quick_header(full_name or name, ready)
        if snapshot:
            header += u'   ' + font(u'Снимок ангара', MUTED, 12)
        return header, quick_text(card, rows[0] if rows else None, None if persistent else age)


def redraw(manager, text, mode):
    # Reuse the active Scaleform tooltip without opening another window.
    _, data, linkage = manager._complex.build(mode, getattr(manager, '_ToolTip__isAdvancedKeyPressed', False), text)
    if data:
        manager.show(data, linkage)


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
            traceback.print_exc()
        return result
    return on_change


def bind(cls, kind):
    def enter(original):
        def populate(view, *args, **kwargs):
            global _active
            result = original(view, *args, **kwargs)
            if _space is None:
                return result
            try:
                if _active:
                    _active.close()
                _active = Room(view, kind)
                _active.tick()
            except Exception:
                traceback.print_exc()
            return result
        return populate

    def leave(original):
        def dispose(view, *args, **kwargs):
            global _active
            if _active and _active.view is view:
                room, _active = _active, None
                try:
                    room.close()
                except Exception:
                    traceback.print_exc()
            return original(view, *args, **kwargs)
        return dispose
    hook(cls, '_populate', enter)
    hook(cls, '_dispose', leave)


def tooltip_hidden(original):
    def hide(manager, *args, **kwargs):
        if _active and _active.hover and _active.hover[0] is manager:
            _active.hover = None
        if _horizontal.owner is manager:
            _horizontal.owner = _horizontal.target = None
        return original(manager, *args, **kwargs)
    return hide


def tooltip(original):
    def show(manager, tooltipID, *args, **kwargs):
        room = _active
        if room and tooltipID and not (room.panel and room.panel.drawing):
            try:
                text = tooltipID.decode('utf8', 'replace') if isinstance(tooltipID, str) else tooltipID
                room.hover = None
                if not _horizontal.creating:
                    _horizontal.owner = _horizontal.target = None
                    if not text.startswith('#'):
                        pid = lookup(text.split('{/HEADER}', 1)[0], room.names)
                        if pid:
                            if not text.startswith('{HEADER}<font color="%s" size="19">' % BRIGHT):
                                tooltipID = complex_text(room.read(pid))
                            if manager is not None:
                                room.hover = (manager, pid, args[0] if args else kwargs.get('stateType','INFO'), room.state(pid))
            except Exception:
                traceback.print_exc()
        return original(manager, tooltipID, *args, **kwargs)
    return show


def player_tooltip(original):
    def show(manager, tooltipType, args, stateType):
        if _active:
            _active.hover = None
            _horizontal.owner = _horizontal.target = None
        if _active and args:
            try:
                ids = set()
                for arg in ([args] if isinstance(args, (dict, basestring)) else args):
                    if isinstance(arg, dict):
                        for key in ('dbID', 'databaseID', 'accountDBID', 'accountDbID', 'playerDBID'):
                            if str(arg.get(key)) in _active.names:
                                ids.add(str(arg[key]))
                        for key in ('userName', 'playerName', 'fullName', 'nickname'):
                            if arg.get(key):
                                ids.add(lookup(clean(arg[key]), _active.names))
                    elif isinstance(arg, basestring):
                        ids.add(lookup(clean(arg), _active.names))
                ids.discard(None)
                if len(ids) == 1:
                    card = _active.read(ids.pop())
                    if card:
                        text = complex_text(card)
                        return manager.onCreateComplexTooltip(text, stateType)
            except Exception:
                traceback.print_exc()
        return original(manager, tooltipType, args, stateType)
    return show


HOVER_MARK = 'CTM'
_hover_messages = set()


def hover_log(message):
    if message not in _hover_messages:
        _hover_messages.add(message)
        print '[Clan Tanks Manager] Hover:', message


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
    hover_log(room.kind + ' row populated')
    return dict(row, fullName=(header + u'\n' + body).encode('utf-8'))


def training_tooltips(original):
    # TrainingPlayerItemRendererBase calls the local Flash show(fullName)
    # directly, bypassing both Python tooltip creation callbacks.
    def make(view, *args, **kwargs):
        result = original(view, *args, **kwargs)
        room = _active
        if room and room.kind == 'train' and room.view is view:
            try:
                return dict(result, listData=[tooltip_row(room, row) for row in result['listData']])
            except Exception as error:
                hover_log('training fallback: ' + type(error).__name__)
        return result
    return make


def fort_tooltips(original):
    def send(view, hasRestrictions, slots):
        room = _active
        if room and room.kind == 'fort' and room.view is view:
            try:
                slots = [dict(slot, player=tooltip_row(room, slot['player']))
                         if slot.get('player') else slot for slot in slots]
            except Exception as error:
                hover_log('fort fallback: ' + type(error).__name__)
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
        self.creating = False
        self.misses = 0
        self.failures = 0

    def clear(self):
        owner, self.owner, self.target = self.owner, None, None
        if owner is not None:
            try:
                owner.hide()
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
                hover_log('horizontal window hidden')
                self.stop()
                return
            if room and room.panel and room.panel.hover:
                self.clear()
            elif room and room.kind in ('squad', 'comp7'):
                self.update(view, room, window)
            else:
                self.clear()
            self.failures = 0
            self.timer = BigWorld.callback(0.1, self.poll)
        except Exception as error:
            import sys
            tb = sys.exc_info()[2]
            while tb.tb_next:
                tb = tb.tb_next
            hover_log('horizontal fallback %s line %s' % (type(error).__name__, tb.tb_lineno))
            # A transient view-model error should not disable hover until reopening.
            self.failures += 1
            if self.failures >= 3:
                self.stop()
            else:
                self.timer = BigWorld.callback(1.0, self.poll)

    def update(self, view, room, window):
        import GUI
        from helpers import dependency
        from skeletons.gui.app_loader import IAppLoader
        width, height = window.size
        left, top = window.globalPosition
        if not width or not height:
            self.clear()
            return
        if not getattr(self, 'reported', False):
            hover_log('horizontal bounds %dx%d at %d,%d focus=%s' % (width, height, left, top, window.isFocused))
            self.reported = True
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
        hover_log('horizontal window: %d slots, %d members' % (len(slots), len(room.names)))
        slot = horizontal_slot(slots, (left, top), (width, height), point)
        if slot is None:
            self.misses += 1
            if self.misses >= 2:
                self.clear()
            return
        self.misses = 0
        hover_log('horizontal occupied slot')
        pid = str(slot.player.getAccID())
        if pid not in room.names:
            pid = lookup(clean(slot.player.commonData.getName()), room.names)
        if pid not in room.names:
            self.clear()
            return
        if room.hover:
            # The game's own slot tooltip has priority over hit-testing.
            return
        target = (pid, room.state(pid))
        if self.target == target:
            return
        text = squad_card(room, slot)
        if not text:
            return
        manager = dependency.instance(IAppLoader).getApp().getToolTipMgr()
        if self.owner is manager and hasattr(manager, '_complex'):
            redraw(manager, text, 'INFO')
        else:
            self.creating = True
            try:
                manager.onCreateComplexTooltip(text, 'INFO')
            finally:
                self.creating = False
        self.owner, self.target = manager, target
        hover_log('horizontal card shown')


_horizontal = HorizontalHover()


def squad_visibility(original, shown):
    def change(view, *args, **kwargs):
        if not shown and _horizontal.view is view:
            _horizontal.stop()
        result = original(view, *args, **kwargs)
        if shown:
            try:
                _horizontal.start(view)
            except Exception as error:
                hover_log('horizontal start: ' + type(error).__name__)
        return result
    return change


def note_squad_layout(view):
    # The game chooses horizontal, compact or vertical for each mode.
    try:
        model = view.viewModel
        layout = 'vertical'
        if model.getIsHorizontal():
            layout = 'compact' if model.getIsShort() else 'horizontal'
        hover_log(type(view).__name__ + ' native ' + layout)
    except AttributeError:
        pass


def existing_squad():
    # A restored platoon can be visible before hangar readiness.
    try:
        from helpers import dependency
        from skeletons.gui.impl import IGuiLoader
        from gui.impl.gen import R
        windows = dependency.instance(IGuiLoader).windowsManager
        view = windows.getViewByLayoutID(R.views.lobby.platoon.MembersWindow())
        if view is not None:
            note_squad_layout(view)
            view._updateMembers()
            _horizontal.start(view)
    except Exception as error:
        hover_log('initial view unavailable: ' + type(error).__name__)


def squad_layout(original):
    def initialize(view, *args, **kwargs):
        global _room_timer
        result = original(view, *args, **kwargs)
        note_squad_layout(view)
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
            if data.getName() and not data.getRating() and allowed():
                data.setRating(HOVER_MARK)
                hover_log('enabled for unrated slot')
        except Exception as error:
            hover_log('slot unavailable: ' + type(error).__name__)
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
                    hover_log('rating slot received' if rating_tip else 'member target received')
                    text = squad_card(room, slot)
                    if text:
                        from gui.impl import backport
                        info = backport.createTooltipData(tooltip=text, isSpecial=False,
                                                          specialAlias=None, specialArgs=())
                        window = backport.BackportTooltipWindow(info, view.getParentWindow())
                        window.load()
                        hover_log('rich squad card loaded')
                        return window
                elif rating_tip:
                    hover_log('rating slot unavailable')
            except Exception as error:
                hover_log('backport fallback: ' + type(error).__name__)
        return original(view, event)
    return create


def key_down(event):
    if not allowed():
        return
    import Keys
    import BigWorld
    if getattr(BigWorld.player(), 'arena', None) is not None:
        return
    if event.key == getattr(Keys, 'KEY_F6', None) and _active and _active.panel:
        _active.panel.toggle()
    if event.key == Keys.KEY_F7 and _base:
        try:
            from gui.shared.event_dispatcher import showBrowserOverlayView
            from gui.clans.clan_cache import g_clanCache
            from urllib import quote
            clan = clean(g_clanCache.clanAbbrev or '').strip('[]')
            query = 'clan=' + quote(clan.encode('utf8'))
            if _active and _active.room and _publishing:
                query += '&room=' + quote(_active.room['kind'] + ':' + _active.room['id'])
            showBrowserOverlayView(_base + '/?' + query)
        except Exception:
            traceback.print_exc()
    if event.key == Keys.KEY_F9:
        try:
            export_hangar()
        except Exception:
            traceback.print_exc()


def listen(event, handler):
    event += handler
    _events.append((event, handler))


def battle_start(*args, **kwargs):
    global _room_signal, _visit
    signal, _room_signal = _room_signal, None
    try:
        if signal and time.time() - signal[2] < 25:
            # One asynchronous control message. No hangar or roster data.
            post_sync(signal[0], signal[1], None, None, battle=True)
    except Exception:
        traceback.print_exc()
    finally:
        _visit = 0
        pause()


def disconnected(*args, **kwargs):
    global _room_signal, _visit
    _room_signal, _visit = None, 0
    pause()


def arena_failed(*args, **kwargs):
    try:
        from gui.game_loading.resources.consts import Milestones
        milestone(Milestones.HANGAR_READY)
    except Exception:
        traceback.print_exc()


def init():
    try:
        from PlayerEvents import g_playerEvents
        listen(g_playerEvents.onLoadingMilestoneReached, milestone)
        listen(g_playerEvents.onAccountBecomeNonPlayer, pause)
        listen(g_playerEvents.onArenaCreated, battle_start)
        listen(g_playerEvents.onAvatarBecomePlayer, battle_start)
        listen(g_playerEvents.onDisconnected, disconnected)
        listen(g_playerEvents.onArenaJoinFailure, arena_failed)
    except Exception:
        traceback.print_exc()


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
            _space.onSpaceDestroy += pause
        model_ready()
    except Exception:
        traceback.print_exc()


def loaded():
    return _space is not None and player_flag(_space, 'spaceInited') and player_flag(_space, 'isModelLoaded')


def model_ready(*args, **kwargs):
    global _start_timer
    if _running or _start_timer is not None or not loaded():
        return
    import BigWorld
    epoch = _epoch
    _start_timer = BigWorld.callback(0.0, lambda: activate(epoch))


@measured
def activate(epoch):
    import BigWorld
    global _running, _start_timer, _selection_timer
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
        schedule_export(remaining_delay())
    if _publishing or _config.get('enabled') is True:
        _selection_timer = BigWorld.callback(5.0, selection_heartbeat)
    if _config.get('enabled') is True:
        if _active:
            _active.wake()
        try:
            watch_squads()
            existing_squad()
        except Exception:
            traceback.print_exc()


def server_base(url):
    if not re.match(r'^(https://[a-zA-Z0-9.-]+|http://127\.0\.0\.1)(:\d+)?(?:/[a-zA-Z0-9_-]+)*/v1/sync\Z', url):
        raise ValueError('invalid URL')
    return str(url)[:-len('/v1/sync')]


# Replaced at package build time; there is no remote script or page download.
PROGRESSION_JS = None
PROGRESSION_ORIGIN = 'https://shevents-ru-static.lstprod.net/'
_progress_sent = None


def progression_listener(original):
    def init(listener, browser):
        from _weakref import ref
        original(listener,browser)
        listener._ctm_browser = ref(browser)
        listener._ctm_progress = None
    return init


def progression_begin(original):
    def begin(listener, frameId, isMainFrame, url):
        if isMainFrame:
            listener._ctm_progress = None
        return original(listener, frameId, isMainFrame, url)
    return begin


def progression_finish(original):
    def finish(listener, frameId, isMainFrame, url, httpStatusCode):
        result = original(listener, frameId, isMainFrame, url, httpStatusCode)
        if not (isMainFrame and _publishing and PROGRESSION_JS and isinstance(url,basestring)
                and url.startswith(PROGRESSION_ORIGIN) and allowed()):
            return result
        try:
            token = listener._ctm_progress = (_epoch, account_id())
            listener._ctm_ready = False
            def install(attempt=0):
                if (listener._ctm_progress is not token or listener._ctm_ready or
                        token[0]!=_epoch or not _publishing or not allowed()):
                    return
                browser = listener._ctm_browser()
                if not browser:
                    return
                try:
                    browser.executeJavascript(PROGRESSION_JS, frameId if not attempt else '')
                    print '[Clan Tanks Manager] Event reader started', attempt
                except Exception:
                    print '[Clan Tanks Manager] Event reader start failed', attempt
                    traceback.print_exc()
                if not attempt and not listener._ctm_ready:
                    import BigWorld
                    BigWorld.callback(2.0,lambda:install(1))
            install()
        except Exception:
            print '[Clan Tanks Manager] Event page unavailable'
            traceback.print_exc()
        return result
    return finish


def account_id():
    import account_helpers
    return str(account_helpers.getAccountDatabaseID())


def publish_progress(data):
    import BigWorld
    from gui.clans.clan_cache import g_clanCache
    global _progress_sent
    if not isinstance(data, dict) or set(data) != set(('season','title','dates','locked','level','tasks')):
        return
    if not isinstance(data['tasks'], list) or not 1 <= len(data['tasks']) <= 32:
        return
    for task in data['tasks']:
        if not isinstance(task, dict) or set(task) != set(('label','repeat','done','value','goal')):
            return
    if data['level'] is not None and (not isinstance(data['level'], dict) or set(data['level']) != set(('value','goal'))):
        return
    clan = clean(g_clanCache.clanAbbrev or '').strip('[]')
    if not clan:
        print '[Clan Tanks Manager] Progress skipped: clan unavailable'
        return
    body = compact_json(dict(player=account_id(), clan=clan, name=clean(BigWorld.player().name), event=data))
    if len(body) > 32768 or (_progress_sent and _progress_sent[0] == body and time.time()-_progress_sent[1]<300):
        return
    print '[Clan Tanks Manager] Progress read', len(data['tasks']), 'tasks, counters', sum(t['value'] is not None for t in data['tasks']), 'locked', data['locked']
    epoch = _epoch
    attempts = [0]
    def send():
        if epoch==_epoch and _publishing and allowed() and not (_progress_sent and _progress_sent[1]>=started):
            attempts[0]+=1
            BigWorld.fetchURL(str(_base+'/v1/progress'),received,headers,8.0,'POST',body)
    started = time.time()
    def received(response):
        global _progress_sent
        code = getattr(response, 'responseCode', None)
        print '[Clan Tanks Manager] Progress HTTP', code, 'tasks', len(data['tasks'])
        if epoch == _epoch and code == 200:
            _progress_sent = (body,time.time())
        elif epoch==_epoch and attempts[0]<3 and (not code or code<0 or code>=500 or code in (408,429)):
            BigWorld.callback(2.0*attempts[0],send)
    headers = [('Authorization', 'Bearer ' + str(_config['key'])), ('Content-Type', 'application/json')]
    send()


def progression_message(original):
    def message(listener, level, message, lineNumber, source, viewId):
        prefix = 'CTM_PROGRESS:'
        if not isinstance(message, basestring) or not message.startswith(prefix):
            return original(listener, level, message, lineNumber, source, viewId)
        try:
            if (_publishing and allowed() and len(message)<=32768 and
                    getattr(listener, '_ctm_progress', None) == (_epoch, account_id())):
                data = json.loads(message[len(prefix):])
                listener._ctm_ready = True
                if data == 'ready':
                    print '[Clan Tanks Manager] Progress reader ready'
                elif isinstance(data, dict) and 'probe' in data:
                    counts = data['probe']
                    if isinstance(counts, list) and len(counts) == 5 and all(type(n) is int for n in counts):
                        print '[Clan Tanks Manager] Progress elements', counts
                else:
                    publish_progress(data)
        except Exception as error:
            print '[Clan Tanks Manager] Progress ignored', type(error).__name__
    return message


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
            print '[Clan Tanks Manager] Read only'
            return
        if not re.match(r'^[A-Za-z0-9_-]{32,100}\Z', config['key']):
            raise ValueError('invalid key')
        from CurrentVehicle import g_currentVehicle
        listen(InputHandler.g_instance.onKeyDown, key_down)
        listen(g_currentVehicle.onChanged, safe_changed)
        _config = config
        if config.get('publishHangar') is True:
            _publishing = True
            try:
                from MTWebBrowser import EventListener
                hook(EventListener, '__init__', progression_listener)
                hook(EventListener, 'onBeginLoadingFrame', progression_begin)
                hook(EventListener, 'onFinishLoadingFrame', progression_finish)
                hook(EventListener, 'onAddConsoleMessage', progression_message)
            except (ImportError, AttributeError):
                print '[Clan Tanks Manager] No event browser support'
        if config.get('enabled') is not True:
            return
        from gui.Scaleform.daapi.view.lobby.trainings.TrainingRoomBase import TrainingRoomBase
        from gui.Scaleform.daapi.view.lobby.prb_windows.BattleSessionWindow import BattleSessionWindow
        from gui.Scaleform.daapi.view.lobby.fortifications.stronghold_battle_room import StrongholdBattleRoom
        from gui.Scaleform.framework.tooltip_mgr import ToolTip
        try:
            from gui.mods import ctm_roster
            _roster_ui = ctm_roster
        except ImportError:
            traceback.print_exc()
        bind(TrainingRoomBase, 'train')
        if hasattr(TrainingRoomBase, '_makeAccountsData'):
            hook(TrainingRoomBase, '_makeAccountsData', training_tooltips)
        bind(BattleSessionWindow, 'special')
        bind(StrongholdBattleRoom, 'fort')
        if hasattr(StrongholdBattleRoom, 'as_setMembersS'):
            hook(StrongholdBattleRoom, 'as_setMembersS', fort_tooltips)
        hook(ToolTip, 'onCreateComplexTooltip', tooltip)
        if hasattr(ToolTip, 'onHideTooltip'):
            hook(ToolTip, 'onHideTooltip', tooltip_hidden)
        hook(ToolTip, 'onCreateTypedTooltip', player_tooltip)
        try:
            from gui.impl.lobby.platoon.view.platoon_members_view import SquadMembersView
            hook(SquadMembersView, 'createToolTip', squad_tooltip)
            hook(SquadMembersView, '_onShown', lambda fn: squad_visibility(fn, True))
            hook(SquadMembersView, '_onHidden', lambda fn: squad_visibility(fn, False))
            hook(SquadMembersView, '_setPlayerData', enable_squad_hover)
            hook(SquadMembersView, '_initWindowData', squad_layout)
        except (ImportError, AttributeError):
            print '[Clan Tanks Manager] Native platoon hover unavailable'
        try:
            from gui.game_control.platoon_controller import PlatoonController
            hook(PlatoonController, 'onUnitVehiclesChanged', unit_vehicle_changed)
        except (ImportError, AttributeError):
            print '[Clan Tanks Manager] Using squad polling'
        print '[Clan Tanks Manager] Enabled', VERSION
    except IOError:
        print '[Clan Tanks Manager] Disabled, missing', CONFIG
    except Exception:
        traceback.print_exc()


def pause(*args, **kwargs):
    global _running, _epoch, _space, _exporting, _active, _last_selection
    global _start_timer, _batch_timer, _timer, _selection_timer, _room_timer
    import BigWorld
    _epoch += 1
    _horizontal.stop()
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
        space.onSpaceDestroy -= pause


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



