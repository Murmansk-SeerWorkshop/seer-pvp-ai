"""Explicit, side-owned battle supplies. Never infer stock from the roster.

SeerAPI/api-data 4c7b35c4, item/{300701,300749,300750,300751}. The catalog
max is a carrying limit. It says nothing about the number brought to a fight.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Item:
    name: str
    maximum: int
    hp: int = 0
    pp: int = 0
    ailment: bool = False
    stages: bool = False

    def describe(self, *, reverse_hp=False):
        parts = []
        if self.ailment:
            parts.append('解除异常状态')
        if self.stages:
            parts.append('解除能力下降')
        if self.hp:
            parts.append(f'体力 −{self.hp}（药剂反转）' if reverse_hp else f'体力 +{self.hp}')
        if self.pp:
            parts.append(f'各技能 PP +{self.pp}')
        return ' · '.join(parts)


ITEMS = {
    300701: Item('全能恢复药剂', 99, hp=150, pp=3),
    300749: Item('修的神奇药水', 5, hp=170, ailment=True),
    300750: Item('龙的振奋药水', 5, pp=5, stages=True),
    300751: Item('雷诺的急救包', 5, hp=330),
}
# Stable slot order shared with replay, demonstration and policy heads.
ITEM_IDS = tuple(ITEMS)
COMMANDS = {f'item:{i}': i for i in ITEM_IDS}


def practice_inventory():
    """One each is a reproducible practice setting, not a match observation."""
    return [dict.fromkeys(ITEM_IDS, 1) for _ in range(2)]


def normalize(inventory):
    """Require two explicit inventories and canonicalize keys for JSON."""
    if type(inventory) not in (tuple, list) or len(inventory) != 2:
        raise ValueError('药剂库存需要双方各一个字典。')
    result = []
    for bag in inventory:
        if not isinstance(bag, dict):
            raise ValueError('每方药剂库存须为道具编号和剩余数量的字典。')
        ready = {}
        for key, count in bag.items():
            ident = COMMANDS.get(f'item:{key}') if type(key) in (int, str) else None
            if ident is None or str(ident) in ready:
                raise ValueError(f'药剂编号未知或重复 {key!r}。')
            if type(count) is not int or not 0 <= count <= ITEMS[ident].maximum:
                raise ValueError(f'{ITEMS[ident].name} 数量必须为 0 至 {ITEMS[ident].maximum} 的整数。')
            ready[str(ident)] = count
        result.append(ready)
    return result


def initialize(b, inventory):
    if inventory is None:
        return
    if b.rules_version < 5:
        raise ValueError('药剂动作需要规则 5 或更高版本。')
    for side, bag in enumerate(normalize(inventory)):
        # Scalar keys keep snapshots and planning forks independent.
        b.party[side].update({f'item:{key}': n for key, n in bag.items() if n})


def remaining(b, side):
    return {i: b.party[side].get(cmd, 0) for cmd, i in COMMANDS.items()}


def available(b, side):
    if (b.rules_version >= 5 and (not b.pending or b.blind_replacement)
            and not b.done and b.front(side).hp and not b.committed(side)):
        return [cmd for cmd in COMMANDS if b.party[side].get(cmd, 0) > 0]
    return []


def _reversed(b, u):
    if b.rules_version >= 11 and b.experimental:
        from .soul_covenants import tea
        if tea(b, u) or u.charges['失心迷阵']:
            return True
    return b.rules_version >= 5 and b.experimental and bool(u.value('体力药剂反转'))


def describe(b, side, command):
    item = ITEMS[COMMANDS[command]]
    detail = item.describe(reverse_hp=_reversed(b, b.front(side)))
    return f'用药 {item.name} ×{b.party[side].get(command, 0)}  {detail}'


def use(b, u, command):
    """The caller locks both decisions before resolving switches and supplies."""
    if u is not b.front(u.side) or command not in available(b, u.side):
        raise ValueError('当前不可使用该药剂。')
    ident = COMMANDS[command]
    item = ITEMS[ident]
    party = b.party[u.side]
    party[command] -= 1
    b.note(u, f'使用道具 {item.name}，剩余 {party[command]}')
    if b.ledger is not None:
        b.ledger.rule(b, u, item.name, True, item_id=ident, remaining=party[command])
    # Negative stat levels and weak/control ailments are distinct. Neither
    # cleanse is a purge of unnamed timed effects or a skill activation.
    if item.ailment:
        b.cleanse(u)
    if item.stages:
        b.clear_stages(u, positive=False)
    if item.hp and b.experimental and b.rules_version >= 11:
        u.temp['体力药剂标称值'] += item.hp
    if item.hp and b.rules_version >= 11 and u.value('体力药剂失效'):
        b.note(u, '体力药剂回复无效')
    elif item.hp and _reversed(b, u):
        # 28383 / 69. Provisional for mixed potions: only the printed HP
        # component becomes a direct debit. This is not an attack or a heal.
        before = u.hp
        b.set_hp(u, before-item.hp, '扣除体力', reason='体力药剂反转')
        b.note(u, f'体力药剂反转，扣除 {before-u.hp} 点体力')
        if b.ledger is not None:
            b.ledger.rule(b, u, '体力药剂反转', True, effect_id=69,
                          item_id=ident, amount=item.hp, loss=before-u.hp)
        if not u.hp:
            b.blessing(u)
    elif item.hp:
        b.heal(u, item.hp, skill=False)
    if item.pp:
        b.pp(u, item.pp)
