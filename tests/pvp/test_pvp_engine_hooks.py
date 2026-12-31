"""Exercise versioned battle events independently of the skill and soul catalogues."""
from dataclasses import replace
import unittest
from unittest.mock import patch

from pvp import Battle, registry, trial_effects, trial_souls
from pvp.snapshot import fork
from pvp.catalog import loadout, skill
from pvp.state import Cast


def panel(uid, hp=12000, **options):
    return dict(uid=uid, panel={'hp': hp}, **options)


def attack_pair(uid, sid, version=5):
    moves = [m.id for m in loadout(uid, experimental=True)]
    if sid not in moves:
        moves[-1 if skill(uid, sid, experimental=True).fifth else 0] = sid
    b = Battle([dict(uid=uid, moves=moves, panel={'hp': 12000, 'atk': 401, 'spa': 301})],
               [dict(uid=2724, panel={'hp': 30000, 'def': 401, 'spd': 451})],
               experimental=True, audit=True, seed=1, rules_version=version)
    return b, b.front(0), b.front(1)


class InherentAttacks(unittest.TestCase):
    def setUp(self):
        # Even a false positive in the trial catalogue must require a matching source row.
        self.enterContext(patch.object(trial_effects, 'has',
                                       side_effect=lambda sid, eid, **kw: eid in (494, 1750, 2554, 1508)))
        self.enterContext(patch.object(trial_souls, 'get_hook', return_value=None, create=True))
        self.enterContext(patch.object(trial_effects, 'prepare'))
        self.enterContext(patch.object(trial_effects, 'hit'))

    @staticmethod
    def formula(b, sid, *, bonus=False):
        u, v = b.front(0), b.front(1)
        c = Cast(u, v, u.skills[sid], True, power=70, hit_muted=True, checked_crit=True, bonus=bonus)
        b.strike(c)
        return b.ledger.report(b)['events'][-1]['formula']

    def test_494_projects_positive_defenses_only_and_never_clears_stages(self):
        for uid, mid in ((4258, 35288), (4421, 36130), (4329, 36696), (4765, 37917), (3994, 38676)):
            b, u, v = attack_pair(uid, mid)
            base = 451 if u.skills[mid].special else 401
            for stage, expected in ((2, base), (0, base), (-2, base//2)):
                v.stages.update({'def': stage, 'spd': stage, 'acc': 2, 'spe': 3})
                prev = v.stages.copy()
                self.assertEqual(self.formula(b, mid)['defense'], expected)
                self.assertEqual(v.stages, prev)

    def test_1750_preserves_positive_stages_and_applies_to_accuracy(self):
        for uid, mid, base in ((4329, 35664, 301), (3994, 38677, 401)):
            b, u, v = attack_pair(uid, mid)
            for stage, expected in ((-2, base), (0, base), (2, 2*base)):
                u.stages.update(atk=stage, spa=stage)
                self.assertEqual(self.formula(b, mid)['attack'], expected)
                self.assertEqual((u.stages['atk'], u.stages['spa']), (stage, stage))
        b, u, v = attack_pair(4329, 35664)
        u.stages.update(acc=-2, spa=-2, spe=-2)
        u.charges['命中失效'] = 1
        c = b.execute(u, 35664, True)
        self.assertTrue(c.hit_muted and not c.missed)
        self.assertEqual(c._formula['accuracy']['probability'], .97)
        self.assertEqual((c._formula['attack'], u.stage('acc'), u.stage('spe')), (301, -2, -2))

    def test_2554_sums_individually_scaled_stats_but_keeps_original_damage_type(self):
        for mid in (38492, 38493, 38494):
            b, u, v = attack_pair(4933, mid)
            u.stages.update(atk=2, spa=-2)
            first = self.formula(b, mid)
            self.assertEqual((first['attack'], first['defense']), (802+150, 451 if mid == 38493 else 401))
            u.give('强化失效', 1)
            self.assertEqual(self.formula(b, mid)['attack'], 401+150)
            self.assertEqual((u.base['atk'], u.base['spa']), (401, 301))

    def test_1508_first_only_neither_spends_nor_removes_a_guard(self):
        for uid, mid in ((4125, 34590), (4355, 35796), (4749, 37881)):
            b, u, v = attack_pair(uid, mid)
            u.give('必中', 1)
            u.charges['命中失效'] = 3
            u.charges['穿免攻'] = v.charges['免攻'] = 1
            c = b.execute(u, mid, True)
            self.assertTrue(c.pierce and c.broke_guard and c.hit_muted)
            self.assertEqual((u.charges['穿免攻'], v.charges['免攻']), (1, 1))
            self.assertTrue(b.execute(u, mid, False).pierce)
            self.assertFalse(u.charges['穿免攻'])
            self.assertTrue(b.execute(u, mid, False).blocked)
            self.assertFalse(v.charges['免攻'])

    def test_new_intrinsics_exclude_old_rules_bonus_and_missing_rows(self):
        for version in range(1, 5):
            b, u, v = attack_pair(3994, 38676, version)
            u.stages['atk'], v.stages['def'] = -2, 2
            self.assertEqual(self.formula(b, 38676)['defense'], 802)
            self.assertEqual(self.formula(b, 38677)['attack'], 200)
            b, u, v = attack_pair(4933, 38493, version)
            self.assertEqual(self.formula(b, 38493)['attack'], 301)
            b, u, v = attack_pair(4749, 37881, version)
            v.charges['免攻'] = 1
            self.assertTrue(b.execute(u, 37881, True).blocked)
        b, u, v = attack_pair(3994, 38676)
        u.stages['atk'], v.stages['def'] = -2, 2
        self.assertEqual(self.formula(b, 38676)['attack'], 200)
        self.assertEqual(self.formula(b, 38677)['defense'], 802)
        self.assertEqual(self.formula(b, 38676, bonus=True)['defense'], 802)
        with patch.object(trial_effects, 'has', return_value=False):
            self.assertEqual(self.formula(b, 38676)['defense'], 802)


class TrialListeners(unittest.TestCase):
    """Supply listeners without importing any particular skill group."""

    def setUp(self):
        self.handlers = {}

        def dispatch(game, owner, phase, *args):
            self.assertTrue(owner.trial_only and game.experimental)
            self.assertTrue(owner.hp or phase in ('leave', 'defeated'))
            self.assertIs(owner, game.front(owner.side))
            self.assertGreaterEqual(game.rules_version, 5)
            if phase in self.handlers:
                return self.handlers[phase](game, owner, *args)

        self.enterContext(patch.object(trial_souls, 'get_hook', return_value=None, create=True))
        self.enterContext(patch.object(trial_effects, 'events', dispatch, create=True))
        self.enterContext(patch.object(trial_effects, 'prepare'))
        self.enterContext(patch.object(trial_effects, 'hit'))
        self.enterContext(patch.multiple(trial_effects, create=True, on_opponent_use=None, damage_bonus=None))


class TrialSkillEvents(TrialListeners):
    def test_event_gate_only_allows_live_active_trial_owners_in_new_rules(self):
        self.handlers['probe'] = lambda b, u, *payload: (u, payload)
        for version in range(1, 6):
            b = Battle([3541, 3022], [3586], experimental=True, rules_version=version)
            u, spare = b.teams[0]
            self.assertIsNone(registry.trial_event(b, b.front(1), 'probe'))
            self.assertIsNone(registry.trial_event(b, spare, 'probe'))
            self.assertEqual(registry.trial_event(b, u, 'probe', 1, 'a'),
                             (u, (1, 'a')) if version >= 5 else None)
            u.hp = 0
            self.assertIsNone(registry.trial_event(b, u, 'probe'))
        with patch.object(trial_effects, 'events', None):
            b = Battle([3541], [2724], experimental=True)
            self.assertIsNone(registry.trial_event(b, b.front(0), 'probe'))

    def test_opponent_use_once_after_pp_before_invalid_and_accuracy_checks(self):
        seen = []

        def watch(game, owner, c):
            self.assertIs(owner, c.target)
            self.assertFalse(c.missed or c.invalid)
            seen.append(('group', c.id, c.user.pp[c.id]))

        self.handlers['opponent_use'] = watch
        with patch.object(trial_effects, 'on_opponent_use',
                          side_effect=lambda b, c: seen.append(('direct', c.id, c.user.pp[c.id]))):
            for mid, reason in ((31661, 'missed'), (31663, 'invalid'), (29016, 'attribute')):
                b, u, v = attack_pair(3541, mid)
                old_pp = u.pp[mid]
                if reason == 'missed':
                    v.temp['闪避'] = 1
                if reason == 'invalid':
                    u.charges['技能无效'] = 1
                c = b.execute(u, mid, True)
                self.assertEqual((c.missed, c.invalid), (reason == 'missed', reason == 'invalid'))
                self.assertEqual(seen, [('direct', mid, old_pp-1), ('group', mid, old_pp-1)])
                seen.clear()

    def test_opponent_use_can_invalidate_the_cast_or_end_it_through_a_fall(self):
        for mode in ('invalid', 'ko', 'switch'):
            b = Battle([3541, 3586], [2724], experimental=True)
            u = b.front(0)

            def reply(game, owner, c):
                if mode == 'invalid':
                    c.invalid = True
                elif mode == 'ko':
                    game.ko(owner, c.user)
                else:
                    game.switch(c.user.side, 1)

            self.handlers['opponent_use'] = reply
            with patch.object(b, 'after_use', wraps=b.after_use) as after:
                c = b.execute(u, 31663, True)
            self.assertTrue(c.invalid)
            self.assertEqual((c.damage, after.call_count), (0, int(mode == 'invalid')))
        b, u, v = attack_pair(3541, 31663)
        self.handlers['opponent_use'] = lambda *args: self.fail('stale listener')
        with patch.object(trial_effects, 'on_opponent_use', side_effect=lambda b, c: b.ko(c.target, c.user)):
            self.assertTrue(b.execute(u, 31663, True).invalid)

    def test_no_use_event_for_unavailable_actions_or_supplementary_strikes(self):
        self.handlers['opponent_use'] = lambda *args: self.fail('not a skill use')
        b, u, v = attack_pair(3541, 31663)
        u.status['睡眠'] = u.turn+2
        self.assertIsNone(b.execute(u, 31663, True))
        u.status.clear()
        u.pp[31663] = 0
        self.assertIsNone(b.execute(u, 31663, True))
        b.strike(Cast(u, v, u.skills[31663], True, power=60, bonus=True))
        b = Battle([3541, 2724], [3577, 3022], experimental=True)
        b.step('switch:1', 'switch:1')

    def test_ordinary_damage_bonus_is_additive_before_extra_multipliers(self):
        def direct(b, c):
            c.multiplier *= 1.5
            return .25

        def group(b, u, c):
            self.assertIs(u, c.user)
            return .5 if c.crit else 0

        self.handlers['damage_bonus'] = group
        with patch.object(trial_effects, 'damage_bonus', direct):
            b, u, v = attack_pair(3541, 31663)
            u.give('增伤', 1, .25)
            u.give('额外增伤', 1, 1)
            u.give('必暴', 1)
            c = b.execute(u, 31663, True)
            self.assertTrue(c.crit)
            self.assertEqual((c.multiplier, c._formula['multiplier']), (6, 6))
            bonus = Cast(u, v, c.move, True, power=60, bonus=True)
            b.strike(bonus)
            self.assertEqual(bonus.multiplier, 2.5)

    def test_bonus_hooks_reject_negative_nonfinite_and_nonnumeric_results(self):
        for bad in (-.1, True, '1', float('nan'), float('inf')):
            self.handlers['damage_bonus'] = lambda *args: bad
            b, u, v = attack_pair(3541, 31663)
            with self.assertRaisesRegex(ValueError, '增伤'):
                b.execute(u, 31663, True)

    def test_1717_is_outgoing_attack_only_before_percent_reduction(self):
        for version in (4, 5):
            b = Battle([3586], [panel(2724)], experimental=True, rules_version=version)
            u, v = b.front(0), b.front(1)
            u.give('攻击伤害减少', 1, 80, later=True)
            v.give('减伤', 2, .5)
            self.assertEqual(b.damage(u, v, 200, '攻击'), 100)
            u.turn += 1
            self.assertEqual(b.damage(u, v, 200, '攻击'), 60 if version == 5 else 100)
            self.assertEqual(b.damage(u, v, 50, '攻击'), 0 if version == 5 else 25)
            for kind in ('固定', '百分比', '真实'):
                self.assertEqual(b.damage(u, v, 200, kind), 200)
            b.purge(u)
            self.assertEqual(b.damage(u, v, 200, '攻击'), 100)


class TrialFieldEvents(TrialListeners):
    def test_both_entries_complete_before_opening_or_switch_listeners(self):
        arrivals = []

        def record(b, u, phase):
            foe = b.enemy(u)
            self.assertIs(foe.rival, u)
            self.assertTrue(u.entries and foe.entries)
            arrivals.append((phase, u.uid, foe.uid))

        self.handlers.update(enter=lambda b, u: record(b, u, 'self'),
                             enemy_entry=lambda b, u: record(b, u, 'foe'))
        b = Battle([3541, 3022], [2724, 3577], experimental=True, host=1)
        self.assertEqual(arrivals, [('self', 2724, 3541), ('foe', 3541, 2724),
                                    ('self', 3541, 2724), ('foe', 2724, 3541)])
        arrivals.clear()
        b.step('switch:1', 'switch:1')
        self.assertEqual(arrivals, [('self', 3022, 3577), ('foe', 3577, 3022),
                                    ('self', 3577, 3022), ('foe', 3022, 3577)])
        arrivals.clear()
        b.step(24707, 26031)
        self.assertFalse(arrivals)

    def test_manual_replacement_and_expulsion_notify_once_after_field_effects(self):
        b = Battle([3541, 3022, 3577], [2724], experimental=True)
        arrivals = []
        self.handlers['enter'] = lambda b, u: arrivals.append((u.uid, u.shield))
        self.handlers['enemy_entry'] = lambda b, u: arrivals.append((u.uid, b.enemy(u).uid))
        b.party[0]['后继护盾'] = 125
        b.ko(b.front(1), b.front(0))
        b.resolve_ko()
        self.assertEqual((b.pending, arrivals), ((0,), []))
        b.step('switch:2', b.actions(1)[0])
        self.assertTrue(b.expel(b.front(0)))
        self.assertEqual(arrivals, [(3577, 125), (2724, 3577), (3022, 0), (2724, 3022)])

    def test_an_entry_listener_cannot_let_an_expired_pair_notify_twice(self):
        b = Battle([3541, 3022, 3577], [2724], experimental=True)
        arrivals = []

        def enter(game, u):
            if u.uid == 3022:
                game.switch(u.side, 2, entering=True)

        self.handlers.update(enter=enter, enemy_entry=lambda b, u: arrivals.append(b.enemy(u).uid))
        b.switch(0, 1)
        self.assertEqual(arrivals, [3577])

    def test_breaking_or_clearing_each_defense_runs_one_listener_only_while_active(self):
        b, u, v = attack_pair(3541, 31663)
        events = []
        self.handlers['shield_broken'] = lambda game, actor, kind: events.append(
            (kind, actor.shield, actor.cover))
        v.shield, v.cover = 120, 80
        self.assertEqual(b.damage(u, v, 70, '攻击'), 0)
        self.assertFalse(events)
        self.assertEqual(b.damage(u, v, 90, '攻击'), 40)
        self.assertEqual(b.damage(u, v, 120, '固定'), 40)
        self.assertEqual((b.clear_shield(v), b.clear_cover(v)), (0, 0))
        v.shield, v.cover = 25, 35
        self.assertEqual((b.clear_cover(v), b.clear_shield(v)), (35, 25))
        self.assertEqual(events, [('盾', 0, 80), ('罩', 0, 0), ('罩', 25, 0), ('盾', 0, 0)])
        b = Battle([3541, 3022], [2724], experimental=True)
        b.front(0).shield = b.front(0).cover = 100
        b.switch(0, 1)
        self.assertEqual(len(events), 4)

    def test_boost_loss_payload_is_positive_and_cannot_change_stolen_levels(self):
        b, u, v = attack_pair(3541, 31663)
        removed = []

        def receive(game, owner, changes):
            self.assertIs(owner, v)
            self.assertFalse(owner.up)
            removed.append(changes.copy())
            changes.clear()

        self.handlers['boosts_cleared'] = receive
        v.stages.update(atk=2, spa=3, spe=-1)
        self.assertEqual(b.clear_stages(v, False), {'spe': 1})
        v.give('锁强化', 1)
        self.assertFalse(b.steal(u, v))
        self.assertFalse(removed)
        b.purge(v)
        self.assertTrue(b.steal(u, v))
        self.assertEqual((u.stages['atk'], u.stages['spa']), (2, 3))
        self.assertFalse(b.clear_stages(v))
        v.stages['acc'] = 2
        self.assertEqual(b.clear_stages(v), {'acc': 2})
        self.assertEqual(removed, [{'atk': 2, 'spa': 3}, {'acc': 2}])

    def test_status_immunity_notifies_only_the_successful_defender(self):
        b, u, v = attack_pair(3541, 31663)
        events = []
        self.handlers['status_immunity'] = lambda game, owner, status: events.append((owner, status))
        v.give('免控制类异常', 1)
        v.charges['免异常'] = 1
        self.assertFalse(b.inflict(u, v, '疲惫', chance=0))
        self.assertFalse(b.inflict(u, v, '睡眠'))
        self.assertEqual(v.charges['免异常'], 1)
        self.assertFalse(b.inflict(u, v, '烧伤'))
        self.assertTrue(b.inflict(u, v, '烧伤'))
        self.assertTrue(b.inflict(v, v, '疲惫'))
        v.give('弹控', 1)
        self.assertFalse(b.inflict(u, v, '害怕'))
        self.assertIn('害怕', u.status)
        self.assertEqual(events, [(v, '睡眠'), (v, '烧伤')])

    def test_except_one_status_handles_zero_code_and_an_inactive_timer(self):
        b, u, v = attack_pair(3541, 31663)
        events = []
        self.handlers['status_immunity'] = lambda game, owner, status: events.append(status)
        v.give('例外免异常', 1, 0, later=True)
        self.assertTrue(b.inflict(u, v, '烧伤'))
        v.turn += 1
        self.assertTrue(b.inflict(u, v, '麻痹'))
        self.assertFalse(b.inflict(u, v, '中毒'))
        v.turn += 1
        self.assertTrue(b.inflict(u, v, '中毒'))
        self.assertEqual(events, ['中毒'])

    def test_except_one_and_control_immunity_remain_purgeable_and_versioned(self):
        for version in (4, 5):
            b, u, v = attack_pair(3541, 31663, version)
            v.give('例外免异常', 2, 8)
            self.assertTrue(b.inflict(u, v, '睡眠'))
            self.assertEqual(b.inflict(u, v, '麻痹'), version == 4)
            v.give('免控制类异常', 2)
            b.cleanse(v)
            self.assertEqual(b.inflict(u, v, '睡眠'), version == 4)
            self.assertTrue(b.purge(v))
            b.cleanse(v)
            self.assertTrue(b.inflict(u, v, '睡眠'))
            self.assertTrue(b.inflict(u, v, '麻痹'))

    def test_incoming_damage_after_reductions_before_shields_and_true_damage_is_read_only(self):
        b, u, v = attack_pair(3541, 31663)
        seen = []

        def reduce(game, owner, kind, amount, cast):
            self.assertIs(owner, v)
            seen.append((kind, amount, cast))
            return amount//2

        self.handlers['incoming_damage'] = reduce
        v.give('减伤', 1, .5)
        v.give('承伤上限', 1, 100)
        v.resist.update({'固定': 50, '百分比': 50})
        c = Cast(u, v, u.skills[31663], True)
        v.shield = 20
        self.assertEqual(b.damage(u, v, 400, '攻击', cast=c), 30)
        for kind in ('固定', '百分比'):
            v.cover = 20
            self.assertEqual(b.damage(u, v, 200, kind), 30)
        self.assertEqual(b.damage(u, v, 200, '真实'), 200)
        self.assertEqual(seen, [('攻击', 100, c), ('固定', 100, None), ('百分比', 100, None),
                                ('真实', 200, None)])
        events = b.ledger.report(b)['events']
        self.assertEqual([e['adjusted'] for e in events[:3]], [50, 50, 50])
        self.assertEqual(events[-1]['pending'], 200)

    def test_no_damage_listener_on_zero_immunity_bonus_or_bench(self):
        self.handlers['incoming_damage'] = lambda *args: self.fail('not eligible')
        b = Battle([3541], [3524, 2724], experimental=True)
        u, v = b.front(0), b.teams[1][1]
        b.damage(u, v, 80, '固定')
        b.switch(1, 1)
        b.damage(u, v, 0, '固定')
        v.give('免固定', 1)
        b.damage(u, v, 80, '固定')
        b.damage(u, v, 80, '攻击', cast=Cast(u, v, u.skills[31663], True, bonus=True))
        b.grant_attack_immunity(v, 1)
        b.damage(u, v, 80, '攻击', cast=Cast(u, v, u.skills[31663], True))

    def test_mirrored_damage_listeners_cannot_reenter_on_the_same_owner(self):
        b, u, v = attack_pair(3541, 31663)
        seen = []

        def retaliate(game, owner, kind, amount, cast):
            seen.append(owner.uid)
            self.assertLessEqual(len(seen), 2)
            game.damage(owner, game.enemy(owner), 10, '固定')

        self.handlers['incoming_damage'] = retaliate
        b.damage(u, v, 40, '固定')
        self.assertEqual(seen, [2724, 3541])
        self.assertEqual((u.maxhp-u.hp, v.maxhp-v.hp), (10, 50))
        self.assertFalse(any(e['residual'] for e in b.ledger.report(b)['net']))
        seen.clear()
        b.damage(v, u, 40, '固定')
        self.assertEqual(seen, [3541, 2724])

    def test_invalid_damage_listener_is_rejected_and_does_not_block_future_notifications(self):
        b = Battle([3586], [2724], experimental=True)
        u, v = b.front(0), b.front(1)
        for invalid in (-1, True, .5):
            self.handlers['incoming_damage'] = lambda *args: invalid
            with self.assertRaisesRegex(ValueError, '承伤'):
                b.damage(u, v, 120, '固定')
            self.assertNotIn('受伤监听中', v.temp)
        self.handlers['incoming_damage'] = lambda *args: 20
        self.assertEqual(b.damage(u, v, 120, '固定'), 20)
        self.assertNotIn('受伤监听中', v.temp)


class SoulEvents(unittest.TestCase):
    def setUp(self):
        self.hooks = {}

        def resolve(b, u, phase, *, allow_dead=False):
            if phase not in registry.GROUP_SOUL_PHASES:
                return
            self.assertGreaterEqual(b.rules_version, 5)
            self.assertTrue(u.trial_only and (u.hp or allow_dead))
            if phase == 'initialize':
                self.assertIn(u, b.teams[u.side])
            else:
                self.assertIs(b.front(u.side), u)
            self.assertEqual(allow_dead, phase in ('defeated_at', 'defeated', 'opponent_action_end'))
            return self.hooks.get((u.soul, phase))

        self.enterContext(patch.object(trial_souls, 'get_hook', resolve, create=True))

    def test_initialize_only_for_selected_souls_on_both_teams_before_either_entry(self):
        seen = []

        def initialize(b, u, v):
            self.assertIs(b.enemy(u), v)
            self.assertTrue(all(not p.entries for team in b.teams for p in team))
            seen.append((u.side, u.slot, u.soul))

        self.hooks[396, 'initialize'] = self.hooks[849, 'initialize'] = initialize
        b = Battle([3541, 3022, 3586], [3550, 3022, 2724], experimental=True, host=1, audit=True)
        self.assertEqual(seen, [(1, 0, 849), (1, 1, 396), (0, 1, 396)])
        self.assertEqual([(e['side'], e['slot'], e['soul']) for e in b.timeline
                          if e.get('hook') == 'initialize'], seen)
        b.switch(0, 1)
        b.switch(1, 1)
        b.trigger('initialize', b.teams[1][0])
        self.assertEqual(len(seen), 3)

    def test_use_before_move_reactions_after_pp_even_on_a_miss_or_invalid_skill(self):
        order = []

        def actor(game, owner, target, cast):
            self.assertIs(owner, cast.user)
            self.assertIs(target, cast.target)
            self.assertEqual(owner.pp[cast.id], start-1)
            self.assertFalse(cast.invalid or cast.missed)
            order.append(('soul', cast.id))

        self.hooks[1209, 'use'] = actor
        for sid, flag in ((31114, 'missed'), (31116, 'invalid'), (25665, 'attribute')):
            b = Battle([3437], [panel(3056)], experimental=True, audit=True, seed=1)
            u, v = b.front(0), b.front(1)
            start = u.pp[sid]
            if flag == 'missed':
                u.skills[sid] = replace(u.skills[sid], accuracy=0)
            u.charges['技能无效'] = int(flag == 'invalid')
            with patch('pvp.move_rules.on_use', side_effect=lambda b, c: order.append(('move', c.id))), \
                    patch.object(trial_effects, 'on_use', create=True,
                                 side_effect=lambda b, c: order.append(('skill', c.id))):
                c = b.execute(u, sid, True)
            self.assertEqual((c.invalid, c.missed), (flag == 'invalid', flag == 'missed'))
            self.assertEqual(order, [('soul', sid), ('move', sid), ('skill', sid)])
            order.clear()

    def test_use_stops_the_cast_if_either_participant_falls_or_reenters(self):
        for side in (0, 1):
            for mode in ('ko', 'return'):
                b = Battle([3437, 4422], [2724, 3022], experimental=True)
                u = b.front(0)

                def react(game, owner, target, c):
                    if mode == 'ko':
                        game.ko(game.front(1-side), game.front(side))
                    else:
                        game.switch(side, 1)
                        game.switch(side, 0)

                self.hooks[1209, 'use'] = react
                with patch('pvp.move_rules.on_use') as move:
                    c = b.execute(u, 31116, True)
                self.assertTrue(c.invalid)
                self.assertEqual((u.uses[31116], c.damage), (1, 0))
                move.assert_not_called()

    def test_use_skips_non_skill_actions_and_supplementary_attacks(self):
        self.hooks[1209, 'use'] = lambda *args: self.fail('not an ordinary use')
        b = Battle([3437, 4422], [2724, 3022], experimental=True)
        u, v = b.front(0), b.front(1)
        u.pp[31116] = 0
        self.assertIsNone(b.execute(u, 31116, True))
        u.give('停动', 1)
        self.assertIsNone(b.execute(u, 31114, True))
        b.strike(Cast(u, v, u.skills[31116], True, bonus=True, power=10))
        b.step('switch:1', 'switch:1')

    def test_blocks_status_after_reflection_before_ordinary_and_team_immunity_charges(self):
        seen = []

        def protect(b, u, v, status):
            seen.append(status)
            return status == '麻痹'

        self.hooks[2093, 'blocks_status'] = protect
        b = Battle([3056], [3407], experimental=True)
        u, v = b.front(0), b.front(1)
        v.charges['免异常'] = v.charges['免异常吸取'] = 1
        b.party[1]['免异常次数'] = 1
        v.give('弹控', 1)
        self.assertFalse(b.inflict(u, v, '麻痹'))
        del v.effects['弹控']
        self.assertFalse(b.inflict(u, v, '麻痹', chance=0))
        self.assertEqual(seen, [])
        with patch.object(trial_effects, 'events', create=True) as events:
            self.assertFalse(b.inflict(u, v, '麻痹'))
            events.assert_called_once_with(b, v, 'status_immunity', '麻痹')
        self.assertEqual((v.charges['免异常'], b.party[1]['免异常次数'], v.charges['免异常吸取']), (1, 1, 1))
        self.assertFalse(b.inflict(u, v, '烧伤'))
        self.assertEqual((seen, v.charges['免异常']), (['麻痹', '烧伤'], 0))

    def test_reflect_extra_before_immunity_only_once_even_if_both_can_return_it(self):
        seen = []

        def reflect(b, owner, other, kind):
            seen.append((owner, other, kind))
            return kind == '固定'

        self.hooks[574, 'reflect_extra_damage'] = reflect
        b = Battle([2987], [2987], experimental=True, audit=True)
        u, v = b.front(0), b.front(1)
        v.give('免固定', 1)
        u.cover = 10
        self.assertEqual(b.damage(u, v, 100, '固定'), 0)
        self.assertEqual((u.hp, v.hp, u.cover), (u.maxhp-90, v.maxhp, 0))
        self.assertEqual(seen, [(v, u, '固定')])
        trace = b.ledger.report(b)
        self.assertEqual([(e['parent'], e['raw'], e['loss']) for e in trace['events']],
                         [(None, 100, 0), (1, 100, 90)])
        self.assertFalse(any(e['residual'] for e in trace['net']))
        self.assertEqual(b.damage(u, v, 60, '百分比'), 60)
        self.assertEqual(seen[-1], (v, u, '百分比'))

    def test_reflect_extra_excludes_other_sources_converted_true_and_silent_packets(self):
        self.hooks[574, 'reflect_extra_damage'] = lambda *args: self.fail('not a reflectable packet')
        b = Battle([3311, 4422], [2987, 2724], experimental=True)
        u, v = b.front(0), b.front(1)
        b.damage(v, v, 10, '固定')
        b.damage(b.teams[0][1], v, 10, '固定')
        b.damage(u, v, 10, '固定', reflected=True)
        b.damage(u, v, 10, '百分比', cast=Cast(u, v, next(iter(u.skills.values())), True, bonus=True))
        u.element = '神灵'
        b.damage(u, v, 10, '固定')

    def test_lethal_only_after_shields_cover_and_sharing_including_true_damage(self):
        seen = []

        def save(b, owner, other, kind, amount, c):
            seen.append((kind, amount, owner.hp, c))
            return owner.hp-1

        self.hooks[128, 'lethal_damage'] = save
        for kind in ('攻击', '固定', '百分比', '真实'):
            b = Battle([3056], [panel(2724, 100)], experimental=True, audit=True)
            u, v = b.front(0), b.front(1)
            c = Cast(u, v, u.skills[19368], True) if kind == '攻击' else None
            v.shield = v.cover = 50
            self.assertEqual(b.damage(u, v, 99 if kind == '真实' else 149, kind, cast=c), 99)
            self.assertFalse(seen)
            b.set_hp(v, 100, '重置')
            v.shield = v.cover = 50
            with patch('pvp.passives.share_damage', side_effect=lambda b, v, n, e: n-20):
                self.assertEqual(b.damage(u, v, 100 if kind == '真实' else 170, kind, cast=c), 99)
            self.assertEqual(seen, [(kind, 100, 100, c)])
            self.assertEqual(v.hp, 1)
            event = b.ledger.report(b)['events'][-1]
            self.assertEqual((event['pending'], event['loss'], event['prevented']), (99, 99, 1))
            self.assertEqual(b.damage(u, v, 1, kind, cast=c), 0)
            self.assertEqual(v.hp, 1)
            self.assertEqual(len(seen), 2)
            seen.clear()

    def test_lethal_skips_bench_bonus_direct_assignment_and_ko(self):
        self.hooks[128, 'lethal_damage'] = lambda *args: self.fail('not eligible')
        b = Battle([3056], [4422, 2724], experimental=True)
        u, v = b.front(0), b.teams[1][1]
        b.damage(u, v, v.maxhp, '固定')
        b.set_hp(v, v.maxhp, '重置')
        b.switch(1, 1)
        self.assertEqual(b.damage(u, v, v.hp, '攻击', cast=Cast(u, v, u.skills[19368], True,
                                                               bonus=True)), v.maxhp)
        b.set_hp(v, 1, '重置')
        b.set_hp(v, 0, '扣除体力')
        b.set_hp(v, 1, '重置')
        b.ko(u, v)
        self.assertEqual(v.hp, 0)

    def test_lethal_rejects_negative_inflated_or_non_integer_results(self):
        for value in (-1, 101, 1.0, True):
            b = Battle([3056], [panel(3467, 100)], experimental=True)
            self.hooks[782, 'lethal_damage'] = lambda *args: value
            with self.assertRaisesRegex(ValueError, '致死'):
                b.damage(b.front(0), b.front(1), 100, '真实')

    def test_none_or_an_older_ruleset_cannot_change_a_lethal_packet(self):
        for version in range(1, 6):
            b = Battle([3056], [panel(3467, 100)], rules_version=version, experimental=True)
            self.hooks[782, 'lethal_damage'] = lambda *args: None
            self.assertEqual(b.damage(b.front(0), b.front(1), 110, '真实'), 100)

    def test_death_grants_only_the_selected_successor_two_actual_uses(self):
        def grant(b, u, v):
            self.assertTrue(u.out and not u.hp)
            self.assertTrue(b.grant_successor_boost(u, 2, 2, 2))

        self.hooks[707, 'defeated'] = grant
        for slot, attack, attr in ((1, 31894, 26056), (2, 31663, 29016)):
            b = Battle([3389, 3586, 3541], [panel(2724)], experimental=True)
            b.ko(b.front(1), b.front(0))
            b.resolve_ko()
            self.assertEqual(b.pending, (0,))
            b.step('switch:'+str(slot), b.actions(1)[0])
            u = b.front(0)
            self.assertEqual(b.priority(0, attack), u.skills[attack].priority+2)
            self.assertEqual(b.priority(0, attr), u.skills[attr].priority+2)
            u.status['束缚'] = u.turn+1
            self.assertEqual(b.priority(0, attack), 0)
            u.status.clear()
            u.status['睡眠'] = u.turn+1
            self.assertIsNone(b.execute(u, attack, True))
            u.status.clear()
            u.pp[attack] = 0
            self.assertIsNone(b.execute(u, attack, True))
            u.pp[attack] = 3
            self.assertEqual(b.execute(u, attack, True).multiplier, 2)
            self.assertEqual(b.priority(0, attr), u.skills[attr].priority+2)
            u.charges['技能无效'] = 1
            self.assertTrue(b.execute(u, attr, True).invalid)
            self.assertEqual(b.priority(0, attack), u.skills[attack].priority)
            self.assertEqual(b.execute(u, attack, True).multiplier, 1)
            self.assertFalse(b.teams[0][3-slot].charges['后继技能强化'])

    def test_successor_multi_hit_is_one_use_and_switch_ends_the_benefit(self):
        self.hooks[707, 'defeated'] = lambda b, u, v: b.grant_successor_boost(u, 2, 2, 2)
        b = Battle([3389, 4422, 3541], [panel(2724, 50000)], experimental=True, audit=True)
        b.ko(b.front(1), b.front(0))
        b.resolve_ko()
        b.step('switch:1', b.actions(1)[0])
        branch = fork(b, 9)
        branch.execute(branch.front(0), 36147, True)
        self.assertEqual(branch.front(0).charges['后继技能强化'], 1)
        self.assertEqual(b.front(0).charges['后继技能强化'], 2)
        c = b.execute(b.front(0), 36147, True)
        hits = [e for e in b.ledger.report(b)['events'] if e['kind'] == '攻击']
        self.assertEqual((c.hits, b.priority(0, 36147)), (14, 2))
        self.assertEqual([(e['formula']['hits'], e['formula']['multiplier']) for e in hits], [(14, 2)])
        b.switch(0, 2)
        self.assertEqual(b.priority(0, 31663), 0)
        b.switch(0, 1)
        self.assertEqual(b.priority(0, 36147), 0)
        self.assertEqual(b.execute(b.front(0), 36147, True).multiplier, 1)

    def test_successor_grant_rejects_live_bench_old_rules_and_blocked_wishes(self):
        def reject(*args):
            self.fail('blocked death reached the trial hook')

        self.hooks[707, 'defeated'] = reject
        for version, block in ((1, None), (2, None), (3, None), (4, None), (5, '消逝'), (5, '不触发遗愿')):
            b = Battle([3389, 3022], [3586], experimental=True, rules_version=version)
            u, bench = b.teams[0]
            self.assertFalse(b.grant_successor_boost(u, 2, 2, 2))
            self.assertFalse(b.grant_successor_boost(bench, 2, 2, 2))
            if block:
                (u.memory if block == '消逝' else u.temp)[block] = 1
            b.ko(b.front(1), u)
            for args in ((True, 2, 2), (0, 2, 2), (2, -1, 2), (2, 2, 1)):
                self.assertFalse(b.grant_successor_boost(u, *args))
            b.resolve_ko()
            self.assertEqual(b.priority(0, 19229), 0)

    def test_opposing_action_end_after_skill_effects_precedes_interruption(self):
        b = Battle([3541], [3532], experimental=True, audit=True)
        u, v = b.front(0), b.front(1)
        u.give('先制', 1, 10)
        order = []

        def act(actor, mid, first):
            order.append(('act', actor.uid))
            if first:
                b.ko(actor, v)

        def revive(game, owner, actor):
            self.assertEqual((owner, actor, owner.hp, game.phase), (v, u, 0, '行动结束'))
            order.append(('restore', owner.uid))
            game.set_hp(owner, owner.maxhp, '重置')

        self.hooks[841, 'opponent_action_end'] = revive
        with patch.object(b, 'execute', act), patch.object(
                trial_effects, 'action_end', create=True,
                side_effect=lambda game, actor, foe: order.append(('end', actor.uid))):
            b.step(31663, 25916)
        self.assertEqual(order, [('act', 3541), ('end', 3541), ('restore', 3532),
                                 ('act', 3532), ('end', 3532)])
        self.assertEqual((b.done, b.turn), (False, 2))
        self.assertFalse(any(e['residual'] for e in b.ledger.report(b)['net']))

    def test_reflected_status_can_be_immune_but_cannot_bounce_again(self):
        calls = []

        def reflect(game, owner, foe, status):
            self.assertIs(foe, game.enemy(owner))
            calls.append((owner.side, status))
            return True

        self.hooks[841, 'reflect_status'] = reflect
        b = Battle([3532], [3532], experimental=True)
        u, v = b.front(0), b.front(1)
        state = b.rng.getstate()
        self.assertFalse(b.inflict(u, v, '睡眠', 3))
        self.assertEqual(calls, [(1, '睡眠'), (0, '睡眠')])
        self.assertFalse(u.status or v.status)
        self.assertEqual((u.attempts, v.attempts), ([('睡眠', 3)], []))
        self.assertEqual(state, b.rng.getstate())

    def test_reflection_after_attempt_probability_and_existing_reflection_charges(self):
        calls = []
        self.hooks[841, 'reflect_status'] = lambda b, u, v, key: calls.append(key) or False
        b = Battle([2724], [3532], experimental=True)
        u, v = b.front(0), b.front(1)
        self.assertFalse(b.inflict(u, v, '麻痹', chance=0))
        v.charges['反弹异常'] = 1
        self.assertFalse(b.inflict(u, v, '麻痹'))
        self.assertIn('麻痹', u.status)
        self.assertTrue(b.inflict(v, v, '烧伤'))
        self.assertTrue(b.inflict(u, v, '疲惫'))
        self.assertEqual(calls, ['疲惫'])

    def test_fixed_and_percentage_reductions_after_resistance_before_cover(self):
        records = []

        def reduce(game, owner, foe, kind, amount):
            records.append(('before', owner, foe, kind, amount, owner.cover))
            return amount//2

        def respond(game, owner, foe, kind, loss):
            records.append(('after', owner, foe, kind, loss, owner.cover))

        for soul, kind in ((2052, '固定'), (2101, '百分比')):
            self.hooks[soul, 'before_extra_damage'] = reduce
            self.hooks[soul, 'after_extra_damage'] = respond
            b = Battle([2724], [panel(4866, soul=soul, resist={kind: 25})], experimental=True, audit=True)
            u, v = b.front(0), b.front(1)
            v.cover = 50
            v.give('减粉', 1, .5)
            self.assertEqual(b.damage(u, v, 800, kind), 100)
            self.assertEqual(records, [('before', v, u, kind, 300, 50), ('after', v, u, kind, 100, 0)])
            records.clear()
            hit = b.ledger.report(b)['events'][-1]
            self.assertEqual((hit['raw'], hit['adjusted'], hit['cover'], hit['loss']), (800, 150, 50, 100))

    def test_after_extra_requires_a_surviving_front_and_real_loss(self):
        records = []
        self.hooks[2101, 'after_extra_damage'] = lambda b, u, v, kind, loss: records.append((kind, loss))
        b = Battle([2724], [4866, 3586], experimental=True)
        u, v = b.front(0), b.front(1)
        v.cover = 30
        self.assertEqual(b.damage(u, v, 30, '固定'), 0)
        v.charges['转化'] = 1
        self.assertEqual(b.damage(u, v, 20, '百分比'), 0)
        for kind in ('攻击', '真实'):
            self.assertEqual(b.damage(u, v, 20, kind), 20)
        self.assertEqual(b.damage(u, v, 0, '固定'), 0)
        self.assertEqual(b.damage(u, v, 20, '固定', cast=Cast(u, v, u.skills[12011], True, bonus=True)), 20)
        b.switch(1, 1)
        b.damage(u, v, 20, '固定')
        b.switch(1, 0)
        self.assertEqual(b.damage(u, v, 20, '固定'), 20)
        b.damage(u, v, v.hp, '百分比')
        self.assertEqual(records, [('固定', 20)])

    def test_extra_reduction_never_sees_converted_true_damage_or_earlier_immunity(self):
        records = []
        self.hooks[2101, 'before_extra_damage'] = lambda b, u, v, kind, n: records.append(n) or 0
        b = Battle([3311], [4866], experimental=True)
        u, v = b.front(0), b.front(1)
        v.give('免固定', 1)
        self.assertEqual(b.damage(u, v, 20, '固定'), 0)
        self.assertEqual(b.damage(u, v, 30, '百分比'), 0)
        u.element = '神灵'
        self.assertEqual(b.damage(u, v, 40, '固定'), 40)
        self.assertEqual(records, [30])

    def test_extra_reduction_rejects_invalid_return_values(self):
        b = Battle([3586], [4866], experimental=True)
        for invalid in (True, -1, 1.5, 121):
            self.hooks[2101, 'before_extra_damage'] = lambda *args: invalid
            with self.assertRaisesRegex(ValueError, '魂印减伤'):
                b.damage(b.front(0), b.front(1), 120, '百分比')

    def test_nested_extra_reactions_use_actual_damage_and_keep_ledger_balanced(self):
        def drain_once(game, owner, foe, kind, loss):
            if not owner.temp['命中反击']:
                owner.temp['命中反击'] = 1
                game.drain(owner, foe, loss)

        self.hooks[2101, 'after_extra_damage'] = drain_once
        b = Battle([4866], [4866], experimental=True, audit=True)
        u, v = b.front(0), b.front(1)
        self.assertEqual(b.damage(u, v, 120, '固定'), 120)
        report = b.ledger.report(b)
        self.assertEqual([e['kind'] for e in report['events']], ['固定', '百分比', '百分比', '恢复', '恢复'])
        self.assertEqual((u.hp, v.hp), (u.maxhp, v.maxhp-120))
        self.assertFalse(any(e['residual'] for e in report['net']))

    def test_unavailable_hooks_and_ordinary_owners_have_no_side_effects(self):
        b = Battle([3532], [4866], experimental=True)
        with patch.object(trial_souls, 'get_hook', None):
            self.assertEqual(b.damage(b.front(0), b.front(1), 40, '固定'), 40)
            self.assertTrue(b.inflict(b.front(1), b.front(0), '睡眠'))
        for uid, version in ((3586, 5), (4866, 1), (4866, 2), (4866, 3), (4866, 4)):
            b = Battle([uid], [uid], rules_version=version, experimental=True)
            b.action_end(b.front(0))
            b.damage(b.front(0), b.front(1), 40, '固定')
            b.inflict(b.front(0), b.front(1), '睡眠')
