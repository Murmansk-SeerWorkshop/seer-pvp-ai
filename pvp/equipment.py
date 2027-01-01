"""Team-wide PvP equipment. IDs and bonuses use SeerAPI 4c7b35c4.

A team panel excludes its title, suit and optional flat eye accessory.
Percentages are applied after flat bonuses, before any soul or field hook.
"""
STATS = ('atk', 'spa', 'def', 'spd', 'spe', 'hp')
TITLES = {
    494: (30, 30, 30, 30, 25, 40),  # 星光之旅
    572: (0, 0, 20, 20, 20, 90),   # 岁业祓除
    300: (0, 0, 25, 25, 0, 100),   # 神话
    591: (40, 40, 0, 0, 10, 80),   # 星光铸就者
    236: (0, 0, 0, 0, 0, 100),     # 齐天小圣
    272: (50, 50, 0, 0, 0, 0),     # 吉光凤羽
    493: (40, 40, 0, 0, 0, 80),    # 洛林卡之星
    564: (30, 30, 30, 30, 0, 50),  # 敌月神
}
SUITS = {
    365: (0, 0, 0, 0, 0, 0),       # 银翼骑士
    387: (0, 0, 0, 0, 0, 0),       # 腐蚀者，双攻另加 10%
    429: (0, 0, 55, 55, 55, 105),  # 皇御神临
    446: (65, 65, 65, 65, 65, 65), # 天光云影
    447: (0, 0, 0, 0, 60, 60),     # 晨曦之星
    462: (60, 60, 0, 0, 80, 0),    # 影翼裁决
    476: (80, 80, 80, 80, 80, 100), # 圣芒佑界
}


def normalize(equipment):
    if equipment is None:
        equipment = [{}, {}]
    if not isinstance(equipment, (tuple, list)) or len(equipment) != 2:
        raise ValueError('equipment 需要双方各一组套装和称号。')
    result = []
    for row in equipment:
        if not isinstance(row, dict) or row.keys() - {'suit', 'title', 'eye'}:
            raise ValueError('每方装备只接受 suit、title 和 eye。')
        side = {}
        for key, accepted in (('suit', SUITS), ('title', TITLES)):
            value = row.get(key, 0)
            if type(value) is not int or (value and value not in accepted):
                raise ValueError(f'尚不支持的 {key} 编号。')
            side[key] = value
        eye = row.get('eye', 0)
        if type(eye) is not int:
            raise ValueError('目镜需要整数编号。')
        if eye:
            eye_stats(eye, side['suit'])
            side['eye'] = eye  # Omit zero to preserve every pre-backpack replay.
        result.append(side)
    return result


def eye_stats(eye, suit):
    from .bag_catalog import eyes
    if type(eye) is not int or eye not in eyes():
        raise ValueError('尚不支持的目镜编号。')
    if suit == 387:
        raise ValueError('腐蚀者面具已占用目镜位置，请先卸下独立目镜。')
    return eyes()[eye]['stats']


def panel(base, suit, title, eye=0):
    out = dict(base)
    if eye:
        for stat, amount in eye_stats(eye, suit).items():
            out[stat] += amount
    for changes in (TITLES.get(title), SUITS.get(suit)):
        if changes:
            for stat, amount in zip(STATS, changes):
                out[stat] += amount
    if suit == 387:
        for stat in ('atk', 'spa'):
            out[stat] = out[stat] * 110 // 100
    return out


def entry_crit(b, u):
    return u.suit == 446 and (u.entered_turn == b.turn or b.enemy(u).entered_turn == b.turn)


def start(b, u):
    if u.suit == 447:
        from .state import attached_names
        if not (u.status.keys() - attached_names(b)):
            u.temp['晨曦忽速'] = 10
    elif u.suit == 462 and not u.cover:
        u.temp['影翼粉伤减免'] = min(25, 5 + (u.maxhp-u.hp)*100//u.maxhp//15*5)
    elif u.suit == 387 and u.charges.pop('腐蚀者', 0) == b.turn:
        v = b.enemy(u)
        if v.hp and not b.inflict(u, v, '麻痹', 1) and v.hp:
            b.limit_hp(v, max(1, v.maxhp - v.maxhp//6), src=u, reason='腐蚀者')


def damage_bonus(b, c):
    """General attack bonuses in percentage points. A multi-hit move is one use."""
    u = c.user
    if c.bonus:
        return 0
    if u.suit == 365:
        return 60 if c.first else 30
    if u.suit == 447:
        return 20 if u.hp * 2 > u.maxhp else 10
    if u.suit == 462:
        return 40 + u.charges['影翼增伤']
    if u.suit == 429:
        if not c.segment:
            u.temp['皇御本招'] = b.party[u.side].pop('皇御增伤', 0)
        return u.temp['皇御本招']
    return 0


def status_resistance(u, status):
    entries = {k: n for k, n in u.resist.items() if k not in ('固定', '百分比', '暴击') and n}
    top = max(entries.values(), default=0)
    if not top or list(entries.values()).count(top) != 1:
        return 0
    return 100 if entries.get(status) == top else 0


def resisted(b, u):
    percent = max(0, 30 - 5*u.charges['圣芒抗性次数'])
    u.charges['圣芒抗性次数'] += 1
    if percent and u.hp:
        b.heal(u, u.maxhp*percent//100, skill=False)


def after_attack(b, c):
    """Resolve a whole attack once. An invalidated skill cannot trigger attack packets."""
    u, v = c.user, c.target
    if c.bonus or c.invalid or c.interrupted or not c.move.attack:
        return
    if v.hp:
        if v.suit == 447:
            b.heal(v, 200 if v.hp*2 < v.maxhp else 100, skill=False)
        elif v.suit == 387:
            v.charges['腐蚀者'] = b.turn + 1
        elif v.suit == 429 and c.damage > 0:
            v.temp['皇御受击'] = 1
            if c.damage < 300:
                if u.hp:
                    b.damage(v, u, 300, '固定', reason='皇御神临')
            else:
                b.party[v.side]['皇御增伤'] = 40
    if not u.hp or not v.hp:
        return
    if u.suit == 447:
        b.damage(u, v, 200 if u.hp*2 > u.maxhp else 100, '固定', reason='晨曦之星')
    elif u.suit == 429 and u.charges['皇御追击'] == b.turn:
        b.damage(u, v, u.maxhp*15//100, '百分比', reason='皇御神临')


def attack_end(b, c):
    # Glossary 437 is later than the after-action hooks, including on a miss.
    u, v = c.user, c.target
    if u.suit != 446 or c.bonus or c.invalid or not u.hp or not v.hp:
        return
    if c.crit or not c.damage:
        v.temp['天光减疗'] = 75
    if not c.crit or not c.damage:
        b.damage(u, v, (v.maxhp-v.hp)//4, '百分比', reason='天光云影')


def end(b, u):
    if not u.hp:
        return
    if u.suit == 462 and '影翼增伤' not in u.charges:
        tenths = (u.maxhp-u.hp)*10//u.maxhp
        u.cover += min(300, tenths*50)
        u.charges['影翼增伤'] = min(40, u.cover//50*10)
        b.note(u, f'影翼裁决 · 护罩 {u.cover}，本次在场攻击增伤 {u.charges["影翼增伤"]}%')
    elif u.suit == 429:
        if not u.temp['皇御受击']:
            u.charges['皇御追击'] = b.turn + 1
        elif u.entered_turn == b.turn:
            b.heal(u, u.maxhp//4, skill=False)
