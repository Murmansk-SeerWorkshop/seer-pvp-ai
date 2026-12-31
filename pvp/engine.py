"""Isolated deterministic turn resolver for the roster-based text simulator."""
import random
from .catalog import _ArchivedId, base_damage, combo_damage, scaled
from .state import Unit, Cast, CONTROL, CURRENT_RULES, follows
from .effects import Effects
from .ledger import Ledger
from .trace import TracedRandom
from .settlement import count_survivors
from . import equipment as gear, shenliu
from . import attack_rules, conditions, ember, entry_fields, field_rules, items, move_rules, passives, poluo, registry, resonator
from . import relics, soul_fracture, soul_loki, soul_prophecy, trial_intervals, trial_reactions, trial_corona, trial_inscriptions, trial_glyphs, soul_moons, soul_covenants
from . import knight, oracle, trial_effects, soul_group_c_late as support, soul_arrivals, star_dial, trial_actions, trial_passives as trial, soul_group_b_special as team_rules
from .registry import KITS, SOUL_HANDLERS  # Re-export for existing callers.


def trial_notice(size):
    return f'{size} 精灵试验对战 · 未实现的词条跳过，不计入正式评测。'


# The retired 242-entry roster included 波克尔. Its banner enables archive-only IDs.
TRIAL_NOTICE = trial_notice(242) + '（含神流）'


