# -*- coding: utf-8 -*-
"""Pure garage filtering. No game state or HTTP."""
import re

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


def vehicle_order(tank):
    # Sort once, before pagination. Asynchronous icon batches never reorder rows.
    filled = tank.get('filled')
    if not isinstance(filled,(int,long)) or not 0<=filled<=6:
        filled = -1
    return (tank.get('state')!='ready', -filled, -tank['level'],
            (tank.get('name') or u'').lower(), tank['cd'])


FILTERS = {'':u'Все', 'ready':u'Готовы', 'issues':u'Проблемы'}

class VehicleFilters(object):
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
        if (self.status=='ready' and not ready) or (self.status=='issues' and ready==len(tanks)):
            self.status = ''
        self.filters['ready'] = [option('ready',key,FILTERS[key],n,self.status==key)
            for key,n in (('',len(tanks)),('ready',ready),('issues',len(tanks)-ready)) if not key or n]
        if self.status:
            tanks = [t for t in tanks if (t.get('state')=='ready')==(self.status=='ready')]
        return tanks
