"""Per-battle state. A group member owns its HP and PP, the field slot owns effects."""
from collections import Counter
from dataclasses import dataclass, field
from . import equipment as gear, unit_rules
from .catalog import DEFAULT, STAGES, loadout, profile, stats
from .terms import trigger_tag
from .peak_terms import SOULS

# Shared by Battle and the trial effect compiler. File layout and roster
# selection are independent of the rules used to resolve each action.
CURRENT_RULES = 16

CONTROL = ('麻痹', '疲惫', '害怕', '睡眠', '石化', '冰封', '感染', '神游', '空定', '焚烬', '诅咒', '瘫痪')
ATTACHED = {'雷解', '星赐', '星哲', '星赎', '狂暴', '超频', '砥砺', '渐冻',
            '致命诅咒', '烈焰诅咒', '虚弱诅咒'}
RESTRICT = {'瘫痪', '凝滞', '魇昧'}
WEAK = {'中毒','冻伤','烧伤','流血','混乱','衰弱','寄生','束缚','失神','失明','易燃','沉默',
        '臣服','凝滞','沸涌','魇昧'}


def attached_names(b, *, effective=False):
    """281 is an attached status, but has no effect for soulmark 2085."""
    if b.rules_version < 6:
        return ATTACHED
    return ATTACHED | ({'山神守护'} if effective else {'山神守护', '异常免疫'})


def control_names(b):
    """515 is conditional. Keep it out of unconditional stops and random draws."""
    return (*CONTROL, '狂信') if b.rules_version >= 6 else CONTROL


def is_control(b, name):
    return name in control_names(b)


def bind_faith(u, source):
    # 517. UID is unique only within one team. Memory survives reset_field.
    u.memory['信仰对象'] = source.uid
    u.memory['信仰方'] = source.side + 1


def follows(u, source):
    return (u.memory['信仰对象'] == source.uid
            and u.memory.get('信仰方', source.side + 1) == source.side + 1)


@dataclass
class Body:
    role: str
    hp: int
    pp: dict

    def info(self):
        return dict(主位=self.role, hp=self.hp, pp=dict(self.pp))


@dataclass
class Effect:
    start: int
    stop: int
    value: float
    removable: bool


