"""Shared state transitions. Keep ability stages, ailments, counters and timed effects separate."""
from dataclasses import dataclass

from .catalog import STAGES, NAMES, effectiveness, parts
from .state import WEAK, bind_faith, is_control
from .terms import status_name
from . import equipment as gear, shenliu
from . import conditions, entry_fields, passives, poluo, registry, soul_arrivals, trial_passives as trial, soul_group_b_special as team_rules

STAGE_NAME = {**NAMES, 'acc': '命中'}
_SACRIFICE_ARGS = {574: (), 753: (5,), 754: (2,)}
_DIRECT_DEBITS = frozenset(('扣除体力', '直接扣除', '汲取'))


@dataclass(slots=True)
class _PinkReceipt:
    # Default False also covers attempts vetoed before a packet was issued.
    unreceived: bool = False


class Effects:
    def chance(self, probability, *, cast=None, check=None):
        # Keep guaranteed outcomes out of the RNG stream, including sure hits.
        roll = self.rng.random() if 0 < probability < 1 else None
        if cast is not None and self.ledger is not None:
            cast.__dict__.setdefault('_formula', {})[check] = dict(probability=probability, roll=roll)
        return probability >= 1 or (roll is not None and roll < probability)

    def bench_safe(self, u):
        return u is not self.front(u.side) and passives.protects_bench(self, u)

    def _current_attack(self, cast, src, dst):
        """One landed attack skill by this pair, excluding bonus actions."""
        return (cast is not None and cast.move.attack and not cast.bonus
                and not cast.invalid and not cast.missed and not cast.interrupted and cast.user is src and cast.target is dst
                and src is self.front(src.side) and dst is self.enemy(src)
                and src.entries == cast.user_entry and dst.entries == cast.target_entry)

    def _grant_attack_charge(self, u, key, value):
        # A second application refreshes the larger remaining benefit. Charges
        # persist through a purge, but reset_field drops them on departure.
        if (self.rules_version < 5 or self.done or u is not self.front(u.side) or not u.hp
                or type(value) is not int or value <= u.charges[key]):
            return False
        u.charges[key] = value
        return True

    def grant_next_ignore_defense(self, u, percent):
        """886. A percentage for one attack, independent of timed effect 1304."""
        return (type(percent) is int and 0 < percent <= 100
                and self._grant_attack_charge(u, '下次忽略双防', percent))

    def grant_successor_boost(self, u, count, priority, multiplier):
        """707. The next entrant can be a standard or trial owner."""
        if (self.rules_version < 5 or self.done or self.pending or not u.trial_only
                or u is not self.front(u.side) or u.hp or u.reserve or not self.choices(u.side)
                or any(type(n) is not int or n <= 0 for n in (count, priority, multiplier))
                or multiplier <= 1 or '后继技能强化' in self.party[u.side]):
            return False
        self.party[u.side].update(后继技能强化=count, 后继技能先制=priority, 后继攻击倍率=multiplier)
        self.note(u, f'下只出战精灵前 {count} 次技能先制 +{priority}，攻击伤害 ×{multiplier}')
        return True

    def grant_next_crit(self, u, count):
        """1204 and 1690. The attack that grants this cannot spend it."""
        return u.trial_only and self._grant_attack_charge(u, '个人下次必暴', count)

    def grant_successor_first_move(self, u):
        """1812. The choice belongs to the next entrant, including a standard ally."""
        if (self.rules_version < 5 or self.done or self.pending or not u.trial_only or u.hp
                or u is not self.front(u.side) or not u.temp['主动退场'] or u.reserve
                or not self.choices(u.side) or self.party[u.side].get('后继首招必先必中')):
            return False
        self.party[u.side]['后继首招必先必中'] = 1
        self.note(u, '下只出战精灵首次使用技能必先必中')
        return True

    def grant_attack_reflect(self, u, count):
        """816. Count incoming attack skills, not individual damage segments."""
        return self._grant_attack_charge(u, '免伤反真', count)

    def grant_attack_immunity(self, u, count):
        """972. A charge prevents attack damage but leaves hit effects intact."""
        return self._grant_attack_charge(u, '免攻击', count)

    def _charged_guard(self, src, dst, cast, amount, event):
        """Helper 179. Spend at most one charge for all segments of this attack."""
        if self.rules_version < 5 or amount <= 0 or not self._current_attack(cast, src, dst):
            return False
        if not (cast.immunity_guard or cast.reflect_guard):
            # Provisionally prefer plain immunity before reflection.
            cast.immunity_guard = dst.spend('免攻击') or (
                self.rules_version >= 6 and poluo.spend(self.party[dst.side], '承免攻击伤害'))
            if not cast.immunity_guard:
                cast.reflect_guard = dst.spend('免伤反真')
                if not cast.reflect_guard:
                    return False
        reason = '免伤反真' if cast.reflect_guard else '免疫攻击'
        if event:
            event.update(adjusted=0, reason=reason, prevented=amount)
        if cast.reflect_guard:
            self.note(dst, f'免疫 {amount} 点攻击伤害并反击')
            self.damage(dst, src, amount, '真实', reflected=True, reason=reason)
        else:
            self.note(dst, f'免疫 {amount} 点攻击伤害')
        return True

    def override_element(self, v, element):
        """2255. Apply one canonical single element until this target leaves."""
        if (self.rules_version < 5 or self.done or v is not self.front(v.side) or not v.hp
                or not isinstance(element, str) or element == v.element):
            return False
        try:
            if parts(element) != (element,):
                return False
        except ValueError:
            return False
        v.marks['临时系别'] = element
        self.note(v, f'系别变为{element}系')
        return True

    def reduce_next_entry_hp(self, v, percent, cap):
        """883. A lethal hit can still mark the target side before replacement."""
        if (self.rules_version < 5 or self.done or v is not self.front(v.side)
                or any(type(n) is not int or not 0 < n <= 100 for n in (percent, cap))):
            return False
        party = self.party[v.side]
        old = party.get('后继体力上限削减', 0)
        if old >= cap:
            return False
        party['后继体力上限削减'] = min(old + percent, cap)
        return True

    def _mark_knockout(self, v, key, divisor):
        # Glossary 327. Bind to the losing side during verdict, before the
        # defeated front leaves. A reserve takeover is not a defeat.
        if (self.rules_version < 5 or self.done or v is not self.front(v.side)
                or v.hp or v.out or v.reserve or v.temp['主动退场']
                or type(divisor) is not int or divisor < 2):
            return False
        party = self.party[v.side]
        if key in party and party[key] <= divisor:
            return False
        party[key] = divisor
        return True

    def reduce_next_entry_hp_fraction(self, v, divisor):
        """67. Reduce the next entrant's maximum HP by one part in divisor."""
        return self._mark_knockout(v, '后继削减分母', divisor)

    def drain_next_entry(self, v, divisor):
        """840. The active foe at entry will drain the next entrant once."""
        return self._mark_knockout(v, '后继吸取分母', divisor)

    def pp(self, u, change, ids=None):
        if self.experimental and self.rules_version >= 11 and change > 0 and u is self.front(u.side):
            from .trial_domains import blocks_pp
            if blocks_pp(self, u):
                return 0
        if change < 0 and self.bench_safe(u):
            return 0
        delta = 0
        cleared = False
        for sid in (ids if ids is not None else u.pp):
            new = min(u.skills[sid].pp, max(0, u.pp[sid] + change))
            if self.rules_version >= 11 and change < 0 and u.pp[sid] and u.value('保留首气'):
                new = max(1, new)
            if u.pp[sid] and not new and change <= -99:
                new = passives.on_pp_clear(self, u, sid)
                cleared |= not new
            delta += new - u.pp[sid]
            if self.ledger is not None:
                self.ledger.pp(self, u, sid, u.pp[sid], new, '效果')
            u.pp[sid] = new
        if delta:
            self.note(u, f'技能 PP 合计 {delta:+d}')
        if cleared and self.rules_version>=11 and self.experimental and u.uid==4000:
            from .trial_history import stamp
            stamp(self,u.memory,'清气回合')
        if cleared and self.rules_version >= 11 and self.experimental and self.party[1-u.side].get('奈落伏尸'):
            from .soul_closing import consume_corpse
            consume_corpse(self,u)
        return delta

    def purge(self, u):
        if trial.invoke(self, u, 'prevent_removal', '回合') or u.value('锁回合'):
            return False
        keys = [k for k, effect in u.effects.items() if effect.removable]
        if not keys:
            return False
        removed = {k: u.effects.pop(k) for k in keys}
        active = {k: e.value for k, e in removed.items() if e.start <= u.turn < e.stop}
        v = self.enemy(u)
        observe = self.rules_version >= 5 and v.trial_only and v.hp and u.hp and u is self.front(u.side)
        entries = u.entries, v.entries
        self.note(u, '消除回合效果 ' + '、'.join(keys))
        if self.rules_version >= 11 and active and u.charges['消强扣限']:
            from .trial_corona import remove_cap
            remove_cap(self,u)
        passives.on_purge(self, u, keys)
        registry.on_purge(self, u, active)
        if observe and entries == (u.entries, v.entries):
            # A delayed effect can be removed before it becomes active.
            registry.on_opponent_purge(self, v, u, {k: e.value for k, e in removed.items()})
        return True

    def change(self, u, n, keys=STAGES):
        if n < 0 and self.enemy(u).temp['限制攻效']:
            return False
        if n < 0 and (passives.absorb(self, u, '弱化') or self.immune(u, '弱化')):
            self.note(u, '免疫能力下降')
            return False
        changed = {}
        for key in keys:
            value = max(-6, min(6, u.stages[key] + n))
            if u.value('禁止强化'):
                value = min(0, value)
            value = passives.limit_stage(self, u, key, value)
            if value != u.stages[key]:
                changed[key] = value - u.stages[key]
                u.stages[key] = value
        if changed:
            passives.on_stage_change(self, u)
            label = ('全属性' if len(changed) == 6 else '、'.join(STAGE_NAME[k] for k in changed))
            self.note(u, f'{label} {n:+d}')
        return bool(changed)

    def clear_stages(self, u, positive=True):
        if positive and trial.invoke(self, u, 'prevent_removal', '强化'):
            return {}
        if not positive and self.rules_version >= 11 and u is self.front(u.side) and self.enemy(u).charges['厄难封锁']:
            return {}
        if u.value('锁强化' if positive else '锁弱化'):
            return {}
        gone = {k: v for k, v in u.stages.items() if v > 0} if positive else {
            k: -v for k, v in u.stages.items() if v < 0}
        for key in gone:
            u.stages[key] = 0
        if gone:
            self.note(u, '清除强化' if positive else '解除弱化')
            if positive:
                if self.rules_version >= 11 and u.charges['消强扣限']:
                    from .trial_corona import remove_cap
                    remove_cap(self,u)
                passives.on_boosts_cleared(self, u)
                if u.trial_only:
                    registry.trial_event(self, u, 'boosts_cleared', gone.copy())
        return gone

    def steal(self, u, v, times=1):
        if u.value('禁止强化'):
            return False
        taken = self.clear_stages(v)
        for key, n in taken.items():
            self.change(u, times*n, (key,))
        return bool(taken)

    def reverse_down(self, u):
        down = self.clear_stages(u, False)
        for key, n in down.items():
            self.change(u, n, (key,))
        return down

    def reverse_up(self, v, times=1):
        if (not v.up or self.enemy(v).temp['限制攻效']
                or passives.absorb(self, v, '弱化') or self.immune(v, '弱化')):
            return {}
        turned = {k: n for k, n in v.stages.items() if n > 0}
        for key, n in turned.items():
            v.stages[key] = -min(6, n*times)
        if turned:
            self.note(v, '强化被反转')
        return turned

    def feedback_status(self, src, dst):
        """592. Copy in application order, including through normal resistance gates."""
        changed = False
        for status, stop in tuple(src.status.items()):
            if not dst.hp:
                break
            remaining = src.remaining(stop)
            if remaining and self.inflict(src, dst, status, remaining):
                changed |= status in dst.status
        return changed

    def status_removed(self, u, status, reason):
        if u.trial_only and self.rules_version >= 5:
            registry.trial_event(self, u, 'status_removed', status, reason)

    def cleanse(self, u, keys=None):
        gone = [k for k in u.status if keys is None or k in keys]
        for key in gone:
            del u.status[key]
        if gone:
            self.note(u, '解除' + '、'.join(gone))
            for key in gone:
                self.status_removed(u, key, '解除')
        return len(gone)

    def convert_status(self, u, to, keys=None, *, turns=1, later=False):
        """SeerAPI glossary 310: convert in place, never reapply via inflict."""
        gone = [key for key in u.status if keys is None or key in keys]
        if not u.hp or not gone:
            return False
        if self.legacy_replay:
            self.cleanse(u, gone)
            return self.inflict(self.enemy(u), u, to, turns, later=later)
        expires = max(u.status.get(to, 0), conditions.deadline(self, u, to, turns, later))
        for key in gone:
            del u.status[key]
        u.status[to] = expires
        for key in gone:
            self.status_removed(u, key, '转化')
        self.note(u, '、'.join(gone) + '转化为' + to)
        return True

    def shorten(self, u):
        changed = False
        for key, stop in tuple(u.status.items()):
            # A previous expiry can revive and cleanse, or replace this entry.
            if key not in u.status or (self.rules_version >= 2 and u.status[key] != stop):
                continue
            changed = True
            u.status[key] -= 1
            if u.status[key] <= u.turn:
                conditions.expire(self, u, key, later=False)
        return changed

    def immune(self, u, kind):
        if kind == '攻击' and self.attack_immunity_disabled(u):
            return False
        if passives.grants_immunity(self, u, kind) or trial.invoke(self, u, 'immune', kind):
            return True
        if u.value('觉醒') and kind in ('异常', '弱化'):
            return True
        if u.value('固有免控') and kind == '异常':
            return True
        return bool(u.value('免'+kind))

    def star_aid(self, u):
        return passives.star_aid(self, u)

    def _conditional_immunity(self, u, status):
        trial_owner = self.rules_version >= 5 and u.trial_only and u is self.front(u.side)
        if (self.rules_version >= 6 or trial_owner) and is_control(self, status) and u.value('免控制类异常'):
            return True
        if not trial_owner:
            return False
        # 2260. Status ID 0 is 麻痹, so a falsy value can be an active exception.
        effect = u.effects.get('例外免异常')
        return bool(effect and effect.start <= u.turn < effect.stop
                    and status != status_name(effect.value))

    def ghost_prison(self, u):
        return (self.experimental and self.rules_version >= 11
                and self.party[u.side].get('四杀鬼囹', 0) >= self.turn)

    def inflict(self, src, dst, status, turns=1, chance=1, *, reflected=False, later=False,
                from_field=False, on_trigger=None):
        """on_trigger runs once the adjusted probability passes, before immunity or resistance."""
        if not dst.hp:
            return False
        if self.ghost_prison(src):
            return False
        if src is not dst and not reflected:
            if (src.temp['限制攻效'] or self.party[src.side].get('圣语空心', 0) >= self.turn
                    or (self.experimental and src.temp['属性招禁异常'] and src is self.enemy(dst))):
                return False
            if self.rules_version >= 15 and passives.blocks_incoming_status(self, src, dst, status, chance):
                return False
            src.attempts.append((status, turns))
            if self.experimental and self.rules_version >= 5:
                trial.status_attempt(self, src, dst, status, chance)
            if (self.rules_version >= 11 and dst.soul == 2058 and self.experimental
                    and dst is self.enemy(src) and src is self.enemy(dst)):
                applied = self._apply_status(src, dst, status, turns, chance, reflected, later, from_field, on_trigger)
                trial.invoke(self, dst, 'after_attempt', chance)
                return applied
        return self._apply_status(src, dst, status, turns, chance, reflected, later, from_field, on_trigger)

    def _apply_status(self, src, dst, status, turns, chance, reflected, later, from_field, on_trigger):
        if (self.rules_version >= 11 and chance <= .5 and self.party[src.side].get('寒月')):
            return False
        if self.rules_version >= 11 and status == '诅咒' and src is not dst:
            if dst.memory['魔眼免咒']:
                return False
            if self.party[src.side].get('混沌魔眼'):
                chance = 0 if src.charges['魔眼已用'] else 1
                src.charges['魔眼已用'] = 1
        if src is not dst and not reflected and passives.blocks_status_attempt(self, src, chance):
            return False
        if not self.chance(chance):
            return False
        if on_trigger is not None:
            on_trigger()
        if passives.absorb(self, dst, '异常'):
            return False
        if src is not dst:
            if self.rules_version < 15 and passives.blocks_incoming_status(self, src, dst, status):
                return False
            as_status = team_rules.reflect_as(self, dst, src, status) if self.experimental else None
            if (as_status or dst.value('弹控') or dst.value('余晖弹控') or dst.spend('反弹异常')
                    or (self.rules_version >= 5 and dst.trial_only and src is self.enemy(dst)
                        and (self.trigger('reflect_status', dst, status)
                             or registry.equipped_event(self, dst, 'reflect_status', status)))):
                # Glossary 409: immunity can stop a reflection, not send it back again.
                message = '免疫' if reflected and self.rules_version >= 2 else '免疫并反弹'
                self.note(dst, message + status)
                if not reflected:
                    rebounded = self.inflict(dst, src, as_status or status, turns, reflected=True, later=later)
                    if self.rules_version >= 11 and rebounded and status in ('睡眠', '疲惫'):
                        from .trial_inscriptions import wake
                        wake(dst, as_status or status)
                return False
        # A field can be resisted, but has no attacking pet to reflect onto.
        if src is not dst or from_field:
            blocked = (self.immune(dst, '异常') or (is_control(self, status) and '凝滞' in dst.status)
                       or (status in WEAK and dst.value('免弱化异常'))
                       or self._conditional_immunity(dst, status)
                       or (self.rules_version >= 5 and dst.trial_only
                           and self.trigger('blocks_status', dst, status))
                       or (self.experimental and team_rules.blocks_status(self, dst, status))
                       or dst.spend('免异常'))
            if self.rules_version>=11 and self.experimental and self.party[dst.side].get('白皑免疫'+status):
                blocked=True
            blocked = passives.status_protection(self, dst, status, blocked)
            if not blocked and self.rules_version >= 11 and self.experimental and dst is self.front(dst.side):
                party = self.party[dst.side]
                if dst.soul == 1948 and src.memory['狩杀之的'] and src.shield and src.cover:
                    blocked = True
                elif party.get('和平对抗',0)>0:
                    party['和平对抗'] = max(1,party['和平对抗']-1)
                    blocked = True
            if not blocked and self.rules_version >= 11 and dst.spend('圣华免疫'):
                dst.temp['圣华免疫次数'] += 1
                blocked = True
            if not blocked and self.party[dst.side].get('免异常次数'):
                self.party[dst.side]['免异常次数'] -= 1
                blocked = True
            resisted = not blocked and self.chance(passives.status_resistance(self, dst, status) / 100)
            if resisted and self.rules_version >= 11 and self.experimental and self.party[dst.side].get('缚神结界'):
                from .trial_glyphs import convert
                if convert(self, dst, status):
                    status, resisted = '诅咒', False
            if blocked or resisted:
                if resisted and dst.suit == 476:
                    gear.resisted(self, dst)
                self.note(dst, '免疫' + status)
                if self.experimental:
                    team_rules.status_event(self, dst, status, immune=True)
                registry.trial_event(self, dst, 'status_immunity', status)
                return False
        if (self.rules_version >= 11 and self.experimental and dst.soul in (1586, 2055)
                and dst.entries and dst.temp['神祇流血'] == dst.entries and dst is self.front(dst.side)):
            status = '流血'
        original = status
        status, turns = passives.incoming_status(self, dst, status, turns)
        if self.rules_version >= 11 and dst.charges['砥砺盾'] and self.effective_shield(dst):
            status, turns = '砥砺', 3
        if self.rules_version >= 11 and dst.soul in (1886, 1860):
            from .soul_covenants import convert as marked_conversion
            status, turns = marked_conversion(self, dst, status, turns)
        if self.rules_version >= 11 and dst.soul == 1763 and dst.charges['春啼待录']:
            dst.charges.pop('春啼待录')
            dst.marks['春啼记录'] = status
            status, turns = '混乱', 3
        if self.rules_version >= 11 and dst.soul == 2019 and status != original:
            dst.charges['甲虫计数'] = min(4, dst.charges['甲虫计数']+1)
        convert = (self.rules_version >= 11 and self.experimental and dst.soul == 2062
                   and dst.charges['劫炎转化'] and dst is self.front(dst.side))
        if convert:
            status, turns = '烧伤', 2
        # Transfers carry an existing deadline. Only an ordinary new status is capped.
        if dst.suit == 476 and status == original and not convert:
            from .state import attached_names
            if status not in attached_names(self):
                turns = min(turns, 2)
        stop = conditions.deadline(self, dst, status, turns, later)
        if dst.status.get(status, 0) >= stop:
            return False
        if ((src is not dst or from_field) and soul_arrivals.warm_snow(self, dst, status)
                or src is not dst and registry.spend_status_guard(self, dst, src, status)):
            self.note(dst, '免疫' + status)
            if self.experimental:
                team_rules.status_event(self, dst, status, immune=True)
            registry.trial_event(self, dst, 'status_immunity', status)
            return False
        if convert:
            dst.spend('劫炎转化')
        first = status not in dst.status
        dst.status[status] = stop
        if first and self.rules_version >= 6 and status == '狂信' and not dst.memory['信仰对象']:
            bind_faith(dst, src)
        if first and self.experimental:
            if self.rules_version >= 13 and dst.soul == 2117 and dst is self.front(dst.side):
                from .soul_group_d_late import dragon_status
                dragon_status(self, dst, status)
            team_rules.status_event(self, dst, status)
            if self.rules_version >= 11:
                from .soul_group_c_late import status_support
                status_support(self, dst)
                if dst is self.front(dst.side):
                    for owner in (dst, self.enemy(dst)):
                        if owner.soul in (2100, 2108):
                            trial.invoke(self, owner, 'enter_status', dst, status)
        self.note(dst, f'进入{status} {turns} 回合')
        if status in (*conditions.EVOLVE, '诅咒') and dst.spend('终止衍化'):
            conditions.expire(self, dst, status, later=False)
        return True

    def bench_target(self, src, dst):
        """Check a specified support target before dispatching the effect."""
        if src is self.front(src.side) or self.party[dst.side].get('隔绝', 0) >= self.turn:
            return False
        return not team_rules.blocks_bench_target(self, src, dst) and passives.on_support(self, src, dst)

    def set_hp(self, u, value, kind, *, src=None, reason=''):
        """An explicit HP assignment bypasses shields, anti-heal and hit effects."""
        before = u.hp
        if value < before and passives.prevents_bench_loss(self, u, '减少'):
            return
        # Soul 1724 also protects against a direct debit such as 1298.
        # Costs, swaps, cap changes and explicit defeat have their own paths.
        if (self.rules_version >= 5 and not self.legacy_replay and value < before
                and kind in _DIRECT_DEBITS and self.bench_safe(u)):
            if self.ledger is not None:
                self.ledger.direct(self, src or u, u, kind, before,
                                   reason='场下保护', raw=before-value)
            return
        u.hp = value
        if self.rules_version >= 11 and self.experimental:
            if kind == '复活' and u.hp:
                from .soul_covenants import revival
                revival(self)
            elif before and not u.hp and u.soul == 1547 and u is not self.front(u.side):
                from .soul_covenants import forge
                forge(self, u)
        if self.ledger is not None:
            self.ledger.direct(self, src or u, u, kind, before, reason=reason, raw=abs(before-value))

    def adjust_hp_stat(self, u, delta, reason, *, raise_current=True):
        # Opening changes are not healing. A later cap loss can clamp HP,
        # but neither a fallen nor a vanished unit may be revived here.
        if not delta or not u.maxhp or u.memory['消逝']:
            return
        self.limit_hp(u, u.maxhp + delta, src=u, reason=reason)
        if delta > 0 and u.hp and raise_current:
            self.set_hp(u, u.hp + delta, '增加体力', reason=reason)

    def limit_hp(self, u, cap, *, src=None, reason=''):
        if self.ledger is None:
            u.limit_hp(cap)
            return
        old = u.maxhp
        bodies = [(body, body.hp) for body in (u.body, u.reserve) if body is not None]
        u.limit_hp(cap)
        for body, before in bodies:
            self.ledger.direct(self, src, u, '体力上限', before, body=body, reason=reason,
                               max_before=old, max_after=u.maxhp)

    def sacrifice(self, u):
        before = u.hp
        u.sacrifice()
        if self.ledger is not None:
            self.ledger.direct(self, u, u, '主动退场', before)

    def sacrifice_with_effect(self, u, eid, *args):
        """Grant the observed 574/753/754 clause and retire its user atomically."""
        if (self.rules_version < 5 or self.done or self.pending or not u.hp or u.reserve
                or u is not self.front(u.side) or type(eid) is not int
                or any(type(n) is not int for n in args) or _SACRIFICE_ARGS.get(eid) != args):
            return False
        party = self.party[u.side]
        if eid == 574:
            # Glossary 356. The team retains the second grant if its next
            # move is a status skill, misses, or is invalidated.
            party['下招必先必中'] = 1
            party['下次命中必暴'] = 1
            note = '己方下次使用技能必先必中，下次命中的攻击必暴'
        elif eid == 753:
            # The user retires immediately. A first-action fall interrupts
            # this turn, so neither order can deny another action until next turn.
            rival = self.party[1-u.side]
            rival['全队封属截止'] = max(rival.get('全队封属截止', 0), self.turn + args[0])
            note = f'对方全队下 {args[0]} 回合属性技能无效'
        else:
            party['后继必先必暴必中'] = args[0]
            note = f'下只出战精灵前 {args[0]} 回合必先、必暴、必中'
        self.sacrifice(u)
        self.note(u, '消耗全部体力，' + note)
        return True

    def heal(self, u, n, *, skill=True):
        return self._recover(u, n, skill=skill)

    def pending_cast_valid(self, c):
        """002/003/006 allow a zero-HP participant until defeat is registered."""
        u, v = c.user, c.target
        return (self.rules_version >= 15 and not self.done and not self.pending and not c.bonus
                and u is self.front(u.side) and v is self.enemy(u)
                and u.entries == c.user_entry and v.entries == c.target_entry
                and not any(p.out or p.temp['已判被击败'] or p.temp['主动退场'] or p.memory['消逝']
                            for p in (u, v)))

    def heal_with_damage(self, u, v, n, *, attach=True):
        """Recovery-first clauses only. A drain has the opposite dependency."""
        gained = self.heal(u, n)
        # Use the credit before any reaction, not a before/after HP snapshot.
        amount = gained if self.rules_version >= 12 else n
        if attach and (amount or self.rules_version < 12):
            return gained + self.damage(u, v, amount, '百分比')
        return gained

    def _recover(self, u, n, *, skill, lethal=False, before_credit=None):
        event = self.ledger.begin(self, None, u, '恢复', n) if self.ledger is not None else None
        gain = self._heal(u, n, skill, event, lethal=lethal, before_credit=before_credit)
        if event is not None:
            self.ledger.end(event, u, recovered=gain)
        # Credit the actual recovery even if its reaction drains HP again.
        if gain and self.experimental and self.rules_version >= 5:
            entry = u.entries
            if self.rules_version >= 11 and not u.temp['首获治疗']:
                from .soul_covenants import tea
                u.temp['首获治疗'] = 1
                if tea(self, u):
                    self.inflict(self.enemy(u), u, '中毒', 2)
            trial.after_heal(self, u, gain)
            if gain > 0 and u.hp and u is self.front(u.side) and entry == u.entries:
                registry.trial_event(self, self.enemy(u), 'enemy_heal', gain)
        return gain

    def annihilated(self, u):
        """Glossary 236 blocks skill execution and every form of recovery this turn."""
        return self.rules_version >= 5 and self.experimental and bool(u.value('湮灭'))

    def _healing_sealed(self, u, skill):
        # 405 covers the recipient's whole action, regardless of the healer.
        # Standalone primitives do not open a turn and retain their source hint.
        if self.rules_version < 6 or (self._acting is None and self.phase == '选招'):
            return skill
        return self._acting == (u.side, u.slot, u.entries)

    def _heal(self, u, n, skill, event=None, *, lethal=False, before_credit=None):
        if not u.hp and not lethal:
            reason = '体力为零'
        elif self.ghost_prison(u):
            reason = '四杀鬼囹'
        elif (self.rules_version >= 11 and skill and self.experimental and u is self.front(u.side)
              and self.enemy(u).value('次元领域')):
            reason = '次元领域'
        elif self.annihilated(u):
            reason = '湮灭'
        elif (self.rules_version >= 11 and u.memory['处决印记'] >= 2
              and u.memory['处决截止'] >= u.turn and u.memory['处决截止']):
            reason = '处决'
        elif self.experimental and u is self.front(u.side) and trial.invoke(self, self.enemy(u), 'blocks_opponent_heal'):
            reason = '帝君禁疗'
        elif self.experimental and u is self.front(u.side) and trial.invoke(self, self.enemy(u), 'blocks_heal'):
            reason = '烧伤禁疗'
        elif self.rules_version >= 5 and self.experimental and u.value('星火之灼'):
            reason = '星火之灼'
        elif (self.rules_version >= 11 and self.experimental and skill and n > 0
              and (u.value('恢复转伤') or u.value('印记转伤')) and self._healing_sealed(u, skill)):
            reason = '恢复转伤'
            if not u.temp.get('恢复转伤中'):
                u.temp['恢复转伤中'] = 1
                try:
                    divisor = u.value('印记转伤') or u.value('恢复转伤')
                    kind = '真实' if u.value('印记转伤') else '百分比'
                    self.damage(self.enemy(u), u, int(n)//divisor, kind, reason=reason)
                finally:
                    u.temp.pop('恢复转伤中', None)
        elif u.value('禁疗') and self._healing_sealed(u, skill):
            reason = '禁疗'
        else:
            reason = passives.heal_block(self, u)
        if reason:
            if event:
                event['reason'] = reason
            return 0
        if self.rules_version>=11 and u.spend('漫雾减疗'):
            if event:
                event['reason']='漫雾敛息'
            return 0
        if '星赎' in u.status:
            n *= 1.3
        if self.rules_version >= 6 and u.temp['鸣銮濒死'] and not u.turn_closed:
            n = n * 60 / 100
        rival = self.enemy(u)
        half = rival.value('抑疗') or rival.value('减疗')
        percent = u.value('受疗降低') if self.rules_version >= 5 else 0
        if self.experimental and self.rules_version >= 5:
            percent = max(percent, team_rules.heal_reduction(self, u))
        if u.temp['天光减疗']:
            percent = max(percent, u.temp['天光减疗'])
        if type(percent) is int and 0 < percent <= 100:
            # 761 belongs to the recipient. Overlap with a standard half-heal
            # marker provisionally uses the larger reduction just once.
            n = n * (100 - max(percent, 50 if half else 0)) / 100
        elif half:
            n *= .5
        n = passives.adjust_healing(self, u, n)
        if before_credit is not None:
            # The modifier chain and any one-use reductions have run exactly once.
            before_credit(max(0, int(n)))
        before = u.hp
        if event:
            event['adjusted'] = max(0, int(n))
        u.hp += max(0, int(n))
        if u.hp > before:
            self.note(u, f'恢复 {u.hp-before} 点体力')
        return u.hp-before

    def siphon_hp(self, u, v, amount, *, reason='', legacy_kind='汲取'):
        """Debit only. The effect decides who receives HP and when."""
        before = v.hp
        if self.rules_version < 15:
            self.set_hp(v, max(0, before - amount), legacy_kind, src=u, reason=reason)
            return before - v.hp
        # 2025-04-11 update, glossary 404 and 470. Unlike ordinary 吸取,
        # 汲取 uses true damage. Credit neither prevented HP nor a chain reaction.
        loss = self.damage(u, v, amount, '真实', reason=reason or '汲取')
        return min(loss, max(0, before - v.hp))

    def drain(self, u, v, n, kind='百分比', *, skill=True):
        loss = self.damage(u, v, n, kind)
        self.heal(u, loss, skill=skill)
        return loss

    def shield_disabled(self, u):
        """Glossaries 284 and 371–373. Suspend shield effects, keep its points."""
        return self.rules_version >= 5 and self.experimental and (
            u.memory['蚀砚之泪'] >= 3 or (self.rules_version >= 11 and bool(u.temp['星烁失盾'])))

    def effective_shield(self, u):
        return 0 if self.shield_disabled(u) else u.shield

    def attack_immunity_disabled(self, u):
        """The fourth tear excludes immunity and conversion, not ordinary reduction."""
        return self.rules_version >= 5 and self.experimental and u.memory['蚀砚之泪'] >= 4

    def shield_cause(self, u):
        """Only the current disappearance listener can observe this shield's cause."""
        context = getattr(self, '_shield_event', None)
        if context and context[0] is u and context[1] == u.entries:
            return context[2]
        return ''

    def _barrier_broken(self, u, kind, cause='击破'):
        # 'shield_broken' covers both disappearance and explicit breaks. Keep
        # cleanup callbacks active even when their attached effects are disabled.
        previous = getattr(self, '_shield_event', None)
        self._shield_event = (u, u.entries, cause if kind == '盾' else '')
        try:
            if kind == '盾':
                passives.shield_broken(self, u)
            else:
                passives.cover_broken(self, u)
            registry.trial_event(self, u, 'shield_broken', kind)
            if self.rules_version >= 11 and kind == '盾' and not u.shield:
                u.charges.pop('砥砺盾', None)
        finally:
            if previous is None:
                del self._shield_event
            else:
                self._shield_event = previous

    def consume_shield(self, u, *, broken=False):
        """1281/2263 spend the balance. Only 2318 also counts it as broken."""
        if self.rules_version < 5 or not self.experimental or u is not self.front(u.side) or not u.hp:
            return 0
        value, u.shield = u.shield, 0
        if value:
            self._barrier_broken(u, '盾', '击破' if broken else '消耗')
            self.note(u, f'消耗护盾 {value}' + ('，视为击破' if broken else ''))
        return value

    def clear_shield(self, u):
        value, u.shield = u.shield, 0
        if value:
            self._barrier_broken(u, '盾', '消除')
            self.note(u, f'护盾消失 {value}')
        return value

    def clear_cover(self, u):
        value, u.cover = u.cover, 0
        if value:
            self._barrier_broken(u, '罩')
            self.note(u, f'护罩消失 {value}')
        return value

    def on_attacked(self, src, dst, n, landed=True):
        passives.on_attacked(self, src, dst, n, landed)

    def blessing(self, u):
        passives.blessing(self, u)

    def ko(self, src, dst, *, instant=False):
        if instant and self.rules_version >= 11 and self.experimental and dst.hp:
            from .soul_group_c_late import intercept_instant_ko
            if self.immune(dst, '秒杀') or intercept_instant_ko(self, dst):
                return False
        if passives.prevents_bench_loss(self, dst, '归零'):
            return
        if dst.hp:
            if self.ledger is not None:
                event = self.ledger.begin(self, src, dst, '归零', dst.hp)
            self.note(src, '令对方体力归零')
            loss, dst.hp = dst.hp, 0
            if dst.soul == 1017 and self.experimental and self.rules_version >= 5:
                trial.invoke(self, dst, 'survive_damage', '归零', loss, None, allow_dead=True)
            self.blessing(dst)
            if self.ledger is not None:
                self.ledger.end(event, dst, loss=event['before'])
            return True
        return False

    def element_damage(self, src, dst, amount, element, *, reason='', review_cast=None):
        """Helpers 168/170. Declared points times the current type matchup only."""
        if self.rules_version < 5 or not self.experimental or not src.trial_only:
            return 0
        if type(amount) is not int or amount < 0 or not isinstance(element, str):
            raise ValueError('属性伤害需要非负整数点数和系别名称')
        element = ''.join(parts(element.replace('•', '·')))
        factor = effectiveness(element, dst.element)
        formula = dict(element=element, base=amount, factor=factor)
        return self._packet(src, dst, int(amount*factor), '属性', review_cast, False, reason,
                            formula, attribute_factor=factor)

    def damage(self, src, dst, amount, kind, *, cast=None, reflected=False, reason=''):
        """Return damage credited before survival effects. The ledger also reports net HP."""
        if kind == '属性':
            raise ValueError('属性伤害须通过 element_damage 提供系别')
        return self._packet(src, dst, max(0, int(amount)), kind, cast, reflected, reason)

    def pink_result(self, src, dst, amount, kind='百分比', *, drain=False):
        """Return credited loss and 未受到 for this packet, even during nested hits."""
        if kind not in ('固定', '百分比'):
            raise ValueError('未受到粉伤仅适用于固定或百分比伤害')
        if self.rules_version < 15:
            loss = (self.drain if drain else self.damage)(src, dst, amount, kind)
            return loss, not loss
        receipt = _PinkReceipt()
        loss = self._packet(src, dst, max(0, int(amount)), kind, None, False, '', receipt=receipt)
        if drain:
            self.heal(src, loss)
        return loss, receipt.unreceived

    def _packet(self, src, dst, amount, kind, cast, reflected, reason, formula=None, *, receipt=None, attribute_factor=None):
        if self.ledger is None:
            return self._damage(src, dst, amount, kind, cast, reflected, receipt=receipt,
                                attribute_factor=attribute_factor)
        event = self.ledger.begin(self, src, dst, kind, amount, cast=cast, reason=reason)
        if formula is not None:
            event['formula'] = formula
        loss = self._damage(src, dst, amount, kind, cast, reflected, event, receipt, attribute_factor)
        self.ledger.end(event, dst, loss=loss)
        return loss

    def _outgoing_amount(self, src, amount, kind):
        """2228 and glossary 268/302. Use integer percentages and truncate once."""
        if self.rules_version < 5 or not self.experimental:
            return amount
        if self.rules_version >= 11:
            tier = src.value('浪潮减伤')
            if (tier >= 3 and kind == '攻击') or (tier >= 5 and kind in ('固定', '百分比')):
                amount = amount*7//10
        rate = src.value('固定百分比输出降低') if kind in ('固定', '百分比') else 0
        fear = src.value('威怯')
        tangled = kind == '攻击' and src.value('星芳之缠')
        black = kind in ('攻击', '固定', '百分比') and src.value('黑幕降伤')
        if not (rate or fear or tangled or black):
            return amount
        kept = 100-round(100*rate) if type(rate) in (float, int) and 0 < rate <= 1 else 100
        divisor = (20000 if tangled else 10000) * (2 if black else 1)
        return amount * kept * (40 if fear else 100) // divisor

    def _damage(self, src, dst, amount, kind, cast, reflected, event=None, receipt=None, attribute_factor=None):
        silent = cast and cast.bonus
        if not amount or not dst.hp:
            if event:
                event['reason'] = '伤害为零' if not amount else '体力为零'
            return 0
        kind = passives.damage_kind(src, kind, event)
        if self.rules_version >= 11 and kind != '真实' and dst.value('受伤翻倍'):
            amount *= 2
        if self.party[src.side].get('圣语空心', 0) >= self.turn:
            if event:
                event['reason'] = '圣语空心'
            return 0
        if self.bench_safe(dst) or (self.experimental and team_rules.protects_bench(self, dst)):
            if event:
                event['reason'] = '场下保护'
            return 0
        if kind != '真实':
            if ('臣服' in src.status and src.side != dst.side
                    and (self.rules_version < 6 or kind in ('攻击', '固定', '百分比'))):
                if event:
                    event['reason'] = '臣服'
                self.note(src, f'臣服使{kind}伤害归零')
                return 0
            # Reference 061. Immunity, conversion, reduction to zero and
            # complete absorption qualify only after the source can deal pink.
            if receipt is not None and kind in ('固定', '百分比') and not src.value('禁粉伤'):
                receipt.unreceived = True
            exposed = kind == '攻击' and self.attack_immunity_disabled(dst)
            if self.rules_version >= 11 and dst.soul == 875 and kind == '攻击' and not exposed:
                from .soul_scales import absorb as royal_scale
                if royal_scale(self, dst, kind, amount):
                    if event:
                        event['reason'] = '邪龙龙鳞免疫'
                    return 0
            if not exposed and passives.absorb(self, dst, kind):
                if event:
                    event['reason'] = '龙鳞吸收'
                return 0
            if self.rules_version >= 11 and kind == '攻击' and self.party[dst.side].get('帽子'):
                from .soul_closing import hat
                if hat(self,dst):
                    if event:
                        event['reason'] = '帽子'
                    return 0
            if self.rules_version >= 11 and kind in ('固定','百分比') and dst.spend('哀霆之声'):
                if event:
                    event['reason'] = '哀霆之声'
                return 0
            if self.rules_version >= 11 and kind in ('固定', '百分比') and dst.spend('战魂粉伤'):
                if event:
                    event['reason'] = '战魂附体'
                return 0
            if self.rules_version >= 11 and kind in ('固定','百分比') and src.value('禁粉伤'):
                if event:
                    event['reason']='禁粉伤'
                return 0
            if kind in ('固定', '百分比') and not reflected and not silent:
                if (dst.value('弹粉') or (self.rules_version >= 5 and dst.trial_only
                                       and src is self.enemy(dst)
                                       and self.trigger('reflect_extra_damage', dst, kind))):
                    if event:
                        event['reason'] = '弹粉'
                    self.damage(dst, src, amount, kind, reflected=True, reason='弹粉反伤')
                    return 0
            # Client helper 179 groups damage immunity with damage blocking,
            # after ordinary reductions and caps, before conversion or shield.
            guard = kind == '攻击' and not exposed and not self.legacy_replay and dst.value('免攻击')
            if not guard and self.immune(dst, kind):
                if event:
                    event['reason'] = '免疫' + kind
                self.note(dst, f'免疫{kind}伤害')
                if not silent:
                    trial.invoke(self, dst, 'damage_immunity', kind, amount)
                    if self.rules_version >= 11 and kind == '攻击' and dst.charges['飞镰专属']:
                        self.heal(dst, amount)
                        self.cleanse(dst)
                return 0
            if self.experimental:
                amount = team_rules.received_damage(self, dst, kind, amount, cast, src=src, reflected=reflected)
            if kind == '属性':
                # Helper 169 and glossaries 111/112. Attack-only modifiers,
                # attack shields and fixed/percentage covers do not apply.
                amount = self._outgoing_amount(src, amount, kind)
                if self.rules_version >= 5 and dst.value('古龙非真减半'):
                    amount //= 2
                amount = registry.incoming_damage(self, dst, kind, amount, cast)
                if self.experimental and self.rules_version >= 5:
                    amount = trial.team_cap(self, src, dst, kind, amount, cast)
                recovery = 0
                if (self.rules_version >= 15 and dst.uid == 4354 and attribute_factor is not None
                        and not src.value('穿限') and not passives.ignores_caps(cast)
                        and not getattr(cast, 'uncapped', False)):
                    from .sand import attribute_cap
                    amount, recovery = attribute_cap(dst, src, amount, attribute_factor)
                if event:
                    event['adjusted'] = amount
                amount = passives.share_damage(self, dst, amount, event)
                loss = self._lose_hp(src, dst, amount, kind, cast, silent, event, reflected)
                if recovery and dst.hp and dst is self.front(dst.side):
                    self.heal(dst, recovery, skill=False)
                return loss
            if self.experimental and self.rules_version >= 11 and kind in ('攻击', '固定', '百分比'):
                if dst.memory['致命裂痕']:
                    amount = amount*5//4
                if src.memory['致命裂痕'] >= 2:
                    amount = amount*3//4
            if self.rules_version>=11 and kind=='攻击' and dst.spend('初始抵挡'):
                amount = amount*(100-dst.charges['初始减伤'])//100
            if dst.value('易伤'):
                amount *= 2
            # SeerAPI config-sources/unity/helper.json 174–181. Extra damage
            # (fixed/percentage) has separate resistance and cover rules.
            if self.rules_version >= 11 and kind == '攻击' and dst.value('失心易伤'):
                amount = amount*11//5
            if kind == '攻击' and dst.spend('下击易伤'):
                amount *= 2
            if self.rules_version < 5 and kind == '攻击' and dst.spend('古龙减伤'):
                dst.temp['心盾'] = 1
            if kind == '攻击':
                amount = self._outgoing_amount(src, amount, kind)
            # Helpers 169/176. Unqualified flat reductions apply to attack
            # damage, before percentage reductions. 811 is a single amount.
            if self.rules_version < 5:
                amount = max(0, amount - dst.value('抵减') - dst.charges.pop('抵减', 0))
            elif kind == '攻击':
                outgoing = src.value('攻击伤害减少') if self.experimental else 0
                once = (dst.charges.pop('抵减', 0) if not cast or self._current_attack(cast, src, dst) else 0)
                amount = max(0, amount - outgoing - dst.value('抵减') - once)
            if self.rules_version < 5 and dst.temp['心盾']:
                amount //= 2
            if kind in ('固定', '百分比'):
                direct = (not reflected and not silent and src is self.front(src.side) and dst is self.enemy(src))
                amount = passives.extra_damage(self, src, amount, kind, direct=direct)
                if self.rules_version >= 11 and direct and src.temp['猎魂增粉']:
                    amount = amount*14//10
                if '星哲' in src.status:
                    amount = amount*13//10
                if (self.rules_version >= 6 and kind == '百分比'
                        and dst.temp['鸣銮濒死'] and not dst.turn_closed):
                    amount = amount*13//10
                amount = self._outgoing_amount(src, amount, kind)
                resist = passives.damage_resistance(self, dst, kind)
                if self.rules_version >= 13:
                    # PvP 2026-04-10. Only the prevented part is rounded down.
                    amount -= amount * min(100, max(0, resist)) // 100
                else:
                    amount = amount * max(0, 100-resist) // 100
                if dst.temp['影翼粉伤减免']:
                    amount = amount * (100-dst.temp['影翼粉伤减免']) // 100
                amount = passives.reduce_extra_damage(self, dst, kind, amount)
                if self.rules_version >= 14 and kind in ('固定', '百分比') and dst.value('神烬减伤'):
                    amount = amount*2//3
                if self.rules_version >= 5 and dst.trial_only and amount > 0 and not silent:
                    reduced = self.trigger('before_extra_damage', dst, kind, amount)
                    if reduced is not None:
                        if type(reduced) is not int or not 0 <= reduced <= amount:
                            raise ValueError('魂印减伤后的伤害应为不超过原值的非负整数')
                        amount = reduced
                if dst.value('粉伤上限'):
                    amount = min(amount, dst.value('粉伤上限'))
                amount = registry.incoming_damage(self, dst, kind, amount, cast)
                absorb = min(amount, dst.cover)
                if event:
                    event.update(adjusted=amount, cover=absorb)
                dst.cover -= absorb
                amount -= absorb
                if absorb and not dst.cover:
                    self._barrier_broken(dst, '罩')
            elif kind == '攻击':
                ignore = cast.ignore_reduction if cast else 0
                ceiling = .3 if src.temp['减伤上限'] else 1
                ordinary, extra = passives.attack_reductions(self, dst, cast)
                if self.rules_version >= 14 and self.experimental:
                    ordinary += .5 if dst.value('神海减伤') else 0
                    extra += shenliu.harmony(self, dst, cast)
                if dst.suit == 447:
                    ordinary += .2 if dst.hp * 2 < dst.maxhp else .1
                if self.rules_version >= 6 and dst.soul == 2153:
                    ordinary += poluo.reduction(self, dst)
                if self.rules_version >= 6 and dst.temp['迎火减伤'] and not dst.turn_closed:
                    ordinary += .5
                if self.rules_version >= 6 and '山神守护' in src.status and dst is self.enemy(src):
                    ordinary += .8  # 280 protects the holder's opponent.
                half, extra_half = passives.charged_reductions(self, src, dst, amount, cast)
                if half:
                    ordinary += .7 if half == 70 else .5
                if self.rules_version >= 5 and self.experimental:
                    ordinary += dst.value('后继攻击固定减伤')
                    if self.rules_version >= 11 and self.party[dst.side].get('时空交错减伤回合') == self.turn:
                        ordinary += .6
                    if dst.temp['逆维矩阵减伤']:
                        ordinary += .5
                reduction = min(ceiling, ordinary) * (1-ignore)
                if cast and not cast.move.special and dst.value('免物攻伤害'):
                    reduction = min(ceiling, 1) * (1-ignore)
                adjusted = amount*(1-reduction)
                # Avoid truncating an exact integer (100 × (1 − 0.8) is 19.999…).
                amount = int(round(adjusted, 9) if self.rules_version >= 6 else adjusted)
                if extra:
                    amount = int(amount*(1-min(ceiling, extra)*(1-ignore)))
                if self.experimental and (rate := trial.invoke(self, dst, 'extra_attack_reduction', cast)):
                    amount = int(amount*(1-min(ceiling, rate)*(1-ignore)))
                amount = passives.remaining_reductions(self, dst, amount, ignore, ceiling, extra_half)
                if dst.trial_only and not silent and amount and self._current_attack(cast, src, dst):
                    adjusted = registry.trial_event(self, dst, 'before_guard', kind, amount, cast)
                    if adjusted is not None:
                        amount = adjusted
                if (not src.value('穿限') and not passives.ignores_caps(cast)
                        and not (self.rules_version >= 11 and getattr(cast,'ice_pierce',False))
                        and not getattr(cast, 'uncapped', False)
                        and not registry.trial_attack_has(cast, 697, rules_version=self.rules_version)):
                    if src.value('输出上限'):
                        amount = min(amount, src.value('输出上限'))
                    if dst.temp['芳馨上限']:
                        amount = min(amount, dst.temp['芳馨上限'])
                    if not exposed and amount < dst.value('免小伤'):
                        if event:
                            event['reason'] = '免小伤'
                        return 0
                    if dst.value('帝录限伤'):
                        amount = min(amount, dst.value('帝录限伤'))
                    if not exposed and dst.value('免大伤') and amount > dst.value('免大伤'):
                        if event:
                            event['reason'] = '免大伤'
                        return 0
                    if dst.value('承伤上限'):
                        amount = min(amount, dst.value('承伤上限'))
                    amount = passives.attack_cap(self, src, dst, amount, cast)
                if not silent and amount:
                    amount = passives.reflect_excess(self, src, dst, amount, cast)
                if guard:
                    if event:
                        event.update(adjusted=0, reason='免疫攻击')
                    self.note(dst, '免疫攻击伤害')
                    if not silent:
                        trial.invoke(self, dst, 'damage_immunity', kind, amount)
                    if self.rules_version >= 11 and kind == '攻击' and dst.charges['飞镰专属']:
                        self.heal(dst, amount)
                        self.cleanse(dst)
                    return 0
                if not exposed and cast and passives.blocks_damage(self, dst, cast):
                    if event:
                        event.update(adjusted=0, reason='魔君抵挡')
                    return 0
                if not exposed and self._charged_guard(src, dst, cast, amount, event):
                    return 0
                amount = registry.incoming_damage(self, dst, kind, amount, cast)
                if self.experimental and self.rules_version >= 5:
                    amount = trial.team_cap(self, src, dst, kind, amount, cast)
                if event:
                    event['adjusted'] = amount
            else:
                raise ValueError(f'未知伤害类别 {kind}')
            # 128 is timed and applies only to direct attack damage. Keep
            # one-use conversions (including 1314) until a later hit needs one.
            timed = self.rules_version >= 5 and kind == '攻击' and dst.value('攻击转化')
            if not exposed and amount > 0 and (dst.value('转化') or timed or dst.spend('转化')
                                               or (kind == '攻击' and dst.spend('攻击转化'))
                                               or (kind == '攻击' and self.rules_version >= 11 and dst.charges['山祇恩怜'])):
                if (kind == '攻击' and self.rules_version >= 11 and dst.charges['山祇恩怜']
                        and not timed and not dst.value('转化')):
                    dst.memory['山祇再临'] = int(dst.charges.pop('山祇恩怜') == self.turn)
                if event:
                    event['reason'] = '转化为恢复'
                self.heal(dst, amount)
                return 0
            if kind == '攻击':
                if not (cast and cast.ignore_shield):
                    absorb = min(amount, self.effective_shield(dst))
                    if event:
                        event['shield'] = absorb
                    dst.shield -= absorb
                    amount -= absorb
                    if absorb:
                        if self.rules_version >= 5 and dst.trial_only:
                            dst.temp['本回合护盾承伤'] += absorb
                        self.note(dst, f'护盾抵挡 {absorb}')
                        if not dst.shield:
                            self._barrier_broken(dst, '盾')
                elif self.rules_version >= 5 and src.trial_only and self._current_attack(cast, src, dst):
                    # 2383 bypasses only the points that would have absorbed
                    # damage here. Later segments share the same capacity.
                    remaining = max(0, self.effective_shield(dst) - cast.ignored_shield)
                    bypassed = min(amount, remaining)
                    cast.ignored_shield += bypassed
                    if bypassed and event:
                        event['ignored_shield'] = bypassed
            amount = passives.share_damage(self, dst, amount, event)
        elif dst is not self.front(dst.side):
            amount = min(amount, dst.hp - 1)
        else:
            registry.incoming_damage(self, dst, kind, amount, cast)
        # A hit reaching retention or immediate recovery has already landed.
        if receipt is not None and amount > 0:
            receipt.unreceived = False
        return self._lose_hp(src, dst, amount, kind, cast, silent, event, reflected)

    def _lose_hp(self, src, dst, amount, kind, cast, silent, event, reflected=False):
        # Glossaries 363 and 366. Test lethality on actual incoming HP loss,
        # after absorption and sharing. Retention also applies to true damage.
        amount = max(0, int(amount))
        if kind == '攻击' and getattr(cast, 'mercy', False):
            amount = min(amount, max(0, dst.hp-1))
        # 363 / 428. Compare after shields and sharing, before a passive
        # leaves the recipient at one HP. The final debit can look nonlethal.
        lethal = amount >= dst.hp > 0
        if self.rules_version >= 5 and dst.trial_only and not silent:
            amount = trial.pending(self, dst, kind, amount, cast, event)
        if self.rules_version >= 6 and not silent and self.experimental and dst.marks.get('谋死'):
            amount = poluo.damage(self, src, dst, amount, kind, cast)
            if amount >= dst.hp > 0:
                poluo.advance(self, dst)
        if (self.rules_version >= 11 and self.experimental and not silent and amount >= dst.hp > 0
                and src and src.uid == 3847 and src.side != dst.side):
            from .relics import lethal
            lethal(self, src)
        if (self.rules_version >= 6 and not silent and amount >= dst.hp > 0
                and dst.memory['鸣銮之罚']):
            dst.temp['鸣銮濒死'] = 1
        if (self.rules_version >= 5 and dst.trial_only and not silent and amount >= dst.hp > 0
                and dst is self.front(dst.side)):
            # Resolve the soul first. Only a still-lethal packet reaches an equipped rescue.
            original = amount
            retained = self.trigger('lethal_damage', dst, kind, amount, cast)
            if retained is not None:
                if type(retained) is not int or not 0 <= retained <= amount:
                    raise ValueError('致死处理后的伤害应为不超过原值的非负整数')
                amount = retained
            if amount >= dst.hp > 0:
                retained = registry.equipped_event(self, dst, 'lethal_damage', kind, amount, cast)
                if retained is not None:
                    amount = retained
            if event and amount < original:
                event['prevented'] = event.get('prevented', 0)+original-amount
        if event:
            event['pending'] = amount
        loss = min(dst.hp, amount)
        if loss:
            dst.hp -= loss
            if self.rules_version >= 11 and not dst.hp and dst.soul == 1547 and dst is not self.front(dst.side):
                from .soul_covenants import forge
                forge(self, dst)
            if kind == '攻击':
                dst.temp['技能承伤'] += amount
                if self.rules_version >= 11:
                    dst.charges.pop('魔眼已用', None)
                dst.memory['上次受击'] = amount
                if self.rules_version >= 5:
                    # Actual HP lost excludes shields and overkill. Keep the
                    # all-kind totals and pre-overkill counters independent.
                    src.temp['造成攻击伤害'] += loss
                    dst.temp['实受攻击伤害'] += loss
            elif kind == '属性':
                dst.temp['属性承伤'] += amount
            if kind == '固定':
                self.this_fixed += loss
            if dst is not self.front(dst.side):
                party = self.party[dst.side]
                party['场下受伤'] = party.get('场下受伤', 0)+loss
            if self.rules_version>=11 and self.experimental and loss and (kind=='真实' or dst.uid==4000):
                from .trial_history import last_loss
                last_loss(self,src,dst,kind,cast)
            src.temp['造成伤害'] += loss
            src.memory['上次伤害'] = loss
            dst.temp['受到伤害'] += loss
            self.note(dst, f'{kind}伤害 -{loss}，剩余 {dst.hp}/{dst.maxhp}')
            if not silent:
                if self.experimental and self.rules_version >= 5:
                    trial.before_survival(self, src, dst, kind, loss, cast, lethal=lethal)
                passives.survive_damage(self, dst)
                if self.experimental and self.rules_version >= 5:
                    trial.after_survival(self, dst, kind, loss)
                    if self.rules_version >= 14:
                        if not dst.hp:
                            shenliu.survive(self, dst)
                        if kind == '攻击':
                            shenliu.polarize(self, src, loss)
            elif not dst.hp:
                dst.temp['不触发遗愿'] = 1
            if kind == '真实' and not silent and self.experimental and self.rules_version >= 10:
                entry_fields.true_loss(self, dst)
            if kind == '真实' and '砥砺' in dst.status and not dst.attempts:
                if self.rules_version < 6:
                    self.heal(dst, loss*8//10, skill=False)
                elif dst.hp and not silent:
                    # 300 specifies an HP increase, not a recovery event.
                    self.set_hp(dst, dst.hp + loss*8//10, '增加体力', reason='砥砺')
            if (self.rules_version >= 11 and self.experimental and kind == '攻击' and cast
                    and dst.memory['虚饰弧光'] and not silent and self._current_attack(cast, src, dst)):
                from .soul_loki import arc
                arc(self, dst)
            passives.after_loss(self, src, dst, loss, kind, silent)
            if self.rules_version >= 5 and dst.trial_only and kind in ('固定', '百分比') and dst.hp and not silent:
                self.trigger('after_extra_damage', dst, kind, loss)
            if (self.rules_version >= 5 and dst.trial_only and dst.hp and not silent
                    and src is self.enemy(dst)):
                registry.equipped_event(self, dst, 'after_damage', kind, loss, cast, reflected)
        return loss