class Battle(Effects):
    # Optional observer for an isolated, audited replay. Never serialized or
    # called on the unaudited forks used to rank candidate moves.
    phase_observer = None

    def __init__(self, left, right, seed=1, *, host=0, limit=50,
                 tie_break='random', turn_end_order='host', audit=False, legacy_replay=False,
                 experimental=False, rules_version=CURRENT_RULES, inventory=None, standby=None,
                 review_terms=None, equipment=None, blind_replacement=None):
        if type(experimental) is not bool or (experimental and legacy_replay):
            raise ValueError('试验模式开关须为布尔值且不可用于旧版回放。')
        if type(rules_version) is not int or not 1 <= rules_version <= CURRENT_RULES:
            raise ValueError('不支持的结算规则版本 rules_version。')
        self.rules_version = 1 if legacy_replay else rules_version
        # Independent from the effect resolver so old saves keep their original
        # number and order of inputs even within a single rules version.
        if blind_replacement is not None and type(blind_replacement) is not bool:
            raise ValueError('补位模式须为布尔值。')
        self.blind_replacement = self.rules_version >= 13 and blind_replacement is not False
        self._commitment = None
        self.experimental = experimental
        if type(host) is not int or host not in (0, 1) or type(limit) is not int or limit < 1:
            raise ValueError('房主方应为 0 或 1，回合上限必须为正整数。')
        if tie_break not in ('host', 'random') or turn_end_order not in ('initiative', 'host'):
            raise ValueError('同速判定只支持 host、random，回合结束顺序只支持 initiative、host。')
        self.tie_break, self.turn_end_order = tie_break, turn_end_order
        self.seed, self.rng = seed, TracedRandom(seed) if audit else random.Random(seed)
        self.turn, self.limit = 1, limit
        self.order = self.initiative = host, 1-host
        self.index = [0, 0]
        self.previous = [None, None]
        self.done, self.winner = False, None
        self.finish_reason = None
        self.settlement_alive = None
        self.legacy_replay = legacy_replay
        self.pending = ()
        self._at_start = False
        self._acting = None
        self._action_side = None  # Includes extra actions, unlike the unit-specific healing window.
        self._started_turn = self._prepared_turn = 0
        self.log = []
        self.teams = []
        if equipment is not None and self.rules_version < 13:
            raise ValueError('整队装备需要规则 13 或更新版本。')
        self.equipment = gear.normalize(equipment)
        self.party = [{}, {}]
        items.initialize(self, inventory)
        self.previous_fixed = self.this_fixed = 0
        for side, rows in enumerate((left, right)):
            if not 1 <= len(rows) <= 6:
                raise ValueError('每方需要 1 至 6 只精灵。')
            team = []
            for i, item in enumerate(rows):
                if isinstance(item, int):
                    item = {'uid': item}
                if not isinstance(item, dict) or 'uid' not in item:
                    raise ValueError('队伍成员需要图鉴编号。')
                if 'resist_slots' in item and self.rules_version < 13:
                    raise ValueError('指定抗性槽需要规则 13 或更新版本。')
                if 'equipment' in item:
                    raise ValueError('请统一在队伍上设置装备。')
                if 'experimental' in item:
                    raise ValueError('请在对战设置中启用试验模式。')
                if (experimental and self.rules_version < 11 and item['uid'] == 3488
                        and item.get('moves') is None and item.get('advanced') is not False):
                    # The old preset was implicit in replays saved before rule 11.
                    item = dict(item, moves=(31388, 29402, 25804, 31390, 38463))
                unit = Unit(side=side, slot=i, experimental=experimental, equipment=self.equipment[side], **item)
                unit.rules_version = self.rules_version
                if any(v.uid == unit.uid for v in team):
                    raise ValueError('同队精灵不能重复。')
                team.append(unit)
            self.teams.append(team)
        from .trial_kings import validate
        self.standby = validate(self,standby)
        self.replay_only = False
        self.archived = experimental and (
            any(u.uid is _ArchivedId.BIRD for team in self.teams for u in team)
            or any(uid is _ArchivedId.BIRD for team in self.standby for uid in team)
        )
        if self.archived:
            # The lookup marker is for constructing old units only. No frame,
            # event or exported ID can grant admission to a new game.
            self.standby = tuple(tuple(map(int, ids)) for ids in self.standby)
            for team in self.teams:
                for unit in team:
                    unit.uid = int(unit.uid)
        from . import trial_review
        self.review_terms = trial_review.validate(self,review_terms)
        self.ledger = Ledger(self) if audit else None
        self.timeline = []
        self._phase('开局')
        if experimental:
            self.log.append(trial_notice(242) if self.archived else TRIAL_NOTICE)
            if self.review_terms:
                self.log.append('已启用待核假设，仅作对照 · 技能 '+'、'.join(map(str,self.review_terms)))
        for side in self.order:
            for u in self.teams[side]:
                oracle.initialize(self, u)
                relics.initialize(self, u)
                if self.experimental and self.rules_version >= 11 and u.trial_only:
                    trial_corona.side_start(self,u)
                    trial_glyphs.initialize(self, u)
                self.trigger('initialize', u)
            field_rules.initialize_team(self, side)
        if self.rules_version >= 6:
            self._reset_turn()
            self._deploy(self.order)
        else:
            arrivals = self._entry_batch(self.order)
            for side in self.order:
                self.enter(self.front(side))
            registry.trial_entries(self, arrivals)
        self._next_operation()
        self.opening = self.log[:]

    def front(self, side):
        return self.teams[side][self.index[side]]

    def present(self, u):
        """Glossary 239. Ordinary defeat does not remove a member from the party."""
        return self.rules_version < 5 or not u.memory['消逝']

    def members(self, side):
        """Current roster for passives. Preserve physical slots for history and replay."""
        return (u for u in self.teams[side] if self.present(u))

    def fallen(self, side):
        """Defeated ordinary and summoned members. Do not use for switch or revival."""
        if self.rules_version < 11:
            # Rules 1–4 keep vanished members on the party, but the original
            # fallen counters excluded them even before the rule 5 roster filter.
            return sum(p.out and not p.memory['消逝'] for p in self.members(side))
        return sum(int(p.out) + p.memory['咽咎尸骸'] for p in self.members(side))

    def previous_member(self, side):
        slot = self.previous[side]
        if slot is not None:
            old = self.teams[side][slot]
            if self.present(old):
                return old

    def enemy(self, u):
        return self.front(1-u.side)

    def note(self, u, message):
        who = '我方' if u.side == 0 else '对方'
        self.log.append(f'{who} {u.name} {message}')

    def _phase(self, name):
        if self.ledger is not None and self.phase_observer is not None:
            self.phase_observer(self, name)
        self.phase = name
        if self.ledger is not None:
            self.timeline.append(dict(turn=self.turn, phase=name))

    def trigger(self, phase, u, *args):
        func = (registry.trial_soul_handler(self, u, phase) if u.trial_only
                else registry.soul_handler(u, phase))
        if func:
            if self.ledger is not None:
                # Dispatch is observable even if a conditional handler does nothing.
                self.timeline.append(dict(turn=self.turn, phase=self.phase, hook=phase,
                                          side=u.side, slot=u.slot, uid=u.uid, soul=u.soul))
            if u.trial_only and phase != 'opponent_used':
                payload = args if phase in registry.GROUP_SOUL_PHASES else ()
                return func(self, u, self.enemy(u), *payload)
            return func(self, u, *args)

    def snapshot(self):
        state = dict(turn=self.turn, active=list(self.index), previous=self.previous.copy(),
                    teams=[[u.info() for u in team] for team in self.teams],
                    party=[dict(x) for x in self.party], previous_fixed=self.previous_fixed,
                    this_fixed=self.this_fixed, done=self.done, winner=self.winner)
        if self.review_terms:
            state['review_terms'] = list(self.review_terms)
        if any(self.standby):
            state['standby'] = list(map(list,self.standby))
        if self.settlement_alive is not None:
            state['settlement_alive'] = list(self.settlement_alive)
        return state

    def _entry_batch(self, sides):
        if self.rules_version >= 5 and self.experimental:
            return tuple((u, u.entries+1) for u in map(self.front, sides))
        return ()

    def _bind_entry(self, u):
        u.rival = self.enemy(u)
        u.rival.rival = u
        u.entries += 1
        u.entered_turn = u.turn
        if self.experimental and self.rules_version >= 5:
            trial.enter(self, u)
            if self.rules_version >= 14 and (n := self.party[u.side].pop('祈祷免异常', 0)):
                u.give('免异常', n)
            if self.rules_version >= 11:
                soul_arrivals.successor(self, u)
                soul_covenants.arrival(self, u)
        if self.party[u.side].pop('后继失先', False):
            u.give('失先', 1, removable=False)
        self.note(u, '登场' + (f'，{u.lead}主位' if u.lead else ''))
        if u.trial_only:
            if u.soul is None:
                self.note(u, '无魂印')
            elif self.rules_version == 1:
                # Opening and switch text is part of strict replay verification.
                self.note(u, f'试验 · 魂印 {u.soul}（EID {u.soul_eid}）未实现')
            else:
                from .trial import soul_note
                note = soul_note(u.uid, u.soul, rules_version=self.rules_version)
                self.note(u, f'试验 · {note}（EID {u.soul_eid}）')

    def enter(self, u):
        self._bind_entry(u)
        self.trigger('enter', u)
        field_rules.entered(self, u)
        if self.experimental and self.rules_version >= 5:
            trial.team_entry(self, u)

    def _deploy(self, sides, transfers=None, *, entering=False, replacement=False, during_start=False):
        """Keep both target identities stable across 386, 385 and 355."""
        units = tuple(map(self.front, sides))
        arrivals = self._entry_batch(sides)
        self._phase('出战时')
        for u in units:
            self._bind_entry(u)
        for u in units:
            field_rules.successor_defenses(self, u)
            if transfers:
                field_rules.deployment_grants(self, u, transfers[u.side][0])
            if self.party[u.side].get('首发禁换') == self.turn:
                u.give('禁换', 1, removable=False)
        for u in units:
            if u.hp:
                self.trigger('deploy', u)
                if registry.entry_point(u) == '出战时':
                    self.trigger('enter', u)
            if transfers:
                _, stacks, penalties = transfers[u.side]
                field_rules.deployment_costs(self, u, penalties, stacks)
                if self.rules_version >= 11 and self.experimental:
                    trial_intervals.switch_effect(self, u, entering and not replacement)
        self._phase('出战后')
        for u in units:
            if u.hp and registry.entry_point(u) == '出战后':
                self.trigger('enter', u)
        self._phase('登场时')
        # A curtain created by an entrant does not apply retroactively to
        # the other member of the same arrival group.
        fields = self.rules_version >= 10 and self.experimental
        if fields:
            curtains = [party.get('幕') for party in self.party]
        for u in units:
            if not u.hp or self.front(u.side) is not u:
                continue
            if registry.entry_point(u) == '登场时':
                self.trigger('enter', u)
            if fields:
                if self.rules_version >= 11:
                    knight.enter(self, u)
                    soul_arrivals.ghost_enter(self, u)
                entry_fields.enter_trees(self, u)
                entry_fields.curtain(self, u, curtains[u.side])
            field_rules.entered(self, u)
            if self.experimental:
                trial.team_entry(self, u)
            if transfers:
                self._finish_arrival(u, transfers[u.side], entering, replacement, during_start)
        registry.trial_entries(self, arrivals)

    def _next_operation(self):
        if self.rules_version < 6:
            self.start()
            return
        if self._prepared_turn != self.turn:
            self._reset_turn()
        self._displacements()
        self.resolve_ko(during_start=True)
        if not self.done and not self.pending:
            self._phase('选招')

    def _reset_turn(self):
        self._prepared_turn = self.turn
        self.previous_fixed, self.this_fixed = self.this_fixed, 0
        for team in self.teams:
            for u in team:
                if self.rules_version >= 6 and self.turn > 1 and u.turn == self.turn:
                    # A between-turn replacement already prepared both fronts.
                    if not u.memory['消逝']:
                        field_rules.expire_blessing(self, u)
                    continue
                u.turn = self.turn
                if u.memory['消逝']:
                    # A skill used before vanishing still counts in its own turn.
                    # Do not carry it (or its status attempts) into later turns.
                    if self.rules_version >= 5:
                        u.reset_turn()
                    continue
                field_rules.expire_blessing(self, u)
                u.reset_turn()

    def start(self):
        """Advance directly to the start window for low-level simulations."""
        if self.rules_version >= 6:
            if self._started_turn == self.turn:
                return
            self._next_operation()
            if self.done or self.pending:
                return
        self._start_turn()
        if not self.done and not self.pending:
            self._phase('选招')

    def _start_turn(self):
        self._phase('回合开始')
        self._started_turn = self.turn
        if self.rules_version < 6:
            self._reset_turn()
        if self.rules_version >= 11 and self.experimental:
            soul_moons.move_moon(self, '寒月')
            soul_covenants.team_start(self)
        order = self.point_order(at_start=True)
        for side in order:
            if self.rules_version >= 11 and self.front(side).memory['骑士落败'] > 0:
                self.front(side).temp['骑士落败计时'] = self.turn
            self.trigger('pre_start', self.front(side))
        for side in order:
            u = self.front(side)
            if not u.hp:
                continue
            if self.rules_version < 6 or not u.temp['已切换']:
                u.stay += 1
                u.field_turns += 1
            if u.suit:
                gear.start(self, u)
                if not u.hp or u is not self.front(side):
                    continue
            field_rules.before_start(self, u)
            if self.experimental and self.rules_version >= 5:
                team_rules.team_start(self, u)
                if not u.hp or u is not self.front(side):
                    continue
            self.trigger('start', u)
            registry.trial_event(self, u, 'start')
        # Start-of-turn clearing, drains and forced switches can already be lethal.
        self.resolve_ko(during_start=True)

    def choices(self, side):
        return [i for i, x in enumerate(self.teams[side]) if x.hp > 0 and i != self.index[side]]

    def committed(self, side):
        lock = self._commitment
        return bool(lock and not self.done and lock[0] == side and
                    lock[1] is self.front(side) and self.front(side).hp > 0)

    def actions(self, side):
        if self.done:
            return []
        if side in self.pending:
            return ['switch:'+str(i) for i in self.choices(side)]
        if self.committed(side) or (self.pending and not self.blind_replacement):
            return ['wait']
        return self._regular_actions(side)

    def _regular_actions(self, side):
        u = self.front(side)
        options = [mid for mid, n in u.pp.items() if field_rules.unlocked(u, mid)
                   and not trial_actions.locked(self, u, mid)
                   and (n or self.free_pp(u, mid) or '超频' in u.status)]
        if (not u.value('禁换') and not self.ghost_prison(u) and not {'瘫痪', '凝滞'}.intersection(u.status)
                and field_rules.can_switch(u, self.enemy(u))):
            options.extend('switch:'+str(i) for i in self.choices(side)
                           if team_rules.can_switch_in(self, self.teams[side][i]))
        options.extend(items.available(self, side))
        return options or ['wait']

    def free_pp(self, u, mid):
        if self.rules_version>=11 and mid==u.memory.get('解析技能'):
            self.note(u, '被解析的技能无法使用')
            return
        if trial_actions.locked(self, u, mid):
            return False
        return (field_rules.free_pp(u, mid) or bool(trial.invoke(self, u, 'allow_zero_pp', mid))
                or bool(trial.invoke(self, u, 'free_pp', mid))
                or bool(registry.equipped_event(self, u, 'allow_zero_pp', mid)))

    def switch(self, side, slot, *, entering=False, replacement=False, during_start=False):
        self._switch_group([(side, slot)], entering=entering, replacement=replacement,
                           during_start=during_start)

    def _switch_group(self, swaps, *, entering=False, replacement=False, during_start=False,
                      automatic=False):
        """Finish both departures and set both targets before either entry hook."""
        if not swaps:
            return
        if self.legacy_replay and len(swaps) > 1:
            for side, slot in swaps:
                self.switch(side, slot, entering=entering, replacement=replacement, during_start=during_start)
            return
        transfer_link = self.experimental and self.rules_version >= 5 and not (entering or replacement)
        if transfer_link and self.rules_version == 5:
            self._transfer_links(swaps)
        if self.rules_version >= 6:
            self._phase('下场时')
        if not replacement:
            knight.leave(self, [side for side, _ in swaps], expelled=entering)
        transfers = [self._leave(side, entering, replacement) for side, _ in swaps]
        if self.rules_version >= 6:
            self._phase('下场后')
            if transfer_link:
                self._transfer_links(swaps)
            # This boundary owns the index change. A viewer must never show
            # the new pair during the outgoing pair's departure callbacks.
            if replacement:
                self._phase('自动补位' if automatic else '阵亡补位')
            else:
                self._phase('驱逐' if entering else '切换')
        for side, slot in swaps:
            self.index[side] = slot
            if replacement and not during_start and self.rules_version == 1:
                self.front(side).turn = self.turn+1
        if replacement and not during_start and self.rules_version >= 2:
            # Both fronts are between turns, even if the previous turn was
            # interrupted before one could act. Start entry timers together.
            for side in self.order:
                u = self.front(side)
                if u.turn != self.turn+1:
                    u.turn = self.turn+1
                    u.reset_turn()
        if self.rules_version >= 6:
            sides = tuple(s for s, _ in swaps)
            self._deploy(sides, dict(zip(sides, transfers)), entering=entering,
                         replacement=replacement, during_start=during_start)
            return
        arrivals = self._entry_batch(side for side, _ in swaps)
        for u, _ in arrivals:
            field_rules.successor_defenses(self, u)
        for (side, _), transfer in zip(swaps, transfers):
            self._arrive(side, transfer, entering, replacement, during_start)
        registry.trial_entries(self, arrivals)

    def _transfer_links(self, swaps):
        # 1806 reads the departing unit before the front indices are rebound.
        for side, slot in swaps:
            trial.invoke(self, self.front(side), 'switch_transfer', '主动', self.teams[side][slot])

    def _leave(self, side, entering, replacement):
        old = self.front(side)
        if not entering and not replacement and self.rules_version >= 11 and old.hp and old.memory['诡符']:
            loss = min(old.hp - 1, 50 * old.memory['诡符'])
            if self.rules_version >= 15:
                # 229. This mark persists when its owner leaves the field.
                owner = next((p for p in self.teams[1-side] if p.soul == 1747), self.enemy(old))
                self.damage(owner, old, loss, '真实', reason='诡符')
            else:
                self.set_hp(old, old.hp - loss, '直接扣除', reason='诡符')
        if self.rules_version >= 13 and old.slot == 0:
            self.party[side].pop('星皇之佑', None)
        transfer = field_rules.transfer(self, old, entering, replacement)
        self.trigger('leave', old)
        if not replacement and old.hp:
            registry.leave(self, old, reason='驱逐' if entering else '主动')
        if self.rules_version >= 6:
            old.memory.pop('待驱逐场次', None)
        if self.rules_version >= 15:
            # A rescued ally may fall again before the next operation. Its
            # replacement remains free to act, Shenliu retains the entry effect.
            self.party[side].pop('神流驱逐', None)
        if self.rules_version >= 11 and self.experimental and old.value('多维一心'):
            self.party[side]['多维一心'] = (old.slot, old.value('多维一心'))
        old.reset_field()
        if self.experimental and self.rules_version >= 5:
            # Only the current entry can count as a voluntary switch. A forced
            # return in this same turn must not inherit the old entry's marker.
            old.temp.pop('已切换', None)
        if self.rules_version >= 3:
            # A forced return in the same turn is a new entry, with no command.
            for key in ('选择技能', '选择编号', '精灵先制'):
                old.temp.pop(key, None)
        old.rival = None
        self.previous[side] = old.slot
        return transfer

    def _arrive(self, side, transfer, entering, replacement, during_start):
        u = self.front(side)
        self.enter(u)
        self._finish_arrival(u, transfer, entering, replacement, during_start)

    def _finish_arrival(self, u, transfer, entering, replacement, during_start):
        if during_start and (self.rules_version < 6 or self._started_turn == self.turn):
            u.stay = 1
            u.field_turns += 1
        field_rules.switched(self, u, transfer, entering, replacement)
        if not (entering or replacement):
            u.temp['已切换'] = 1
            if self.experimental and self.rules_version >= 11 and u.soul in (1408,1580):
                self.enemy(u).temp['领域耗气'] = 5 if u.soul == 1408 else 20
            u.stay = 1
            u.field_turns += 1

    def request_expulsion(self, u):
        """402. Store the target of the next operation, never the caster."""
        if self.rules_version < 6:
            return self.expel(u)
        if self.done or not u.hp or u is not self.front(u.side) or not self.choices(u.side):
            return False
        u.memory['待驱逐场次'] = u.entries
        return True

    def _displacements(self):
        swaps = []
        for side in self.point_order():
            u = self.front(side)
            if self.rules_version >= 14 and (slot := self.party[side].pop('神流驱逐', 0)):
                if u.hp and slot - 1 in self.choices(side):
                    u.memory.pop('待驱逐场次', None)
                    swaps.append((side, slot - 1))
                    continue
            if u.memory.pop('待驱逐场次', None) != u.entries or not u.hp:
                continue
            if valid := self.choices(side):
                self.note(u, '被驱逐')
                swaps.append((side, self.rng.choice(valid)))
        if swaps:
            self._switch_group(swaps, entering=True)

    def expel(self, u):
        # Glossaries 189, 402. Displacement cannot replace KO resolution
        # or spend a random draw on a target that has already left.
        if self.rules_version >= 3 and (self.done or self.pending or not u.hp or u is not self.front(u.side)):
            return False
        valid = self.choices(u.side)
        if valid:
            self.note(u, '被驱逐')
            self.switch(u.side, self.rng.choice(valid), entering=True)
            return True
        return False

    def effective_move(self, u, mid):
        """Preview a legal slot's current move without spending PP or marks."""
        original = u.skills[mid]
        return registry.transformed_move(self, u) or soul_arrivals.fifth(self, u, mid) or star_dial.form(self, u, original)

    def priority(self, side, mid, *, against=None):
        u = self.front(side)
        m = self.effective_move(u, mid)
        if self.rules_version >= 11 and self.experimental and self.enemy(u).charges['烛']:
            from .soul_lanterns import first_pp
            if first_pp(u,mid):
                return 0
        if ('束缚' in u.status or u.value('失先')
                or (self.experimental and self.rules_version >= 5
                    and u.hp*100 < u.maxhp*u.value('低体失先阈值'))):
            # Glossary 14 also suppresses priority contingent on the opposing move.
            if self.rules_version == 1 and against is not None:
                return move_rules.opposed_priority(0, mid, self.enemy(u), against)
            return 0
        if (self.rules_version >= 11 and self.experimental and
                u.hp*100 < u.maxhp*u.value('低血先制失效')):
            return 0
        value = m.priority + u.value('先制') - u.value('降先制') + u.value('登场先制')
        if self.rules_version >= 5 and u.charges['后继技能强化']:
            value += u.marks['后继技能先制']
        if self.rules_version >= 11 and self.experimental:
            value += u.value('加护先制') + int(bool(self.party[u.side].get('圣剑重铸')))
            if m.attack and (u.charges['无尽八荒'] or u.value('八荒之力')):
                value += 1
            if u.charges['后续先制次数']:
                value += u.charges['后续先制值']
            if m.attack and trial_reactions.miracle(u):
                value += 1
        value += u.temp['先制'] + ('超频' in u.status) + bool(u.value('觉醒'))
        if m.attack:
            if self.rules_version >= 11:
                value += u.charges['魂落先制']
                value += int(bool(u.charges['邪龙之噬']))
            value += u.value('攻击先制') + u.temp['攻击先制']
            if u.charges['攻击先制']:
                value += 2
        if self.rules_version>=11 and not m.attack:
            value += u.value('缔姻属性先制') - u.value('弘善降先')
        value += move_rules.priority_bonus(self, u, mid, move=m)
        value += registry.priority_bonus(self, u, mid, move=m)
        if self.experimental and self.rules_version >= 5:
            if self.rules_version >= 11 and u.memory['致命裂痕'] >= 3:
                value -= 1
            value += u.value('帝君队友先制')
            value -= u.value('唱词降先制') + u.value('装备降先制') + u.value('归零屏障降先制')
            if not m.attack and u.charges['格劳恩斯·属性限制']:
                value -= 2
        if against is not None:
            if self.rules_version >= 11 and self.experimental and mid in (37398,28957,38085):
                from .trial_hunts import opposed
                value+=opposed(self,u,mid,against)
            if (self.rules_version >= 11 and self.experimental and u.trial_only
                    and m.id in (38273,37860) and against in self.enemy(u).skills
                    and self.enemy(u).skills[against].attack and trial_effects.has(m.id,2273,rules_version=self.rules_version)):
                value += 3
            opposing = registry.transformed_move(self, self.enemy(u)) if isinstance(against, int) else None
            value = move_rules.opposed_priority(value, m.id, self.enemy(u), against, replacement=opposing)
        if (self.rules_version >= 11 and self.experimental and against == 38426 and value > 0
                and not self.enemy(u).charges['告天已中'] and soul_arrivals.carries(self.enemy(u), against, 2504, ())):
            return 0
        if (self.rules_version >= 11 and self.experimental and against == 38624
                and self.enemy(u).element == '神灵' and against in self.enemy(u).skills
                and trial_effects.has(against, 2603, rules_version=self.rules_version)):
            return 0
        if (self.rules_version >= 11 and value > 0 and isinstance(against, int)
                and against in (38325, 38418) and against in self.enemy(u).skills
                and trial_effects.has(against, 2142, rules_version=self.rules_version)):
            return 0
        if self.rules_version >= 11 and self.experimental:
            if u.soul in (2074,2103) and value>0:
                return 0
            if m.attack and u.value('花寅失先'):
                return 0
            if (not m.attack and m.priority > 0 and self.enemy(u).soul == 2110
                    and not soul_moons.owns(self, 1-side, '寒月')):
                value = int(value / 2)
        if self.experimental and team_rules.no_priority(self, u, m, value):
            return 0
        return value

    def _priorities(self, commands):
        # Skill priority converts to unit priority only in a skill vs skill turn.
        if not all(isinstance(cmd, int) for cmd in commands):
            return (0, 0)
        values = (self.priority(0, commands[0], against=commands[1]),
                  self.priority(1, commands[1], against=commands[0]))
        if self.experimental and self.rules_version >= 5:
            return trial.capped_priorities(self, values)
        return values

    def _order_actions(self, commands, priorities=None):
        # Replacing a unit happens before attacks, but never grants first-strike bonuses.
        skills = [s for s, cmd in enumerate(commands) if isinstance(cmd, int)]
        if not skills:
            return self.order[::-1]
        if len(skills) == 1:
            return skills[0], 1-skills[0]
        if self.rules_version >= 5:
            # 574/754 change the order only. Preserve actual numerical
            # priority for moves whose power or hit count depends on it.
            forced = [s for s in skills if self.front(s).value('必先') or self.party[s].get('下招必先必中')
                      or self.front(s).charges['首招必先必中']
                      or (self.rules_version >= 11 and self.experimental
                          and trial_reactions.first_move(self,self.front(s),commands[s]))
                      or (self.front(s).charges['后继首攻'] and self.effective_move(self.front(s), commands[s]).attack)
                      or (self.front(s).trial_only and self.front(s).value('攻击必先')
                          and self.effective_move(self.front(s), commands[s]).attack)]
            if len(forced) == 1:
                return forced[0], 1-forced[0]
            if self.rules_version >= 13 and len(forced) == 2:
                # 1812 uses the distinct successor tier in the native resolver.
                # Equal guaranteed-first effects stop here, before priority and speed.
                tiers = [6 if self.front(s).charges['首招必先必中'] else 1 for s in skills]
                if tiers[0] == tiers[1]:
                    return self.order
                first = int(tiers[1] > tiers[0])
                return first, 1-first
        if priorities is None:
            priorities = self._priorities(commands)
        a, b = ((priorities[s], self.front(s).stat('spe') - self.front(1-s).temp['晨曦忽速'])
                for s in (0, 1))
        if a == b:
            first = self.order[0] if self.tie_break == 'host' else self.rng.randrange(2)
        else:
            first = int(b > a)
        return first, 1-first

    def _lock_initiative(self, commands):
        if self.experimental and self.rules_version >= 11:
            from .trial_rituals import draw_priority
            for side, mid in enumerate(commands):
                if type(mid) is int:
                    draw_priority(self,self.front(side),mid)
        priorities = self._priorities(commands)
        self.initiative = self._order_actions(commands, priorities)
        for side in self.initiative:
            if isinstance(commands[side], int):
                self.front(side).temp['精灵先制'] = priorities[side]

    def _before_impact(self, c):
        """One window after vetoes and before the move's direct damage."""
        if c.bonus or c.segment or self.rules_version < 5 or not self.experimental:
            return True
        if c.move.attack and c.target.trial_only and registry._active_pair(self, c):
            registry.equipped_event(self, c.target, 'before_opponent_damage', c)
            if not registry._active_pair(self, c):
                c.interrupted, c.raw = True, 0
                return False
        if self.rules_version >= 11 and (c.target.soul == 921 or (c.move.attack and c.target.soul == 1733)):
            self.trigger('before_impact', c.target, c)
            if not registry._active_pair(self, c):
                c.interrupted, c.raw = True, 0
                return False
        if c.user.soul == 1718 or (self.rules_version >= 11 and c.user.soul in (796, 921, 1081, 1577, 1597, 1725, 1733)):
            self.trigger('before_impact', c.user, c)
            if not registry._active_pair(self, c):
                c.interrupted = True
                c.raw = 0
                return False
        return True

    def strike(self, c):
        u, v, m = c.user, c.target, c.move
        if not m.attack:
            return
        if self.rules_version >= 13 and u.memory['冥龙之契'] and not c.bonus:
            c.ignore_shield = True
        if self.rules_version >= 5 and c.ignore_defense is None and self._current_attack(c, u, v):
            c.ignore_defense = u.charges.pop('下次忽略双防', 0)
        if self.experimental and self.rules_version >= 5 and not c.bonus and u.value('冰呪'):
            c.crit = True
            c.ignore_reduction = max(c.ignore_reduction, .2)
        if u.spend('破晓'):
            self.purge(v)
            c.crit = True
        offense, defense = ('spa', 'spd') if m.special else ('atk', 'def')
        if not c.bonus and gear.entry_crit(self, u):
            c.crit = True
        rate = attack_rules.crit_rate(c)
        if not c.checked_crit:
            c.crit = (c.crit or bool(u.value('必暴') or u.value('觉醒'))
                      or self.party[u.side].get('辛之印记', 0) >= self.turn
                      or self.chance(rate, cast=c, check='crit'))
        if self.rules_version>=11 and getattr(c,'cancel_crit',False):
            from .trial_history import cancel_crit
            cancel_crit(self,c)
        if c.crit and self.legacy_replay:
            c.multiplier *= 1+u.value('暴击增伤')
        stab = attack_rules.power_and_type(self, c)
        mul = c.factor * (1.5 if stab else 1)
        combined = self.rules_version >= 15 and c.hits > 1
        resistance = None
        if c.crit:
            resistance = passives.damage_resistance(self, v, '暴击')
            if not combined:
                mul *= 2 * max(0, 100-resistance)/100
            if self.rules_version >= 11 and v.memory['诡符']:
                if combined:
                    c.multiplier *= 1 + .15*v.memory['诡符']
                else:
                    mul *= 1 + .15*v.memory['诡符']
        power = c.power // 2 if '烧伤' in u.status else c.power
        attack, defense_stat = attack_rules.stats(c, offense, defense, rules_version=self.rules_version)
        # A legal custom panel of 1 can round down to 0 after a stage drop.
        c.applied_attack = attack
        defense_stat = max(1, defense_stat)
        roll = self.rng.randint(217, 255)
        raw = (combo_damage(power, attack, defense_stat, mul, roll, c.hits, resistance)
               if combined else base_damage(power, attack, defense_stat, mul, roll))
        if self.ledger is not None:
            c.__dict__.setdefault('_formula', {}).update(
                power=power, attack=attack, defense=defense_stat, factor=c.factor, stab=stab,
                coefficient=mul, roll=roll, base=raw)
            if combined:
                c._formula.update(hits=c.hits, crit_resist=resistance, per_hit=raw // c.hits)
        increase = attack_rules.damage_bonus(self, c, u.value('增伤') + u.temp['增伤'])
        if self.rules_version >= 14 and c.id == 38696 and not c.bonus:
            increase += shenliu.elements(u).count(2) * shenliu.ROWS[38696, 2648][0] / 100
        if u.suit:
            increase += gear.damage_bonus(self, c) / 100
        # Preview the 2383 percentage for this roll. Guard or critical vetoes
        # still leave it available for a later attack.
        next_bonus = c.next_attack_bonus
        if next_bonus is None and self.rules_version >= 5 and u.trial_only and self._current_attack(c, u, v):
            next_bonus = u.charges['下次攻击增伤']
        if next_bonus:
            increase += next_bonus/100
        if self.rules_version >= 2 and '星赐' in u.status:
            increase += .3  # Glossary 265 and helper 174: ordinary, additive.
        c.multiplier *= (1 + increase) * (1 + u.value('额外增伤'))
        c.multiplier *= conditions.damage_factor(u, v, legacy=self.rules_version == 1)
        c.multiplier *= 1-u.value('输出降低')
        if self.ledger is not None:
            c._formula['multiplier'] = c.multiplier
        c.raw = max(c.floor, u.value('最低伤害'), int(raw * c.multiplier))
        if '沸涌' in v.status:
            c.raw = max(c.raw, v.maxhp*(5 if c.crit else 3)//10)
        if not attack_rules.before_damage(self, c):
            return
        if c.crit and v.stages[defense] > 0:
            v.stages[defense] = 0
        if c.cost:
            self.set_hp(u, u.hp-c.cost, '消耗')
            self.note(u, f'消耗 {c.cost} 体力')
        attack_rules.pierce_reduction(self, c)
        exposed = c.crit and self.attack_immunity_disabled(v)
        if (c.crit and not exposed and not c.bonus
                and (v.value('免暴') or v.value('黄幕抵暴') or v.spend('抵暴'))):
            attack_rules.crit_blocked(self, v)
            c.invalid = c.blocked = True
            trial.invoke(self, v, 'crit_blocked', c)
            if self.ledger is not None:
                self.ledger.blocked(self, c, '免暴或抵暴')
            return
        if not self._before_impact(c):
            return
        if self.rules_version>=11 and hasattr(c,'link_slot'):
            from .trial_hunts import debit_link
            debit_link(self,c)
        if c.crit and self.experimental and self.rules_version >= 11:
            extra = support.ally_critical(self, c)
            if extra and 1+increase > 0:
                # 350 belongs to the ordinary bonus group. No second stat query or roll.
                c.multiplier *= (1+increase+extra)/(1+increase)
                c.raw = max(c.raw, int(raw*c.multiplier))
                if self.ledger is not None:
                    c._formula['multiplier'] = c.multiplier
        # 2240/2336 may change power or an independent factor after the
        # last veto. Reuse the roll and projected stats. Re-entering stats()
        # would spend one-use penetration twice.
        if (u.trial_only and self.rules_version >= 5 and not c.segment
                and self._current_attack(c, u, v) and registry._active_pair(self, c)):
            previous = c.power, c.multiplier
            registry.trial_event(self, u, 'before_damage', c)
            if not registry._active_pair(self, c):
                c.interrupted, c.raw = True, 0
                return
            if previous != (c.power, c.multiplier):
                if previous[1]:
                    c.before_multiplier = c.multiplier / previous[1]
                power = c.power // 2 if '烧伤' in u.status else c.power
                raw = (combo_damage(power, attack, defense_stat, mul, roll, c.hits, resistance)
                       if combined else base_damage(power, attack, defense_stat, mul, roll))
                c.raw = max(c.floor, u.value('最低伤害'), int(raw * c.multiplier))
                if '沸涌' in v.status:
                    c.raw = max(c.raw, v.maxhp*(5 if c.crit else 3)//10)
                if self.ledger is not None:
                    c._formula.update(power=power, base=raw, multiplier=c.multiplier)
                    if combined:
                        c._formula['per_hit'] = raw // c.hits
        if c.next_attack_bonus is None and next_bonus is not None:
            c.next_attack_bonus = next_bonus
            if next_bonus:
                u.charges.pop('下次攻击增伤', None)
        # Soul 2005 needs the attack to land. Damage immunity may still
        # reduce this attack to zero after the once-per-skill trigger.
        if (self.rules_version >= 5 and v.soul == 2005 and not c.segment
                and self._current_attack(c, u, v) and v.spend('古龙减伤')):
            v.give('古龙非真减半', 1, removable=False)
        if c.hit_multiplier is None:
            c.hit_multiplier = registry.before_damage(self, c)
        if c.hit_multiplier and c.hit_multiplier > 1:
            # Reuse the original roll. Scale the formula, never a damage floor.
            c.multiplier *= c.hit_multiplier
            c.raw = max(c.raw, int(raw * c.multiplier))
            if self.ledger is not None:
                c._formula['multiplier'] = c.multiplier
        # Effect 692 deducts HP as a consequence of critical damage immunity.
        if c.crit and not exposed and v.value('反暴'):
            if self.ledger is not None:
                self.ledger.blocked(self, c, '反暴')
            self.set_hp(u, u.hp-c.raw, '反暴', src=v)
            self.blessing(u)
        elif c.crit and not exposed and v.value('免暴伤'):
            if self.ledger is not None:
                self.ledger.blocked(self, c, '免疫暴击伤害')
            self.note(v, '免疫暴击伤害')
        elif c.crit and not exposed and v.reserve:
            if self.ledger is not None:
                self.ledger.blocked(self, c, '双人魂印免疫暴击伤害')
            self.note(v, '双人魂印免疫暴击伤害')
        else:
            c.damage = self.damage(u, v, c.raw, '攻击', cast=c)
        c.limited = c.damage < c.raw
        if c.reflect:
            self.damage(v, u, c.damage, '百分比', reflected=not self.legacy_replay, reason='武道反伤')

    def resolve_hit(self, c):
        return registry.hit(self, c)

    def _legacy_combo_hits(self, c, inherited, next_crit):
        """Preserve separate rolls, damage packets and RNG state for recordings through v14."""
        u, v, m, first = c.user, c.target, c.move, c.first
        for index in range(1, c.hits):
            if c.invalid or c.interrupted or not u.hp or not v.hp:
                break
            segment = Cast(u, v, m, first, power=c.power, segment=index,
                           original_id=c.original_id, prophecy=c.prophecy,
                           crit=next_crit, damage_guard=c.damage_guard,
                           multiplier=inherited*c.before_multiplier, ignore_defense=c.ignore_defense,
                           ignore_positive_defense=c.ignore_positive_defense, reflect_guard=c.reflect_guard,
                           immunity_guard=c.immunity_guard, half_guards=c.half_guards,
                           next_attack_bonus=c.next_attack_bonus, ignored_shield=c.ignored_shield,
                           ignore_shield=self.rules_version >= 5 and u.trial_only and c.ignore_shield,
                           hit_multiplier=c.hit_multiplier,
                           pierce=self.rules_version >= 3 and c.pierce,
                           hit_muted=c.hit_muted, bypass=c.bypass)
            if self.rules_version>=11 and self.experimental:
                from .trial_hunts import continue_segments
                continue_segments(c,segment)
            self.strike(segment)
            if u.trial_only:
                registry.trial_event(self, u, 'segment_hit', segment, index)
            c.damage_guard |= segment.damage_guard
            c.ignored_positive_defense |= segment.ignored_positive_defense
            c.reflect_guard |= segment.reflect_guard
            c.immunity_guard |= segment.immunity_guard
            c.half_guards = segment.half_guards
            c.ignored_shield = segment.ignored_shield
            c.raw += segment.raw
            c.damage += segment.damage
            c.crit |= segment.crit
            if self.rules_version >= 3:
                c.limited = c.damage < c.raw

    def execute(self, u, mid, first):
        if self.ledger is not None:
            prior, self.ledger.skill = self.ledger.skill, mid
        previous = u.temp.pop('属性招禁异常', None)
        try:
            c = self._execute(u, mid, first)
            if c and c.prophecy:
                soul_prophecy.after(self, c)
            if c and c.fatal:
                soul_fracture.after(self, c)
            return c
        finally:
            u.temp.pop('属性招禁异常', None)
            if previous is not None:
                u.temp['属性招禁异常'] = previous
            if self.ledger is not None:
                self.ledger.skill = prior

    def _execute(self, u, mid, first):
        v, m = self.enemy(u), u.skills[mid]
        if (set(CONTROL).intersection(u.status) or u.value('停动')
                or (self.rules_version >= 6 and '狂信' in u.status and follows(u, v))
                or self.annihilated(u) or move_rules.bound(u, v)):
            self.note(u, '无法行动')
            return
        chosen = mid
        mid = knight.convert(self, u, chosen)
        if mid is None:
            return
        if mid != chosen:
            m = u.skills[mid]
            if self.ledger is not None:
                self.ledger.skill = mid
        if self.rules_version>=11 and mid==u.memory.get('解析技能'):
            self.note(u, '被解析的技能无法使用')
            return
        if trial_actions.locked(self, u, mid):
            self.note(u, '技能未解封或已废除')
            return
        if not u.pp[mid] and not self.free_pp(u, mid):
            self.note(u, '技能次数已被清空')
            return
        replacement = registry.transformed_move(self, u) or soul_arrivals.fifth(self, u, mid)
        echo = None
        if not replacement and self.rules_version>=11 and self.experimental and mid in (28767,29484,36303):
            from .trial_echo import choose
            echo = choose(self,u,mid)
            if echo:
                replacement = echo[1]
        if not replacement:
            m = star_dial.form(self, u, m)
        if replacement:
            m = replacement
            if self.ledger is not None:
                self.ledger.skill = m.id
        if self.rules_version >= 6 and self._acting is not None:
            self._phase('使用技能时')
        if echo:
            self.note(u, '使用 '+u.skills[mid].name+'，再现 '+m.name)
        else:
            self.note(u, '使用 ' + m.name)
        if u.trial_only and (not replacement or m.id in (38462, 38463)):
            from .trial import missing
            skipped = missing(u.uid, m.id, rules_version=self.rules_version)
            if self.review_terms:
                from .trial_review import selected
                if (code:=selected(self,u,m.id)) and code in skipped:
                    self.note(u,'试验 · 待核假设 '+code)
                    skipped=tuple(item for item in skipped if item!=code)
            if skipped:
                self.note(u, '试验 · 未实现效果 ' + '、'.join(skipped) + '，已跳过')
                if self.ledger is not None:
                    self.ledger.rule(self, u, '试验 · 跳过未实现效果', False, skipped=list(skipped))
        u.temp['本招先制'] = (u.temp['精灵先制'] if '精灵先制' in u.temp
                          else self.priority(u.side, chosen))
        # 1862 tests the original slot's PP, including legal zero-PP uses.
        force = bool(self.trigger('before_use', u, u.skills[mid] if u.uid == 4661 else m))
        prophecy = soul_prophecy.pay(u, m) if self.experimental and self.rules_version >= 11 else None
        old_pp = u.pp[mid]
        triple = self.rules_version>=11 and u.spend('三倍耗气')
        ice_sources = trial_inscriptions.ice_sources(self, u, mid)
        from .trial_responses import waive
        if not trial.invoke(self, u, 'skip_pp_cost', mid) and not (
                self.rules_version >= 11 and self.experimental and waive(self,u,v,mid)) and not (
                ice_sources and self.chance(min(1, ice_sources/5))):
            cost = (2 if prophecy == '迷失' else 1)*(3 if triple else 1)
            if self.rules_version >= 11 and u.temp['领域耗气']:
                cost *= u.temp['领域耗气']
            u.spend_pp(mid, multiplier=cost)
        if self.ledger is not None:
            self.ledger.pp(self, u, mid, old_pp, u.pp[mid], '出招')
        paid = max(0, old_pp-u.pp[mid])
        if self.rules_version >= 11 and m.attack:
            u.charges.pop('诡魅先制', None)
        if self.experimental and self.rules_version >= 11 and u.spend('使用后清气'):
            self.pp(u, -99, [mid])
        if (self.experimental and self.rules_version >= 5 and not m.attack
                and u.spend('格劳恩斯·属性限制')):
            u.temp['属性招禁异常'] = 1
        if replacement and m.id == 13749:
            u.memory.pop('入魅', None)
        self.trigger('spent',u,m)
        u.uses[mid] += 1
        u.temp['使用技能'] += 1
        u.streak = u.streak + 1 if mid == u.last_move else 1
        u.last_move = mid
        if u.uid == 3524 and self.rules_version >= 5:
            if replacement:
                u.marks['上次入魅'] = True
            else:
                u.marks.pop('上次入魅', None)
        inherited = field_rules.successor_multiplier(self, u, m)
        if self.experimental and self.rules_version >= 11:
            inherited *= trial_reactions.cast_bonus(self,u,m)
            if m.attack and (u.charges['无尽八荒'] or u.value('八荒之力')):
                inherited *= 1.5
            if m.attack and u.charges['清强额外提升']:
                inherited *= 1 + u.charges.pop('清强额外提升')/100
        c = Cast(u, v, m, first, power=m.power, bypass=force, multiplier=inherited)
        if self.rules_version >= 14 and u.uid == 4982:
            shenliu.used(self, c)
        if self.rules_version >= 11 and self.experimental:
            c.fatal = soul_fracture.spend(self, u, mid)
        c.prophecy = prophecy
        c.pp_before_use = old_pp
        if self.rules_version >= 11 and self.experimental:
            c.paid = paid
            if m.attack:
                c.power += u.charges.pop('命起蓄力', 0)
                u.charges.pop('魂落先制', None)
            if m.attack and u.spend('构造降伤'):
                c.multiplier *= .5
                inherited *= .5
        if self.experimental and self.rules_version>=11:
            u.temp['实际使用']=m.id
        if replacement:
            c.original_id = mid
            mid = m.id  # All inherent and hit checks below use the actual move.
        if self.experimental and self.rules_version>=11 and c.pp_slot in (28767,29484,36303):
            from .trial_echo import activate
            activate(self,c,echo)
            inherited = c.multiplier
        # 574. Reaching actual use spends the first grant even on an invalid
        # move. Its second grant requires a landed attack, possibly much later.
        team_grants = self.rules_version >= 5 and u is self.front(u.side)
        next_sure = team_grants and self.party[u.side].pop('下招必先必中', False)
        if m.attack and u.spend('后继首攻'):
            next_sure = True
        if team_grants and u.spend('首招必先必中'):
            next_sure = True
        personal = bool(team_grants and m.attack and u.charges['个人下次必暴'])
        next_crit = personal or bool(team_grants and m.attack and self.party[u.side].get('下次命中必暴'))
        if m.attack and gear.entry_crit(self, u):
            next_crit = True
        if self.experimental and self.rules_version >= 11 and team_grants and m.attack:
            if u.spend('斥空必暴'):
                next_crit = True
            if u.temp.pop('后继必暴',0):
                next_crit = True
            team = self.party[u.side]
            if team.get('己方下次攻击必暴'):
                team['己方下次攻击必暴'] -= 1
                next_crit = True
            if trial_actions.forced_crit(self, u, mid):
                next_crit = True
        if self.rules_version >= 6 and self.experimental:
            resonator.on_use(self, c)
        if u.trial_only:
            registry.equipped_event(self, u, 'use', c)
        if self.rules_version >= 11 and self.experimental:
            if m.attack and u.charges['猎物增伤']:
                c.multiplier*=1+u.charges.pop('猎物增伤')/100
            if m.attack and u.spend('邪龙之噬'):
                self.drain(u, v, self.rng.randint(150, 300))
            if m.attack and u.charges['龙鳞穿伤']:
                c.ignore_reduction = max(c.ignore_reduction, u.charges.pop('龙鳞穿伤')/100)
            soul_covenants.sword_use(self, c)
            if not u.hp or not v.hp:
                c.interrupted = True
                return c
        if not registry.soul_use(self, c):
            c.invalid = True
            return c
        move_rules.on_use(self, c)
        if c.invalid:
            return c
        if not registry.opponent_use(self, c):
            c.invalid = True
            return c
        team_seal = not m.attack and self.rules_version >= 5 and self.party[u.side].get('全队封属截止', 0) >= self.turn
        star_seal = not m.attack and self.rules_version >= 5 and self.experimental and u.value('星海之浸')
        round_seal = (self.rules_version >= 5 and self.experimental
                      and self.party[u.side].get('攻击失效回合' if m.attack else '属性失效回合') == self.turn)
        king_seal = self.experimental and self.rules_version>=11 and self.party[u.side].pop('奉世封招',0)
        c.invalid = bool(c.invalid or king_seal or u.value('技能无效') or u.spend('技能无效') or u.value('封攻' if m.attack else '封属')
                         or (m.fifth and '沉默' in u.status) or team_seal or star_seal or round_seal
                         or (not m.attack and self.rules_version >= 11 and u.charges['崩溃封属'])
                         or (not m.attack and self.chance(u.value('概率封属'))))
        if self.rules_version>=11 and self.experimental:
            if not m.attack and not c.invalid and u.value('究极封属'):
                c.invalid = True
                v.charges['免攻'] += u.value('究极封属')
            if m.attack and u.spend('龙予转系'):
                self.override_element(v,'龙')
        if self.rules_version >= 6 and self.experimental and resonator.blocks(self):
            c.invalid = True
            self.note(u, '赛博共振器令技能无效')
        locked = move_rules.locked(u)
        if team_seal:
            self.note(u, '全队封属令属性技能无效')
        if star_seal:
            self.note(u, '星海之浸令属性技能无效')
        if round_seal:
            self.note(u, '本回合攻击技能无效' if m.attack else '本回合属性技能无效')
        if not m.attack and (locked or u.spend('封属') or self.party[u.side].pop('下一属性无效', False)):
            c.invalid = True
        if m.attack and self.party[u.side].pop('下一攻击无效', False):
            c.invalid = True
        if (self.rules_version >= 11 and self.experimental and m.attack
                and 0 < u.charges['高威力无效'] < m.power):
            u.charges.pop('高威力无效')
            c.invalid = True
        if m.attack and u.spend('封攻'):
            c.invalid = True
        if move_rules.dream_blocked(self, c):
            c.invalid = c.blocked = True
        u.temp['限制攻效'] = bool(locked and m.attack)
        # 1508 is inherent. Short-circuit before the usual one-use pierce charge.
        c.pierce = m.attack and (
            getattr(c, 'thorn', False)
            or (first and registry.trial_attack_has(c, 1508, rules_version=self.rules_version))
            or (self.rules_version >= 11 and (u.temp['圣剑穿免']
                    or (u.soul == 1951 and soul_covenants.rank(u) == 2)))
            or (self.rules_version >= 11 and registry.trial_attack_has(c, 2331, rules_version=self.rules_version))
            or (self.rules_version >= 11 and u.trial_only and
                (u.charges['无尽八荒']>=2 or (mid==37989 and trial_effects.has(mid,2313,rules_version=self.rules_version))))
            or move_rules.pierces(u, mid, rules_version=self.rules_version))
        mute_hit = u.spend('首招附加失效') or c.fatal == 3
        mute_hit |= u.spend('命中失效') if m.attack else bool(u.value('属性命中失效'))
        if self.rules_version >= 11 and m.attack:
            mute_hit |= bool(u.value('攻击命中失效'))
        suppression = move_rules.suppression(c)
        if self.rules_version >= 5 and self.experimental:
            # 2145 mutes hit clauses. 1776 also suppresses attack damage.
            mute_hit |= bool(u.value('技能命中失效'))
            if (self.rules_version >= 9 and v.soul == 1851) or (self.rules_version >= 11 and v.soul in (1559,1826)):
                mute_hit |= bool(trial.invoke(self, v, 'mute_hit', c))
            if m.attack and u.value('攻击失效'):
                suppression = suppression or '攻击失效'
        exposed = m.attack and self.attack_immunity_disabled(v)
        c.broke_guard = bool(c.pierce and not exposed and move_rules.has_guard(v))
        if m.attack and not c.pierce:
            pending_guard = v.charges['免攻']
            if ((not exposed and ((self.experimental and self.rules_version >= 11 and not c.invalid
                                   and soul_loki.immunity(self, v, u))
                                  or (self.rules_version >= 11 and v.value('星域免特殊' if m.special else '星域免物理'))
                                  or v.value('免攻') or v.spend('免攻')
                                  or (self.rules_version >= 11 and not c.invalid and v.spend('孢子守护'))
                                  or (self.rules_version >= 6 and not c.invalid
                                      and poluo.spend(self.party[v.side], '转免攻击'))))
                    or (self.legacy_replay and v.temp.pop('魔君抵挡', 0))
                    or move_rules.blocks(self, c)):
                c.invalid = c.blocked = True
            if self.experimental and self.rules_version >= 11 and pending_guard:
                trial_reactions.restore_on_immunity(self,v,u,v.charges['免攻'] < pending_guard)
        if m.attack and u.charges['暴击强制命中']:
            c.checked_crit = True
            c.crit = (next_crit or bool(u.value('必暴')) or self.party[u.side].get('辛之印记', 0) >= self.turn
                      or self.chance(attack_rules.crit_rate(c) if self.rules_version>=11 and mid in (35741,36687)
                                     else m.crit, cast=c, check='crit'))
            c.bypass = c.bypass or (c.crit and u.spend('暴击强制命中'))
        sure = next_sure or m.sure or u.value('觉醒') or u.value('必中') or c.bypass or move_rules.sure_hit(u, mid)
        if self.experimental and self.rules_version >= 5:
            sure = (sure or team_rules.sure_attack(self, u, m) or trial.invoke(self, u, 'sure_hit', c)
                    or registry.trial_sure_hit(self, u, m))
        if not sure and v.memory['曝'] and registry.trial_attack_has(c, 2382, rules_version=self.rules_version):
            sure = True
        accuracy_stage = u.stage('acc')
        if accuracy_stage < 0 and registry.trial_attack_has(c, 1750, rules_version=self.rules_version):
            accuracy_stage = 0
        accuracy = scaled(round(m.accuracy*100)+100*ice_sources, accuracy_stage) / 100
        if u.suit == 476:
            accuracy = (round(accuracy * 100) * 115 // 100) / 100
        if m.attack and '混乱' in u.status:
            accuracy *= .2
        if m.attack and '易燃' in u.status:
            accuracy *= .7
        if not m.attack and '失神' in u.status and self.chance(.5):
            c.invalid = True
        c.missed = not c.invalid and not sure and not self.chance(accuracy, cast=c, check='accuracy')
        if self.rules_version >= 11 and mid == 10036 and v.hp <= u.hp and not c.invalid:
            c.missed = True
        if self.rules_version >= 11 and m.attack and not c.invalid and not sure:
            if v.value('强制落空') or v.value('特攻落空' if m.special else '物攻落空'):
                c.missed = True
        if self.rules_version >= 11 and m.attack and not c.invalid and u.spend('天敌攻击落空'):
            c.missed = True
        if self.rules_version < 6 and m.special and v.value('避特攻') and not sure:
            c.missed = True
        if (m.attack and '失明' in u.status and (self.rules_version < 6 or not c.invalid)
                and self.chance(.5)):
            if sure and not self.legacy_replay:
                # glossary_entry/18: blind suppresses sure-hit damage and on-hit clauses.
                suppression = suppression or '失明'
            elif sure:
                c.invalid = True
            else:
                c.missed = True
        if self.rules_version >= 6:
            if not c.invalid and not c.missed:
                move_rules.check_evasion(self, c, sure)
        else:
            if not c.invalid and not sure and self.chance(v.temp['闪避']):
                c.missed = True
            if m.attack and not c.invalid:
                move_rules.evade(self, c, sure)
                if (self.rules_version >= 11 and not sure and
                        v.value('幽冥魔盾' if m.special else '暗影魔盾')):
                    c.missed = True
                if not sure and self.chance(v.value('闪避攻击')):
                    c.missed = True
        # 675 invalidates a connected, non-guaranteed critical attack. Reuse the
        # roll in strike and leave unrelated casts (including old replays) alone.
        if (self.rules_version >= 11 and m.attack and not sure and not c.invalid and not c.missed
                and not suppression and v.value('非必中暴击无效')):
            if not c.checked_crit:
                c.checked_crit = True
                c.crit = (c.crit or next_crit or bool(u.value('必暴') or u.value('冰呪'))
                          or self.party[u.side].get('辛之印记', 0) >= self.turn
                          or self.chance(attack_rules.crit_rate(c), cast=c, check='crit'))
            if c.crit:
                c.invalid = True
        c.bypass = c.bypass or bool(u.value('觉醒'))
        c.hit_muted = bool(mute_hit or suppression or self.ghost_prison(u))
        if suppression and not c.invalid and not c.missed:
            if self.ledger is not None:
                move_rules.record_suppression(self, c, suppression)
        elif not c.invalid and not c.missed:
            move_rules.before_hit(self, u, v)
            if m.attack:
                c.crit = c.crit or next_crit
                registry.prepare(self, c)
                if self.rules_version>=11 and c.pp_slot==29484:
                    from .trial_echo import prepare
                    prepare(self,c)
                self.trigger('prepare',u,c)
            else:
                self._before_impact(c)
            self.strike(c)
            if m.attack and u.trial_only:
                registry.trial_event(self, u, 'segment_hit', c, 0)
            if next_crit and self._current_attack(c, u, v):
                self.party[u.side].pop('下次命中必暴', None)
                if personal:
                    c.personal_crit = u.spend('个人下次必暴')
            if self.rules_version >= 15 and c.hits > 1 and u.trial_only:
                # Per-hit clauses (1172, 1454, 1141) keep their separate attempts.
                # Do not allocate or resolve another red packet for those callbacks.
                if any(sid == c.id for sid, _ in trial_effects.listeners(u, 'segment_hit', self.rules_version)):
                    for index in range(1, c.hits):
                        if not u.hp or not v.hp or not self._current_attack(c, u, v):
                            break
                        registry.trial_event(self, u, 'segment_hit', c, index)
            if self.rules_version < 15 and c.hits > 1:
                self._legacy_combo_hits(c, inherited, next_crit)
        elif m.attack and self.ledger is not None:
            self.ledger.blocked(self, c, '闪避' if c.evaded else '技能无效' if c.invalid else '未命中')
        if c.invalid or c.missed:
            if c.invalid and self.experimental and self.rules_version >= 11:
                support.invalid_support(self, c)
            if c.evaded:
                self.note(u, '被闪避，技能无效' if c.invalid else '被闪避，未命中')
            else:
                self.note(u, '技能无效' if c.invalid else '未命中')
        # 245–246. Restore hit clauses only, after the blocked attack is accounted for.
        if (self.rules_version >= 11 and self.experimental and u.soul == 1809
                and (c.invalid or c.hit_muted) and not c.missed and not c.interrupted):
            c.bypass = True
            self.note(u, '未来指令强制执行命中效果')
        if not c.interrupted and ((not c.invalid and not c.missed) or c.bypass):
            if m.attack and c.hit_multiplier is None:
                self.cleanse(v, ['睡眠'])
            if c.hit_muted and not c.bypass:
                self.note(u, ('攻击' if m.attack else '属性') + '技能命中效果失效')
            else:
                self.resolve_hit(c)
                if self.rules_version >= 14 and u.uid == 4982:
                    shenliu.landed(self, c)
                if self.rules_version>=11 and c.pp_slot in (29484,36303):
                    from .trial_echo import landed
                    landed(self,c)
        if self.rules_version >= 6 and self._acting is not None:
            self._phase('行动后')
        if not c.interrupted and ((not c.invalid and not c.missed) or c.bypass):
            move_rules.after_hit(self, c)
        self.after_use(c)
        if not v.hp and v.value('堕世') and not v.temp['不触发遗愿']:
            self.set_hp(v, v.maxhp, '复活', reason='堕世')
            self.note(v, '堕世恢复全部体力')
        u.temp['限制攻效'] = False
        return c

    def after_use(self, c):
        u, v, m = c.user, c.target, c.move
        if m.attack:
            # Glossary 466. Using an attack and landing it are distinct events.
            landed = self.rules_version < 5 or self._current_attack(c, u, v)
            if landed:
                v.temp['被攻击'] += 1
            move_rules.after_attack(self, c)
            if c.damage and '雷解' in u.status:
                self.damage(u, v, c.damage*6//10, '真实')
            self.on_attacked(u, v, c.damage, landed)
            registry.on_attack(self, c)
            if (self.rules_version>=11 and landed and v.hp and
                (u.charges['无尽八荒'] or (m.attack and u.value('八荒之力')))):
                self.limit_hp(v,max(1,v.maxhp-20),src=u,reason='无尽八荒')
            if (landed and self.experimental and self.rules_version >= 11 and not c.bonus and u.hp and v.hp
                    and u.temp.pop('奇迹攻击',None) == u.temp['使用技能']):
                self.damage(u,v,u.maxhp//3,'固定')
            if self.experimental and self.rules_version >= 5 and self._current_attack(c, u, v):
                trial.landed(self, c)
            if u.value('吸血'):
                self.heal(u, c.damage*u.value('吸血'))
            if u.suit or v.suit:
                self._at_action_boundary(c, gear.after_attack)
        if self.rules_version>=11 and getattr(c,'mirage',False) and not c.damage:
            self.inflict(u,v,'石化')
        move_rules.used(self, c)
        if self.experimental and self.rules_version >= 5 and not c.bonus:
            trial.successor_used(self, c)
            trial.soul_group_c.carrier_used(self, u, v, c)
        if v.hp and v is self.enemy(u):
            self.trigger('opponent_used',v,c)
            if not c.bonus and v.entries == c.target_entry:
                registry.trial_event(self, v, 'opponent_used', c)
        if self.rules_version >= 10 and self.experimental:
            entry_fields.opponent_used(self, c)
        move_rules.after_use(self, c)
        if c.xuan_pending_loss:
            loss, c.xuan_pending_loss = c.xuan_pending_loss, 0
            if u.hp and v.hp and self._current_attack(c, u, v):
                trial.invoke(self, u, 'dealt_damage', '攻击', loss, c)

    def in_action_window(self, u):
        # An isolated primitive may be run with the source and use already
        # supplied. A real turn must match the active side, including extras.
        if self._action_side is not None:
            return self._action_side == u.side
        if self._acting is not None:
            return self._acting[0] == u.side
        return self.phase == '选招' and not u.acted

    def action_start(self, u, action):
        if self.rules_version >= 6:
            self._acting = (u.side, u.slot, u.entries)
        conditions.begin(self, u, action)

    def _at_action_boundary(self, c, callback):
        """Keep the original skill in the ledger, including a bonus action's packets."""
        u, v = c.user, c.target
        if (u is not self.front(u.side) or u.entries != c.user_entry
                or v is not self.front(v.side) or v.entries != c.target_entry or c.interrupted):
            return
        if self.ledger is None:
            callback(self, c)
            return
        prior, self.ledger.skill = self.ledger.skill, c.id
        try:
            callback(self, c)
        finally:
            self.ledger.skill = prior

    def point_order(self, default=None, *, at_start=False):
        """338. Resolve one simultaneous window without changing skill priority."""
        order = self.order if default is None else default
        if self.rules_version >= 6:
            a, b = order
            pa, pb = self.front(a).value('时点先制'), self.front(b).value('时点先制')
            if at_start:
                # 298 gives the configured team priority only in this window.
                pa += int(resonator.KEY in self.party[a])
                pb += int(resonator.KEY in self.party[b])
            if pb > pa:
                return b, a
        return order

    @property
    def end_order(self):
        return self.point_order(self.initiative if self.turn_end_order == 'initiative' else self.order)

    def finish_conditions(self, *, with_hooks=False):
        """Run the status clocks alone, or interleave them with the turn's hooks."""
        if with_hooks and self.rules_version >= 11 and self.experimental:
            soul_moons.move_moon(self, '血月')
        for side in self.end_order:
            u = self.front(side)
            if with_hooks and u.hp:
                self.trigger('end', u, self.enemy(u))
                if self.rules_version >= 11 and u.value('后继恢复'):
                    self.heal(u, u.value('后继恢复'))
                if u.suit:
                    gear.end(self, u)
                field_rules.turn_end(self, u)
                registry.turn_end(self, u)
                if self.experimental and self.rules_version >= 11:
                    from .trial_rituals import grow
                    grow(self,u)
                    trial_corona.oscar(self,u)
            if with_hooks and self.rules_version >= 10 and self.experimental:
                entry_fields.turn_end(self, u)
                if self.rules_version >= 14:
                    shenliu.end_round(self, side)
            if u.hp and self.rules_version >= 2:
                conditions.turn_end(self, u)
        if with_hooks:
            self._phase('异常结算')
        due = {}
        for side in self.end_order:
            due[side] = conditions.finish(self, self.front(side))
            field_rules.finish_conditions(self, side)
        if with_hooks and self.rules_version >= 6:
            if ember.active(self):
                ember.end_turn(self)
            for team in self.teams:
                for member in team:
                    member.close_turn()
        if with_hooks:
            self._phase('回合结束后')
        for side in self.point_order():
            u = self.front(side)
            conditions.after_turn(self, u, due[side])
            if with_hooks:
                if u.hp:
                    self.trigger('after_turn', u, self.enemy(u))
                    registry.after_turn(self, u)
            if (self.rules_version >= 11 and u.soul == 1879 and u.hp
                    and u is self.front(side) and '星哲' in u.status):
                self.heal(u, u.maxhp//4, skill=False)
            if with_hooks:
                field_rules.after_turn(self, side)
                if self.rules_version >= 10 and self.experimental:
                    entry_fields.after_turn(self, side)
                if self.experimental and self.rules_version >= 5:
                    trial.team_after_turn(self, side)
                if self.rules_version >= 11:
                    trial_reactions.after_round(self,side)
        if with_hooks and self.experimental and self.rules_version>=11:
            from .soul_closing import peace_end
            from .soul_lanterns import remove_limits
            peace_end(self)
            for side in self.order:
                p=self.front(side)
                if p.uid==3430 and p.hp and not p.status:
                    from .trial_history import stamp
                    stamp(self,p.memory,'星域无异常')
            remove_limits(self)

    def action_end(self, u):
        if u.hp:
            self.trigger('acted', u)
        field_rules.action_end(self, u)
        registry.action_end(self, u)
        if self.rules_version >= 5 and u is self.front(u.side) and self.enemy(u).trial_only:
            # 841 can reset HP before a fall interrupts the second action.
            self.trigger('opponent_action_end', self.enemy(u))
        if self.experimental and self.rules_version >= 5:
            u.temp['行动结束'] = 1
        if self.rules_version >= 6:
            self._acting = None
            if u is self.front(u.side):
                field_rules.gift(self, u)

    def end_phase(self, *, interrupted=False):
        # A fall at the first action boundary cancels only the battle-end window.
        # A fall at the second boundary may itself be a battle-end condition.
        if not interrupted:
            self._phase('战斗阶段结束')
            for side in self.point_order(self.initiative):
                u = self.front(side)
                if u.hp:
                    if self.rules_version>=11 and self.experimental and self.party[u.side].get('天殛余罚'):
                        from .trial_history import delayed
                        delayed(self,u)
                        if not u.hp:
                            continue
                    self.trigger('battle_end', u, self.enemy(u))
                    registry.finish(self, u)
                    field_rules.battle_end(self, u)
                    if self.experimental and self.rules_version >= 5:
                        team_rules.team_finish(self, u)
                    registry.trial_event(self, u, 'finish')
                elif not u.temp['不触发遗愿'] and not u.memory['消逝']:
                    self.trigger('fallen_at_end', u, self.enemy(u))
        self._phase('回合结束')
        # 581. Do not discard a reserve owed to an earlier action death.
        # A new lethal tick at or beyond this boundary defeats the group.
        exposed = ()
        if self.rules_version >= 13:
            exposed = tuple(u for u in map(self.front, self.order) if u.reserve and u.hp)
        self.finish_conditions(with_hooks=True)
        for u in exposed:
            if not u.hp and u.reserve:
                if self.ledger:
                    self.ledger.retire_reserve(u)
                u.reserve = None
                self.note(u, '回合末致死，主副位同时退场')

    def verdict(self, c):
        u, v = c.user, c.target
        if ((c.invalid or c.missed) and not c.bypass) or not u.hp:
            return
        if self.rules_version >= 3 and (u is not self.front(u.side) or u.entries != c.user_entry):
            return
        if self.rules_version >= 6 and (v is not self.enemy(u) or v.entries != c.target_entry):
            return
        ko = not v.hp and not v.reserve and not v.temp['主动退场']
        if ko and knight.lost(self, u):
            return False
        registry.move_hook(self, 'verdict', c, ko)
        move_rules.verdict(self, c, ko)
        if ko and self.rules_version < 6:
            registry.after_ko(self, c)
        return ko

    def team_phase(self):
        for side in self.order:
            field_rules.team_phase(self, side)

    def resolve_ko(self, *, during_start=False, victories=None):
        # Entry damage can defeat a replacement, including the first half of a
        # paired unit. Resolve it before exposing the next decision to the planner.
        while not self.done and not self.pending and any(not self.front(s).hp for s in self.order):
            self._phase('阵亡判定')
            self._resolve_falls(during_start, victories)
            victories = None  # Cascading entry KOs cannot spend the original move again.
            # No replacement is required after the last playable turn.
            if not during_start and self.turn == self.limit and not self.legacy_replay:
                break

    def _defeated_at(self, *, survivors=False):
        # Happens before the opponent's victory check, also for entry damage.
        knight.at_death(self)
        for side in self.point_order():
            u = self.front(side)
            if u.hp:
                if survivors and self.rules_version >= 6:
                    self.trigger('unbeaten', u)
                continue
            if u.reserve or u.out or u.temp['已判被击败']:
                continue
            u.temp['已判被击败'] = 1
            if knight.lost(self, u):
                continue
            field_rules.defeated_at(self, u)
            if not u.temp['不触发遗愿'] and not u.memory['消逝']:
                if self.rules_version >= 6 or u.uid != 3788:
                    self.trigger('defeated_at', u)

    def _resolve_falls(self, during_start, victories):
        self._defeated_at()
        # Lock both sides together before 413. A reserve (581) can still
        # take over. A later revival can change HP but cannot undo a wipe.
        if self.rules_version >= 9:
            counts = tuple(sum(bool(u.hp or (u.reserve and u.reserve.hp)) for u in team)
                           for team in self.teams)
            if 0 in counts:
                self.settlement_alive = counts
        if self.rules_version >= 6 and any(not (u.hp or u.reserve or u.out)
                                           for u in map(self.front, self.order)):
            self._phase('被击败后')
        for s in self.point_order():
            u = self.front(s)
            if u.hp or u.out:
                continue
            if u.reserve:
                u.body, u.reserve = u.reserve, None
                if self.rules_version >= 13:
                    u.charges.pop('择系', None)
                    u.marks.pop('择系', None)
                u.effects.pop('登场先制', None)
                u.effects.pop('固有免控', None)
                self.note(u, f'副位接替，{u.lead}主位')
                continue
            u.out = True
            if self.rules_version >= 11 and self.experimental:
                soul_fracture.defeat(self, u)
                if u.charges['米罗遗愿']:
                    from .trial_swords import milo
                    milo(self, u)
            self.note(u, '退场')
            if not u.temp['不触发遗愿'] and not u.memory['消逝'] and not knight.lost(self, u):
                self.trigger('defeated', u)
                registry.trial_event(self, u, 'defeated')
                if self.experimental and self.rules_version >= 5:
                    trial.soul_group_c.carrier_defeated(self, u, self.enemy(u))
                field_rules.grant_successor_resistance(self, u)
            if ember.active(self):
                ember.after_defeat(self, u)
            # Cleanup also applies on the last KO or while awaiting a manual choice.
            registry.leave(self, u, reason='献祭' if u.temp['主动退场'] else '阵亡')
        for side in self.point_order():
            winner = self.front(side)
            loser = self.enemy(winner)
            if not winner.hp or not loser.out or knight.lost(self, winner):
                continue
            if self.rules_version >= 6:
                if loser.temp['主动退场']:
                    continue
                self._phase('击败对手后')
                if victories and side in victories:
                    self._at_action_boundary(victories[side], registry.after_ko)
                if not winner.trial_only:
                    self.trigger('post_ko', winner)
            if self.experimental and self.rules_version >= 5:
                if self.rules_version >= 11:
                    soul_covenants.victory(self, winner)
                if self.rules_version >= 11 and winner.charges['焚罡九虺']:
                    from .trial_oaths import knockout
                    knockout(winner)
                if winner.soul == 574 or (self.rules_version >= 11 and winner.soul in (697, 796, 951, 1045, 1113, 1713, 1733, 1739, 1751, 1886, 1912, 1939, 1948, 1952, 2127)):
                    self.trigger('post_ko', winner)
                trial.soul_group_c.carrier_victory(self, winner, loser)
        live = [any(u.hp for u in team) for team in self.teams]
        if self.settlement_alive is not None:
            if live != list(map(bool, self.settlement_alive)):
                self.log.append('全队阵亡时胜负已锁定，后续复活只记录体力变化。')
            live = list(map(bool, self.settlement_alive))
        if not all(live):
            self.done = True
            self.finish_reason = '阵亡'
            self.winner = live.index(True) if any(live) else None
            self._phase('终局')
            return
        if not during_start and self.turn == self.limit and not self.legacy_replay:
            return
        fallen = tuple(s for s in self.order if not self.front(s).hp)
        if self._commitment and self._commitment[0] in fallen:
            self._commitment = None
        if not self.legacy_replay and ((self.blind_replacement and len(fallen) == 1)
                                      or any(len(self.choices(s)) > 1 for s in fallen)):
            self.pending = fallen
            self._at_start = during_start
            self._phase('等待补位')
            return
        if fallen:
            if self.rules_version < 6:
                self._phase('自动补位')
            self._switch_group([(s, self.choices(s)[0]) for s in fallen],
                               replacement=True, during_start=during_start, automatic=True)

    def _finish_turn(self):
        if self.done or self.pending:
            return
        if self.turn < self.limit:
            self.turn += 1
            self._next_operation()
            return
        self.done = True
        if self.limit == 50 and not self.legacy_replay:
            self.finish_reason = '存活数'
            alive = [count_survivors(
                (u.info() for u in team),
                exclude_marked=self.rules_version >= 6 and self.party[1-side].get('谋死进度') == '无人生还')
                for side, team in enumerate(self.teams)]
            if self.rules_version >= 9:
                self.settlement_alive = tuple(alive)
            self.winner = None if alive[0] == alive[1] else int(alive[1] > alive[0])
            self.log.append(f'第 50 回合结束，存活精灵 {alive[0]} 比 {alive[1]}。')
        else:
            self.finish_reason = '练习上限'
            self.log.append('到达练习回合上限，本局记为未决。')
        self._phase('终局')

    def _replace(self, commands, switch_first=None):
        sides, during_start = self.pending, self._at_start
        if self.blind_replacement and len(sides) == 1:
            survivor = 1 - sides[0]
            if not self.committed(survivor):
                self._commitment = survivor, self.front(survivor), commands[survivor]
        if switch_first is not None:
            sides = switch_first, 1-switch_first
        self.pending, self._at_start = (), False
        if self.rules_version < 6:
            self._phase('阵亡补位')
        self._switch_group([(s, int(commands[s][7:])) for s in sides],
                           replacement=True, during_start=during_start)
        self.resolve_ko(during_start=during_start)
        if not during_start:
            self._finish_turn()
        elif not self.done and not self.pending:
            self._phase('选招')

    def step(self, left, right, *, switch_first=None):
        if self.replay_only:
            raise ValueError('已移出名单的历史阵容只读。')
        commands = left, right
        # 355 describes actual switch order, independent of the host and
        # move initiative. Preserve the old fallback for unknown orders.
        if switch_first is not None and (
                self.rules_version < 6 or type(switch_first) is not int or switch_first not in (0, 1)
                or len(self.pending) == 1
                or not all(isinstance(a, str) and a.startswith('switch:') for a in commands)):
            raise ValueError('仅规则 6 起的双换或双方补位可指定先切换方 0 或 1。')
        for s, cmd in enumerate(commands):
            if type(cmd) not in (int, str) or cmd not in self.actions(s):
                raise ValueError(f'第 {self.turn} 回合非法选择 {cmd!r}。')
        self.log = []
        if self.ledger is not None:
            self.ledger = Ledger(self)
            self.timeline = []
            self.rng.draws = []
        if self.pending:
            self._replace(commands, switch_first)
            return self.log[:]
        if self._commitment:
            side, _, command = self._commitment
            valid_owner = self.committed(side)
            self._commitment = None
            if valid_owner:
                # Resolve selection hooks only now, after the entrant has
                # chosen. Entry locks can cancel the action, never reopen it.
                action = command if command in self._regular_actions(side) else 'wait'
                commands = (action, right) if side == 0 else (left, action)
        self._phase('选择技能')
        for s in (0, 1):
            self.front(s).temp['选择技能'] = isinstance(commands[s], int)
            if isinstance(commands[s], int):
                self.front(s).temp['选择编号'] = commands[s]
        for s in self.order:
            self.trigger('selected', self.front(s), commands[s], commands[1-s])
            if self.rules_version >= 11 and self.experimental:
                unit = self.front(s)
                if commands[s] in unit.skills and unit.skills[commands[s]].attack and (unit.value('不破诛罚') or unit.spend('视强化为弱化')):
                    unit.temp['视强化为弱化'] = commands[s]
        selected = self.front(0), self.front(1)
        if self.rules_version < 6:
            self._lock_initiative(commands)
            self._phase('切换')
        order = self.initiative if self.rules_version < 6 else self.order[::-1]
        swaps = [(s, int(commands[s][7:])) for s in order
                 if isinstance(commands[s], str) and commands[s].startswith('switch:') and selected[s].hp]
        if switch_first is not None and len(swaps) == 2 and swaps[0][0] != switch_first:
            swaps.reverse()
        self._switch_group(swaps)
        if self.rules_version >= 6:
            # 355 precedes both 333 windows. Converting priority (339) also
            # needs the actual fronts and any effects granted at turn start.
            if self._started_turn != self.turn:
                self._start_turn()
                if self.done or self.pending:
                    return self.log[:]
                if any(isinstance(cmd, int) and self.front(s) is not selected[s]
                       for s, cmd in enumerate(commands)):
                    self._phase('选招')
                    return self.log[:]
            self._phase('先制判定')
            self._lock_initiative(commands)

        # Practice timing pending a discriminating field observation. A potion
        # is a non-skill decision. The opposing move retains first-strike rights.
        if any(cmd in items.COMMANDS for cmd in commands):
            self._phase('使用药剂')
            for side in self.initiative:
                user = selected[side]
                if (commands[side] in items.COMMANDS and user.hp
                        and user is self.front(side) and self.enemy(user).hp):
                    items.use(self, user, commands[side])

        casts = {}
        interrupted = False
        for s in self.initiative:
            self._action_side = s
            action = commands[s]
            u = self.front(s)
            self._phase('先手行动' if s == self.initiative[0] else '后手行动')
            if u.hp and self.enemy(u).hp:
                # A forced replacement still has an action boundary, but no
                # selected skill, even when it knows the same move (超频).
                if self.rules_version >= 3 and isinstance(action, int) and u.temp['选择编号'] != action:
                    action = 'wait'
                if self.rules_version >= 6:
                    self._phase('行动开始')
                self.action_start(u, action)
            if u.hp and self.enemy(u).hp and isinstance(action, int) and u is selected[s]:
                c = self.execute(u, action, s == self.initiative[0])
                if c:
                    casts[s] = c
            if self.rules_version >= 6 and self._acting is not None and self.phase != '行动后':
                self._phase('行动后')
            self._phase('行动结束')
            self.front(s).acted = True
            cast = casts.get(s)
            if self.rules_version >= 6 and cast and cast.move.attack:
                if cast.user.suit == 446:
                    self._at_action_boundary(cast, gear.attack_end)
                self._at_action_boundary(cast, move_rules.attack_end)
                if self.rules_version >= 11 and self.experimental:
                    for ally in self.members(1-s):
                        if ally.soul in soul_loki.MARKS and ally is not self.front(1-s):
                            trial.invoke(self, ally, 'bench_attack_end', cast)
            self.action_end(self.front(s))
            if self.rules_version >= 6 and cast:
                self._at_action_boundary(cast, move_rules.extra_action)
            if self.rules_version >= 11 and self.experimental:
                star_dial.returning(self, self.front(s))
            self._action_side = None
            if s == self.initiative[0] and any(not self.front(i).hp for i in self.order):
                interrupted = True
                self.log.append('先手行动后有精灵体力归零，战斗阶段中断。')
                break
        self.end_phase(interrupted=interrupted)
        self._phase('被击败时')
        self._defeated_at(survivors=True)
        self._phase('击败判定')
        victories = {}
        for s in self.point_order():
            if s in casts:
                if self.ledger is not None:
                    self.ledger.skill = casts[s].id
                if self.verdict(casts[s]) and self.rules_version >= 6:
                    victories[s] = casts[s]
                if self.ledger is not None:
                    self.ledger.skill = None
        if self.rules_version < 6:
            self._phase('队伍结算')
            self.team_phase()
        self.resolve_ko(victories=victories)
        knight.tick(self)
        self._finish_turn()
        return self.log[:]