class Unit:
    rules_version = CURRENT_RULES

    def __init__(self, uid, side, slot, *, moves=None, panel=None, resist=None,
                 soul=None, traits=None, advanced=None, experimental=False, equipment=None,
                 resist_slots=None, **training):
        if type(experimental) is not bool:
            raise ValueError('试验模式开关必须是布尔值。')
        row = profile(uid, experimental=experimental)
        self.trial_only = uid not in DEFAULT
        self.side, self.slot, self.uid = side, slot, uid
        self.name, self._element = row['name'], row['element']
        default_soul = row['souls'][-1]['id'] if row['souls'] else None
        self.soul = soul if soul is not None else default_soul
        if self.soul is None and self.trial_only:
            self.soul_eid = None  # 无魂印的历史记录不能借用其他精灵的编号。
        elif type(self.soul) is not int or self.soul not in {s['id'] for s in row['souls']}:
            raise ValueError(f'{self.name} 没有该魂印。')
        elif self.trial_only:
            self.soul_eid = next(s['effect_id'] for s in row['souls'] if s['id'] == self.soul)
        else:
            self.soul_eid = SOULS[self.soul][1]
        self.advanced = (self.soul == default_soul and self.soul is not None) if advanced is None else advanced
        self.skills = {s.id: s for s in loadout(uid, moves, advanced=self.advanced, experimental=experimental)}
        base = stats(uid, advanced=self.advanced, experimental=experimental, **training)
        self.iv = training.get("iv", 31)
        self.suit = equipment['suit'] if equipment else 0
        self.title = equipment['title'] if equipment else 0
        self.rival = None
        if isinstance(traits, list):
            traits = dict.fromkeys(traits, 0)
        self.traits = traits or {}
        if not isinstance(self.traits, dict) or any(k not in ('顽强','回神','瞬杀') or
                type(v) is not int or not 0 <= v <= 5 for k, v in self.traits.items()):
            raise ValueError('可指定瞬杀、回神、顽强及 0 到 5 的特性星级。')
        if panel is not None:
            if (not isinstance(panel, dict) or not panel.keys() <= base.keys()
                    or any(type(v) is not int or v <= 0 for v in panel.values())):
                raise ValueError('面板数值必须是正整数，支持 hp、atk、def、spa、spd、spe。')
        eye = equipment.get('eye', 0) if equipment else 0
        if self.suit or self.title or eye:
            raw = gear.panel({**base, **(panel or {})}, self.suit, self.title, eye)
            self.base = unit_rules.base_panel(uid, raw)
        else:
            # Preserve legacy fully resolved manual panels (including 4661).
            self.base = unit_rules.base_panel(uid, base)
            self.base.update(panel or {})
        self.resist = Counter(resist or {})
        if any(type(x) is not int or not 0 <= x <= 100 for x in self.resist.values()):
            raise ValueError('抗性为 0 到 100 的百分数。')
        self.resist_slots = {}
        if resist_slots is not None:
            if not isinstance(resist_slots, (list, tuple)) or len(resist_slots) != 3:
                raise ValueError('抗性槽需要三组已配置的异常名称。')
            for pos, names in enumerate(resist_slots, 1):
                if not isinstance(names, (tuple, list)) or len(names) > 2:
                    raise ValueError('每个槽最多对应一种控制和一种弱化异常。')
                seen = set()
                for name in names:
                    if (not isinstance(name, str) or name not in self.resist or not self.resist[name]
                            or name in self.resist_slots or name in ('固定', '百分比', '暴击')
                            or name not in (*CONTROL, '狂信') and name not in WEAK):
                        raise ValueError('抗性槽需要不重复的已启用异常抗性。')
                    if (name in WEAK) in seen:
                        raise ValueError('同类异常不能共享一个抗性槽。')
                    seen.add(name in WEAK)
                    self.resist_slots[name] = pos
        self.speed_hp = 0
        if self.soul == 976 and (not panel or 'hp' not in panel):
            self.speed_hp = ((training.get('effort') or {}).get('spe', 0)//4
                             + (training.get('extra') or {}).get('spe', 0))
        self.maxhp = self.base['hp']
        lead, reserve = unit_rules.body_roles(uid, slot)
        self.body = self._body(lead)
        self.reserve = self._body(reserve) if reserve else None
        self.turn = 1
        self.entered_turn = self.entries = self.field_turns = 0
        self.memory = Counter()  # Numeric counters that survive switching.
        self.uses = Counter()
        self.marks = {}
        self.out = False
        self.reset_field()
        self.reset_turn()

    def _body(self, role):
        return Body(role, self.maxhp, {s.id: s.pp for s in self.skills.values()})

    def reset_field(self):
        if hasattr(self, 'temp'):
            self.temp.pop('本回合护盾承伤', None)
            self.temp.pop('逆维矩阵减伤', None)
            self.temp.pop('逆维矩阵恢复', None)
        if self.rules_version >= 13:
            self.marks.pop('讨', None)  # 577 ends on leaving. 578 stays on its provider.
        for key in ('临时系别', '咒骸魂契', '后继技能先制', '后继攻击倍率', '上次入魅'):
            self.marks.pop(key, None)
        self.stages = dict.fromkeys(STAGES, 0)
        self.effects = {}
        self._expired = {}
        self.charges = Counter()
        self.status = {}
        self.shield = self.cover = self.stay = 0
        self.last_move = self.streak = 0

    def close_turn(self):
        """330, 340. Debit this window without opening next turn's delayed effects."""
        self.turn_closed = True
        self.temp.pop('精灵先制', None)
        # Only scheduled callbacks may read the final tick. Ordinary value(),
        # immunity, purge and the next operation must not see an expired buff.
        self._expired = {k: e for k, e in self.effects.items()
                         if e.start <= self.turn and e.stop == self.turn + 1}
        for key in self._expired:
            del self.effects[key]

    def due_effect(self, key):
        effect = self._expired.get(key) or self.effects.get(key)
        if effect and effect.start <= self.turn < effect.stop:
            return effect

    def due_value(self, key):
        effect = self.due_effect(key)
        return effect.value if effect else 0

    def consume_due(self, key):
        if key in self._expired:
            del self._expired[key]
        else:
            self.effects.pop(key, None)

    def remaining(self, stop):
        return max(0, stop - self.turn - int(self.turn_closed))

    def reset_turn(self):
        self._expired = {}
        self.turn_closed = False
        self.acted = False
        # Replacements may prepare the next turn before Battle._reset_turn.
        # Rotate the credited attack loss precisely where the counter resets.
        previous = getattr(self, 'temp', {}).get('造成攻击伤害', 0) if self.rules_version >= 11 else 0
        self.temp = Counter()
        if previous:
            self.temp['上回合攻击伤害'] = previous
        self.attempts = []
        self.effects = {k: e for k, e in self.effects.items() if e.stop > self.turn}
        self.status = {k: n for k, n in self.status.items() if n > self.turn}

    @property
    def element(self):
        return self.value('限时系别') or self.marks.get('临时系别', self._element)

    @element.setter
    def element(self, value):
        # A later form change (e.g. soul 638 on revival) takes precedence.
        self.marks.pop('临时系别', None)
        self.effects.pop('限时系别', None)
        self._element = value

    @property
    def lead(self):
        return self.body.role

    @property
    def hp(self):
        return self.body.hp

    @hp.setter
    def hp(self, new):
        self.body.hp = min(self.maxhp, max(int(new), 0))

    def limit_hp(self, cap):
        """Both bodies share the panel cap even when only the leader is visible."""
        self.maxhp = max(1,cap)
        self.hp = min(self.hp,self.maxhp)
        if self.reserve:
            self.reserve.hp = min(self.reserve.hp,self.maxhp)

    @property
    def pp(self):
        return self.body.pp

    def sacrifice(self):
        self.temp['主动退场'] = 1
        self.hp = 0

    def spend_pp(self, mid, *, multiplier=1):
        cost = self.value('耗竭') or (2 if self.value('耗竭双倍') else 1)
        self.pp[mid] = unit_rules.spend_pp(self, mid, max(1, cost)*multiplier)

    @property
    def up(self):
        return sum(n > 0 for n in self.stages.values())

    @property
    def down(self):
        return sum(n < 0 for n in self.stages.values())

    @property
    def low(self):
        return self.hp * 2 < self.maxhp

    def give(self, key, turns, value=1, *, later=False, missed_window=False, removable=True):
        """313, 410. A missed trigger adds time. Only explicit next-turn grants wait."""
        if missed_window and not later:
            if self.rules_version < 6:
                later = True
            elif not self.turn_closed and turns > 0:
                turns += 1
        start = self.turn + int(later)
        # Immediate grants after the debit can apply now; their first full
        # turn has not been spent. Delayed grants already start next turn.
        stop = start + turns + int(self.turn_closed and not later and turns > 0)
        old = self.effects.get(key)
        if old and old.stop >= start and old.value == value and old.removable == removable:
            old.start = min(start, old.start)
            old.stop = max(old.stop, stop)
        else:
            self.effects[key] = Effect(start, stop, value, removable)

    def value(self, key):
        entry = self.effects.get(key)
        return entry.value if entry and entry.start <= self.turn < entry.stop else 0

    def spend(self, key):
        if self.charges[key] <= 0:
            return False
        self.charges[key] -= 1
        if not self.charges[key]:
            del self.charges[key]
        return True

    def stat(self, key, *, ignore_boost=False, map_stage=None):
        return unit_rules.stat(self, key, ignore_boost, map_stage)

    def stage(self, key):
        return unit_rules.stage(self, key)

    def info(self):
        return dict(id=self.uid, name=self.name, element=self.element, soul=self.soul, slot=self.slot,
                    panel=dict(self.base), traits=self.traits.copy(), advanced=self.advanced,
                    lead=self.lead, hp=self.hp, maxhp=self.maxhp, pp=dict(self.pp),
                    reserve=self.reserve.info() if self.reserve else None, stages=dict(self.stages),
                    shield=self.shield, cover=self.cover, entries=self.entries, stay=self.stay,
                    field_turns=self.field_turns, marks=dict(self.marks), charges=dict(self.charges),
                    counters=dict(self.memory), uses=dict(self.uses), resistance=dict(self.resist),
                    status={k: self.remaining(v) for k, v in self.status.items()},
                    effects={k: dict(in_turns=max(v.start-self.turn, 0), left=self.remaining(v.stop),
                                     amount=v.value, removable=v.removable)
                             for k, v in self.effects.items() if v.stop > self.turn})


