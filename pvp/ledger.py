"""文字模拟器内部结算证据，按决策段保存，不作为单侧玩家观测。

report(b) 返回 JSON 可序列化副本。events 按开始结算顺序排列。
seq 为从 1 开始的序号，parent 指向触发本条的事件，turn/phase 为发生时机。
skill 为当前招式（可能为空），source/target 为来源和目标。身份以
side/slot/uid/role 区分双方、格子、精灵和团体成员，换位不合并血量。
kind 为伤害类型或恢复、消耗等，reason 解释免疫、反伤等特殊路径。

raw 为请求量。adjusted 是减免和上限后的量，shield/cover 为盾/罩吸收量。
ignored_shield 仅记录该段绕过的有效护盾量，不从护盾或体力流水重复扣减。
按次免伤、免伤反真及保留体力的 prevented 是该段被阻止的量，反击实扣单列嵌套条目。
shared 为辛分担量，share_before/share_after 为辛实际血量。pending 是落血前数值。
loss 是保留体力判定后的直接扣除值（扣血后复活前），recovered 是实际增加值，max_before/max_after
记录上限调整。before/after 包含嵌套结算，total_loss 为两者之差，net_loss 为
扣除同目标子事件后的本条净扣血，正扣负回。汇总用 net_loss，避免重复算复活等。
攻击附带 crit 暴击结果、bonus 追加行动和 formula 计算要素。accuracy/crit 的
probability 与 roll 仅在执行判定时记录，确定性判定不抽随机数。power、attack、
defense、factor、stab、coefficient、roll、base、multiplier 依次为威力、攻防、
克制、本系、系数、随机整数、基础伤害、后续倍率。单击及旧档系数含暴击。
规则 15 起普通连击只记一笔，coefficient 只含克制和本系。hits 是次数，
crit_resist 是本次暴击抗性（非暴击为空），per_hit 是乘次数前的单击初伤。
属性伤害的 formula 仅含 element 声明系别、base 声明点数、factor 克制倍数。

net 单独从各成员前后血量计算。residual 等于净扣血减去逐条净扣血之和以及副位随主位退场的剩余体力 retired_hp，
可发现未经过公共结算路径的直接置血。新加入成员
没有起始观测，before/net_loss/residual 用空值。pp 对每招保留来源 skill、
受影响招式 move、当时主位及变更前后值。rules 记录效果名 name、
触发结果 triggered、关联事件数 after_event 及可选参数，与体力变化分开。
"""
from collections import Counter
from copy import deepcopy


def _identity(unit, role=None):
    return (unit.side, unit.slot, unit.uid, unit.lead if role is None else role)


def _ref(identity):
    side, slot, uid, role = identity
    return dict(side=side, slot=slot, uid=uid, role=role)


def _health(battle):
    return {_identity(unit, body.role): body.hp
            for team in battle.teams for unit in team
            for body in (unit.body, unit.reserve) if body is not None}


class Ledger:
    """Observe results only. Never call a resolver or draw from the battle RNG."""

    def __init__(self, battle):
        self._before = _health(battle)
        self._retired = {}
        self._events = []
        self._rules = []
        self._pp = []
        self._stack = []
        self.skill = None

    def rule(self, battle, unit, name, triggered, **details):
        self._rules.append(dict(turn=battle.turn, phase=getattr(battle, 'phase', ''),
                                skill=self.skill, source=_ref(_identity(unit)),
                                after_event=len(self._events), name=name,
                                triggered=triggered, **details))

    def pp(self, battle, unit, mid, before, after, reason):
        if before != after or reason == '出招':
            self._pp.append(dict(turn=battle.turn, phase=battle.phase, skill=self.skill,
                                 target=_ref(_identity(unit)), move=mid, before=before,
                                 after=after, reason=reason, after_event=len(self._events)))

    def begin(self, battle, src, dst, kind, raw, *, cast=None, reason=''):
        event = dict(seq=len(self._events)+1, turn=battle.turn,
                     phase=getattr(battle, 'phase', ''), parent=self._stack[-1] if self._stack else None,
                     skill=cast.id if cast else self.skill, kind=kind, reason=reason,
                     source=_ref(_identity(src)) if src else None, target=_ref(_identity(dst)),
                     before=dst.hp, raw=raw, loss=0, recovered=0, shield=0, cover=0, shared=0)
        if cast:
            event.update(crit=cast.crit, bonus=cast.bonus, formula=dict(getattr(cast, '_formula', {})))
        self._events.append(event)
        self._stack.append(event['seq'])
        return event

    def end(self, event, dst, **details):
        self._stack.pop()
        # The outer damage may trigger healing or a reflected blow to this same
        # body. Count children once, even through multiple levels of reflection.
        nested = sum(e['net_loss'] for e in self._events[event['seq']:]
                     if e['target'] == event['target'])
        delta = event['before']-dst.hp
        event.update(after=dst.hp, total_loss=delta, net_loss=delta-nested, **details)

    def direct(self, battle, src, dst, kind, before, *, body=None, reason='', raw=None, **details):
        """Record an atomic HP assignment that bypasses damage and healing rules."""
        body = body or dst.body
        delta = before-body.hp
        event = self.begin(battle, src, dst, kind, abs(delta) if raw is None else raw, reason=reason)
        event.update(target=_ref(_identity(dst, body.role)), before=before)
        self.end(event, body, loss=max(delta, 0), recovered=max(-delta, 0), **details)

    def retire_reserve(self, unit):
        """Observe the actual HP removed with the reserve. This is not a damage hit."""
        body = unit.reserve
        self._retired[_identity(unit, body.role)] = body.hp

    def blocked(self, battle, cast, reason):
        event = self.begin(battle, cast.user, cast.target, '攻击', cast.raw,
                           cast=cast, reason=reason)
        self.end(event, cast.target)

    def report(self, battle):
        after = _health(battle)
        recorded = Counter()
        for event in self._events:
            target = event['target']
            key = target['side'], target['slot'], target['uid'], target['role']
            recorded[key] += event['net_loss']
        net = []
        for key in sorted(self._before.keys() | after.keys()):
            start, stop = self._before.get(key), after.get(key, 0)
            delta = start-stop if start is not None else None
            retired = self._retired.get(key, 0)
            row = dict(**_ref(key), before=start, after=stop, net_loss=delta,
                       residual=delta-recorded[key]-retired if delta is not None else None)
            if retired:
                row['retired_hp'] = retired
            net.append(row)
        return dict(events=deepcopy(self._events), net=net, rules=deepcopy(self._rules),
                    pp=deepcopy(self._pp))
