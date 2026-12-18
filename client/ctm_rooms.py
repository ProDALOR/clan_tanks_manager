# -*- coding: utf-8 -*-
"""Read-only room metadata and level restrictions from game state."""
import re

LEVELS = ('', 'I', 'II', 'III', 'IV', 'V', 'VI', 'VII', 'VIII', 'IX', 'X', 'XI', 'XII')

def clean(value):
    if isinstance(value, str):
        value = value.decode('utf8', 'replace')
    return re.sub(ur'[<>{}&\x00-\x1f]', u' ', unicode(value)).strip()[:100]




def special_side(entity, settings):
    from gui.prb_control.settings import PREBATTLE_SETTING_NAME as S
    try:
        extra = settings[S.EXTRA_DATA] or {}
        opponents = extra.get('opponents') or {}
        ids = [int((opponents.get(str(i)) or {}).get('id') or 0) for i in (1,2)]
        front = extra.get('front_level') and min(ids)>0 and ids[0]!=ids[1]
    except (AttributeError, KeyError, TypeError, ValueError):
        front = False

    defender = None
    try:
        if settings[S.SWITCH_TEAMS]:
            positions = entity.getProps().teamsPositions
            position = positions[0]
            if position in (1,2):
                defender = positions[position]
        elif front:
            defender = settings[S.WINNER_IF_DRAW]
    except (AttributeError, IndexError, KeyError, TypeError):
        pass
    if defender not in (1,2):
        if not front:
            return None
        # Province fallback: opponent 1 is the left clan, not the reserve list.
        defender = 1

    try:
        team = entity.getPlayerTeam()
        if team not in (1,2) and front:
            from gui.clans.clan_cache import g_clanCache
            team = ids.index(int(g_clanCache.clanDBID))+1
        if team in (1,2):
            return 'defence' if defender == team else 'attack'
    except (AttributeError, ImportError, TypeError, ValueError):
        pass


def invited_level(number):
    # Read the account cache directly. The GUI getter also dispatches an event.
    import BigWorld
    try:
        invites = getattr(BigWorld.player(), 'prebattleAutoInvites', None) or {}
        invite = invites.get(int(number)) or {}
        if invite.get('isValid', True):
            level = (invite.get('description') or {}).get('front_level')
            if type(level) in (int,long) and 0 < level < len(LEVELS):
                return level
    except (AttributeError, TypeError, ValueError, OverflowError):
        return None


def room_description(entity, kind, levels):
    # Read lobby state only. Never forward raw settings, invites or free-form comments.
    data = {}
    if len(levels) == 1 and levels[0] in range(1,len(LEVELS)):
        data['level'] = levels[0]
    try:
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
        if kind == 'special':
            side = special_side(entity,settings)
            if side:
                data['side'] = side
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