@dataclass
class Cast:
    user: Unit
    target: Unit
    move: object
    first: bool
    crit: bool = False
    checked_crit: bool = False
    missed: bool = False
    invalid: bool = False
    pierce: bool = False
    broke_guard: bool = False
    blocked: bool = False
    damage: int = 0
    hits: int = 1
    raw: int = 0
    limited: bool = False
    bypass: bool = False
    ignore_shield: bool = False
    ignore_reduction: float = 0
    power: int = 0
    multiplier: float = 1
    factor: float = 1
    floor: int = 0
    cost: int = 0
    bonus: bool = False
    rage_chance: float = 0
    rage_power: bool = False
    reflect: bool = False
    damage_guard: bool = False  # Carries across segments of this attack only.
    hit_muted: bool = False
    ignore_defense: int | None = None  # None until the first direct attack formula.
    reflect_guard: bool = False  # 816 has spent one charge for this skill.
    immunity_guard: bool = False  # 972 covers the remaining segments too.
    half_guards: tuple[bool, bool] | None = None  # Ordinary and extra, shared by all attack segments.
    ignored_shield: int = 0  # Cumulative bypassed capacity, never subtracted from the shield.
    next_attack_bonus: int | None = None  # 2383, percentage points committed on a landed attack.
    hit_multiplier: int | None = None  # Hit clauses resolved once after all invalidation checks.
    segment: int = 0  # Zero-based index in a multi-hit attack.
    personal_crit: bool = False  # A single landed attack, including all of its segments.
    ignore_positive_defense: bool = False
    ignored_positive_defense: bool = False
    fatal: int = 0
    prophecy: str | None = None
    before_multiplier: float = 1  # A hit-time factor inherited by later segments.
    interrupted: bool = False  # A pre-impact effect removed a participant.
    original_id: int | None = None  # 297 redirects the move but keeps its original PP slot.
    user_entry: int = field(init=False)
    target_entry: int = field(init=False)
    pp_before_use: int | None = field(init=False, default=None)
    evaded: bool = field(init=False, default=False)
    soul_evasion: bool = field(init=False, default=False)
    combo_control_triggered: bool = field(init=False, default=False)  # 1141, scoped to this cast.
    xuan_pending_loss: int = field(init=False, default=0)  # 428, before the HP threshold recheck.

    user_hp_at_use: int = field(init=False, default=0)
    target_hp_at_use: int = field(init=False, default=0)
    user_maxhp_at_use: int = field(init=False, default=0)
    target_maxhp_at_use: int = field(init=False, default=0)
    user_up_at_use: int = field(init=False, default=0)
    damage_taken_at_use: int = field(init=False, default=0)

    def __post_init__(self):
        self.user_entry = self.user.entries
        self.target_entry = self.target.entries
        u, v = self.user, self.target
        self.user_hp_at_use, self.target_hp_at_use = u.hp, v.hp
        self.user_maxhp_at_use, self.target_maxhp_at_use = u.maxhp, v.maxhp
        self.user_up_at_use = u.up
        self.damage_taken_at_use = u.temp.get('实受攻击伤害', u.temp['技能承伤'])

    def allows(self, eid):
        """For reviewed clauses that run outside the regular hit handler."""
        return not self.hit_muted or self.bypass or trigger_tag(eid) != 'iconHit'

    @property
    def pp_slot(self):
        """The selected skill pays PP even if the executed move is replaced (297)."""
        return getattr(self, 'original_id', None) or self.id

    @property
    def id(self):
        return self.move.id
