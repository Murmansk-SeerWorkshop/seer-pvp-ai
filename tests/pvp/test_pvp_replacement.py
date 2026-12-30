"""Replacement is a decision between turns, never a free attack or an extra tick."""
import unittest
from tests.pvp import finish_replacement
from unittest.mock import patch

from pvp import Battle, trial_effects
from pvp.session import Match, outcome, describe
from pvp.snapshot import fork


def sacrifice():
    return Match([4950, 4766, 4422],
                 [dict(uid=4510, panel={'hp': 1600}), 3432, 3586], seed=42)


class TrialBoundaries(unittest.TestCase):
    """Action and departure boundaries for trial field effects (glossary 426)."""

    def setUp(self):
        self.ends = []
        self.exits = []

        def ended(b, u, v):
            self.assertIs(u, b.front(u.side))
            self.assertIs(v, b.enemy(u))
            self.assertTrue(u.hp)
            self.ends.append((u.uid, v.uid, b.phase))

        def left(b, u, v, *, reason):
            self.assertIs(u, b.front(u.side))
            self.assertIs(v, b.enemy(u))
            self.exits.append((u.uid, v.uid, reason, u.value('先制')))

        self.enterContext(patch.multiple(trial_effects, create=True, action_end=ended, leave=left))

    def test_switches_finish_departures_before_both_arrivals_and_only_new_owners_act(self):
        b = Battle([4861, 2724], [3577, 3022], experimental=True)
        b.front(0).give('先制', 1, 3)
        b.front(1).give('先制', 1, 2)
        b.step('switch:1', 'switch:1')
        self.assertEqual(self.exits, [(3577, 4861, '主动', 2), (4861, 3577, '主动', 3)])
        self.assertEqual(self.ends, [(3022, 2724, '行动结束'), (2724, 3022, '行动结束')])
        self.assertFalse(b.teams[0][0].value('先制'))

    def test_expulsion_is_distinct_and_stale_owners_do_not_receive_action_end(self):
        b = Battle([4861, 3577], [3586], experimental=True)
        old = b.front(0)
        old.give('先制', 1, 4)
        self.assertTrue(b.expel(old))
        b.action_end(old)
        self.assertEqual(self.exits, [(4861, 3586, '驱逐', 4)])
        self.assertEqual(self.ends, [])
        b.action_end(b.front(0))
        self.assertEqual(self.ends, [(3577, 3586, b.phase)])

    def test_action_end_rechecks_survival_and_active_owner_after_field_rules(self):
        for active in (True, False):
            b = Battle([4861, 2724], [3586], experimental=True)
            u = b.front(0)
            action = (lambda game, actor: game.sacrifice(actor)) if active else (
                lambda game, actor: game.switch(actor.side, 1))
            with patch('pvp.field_rules.action_end', side_effect=action):
                b.action_end(u)
        self.assertEqual(self.ends, [])

    def test_first_action_end_damage_interrupts_and_manual_replacement_never_ticks_again(self):
        b = Battle([4861], [dict(uid=2724, panel={'hp': 399}), 3577, 3022],
                   experimental=True, audit=True)
        u, v = b.front(0), b.front(1)
        v.effects.pop('幻影留命', None)  # Isolate the KO window from soul 128.
        u.give('先制', 1, 10)
        actions = []

        def twice(game, actor, foe):
            actions.append((actor, foe, game.phase))
            for _ in range(2):
                game.damage(actor, foe, 200, '真实')

        with patch.object(trial_effects, 'action_end', twice):
            b.step(29242, 23977)
            self.assertEqual(b.pending, (1,))
            self.assertEqual([e['net_loss'] for e in b.ledger.report(b)['events']], [200, 199])
            self.assertEqual(self.exits, [(2724, 4861, '阵亡', 0)])
            b.step(b.actions(0)[0], 'switch:1')
        self.assertEqual(actions, [(u, v, '行动结束')])
        self.assertEqual(len(self.exits), 1)
        self.assertEqual((b.turn, b.front(1).uid), (2, 3577))

    def test_ko_cleanup_occurs_once_with_or_without_a_replacement_even_if_last_wish_blocked(self):
        for reserve in ([], [2724]):
            b = Battle([4861, *reserve], [3586], experimental=True)
            u = b.front(0)
            u.temp['不触发遗愿'] = 1
            b.ko(b.front(1), u)
            b.resolve_ko()
            b.resolve_ko()
            self.assertEqual(b.done, not reserve)
        self.assertEqual(self.exits, [(4861, 3586, '阵亡', 0)]*2)

    def test_sacrifice_and_new_entry_death_have_separate_reasons(self):
        b = Battle([4861, 2724, 3577], [3586], experimental=True)
        b.sacrifice(b.front(0))
        b.resolve_ko()
        self.assertEqual(self.exits, [(4861, 3586, '献祭', 0)])
        enter = b._bind_entry

        def lethal(unit):
            enter(unit)
            if unit.uid == 2724:
                b.ko(b.enemy(unit), unit)

        with patch.object(b, '_bind_entry', lethal):
            b.step('switch:1', b.actions(1)[0])
        finish_replacement(b)
        self.assertEqual(self.exits[1:], [(2724, 3586, '阵亡', 0)])
        self.assertEqual((b.front(0).uid, self.ends), (3577, []))

    def test_no_hooks_on_standard_or_historical_owners_and_missing_module_is_safe(self):
        for version in range(1, 6):
            b = Battle([4861 if version < 5 else 3586, 3022], [3311], experimental=True,
                       rules_version=version)
            b.action_end(b.front(0))
            b.switch(0, 1)
        self.assertEqual((self.ends, self.exits), ([], []))
        with patch.multiple(trial_effects, leave=None, action_end=None):
            b.action_end(b.front(0))
            self.assertTrue(b.expel(b.front(0)))


class Displacement(unittest.TestCase):
    def test_invalid_expel_never_chooses_a_replacement_or_spends_randomness(self):
        # Glossaries 189 and 402. Only the living front can be displaced.
        for case in ('bench', 'dead', 'alone', 'pending', 'done'):
            with self.subTest(case=case):
                b = Battle([4422, 3432, 3586], [3586, 4422, 3432], audit=True)
                u, spare, last = b.teams[0]
                if case == 'alone':
                    spare.hp = last.hp = 0
                if case == 'dead':
                    u.hp = 0
                if case == 'pending':
                    b.front(1).hp = 0
                    b.resolve_ko()
                if case == 'done':
                    b.done = True
                before = b.snapshot(), b.rng.getstate(), b.log[:]
                self.assertFalse(b.expel(spare if case == 'bench' else u))
                self.assertEqual((b.snapshot(), b.rng.getstate(), b.log), before)

    def test_forced_switch_does_not_recharge_the_replacements_copy_of_the_move(self):
        # Inject expulsion between actions. Both owners know 暮色华章.
        for version, pp in [(2, 5), (3, 1)]:
            with self.subTest(version=version):
                b = Battle([2724], [4532, 4502], experimental=True, limit=1, rules_version=version)
                old, new = b.teams[1]
                new.pp[36571] = 1
                b.front(0).give('先制', 1, 10)

                def displace(u, mid, first):
                    self.assertTrue(b.expel(old))
                    new.status['超频'] = 3
                    # The opposing periodic clock still advances at this boundary.
                    u.status['流血'] = 2

                hp = b.front(0).hp
                with patch.object(b, 'execute', side_effect=displace) as execute:
                    b.step(23977, 36571)
                execute.assert_called_once()
                self.assertIs(b.front(1), new)
                self.assertEqual((new.pp[36571], b.front(0).hp), (pp, hp-80))

    def test_forced_return_cannot_restore_pre_exit_choice_or_verdict(self):
        # Survive the extra fixed hit from 1745 before attempting expulsion.
        lead = dict(uid=4532, panel={'hp': 3500})
        b = Battle([lead, 4502], [lead, 4502], experimental=True, limit=1)
        left, right = b.front(0), b.front(1)
        left.give('先制', 1, 10)
        left.give('必中', 1)
        right.pp[36571] = 1
        execute = b.execute

        def return_both(u, mid, first):
            self.assertIs(u, left)
            cast = execute(u, mid, first)
            for owner in (left, right):
                self.assertTrue(b.expel(owner))
                self.assertTrue(b.expel(b.front(owner.side)))
            right.status['超频'] = 3
            return cast

        with patch.object(b, 'execute', side_effect=return_both), \
                patch.object(trial_effects, 'verdict', create=True) as verdict:
            b.step(36571, 36571)
        self.assertEqual((left.entries, right.entries, right.pp[36571]), (2, 2, 1))
        verdict.assert_not_called()

    def test_only_living_front_is_a_trial_turn_end_owner_after_expulsion(self):
        b = Battle([4532, 4502, 2724], [3586], experimental=True)
        u, dead, spare = b.teams[0]
        dead.hp = 0
        u.give('禁换', 1)
        self.assertNotIn('switch:2', b.actions(0))
        self.assertTrue(b.expel(u))
        self.assertIsNone(u.rival)
        self.assertIs(b.front(1).rival, spare)
        with patch.object(trial_effects, 'turn_end', create=True) as end:
            b.end_phase()
        end.assert_called_once_with(b, spare, b.front(1))

    def test_sacrifice_and_revival_do_not_count_as_a_ko(self):
        for uid, hp, move in [(4510, 5000, 28318), (2724, 1, 23977)]:
            with self.subTest(uid=uid):
                b = Battle([3541], [dict(uid=uid, panel={'hp': hp}), 3586, 3432], experimental=True)
                u, v = b.front(0), b.front(1)
                u.give('先制', 1, 10)
                if uid == 2724:
                    v.give('堕世', 1)
                seen = []

                def verdict(b, c, ko):
                    if c.user is u:
                        seen.append((c.target, c.id, ko))

                with patch.object(trial_effects, 'verdict', verdict, create=True):
                    b.step(38372, move)
                self.assertEqual(seen, [(v, 38372, False)])
                self.assertEqual((v.hp, b.pending), (0, (1,)) if uid == 4510 else (1, ()))

    def test_leader_and_reserve_have_two_separate_falls_but_one_ko(self):
        # Glossaries 579–581. No team replacement when only the leader falls.
        b = Battle([3541], [dict(uid=4950, panel={'hp': 1}), 2724, 3577],
                   experimental=True, audit=True)
        u, v = b.front(0), b.front(1)
        v.reserve.pp[38567] = 2
        seen = []

        def verdict(b, c, ko):
            seen.append((b.phase, c.target.lead, ko))

        with patch.object(trial_effects, 'verdict', verdict, create=True):
            for role in ('钺', '御'):
                u.give('先制', 1, 10)
                b.step(38372, 38568)
                report = b.ledger.report(b)
                self.assertFalse(any(h['residual'] for h in report['net']))
                self.assertEqual([h['role'] for h in report['net'] if h['net_loss']], [role])
                if role == '钺':
                    self.assertEqual((v.lead, v.hp, v.pp[38567], v.entries), ('御', 1, 2, 1))
                    self.assertFalse(b.pending)
            self.assertEqual(b.pending, (1,))
            b.step(b.actions(0)[0], 'switch:2')
        self.assertEqual(seen, [('击败判定', '钺', False), ('击败判定', '御', True)])
        self.assertEqual(b.front(1).uid, 3577)


class NextEntryHealth(unittest.TestCase):
    key = '后继体力上限削减'

    def test_883_caps_once_on_the_marked_side_of_a_double_switch(self):
        b = Battle([3022, 2724], [3586, dict(uid=4950, panel={'hp': 1001})],
                   experimental=True, audit=True)
        v, incoming = b.teams[1]
        other = b.teams[0][1]
        before = v.maxhp, other.maxhp
        self.assertTrue(b.reduce_next_entry_hp(v, 13, 52))
        saved = b.snapshot()
        self.assertTrue(b.reduce_next_entry_hp(v, 20, 40))
        self.assertTrue(b.reduce_next_entry_hp(v, 20, 40))
        self.assertFalse(b.reduce_next_entry_hp(v, 10, 30))
        self.assertEqual(b.party[1][self.key], 40)
        self.assertEqual(incoming.maxhp, 1001)
        b.step('switch:1', 'switch:1')
        self.assertEqual(saved['party'][1][self.key], 13)
        self.assertNotIn(self.key, b.party[1])
        self.assertEqual((v.maxhp, other.maxhp), before)
        self.assertEqual((incoming.maxhp, incoming.hp, incoming.reserve.hp), (600, 600, 600))
        report = b.ledger.report(b)
        self.assertCountEqual([(e['target']['role'], e['max_before'], e['max_after'], e['net_loss'])
                               for e in report['events'] if e['reason'] == self.key],
                              [('御', 1001, 600, 401), ('钺', 1001, 600, 401)])
        self.assertFalse(any(h['residual'] for h in report['net']))

    def test_883_created_by_first_entry_during_double_switch_waits_for_next_switch(self):
        team = [dict(uid=uid, panel={'hp': 1001}) for uid in (3586, 2724)]
        b = Battle([4288, 3022], team, host=1, experimental=True)
        old, incoming = b.teams[1]
        b.reduce_next_entry_hp(old, 20, 40)
        trigger = b.trigger

        def mark_on_entry(phase, u, *args):
            if phase == 'enter' and u.side == 0:
                self.assertIs(u.rival, incoming)
                self.assertTrue(b.reduce_next_entry_hp(u.rival, 13, 52))
            return trigger(phase, u, *args)

        with patch.object(b, 'trigger', mark_on_entry):
            b.step('switch:1', 'switch:1')
        self.assertEqual((incoming.maxhp, b.party[1].get(self.key)), (800, 13))
        b.switch(1, 0)
        self.assertEqual(old.maxhp, 870)
        self.assertNotIn(self.key, b.party[1])

    def test_883_follows_prayer_and_dragon_cap_before_entry_damage(self):
        b = Battle([4288], [3586, dict(uid=2724, panel={'hp': 2003})],
                   experimental=True, audit=True)
        v, incoming = b.teams[1]
        b.set_hp(incoming, 1200, '消耗')
        v.marks['星祈'] = 500
        v.memory['荒古之慑'] = 1
        b.party[1]['龙神惩戒'] = 1
        b.reduce_next_entry_hp(v, 20, 40)
        b.switch(1, 1)
        # 2003 → 1802 → 1441. The 9% floor now deals 129.
        events = b.ledger.report(b)['events']
        self.assertEqual([(e['reason'] or e['kind'], e['after']) for e in events[1:]],
                         [('恢复', 1700), ('龙神惩戒', 1700), (self.key, 1441), ('固定', 1312)])

    def test_883_survives_reserve_takeover_until_auto_or_chosen_replacement(self):
        for manual in (False, True):
            with self.subTest(manual=manual):
                team = [4950, dict(uid=2724, panel={'hp': 1001})] + ([3586] if manual else [])
                b = Battle([3022], team, experimental=True)
                u, v = b.front(0), b.front(1)
                b.teams[1][1].hp = 500  # Reducing a cap must never heal an injured reserve.
                hp = v.maxhp
                for role in ('钺', '御'):
                    self.assertEqual(v.lead, role)
                    b.ko(u, v)
                    self.assertTrue(b.reduce_next_entry_hp(v, 13, 52))
                    b.resolve_ko()
                    if role == '钺':
                        self.assertEqual((v.hp, v.maxhp, b.party[1][self.key]), (hp, hp, 13))
                if manual:
                    self.assertEqual(b.pending, (1,))
                    self.assertEqual(b.party[1][self.key], 26)
                    b.step(b.actions(0)[0], 'switch:1')
                else:
                    finish_replacement(b)
                incoming = b.front(1)
                self.assertEqual((incoming.uid, incoming.maxhp, incoming.hp), (2724, 740, 500))
                self.assertNotIn(self.key, b.party[1])

    def test_883_expulsion_clamps_at_one_and_consumes_the_mark(self):
        b = Battle([3022], [3586, dict(uid=2724, panel={'hp': 2})], experimental=True)
        v, incoming = b.teams[1]
        hp = v.maxhp
        for _ in range(4):
            self.assertTrue(b.reduce_next_entry_hp(v, 13, 52))
        self.assertFalse(b.reduce_next_entry_hp(v, 13, 52))
        self.assertTrue(b.expel(v))
        self.assertEqual((incoming.hp, incoming.maxhp), (1, 1))
        self.assertTrue(b.expel(incoming))
        self.assertEqual(v.maxhp, hp)

    def test_883_rejects_old_rules_wrong_targets_and_invalid_percentages(self):
        for version in (1, 2, 3, 4):
            old = Battle([3022], [3586], experimental=True, rules_version=version)
            self.assertFalse(old.reduce_next_entry_hp(old.front(1), 13, 52))
            self.assertNotIn(self.key, old.party[1])
        b = Battle([3022], [3586, 2724], experimental=True)
        v, spare = b.teams[1]
        before = b.snapshot(), b.rng.getstate()
        for bad in (True, 1.5, 0, 101):
            self.assertFalse(b.reduce_next_entry_hp(v, bad, 52))
            self.assertFalse(b.reduce_next_entry_hp(v, 13, bad))
        for target in (spare, old.front(1)):
            self.assertFalse(b.reduce_next_entry_hp(target, 13, 52))
        self.assertEqual((b.snapshot(), b.rng.getstate()), before)
        b.done = True
        self.assertFalse(b.reduce_next_entry_hp(v, 13, 52))
        self.assertNotIn(self.key, b.party[1])


class KnockoutEntryEffects(unittest.TestCase):
    cap = '后继削减分母'
    drain = '后继吸取分母'

    def test_67_and_840_require_a_real_fall_in_this_battle_under_rules_5(self):
        for version in (1, 2, 3, 4):
            old = Battle([4186], [2724, 3022], experimental=True, rules_version=version)
            v = old.front(1)
            old.ko(old.front(0), v)
            self.assertFalse(old.reduce_next_entry_hp_fraction(v, 3))
            self.assertFalse(old.drain_next_entry(v, 2))
            old.party[1].update(后继削减分母=3, 后继吸取分母=2)
            incoming = old.teams[1][1]
            hp = incoming.maxhp
            old.resolve_ko()
            self.assertEqual((incoming.hp, incoming.maxhp), (hp, hp))

        b = Battle([4186], [4950, 2724, 3022], experimental=True)
        u = b.front(0)
        v, bench, _ = b.teams[1]
        bench.hp = 0
        grants = b.reduce_next_entry_hp_fraction, b.drain_next_entry
        for grant in grants:
            for target in (v, bench, old.teams[1][0]):
                self.assertFalse(grant(target, 2))
        b.ko(u, v)
        for grant in grants:
            self.assertFalse(grant(v, 2))  # The other body is still alive.
        b.resolve_ko()
        b.sacrifice(v)
        for grant in grants:
            self.assertFalse(grant(v, 2))
        self.assertNotIn(self.cap, b.party[1])
        self.assertNotIn(self.drain, b.party[1])

    def test_67_and_840_keep_the_stronger_fraction_independently(self):
        b = Battle([4186], [2724, 3022], experimental=True)
        v = b.front(1)
        b.ko(b.front(0), v)
        state = b.rng.getstate()
        for grant, key in ((b.reduce_next_entry_hp_fraction, self.cap), (b.drain_next_entry, self.drain)):
            for bad in (True, 2.0, 0, 1):
                self.assertFalse(grant(v, bad))
            self.assertTrue(grant(v, 3))
            saved = b.snapshot()
            self.assertTrue(grant(v, 2))
            self.assertFalse(grant(v, 2))
            self.assertFalse(grant(v, 3))
            self.assertEqual((saved['party'][1][key], b.party[1][key]), (3, 2))
        self.assertEqual(b.rng.getstate(), state)

    def test_chosen_entry_runs_883_then_67_then_840_before_ancient_damage(self):
        incoming = dict(uid=3022, soul=395, advanced=True, panel={'hp': 2006}, resist={'百分比': 25})
        b = Battle([dict(uid=4186, panel={'hp': 3200})], [2724, incoming, 3586],
                   experimental=True, audit=True)
        u, v = b.front(0), b.front(1)
        b.set_hp(u, 800, '消耗')
        b.ko(u, v)
        v.memory['荒古之慑'] = 1
        b.party[1]['后继护罩'] = 100
        b.reduce_next_entry_hp(v, 20, 40)
        b.reduce_next_entry_hp_fraction(v, 3)
        b.drain_next_entry(v, 2)
        b.resolve_ko()
        self.assertEqual((b.pending, b.teams[1][1].maxhp, u.hp), ((1,), 2006, 800))
        for cmd in b.actions(1):
            preview = describe(b, 1, cmd)
            self.assertIn('登场时体力上限 −20%', preview)
            self.assertIn('体力上限 −1/3', preview)
            self.assertIn('吸取最大体力的 1/2', preview)
        # Planning probes may spend the marks only on their own copy.
        saved = b.snapshot(), b.rng.getstate()
        child = fork(b, 7)
        child.step(child.actions(0)[0], 'switch:1')
        self.assertEqual((child.front(1).maxhp, child.front(1).hp), (1069, 672))
        self.assertEqual((b.snapshot(), b.rng.getstate()), saved)
        b.step(b.actions(0)[0], 'switch:1')
        self.assertEqual((b.front(1).maxhp, b.front(1).hp, u.hp), (1069, 672, 1101))
        report = b.ledger.report(b)
        self.assertEqual([(e['kind'], e['net_loss']) for e in report['events']],
                         [('体力上限', 402), ('体力上限', 535), ('百分比', 301), ('恢复', -301), ('固定', 96)])
        drain = report['events'][2]
        self.assertEqual((drain['raw'], drain['adjusted'], drain['cover']), (534, 401, 100))
        self.assertFalse(any(e['residual'] for e in report['net']))

    def test_double_switch_840_belongs_to_the_new_front_and_only_drains_the_leader(self):
        # Glossaries 356 and 386. Both new fronts are installed before either entry.
        for host in (0, 1):
            b = Battle([4186, dict(uid=3022, panel={'hp': 2000})],
                       [2724, dict(uid=4950, panel={'hp': 1001})], experimental=True, host=host, audit=True)
            old, new = b.teams[0]
            old.hp = new.hp = 200
            b.party[1].update(后继削减分母=2, 后继吸取分母=3)
            b.step('switch:1', 'switch:1')
            v = b.front(1)
            self.assertEqual((v.maxhp, v.hp, v.reserve.hp), (500, 334, 500))
            self.assertEqual((old.hp, new.hp), (200, 366))
            drain, = [e for e in b.ledger.report(b)['events'] if e['kind'] == '百分比']
            self.assertEqual((drain['source']['slot'], drain['target']['role']), (1, '御'))
            self.assertNotIn(self.cap, b.party[1])
            self.assertNotIn(self.drain, b.party[1])

    def test_lethal_840_heals_only_actual_loss_and_spares_the_auto_replacement(self):
        b = Battle([4186], [2724, dict(uid=3022, panel={'hp': 1001}), 3586], experimental=True)
        u = b.front(0)
        v, injured, last = b.teams[1]
        u.hp, injured.hp = 100, 120
        b.ko(u, v)
        b.drain_next_entry(v, 3)
        b.resolve_ko()
        b.step(b.actions(0)[0], 'switch:1')
        finish_replacement(b)
        self.assertIs(b.front(1), last)
        self.assertEqual((injured.hp, u.hp, last.hp), (0, 220, last.maxhp))
        self.assertNotIn(self.drain, b.party[1])

    def test_840_skips_the_fallen_source_during_a_double_switch(self):
        team = [4186, dict(uid=3022, panel={'hp': 1001})]
        b = Battle(team, team, experimental=True, host=1)
        for side in (0, 1):
            b.teams[side][1].hp = 120
            b.party[side][self.drain] = 3
        with patch.object(b, 'drain', wraps=b.drain) as drain:
            b.step('switch:1', 'switch:1')
        drain.assert_called_once()
        self.assertEqual([team[1].hp for team in b.teams], [0, 240])
        self.assertFalse(any(self.drain in party for party in b.party))

    def test_auto_entry_limit_never_heals_and_immunity_prevents_drain_recovery(self):
        b = Battle([4186], [2724, dict(uid=3291, panel={'hp': 1001})],
                   experimental=True, audit=True)
        u, v = b.front(0), b.front(1)
        b.set_hp(u, 50, '消耗')
        b.set_hp(b.teams[1][1], 100, '消耗')
        b.ko(u, v)
        self.assertTrue(b.reduce_next_entry_hp_fraction(v, 3))
        self.assertTrue(b.drain_next_entry(v, 2))
        b.resolve_ko()
        finish_replacement(b)
        incoming = b.front(1)
        self.assertEqual((incoming.maxhp, incoming.hp, u.hp), (667, 100, 50))
        report = b.ledger.report(b)
        drain, = [e for e in report['events'] if e['kind'] == '百分比']
        self.assertEqual((drain['raw'], drain['reason'], drain['loss']), (333, '免疫百分比', 0))
        self.assertFalse(any(e['residual'] for e in report['net']))

    def test_840_can_defeat_one_body_without_spending_a_second_mark_or_turn(self):
        b = Battle([4186], [2724, dict(uid=4950, panel={'hp': 1000}), 3022],
                   experimental=True, audit=True)
        u = b.front(0)
        v, paired, spare = b.teams[1]
        u.hp, paired.hp = 25, 30
        b.ko(u, v)
        b.drain_next_entry(v, 2)
        b.resolve_ko()
        self.assertFalse(b.drain_next_entry(v, 3))
        self.assertFalse(b.reduce_next_entry_hp_fraction(v, 2))
        b.step(b.actions(0)[0], 'switch:1')
        self.assertIs(b.front(1), paired)
        self.assertEqual((paired.lead, paired.hp, paired.reserve), ('钺', 1000, None))
        self.assertEqual((u.hp, b.turn, spare.entries), (55, 2, 0))
        self.assertNotIn(self.drain, b.party[1])
        self.assertFalse(any(e['residual'] for e in b.ledger.report(b)['net']))


class SacrificeGrants(unittest.TestCase):
    """574 follows the side, 754 the entrant, 753 the opposing side."""

    @staticmethod
    def battle(*, manual=False, version=5, lead=4502, actor=None):
        left = [lead, actor or dict(uid=2724, panel={'hp': 7000, 'spe': 1})]
        if manual:
            left.append(4866)
        return Battle(left, [dict(uid=2724, panel={'hp': 9000, 'spe': 800}), 3022],
                      experimental=True, rules_version=version, audit=True)

    @staticmethod
    def bind(b, c):
        # Only bind the clause under test. The catalogue is maintained separately.
        if c.user.side:
            return
        eid, args = {28297: (574, ()), 25861: (753, (5,)), 23976: (754, (2,))}[c.id]
        b.sacrifice_with_effect(c.user, eid, *args)

    def test_unknown_or_malformed_grants_never_sacrifice_or_overwrite_team_state(self):
        b = self.battle()
        u, spare = b.teams[0]
        foreign = self.battle().front(0)
        before = b.snapshot(), b.rng.getstate(), b.ledger.report(b)
        for args in [(575,), (574, 1), (753,), (753, 0), (753, 5.0), (754, True), (754, 1, 1)]:
            self.assertFalse(b.sacrifice_with_effect(u, *args))
        for target in (spare, foreign):
            self.assertFalse(b.sacrifice_with_effect(target, 574))
        self.assertEqual((b.snapshot(), b.rng.getstate(), b.ledger.report(b)), before)
        self.assertTrue(b.sacrifice_with_effect(u, 574))
        self.assertFalse(b.sacrifice_with_effect(u, 753, 5))
        self.assertEqual((u.hp, u.temp['主动退场']), (0, 1))
        self.assertFalse(any(row['residual'] for row in b.ledger.report(b)['net']))

    def test_old_rules_neither_award_nor_consume_these_marks(self):
        for version in range(1, 5):
            b = self.battle(version=version)
            u, v = b.front(0), b.front(1)
            for args in [(574,), (753, 5), (754, 2)]:
                self.assertFalse(b.sacrifice_with_effect(u, *args))
            b.party[0].update(下招必先必中=1, 下次命中必暴=1, 后继必先必暴必中=2, 全队封属截止=5)
            saved = b.party[0].copy()
            b.switch(0, 1)
            u = b.front(0)
            self.assertFalse(u.value('必先') or u.value('必中') or u.value('必暴'))
            self.assertEqual(b._order_actions((12011, 17226)), (1, 0))
            self.assertFalse(b.execute(u, 23977, False).invalid)
            v.temp['闪避'] = 1
            self.assertTrue(b.execute(u, 12011, False).missed)
            self.assertEqual(b.party[0], saved)

    def test_574_auto_replacement_uses_both_guarantees_once_without_inflating_priority(self):
        b = self.battle()
        old, new = b.teams[0]
        v = b.front(1)
        with patch.object(trial_effects, 'hit', self.bind):
            b.step(28297, 23977)
        self.assertEqual((b.turn, old.hp, new.entries, v.pp[23977]), (2, 0, 1, 5))
        self.assertTrue(old.out)
        entry, = [e for e in b.ledger.report(b)['events'] if e['kind'] == '主动退场']
        self.assertEqual((entry['skill'], entry['loss']), (28297, old.maxhp))
        before = b.snapshot(), b.rng.getstate()
        self.assertEqual(b._priorities((12011, 17226)), (0, 2))
        self.assertEqual(b._order_actions((12011, 17226)), (0, 1))
        self.assertEqual((b.snapshot(), b.rng.getstate()), before)
        v.temp['闪避'] = 1
        b.step(12011, 17226)
        hit = next(e for e in b.ledger.report(b)['events'] if e['skill'] == 12011)
        self.assertTrue(hit['crit'] and hit['loss'])
        self.assertNotIn('accuracy', hit['formula'])
        self.assertEqual(b.initiative, (0, 1))
        self.assertNotIn('下招必先必中', b.party[0])
        self.assertNotIn('下次命中必暴', b.party[0])
        self.assertEqual(b._order_actions((12011, 17226)), (1, 0))

    def test_574_wait_switch_and_control_keep_next_use_but_status_spends_it(self):
        b = self.battle(manual=True)
        self.assertTrue(b.sacrifice_with_effect(b.front(0), 574))
        b.resolve_ko()
        self.assertEqual(b.pending, (0,))
        b.step('switch:2', 'wait')
        b.step('switch:1', 'switch:1')
        u, v = b.front(0), b.front(1)
        u.status['睡眠'] = u.turn+1
        self.assertIsNone(b.execute(u, 23977, True))
        self.assertTrue(b.party[0]['下招必先必中'])
        b.cleanse(u)
        b.execute(u, 23977, True)
        self.assertNotIn('下招必先必中', b.party[0])
        v.temp['闪避'] = 1
        self.assertTrue(b.execute(u, 12011, True).missed)
        self.assertIn('下次命中必暴', b.party[0])
        u.charges['技能无效'] = 1
        self.assertTrue(b.execute(u, 12011, True).invalid)
        self.assertIn('下次命中必暴', b.party[0])
        u.give('必中', 1)
        v.give('免攻击', 1)
        c = b.execute(u, 12011, True)
        self.assertTrue(c.crit and not c.invalid and not c.damage)
        self.assertNotIn('下次命中必暴', b.party[0])

    def test_574_failed_use_spends_sure_hit_but_keeps_crit_until_a_landed_attack(self):
        b = self.battle()
        b.sacrifice_with_effect(b.front(0), 574)
        b.resolve_ko()
        u, v = b.front(0), b.front(1)
        v.charges['免攻'] = 1
        self.assertTrue(b.execute(u, 12011, True).invalid)
        self.assertNotIn('下招必先必中', b.party[0])
        self.assertIn('下次命中必暴', b.party[0])
        u.give('必中', 1)
        v.charges['抵暴'] = 1
        self.assertTrue(b.execute(u, 12011, True).invalid)
        self.assertIn('下次命中必暴', b.party[0])
        u.charges['命中失效'] = 1
        c = b.execute(u, 12011, True)
        self.assertTrue(c.hit_muted and c.crit and c.damage)
        self.assertNotIn('下次命中必暴', b.party[0])

    def test_574_guarantees_crit_for_every_segment_of_one_skill(self):
        actor = dict(uid=4712, moves=[15247, 28934, 28936, 37743])
        b = self.battle(actor=actor)
        b.sacrifice_with_effect(b.front(0), 574)
        b.resolve_ko()
        c = b.execute(b.front(0), 15247, True)
        hits = [e for e in b.ledger.report(b)['events'] if e['kind'] == '攻击']
        self.assertGreaterEqual(c.hits, 4)
        self.assertEqual([e['crit'] for e in hits], [True]*c.hits)
        self.assertNotIn('下次命中必暴', b.party[0])

    def test_both_forced_first_use_normal_tie_break_and_no_attack_when_pp_gone(self):
        b = self.battle()
        b.sacrifice_with_effect(b.front(0), 574)
        b.resolve_ko()
        u, v = b.front(0), b.front(1)
        v.give('必先', 1)
        self.assertEqual(b._order_actions((12011, 17226)), (1, 0))
        u.base['spe'] = v.base['spe']
        b.tie_break = 'host'
        self.assertEqual(b._order_actions((12011, 12011)), (0, 1))
        u.pp[12011] = 0
        self.assertIsNone(b.execute(u, 12011, True))
        self.assertTrue(b.party[0]['下招必先必中'] and b.party[0]['下次命中必暴'])

    def test_574_combines_with_critical_accuracy_without_an_extra_crit_draw(self):
        b = self.battle()
        b.sacrifice_with_effect(b.front(0), 574)
        b.resolve_ko()
        u = b.front(0)
        u.charges['暴击强制命中'] = 1
        c = b.execute(u, 12011, True)
        self.assertTrue(c.crit and c.bypass)
        self.assertEqual(u.charges['暴击强制命中'], 0)
        hit = next(e for e in b.ledger.report(b)['events'] if e['kind'] == '攻击')
        self.assertTrue({'accuracy', 'crit'}.isdisjoint(hit['formula']))

    def test_753_applies_to_five_playable_turns_including_after_purge_and_switch(self):
        for goes_first in (False, True):
            b = self.battle(lead=3512)
            u, v = b.front(0), b.front(1)
            (u if goes_first else v).give('先制', 1, 10)
            with patch.object(trial_effects, 'hit', self.bind):
                b.step(25861, 23977)
            self.assertEqual((b.turn, v.pp[23977]), (2, 5 if goes_first else 4))
            self.assertEqual(b.party[1]['全队封属截止'], 6)
            self.assertFalse(b.execute(v, 12011, False).invalid)
            for turn in range(2, 8):
                if turn == 4:
                    b.switch(1, 1)
                v = b.front(1)
                b.purge(v)
                sid = 23977 if v.uid == 2724 else 24707
                self.assertEqual(b.execute(v, sid, False).invalid, turn < 7)
                if turn < 7:
                    b.turn += 1
                    b.start()
            self.assertNotIn('全队封属截止', b.party[1])

    def test_753_guaranteed_status_invalidation_skips_an_optional_seal_roll(self):
        b = self.battle(lead=3512)
        b.sacrifice_with_effect(b.front(0), 753, 5)
        b.resolve_ko()
        b.turn += 1
        b.start()
        v = b.front(1)
        v.give('概率封属', 1, .5)
        before = b.rng.getstate()
        self.assertTrue(b.execute(v, 23977, False).invalid)
        self.assertEqual(b.rng.getstate(), before)

    def test_754_manual_entry_counts_two_turns_not_the_replacement_decision(self):
        b = self.battle(lead=2724, actor=dict(uid=3022, panel={'hp': 8000, 'spe': 1}), manual=True)
        b.front(0).give('先制', 1, 10)
        with patch.object(trial_effects, 'hit', self.bind):
            b.step(23976, 23977)
        self.assertEqual((b.pending, b.turn), ((0,), 1))
        self.assertTrue(b.party[0]['后继必先必暴必中'])
        b.step('switch:1', 'wait')
        self.assertNotIn('后继必先必暴必中', b.party[0])
        u, v = b.front(0), b.front(1)
        for turn in (2, 3):
            self.assertEqual(b.turn, turn)
            self.assertTrue(all(u.value(k) for k in ('必先', '必中', '必暴')))
            v.temp['闪避'] = 1
            b.step(19229, 23977)
            self.assertEqual(b.initiative, (0, 1))
            self.assertTrue(next(e['crit'] for e in b.ledger.report(b)['events'] if e['kind'] == '攻击'))
        self.assertEqual(b.turn, 4)
        self.assertFalse(any(u.value(k) for k in ('必先', '必中', '必暴')))
        self.assertEqual(b._order_actions((19229, 23977)), (1, 0))

    def test_754_is_lost_on_purge_or_departure_and_does_not_pass_to_another_entrant(self):
        for purge in (True, False):
            b = self.battle(manual=True)
            self.assertTrue(b.sacrifice_with_effect(b.front(0), 754, 2))
            b.resolve_ko()
            b.step('switch:1', 'wait')
            u = b.front(0)
            self.assertTrue(u.value('必先'))
            if purge:
                self.assertTrue(b.purge(u))
            else:
                b.switch(0, 2)
                self.assertFalse(b.front(0).value('必先'))
                b.switch(0, 1)
            self.assertFalse(any(u.value(k) for k in ('必先', '必中', '必暴')))

    def test_a_last_standing_sacrifice_does_not_invent_a_teammate(self):
        b = Battle([4502], [2724], experimental=True)
        with patch.object(trial_effects, 'hit', self.bind):
            b.step(28297, 23977)
        self.assertEqual((b.done, b.winner, b.pending, b.choices(0)), (True, 1, (), []))
        self.assertFalse(b.sacrifice_with_effect(b.front(1), 754, 2))


class Replacement(unittest.TestCase):
    def test_both_switches_install_new_targets_before_any_entry(self):
        for host in (0, 1):
            b = Battle([3586, 3432], [3432, 3586], host=host)
            first = 1-host
            b.party[first]['后继封属'] = 2
            b.step('switch:1', 'switch:1')
            self.assertEqual(b.index, [1, 1])
            self.assertIs(b.front(host).rival, b.front(first))
            self.assertTrue(b.front(host).value('封属'))
            self.assertFalse(b.teams[host][0].value('封属'))
            self.assertEqual([u.entries for u in b.teams[host]], [1, 1])

    def test_summoned_emperor_heals_but_never_occupies_a_slot_or_prevents_defeat(self):
        b = Battle([dict(uid=4950, panel={'hp': 1000}), 3432, 3586, 4766, 4946, 4422],
                   [dict(uid=3586, panel={'hp': 1}), 3432])
        b.step(38567, 26056)
        finish_replacement(b)
        self.assertEqual(len(b.teams[0]), 6)
        self.assertEqual(b.choices(0), [1, 2, 3, 4, 5])
        self.assertNotIn('switch:6', b.actions(0))
        u = b.front(0)
        self.assertFalse(b.immune(u, '弱化'))
        u.effects.pop('固有免控', None)
        self.assertFalse(b.immune(u, '异常'))
        u.hp = 400
        b.action_end(u)
        self.assertEqual(u.hp, 650)
        for ally in b.teams[0]:
            ally.hp = 0
        u.reserve = None
        b.resolve_ko()
        self.assertTrue(b.done)
        self.assertEqual(b.winner, 1)

    def test_ordinary_star_still_switchable(self):
        b = Battle([4950, 3291], [dict(uid=3586, panel={'hp': 1}), 3432])
        b.step(38567, 26056)
        self.assertEqual(b.choices(0), [1])
        self.assertIn('switch:1', b.actions(0))
        self.assertEqual([p.uid for p in b.teams[0]], [4950, 3291])

    def test_replacement_entry_duration_survives_first_action_interruption(self):
        # Soul 1878 grants two turns on entry, even if the opponent never acted
        # before the previous turn ended (glossaries 317 and 330).
        for legacy, other, turns in [(False, 26056, 2), (False, 31894, 2), (True, 26056, 1)]:
            with self.subTest(legacy=legacy, other=other):
                b = Battle([4510, 4676], [dict(uid=3586, panel={'spe': 999})],
                           seed=42, legacy_replay=legacy)
                b.step(28318, other)
                if not legacy:
                    finish_replacement(b)
                self.assertEqual((b.turn, b.front(0).uid), (2, 4676))
                self.assertTrue(b.front(1).value('迷梦'))
                self.assertEqual(b.front(1).info()['effects']['迷梦']['left'], turns)

    def test_manual_replacement_keeps_all_three_turns_of_inherited_seal(self):
        # 19473 / 904 supplies the successor's shield and three turns of 封属.
        actor = dict(uid=4676, moves=[24834, 19473, 37509, 28809])
        b = Battle([actor, 3586, 4766], [3586], seed=42)
        b.step(19473, 26056)
        self.assertEqual(b.pending, (0,))
        b.step('switch:1', b.actions(1)[0])
        self.assertEqual((b.turn, b.front(0).shield), (2, 500))
        self.assertTrue(b.front(1).value('封属'))
        self.assertEqual(b.front(1).info()['effects']['封属']['left'], 3)

    def test_double_replacement_and_start_replacement_do_not_delay_entry_again(self):
        for during_start in (False, True):
            with self.subTest(during_start=during_start):
                b = Battle([3586, 4676], [3586, 4676])
                for side in (0, 1):
                    b.front(side).hp = 0
                b.resolve_ko(during_start=during_start)
                if not during_start:
                    b._finish_turn()
                for side in (0, 1):
                    u = b.front(side)
                    self.assertTrue(u.value('迷梦'))
                    self.assertEqual(u.info()['effects']['迷梦']['left'], 2)

    def test_entry_cannot_purge_an_expired_effect(self):
        for turns in (1, 2):
            with self.subTest(turns=turns):
                b = Battle([4422], [3586, 4930], seed=42)
                u = b.front(0)
                u.give('增伤', turns, .5)
                b.front(1).hp = 0
                b.resolve_ko()
                finish_replacement(b)
                self.assertEqual(bool(u.status), turns == 2)
                self.assertNotIn('增伤', u.effects)

    def test_selected_move_immunity_ends_before_replacement_entry(self):
        # Soul 1825 grants immunity on this turn only. The selection is not repeated.
        b = Battle([3613], [dict(uid=4422, panel={'hp': 1}), 4930], seed=42)
        b.front(0).hp -= 7  # Actual recovery supplies the lethal damage on the first hit.
        b.step(26131, 28090)
        self.assertTrue(any('免疫沉默' in s for s in b.log))
        finish_replacement(b)
        self.assertEqual((b.turn, b.front(1).uid), (2, 4930))
        self.assertIn('麻痹', b.front(0).status)

    def test_vacancy_only_exposes_legal_bench_and_does_not_consume_next_move(self):
        m = sacrifice()
        m.play(38567, 28318)
        b = m.battle
        self.assertEqual(b.actions(1), ['switch:1', 'switch:2'])
        self.assertIn(38567, b.actions(0))
        self.assertIn('补位', describe(b, 1, 'switch:2'))
        before = b.snapshot(), b.rng.getstate(), b.log[:]
        self.assertEqual(set(b.actions(1)), {'switch:1', 'switch:2'})
        for args in [(-1, 'switch:2'), (38567, 'switch:0'), ('wait', 'wait')]:
            with self.assertRaises(ValueError):
                m.play(*args)
        self.assertEqual(before, (b.snapshot(), b.rng.getstate(), b.log))
        self.assertEqual(len(m.steps), 1)
        m.play(38567, 'switch:2')
        self.assertEqual((b.turn, b.index, b.front(1).stay), (2, [0, 2], 0))
        self.assertIn(26056, b.actions(1))
        self.assertEqual(['wait'], b.actions(0))
        self.assertEqual(b.front(0).pp[38567], 4)
        with self.assertRaises(ValueError):
            m.play(38567, 26056)
        m.play('wait', 26056)
        self.assertEqual(b.front(0).pp[38567], 3)
        self.assertFalse(b.committed(0))

    def test_last_reserve_both_seats_and_fork_keep_survivor_locked(self):
        for side in (0, 1):
            teams = [[3586], [4510, 3586]]
            b = Battle(*teams[::1-2*side], seed=42)
            b.front(1-side).hp = 0
            b.resolve_ko()
            self.assertEqual(b.actions(1-side), ['switch:1'])
            self.assertIn(26056, b.actions(side))
            before = b.front(side).pp[26056]
            b.step(*[26056, 'switch:1'][::1-2*side])
            self.assertEqual(b.actions(side), ['wait'])
            c = fork(b, 42)
            self.assertEqual(c.actions(side), ['wait'])
            self.assertIn(26056, c.actions(1-side))
            c.step(*['wait', 26056][::1-2*side])
            self.assertLess(c.front(side).pp[26056], before)
            self.assertLess(c.front(1-side).pp[26056], before)
            self.assertEqual(b.front(side).pp[26056], before)
            self.assertTrue(b.committed(side))

    def test_item_and_voluntary_switch_run_only_when_both_have_chosen(self):
        for action in ('item:300701', 'switch:1'):
            b = Battle([3586, 3432], [4510, 3586], seed=42, inventory=[{300701: 1}, {}])
            b.front(1).hp = 0
            b.resolve_ko()
            b.step(action, 'switch:1')
            self.assertEqual((b.index, b.party[0]['item:300701']), ([0, 1], 1))
            self.assertEqual(b.actions(0), ['wait'])
            b.step('wait', 26056)
            self.assertEqual(b.index[0], int(action == 'switch:1'))
            self.assertEqual(b.party[0]['item:300701'], int(action == 'switch:1'))

    def test_simultaneous_ko_all_choices_validated_before_any_entry(self):
        b = Battle([3586, 3432, 4766], [3586, 4766, 3432])
        b.front(0).hp = b.front(1).hp = 0
        b.resolve_ko()
        self.assertEqual(b.actions(0), ['switch:1', 'switch:2'])
        with self.assertRaises(ValueError):
            b.step('switch:1', 'wait')
        self.assertEqual(b.index, [0, 0])
        b.step('switch:2', 'switch:2')
        self.assertEqual((b.turn, b.index), (2, [2, 2]))
        self.assertIs(b.front(0).rival, b.front(1))

    def test_death_on_entry_reopens_choice_without_starting_an_extra_turn(self):
        b = Battle([3524], [4510, dict(uid=3432, panel={'hp': 70}, soul=748), 4766, 3586])
        b.start()
        b.front(1).memory['荒古之慑'] = 1
        b.front(1).hp = 0
        b.resolve_ko()
        self.assertNotEqual(b.actions(0), ['wait'])
        b.step(b.actions(0)[0], 'switch:1')
        self.assertTrue(b.teams[1][1].out)
        self.assertEqual(b.actions(1), ['switch:2', 'switch:3'])
        self.assertEqual(b.actions(0), ['wait'])
        b.step('wait', 'switch:3')
        self.assertEqual((b.turn, b.front(0).stay, b.front(1).uid), (2, 1, 3586))
        b.start()
        self.assertEqual((b.front(0).stay, b.front(1).stay), (2, 1))

    def test_start_phase_does_not_start_twice(self):
        b = Battle([3673, 3432, 4766], [3613])
        b.start()
        b.front(0).hp = 10
        b.change(b.front(1), 1)
        b.front(1).give('失强吸取', 3)
        b.turn += 1
        b.start()
        self.assertEqual(b.actions(0), ['switch:1', 'switch:2'])
        b.step('switch:2', b.actions(1)[0])
        self.assertEqual((b.turn, b.front(0).stay, b.front(1).stay), (2, 1, 2))
        self.assertIn(29046, b.actions(0))

    def test_turn_50_counts_party_slots_not_two_bodies_and_short_limit_is_not_a_draw(self):
        for left, right, limit, expected, label in [
            ([3586, 3432], [3586], 50, 0, '我方获胜'),
            ([3586], [3586, 4950], 50, 1, '对方获胜'),
            ([3586, 4950], [3586, 3432], 50, None, '平局'),
            ([3586, 3432], [3586], 2, None, '未决'),
        ]:
            with self.subTest(expected=label):
                b = Battle(left, right, limit=limit)
                b.turn = limit
                b.step(26056, 26056)
                self.assertTrue(b.done)
                self.assertEqual(b.winner, expected)
                self.assertIn(label, outcome(b))

    def test_last_turn_does_not_request_a_replacement(self):
        b = Battle([4950], [dict(uid=4510, panel={'hp': 1600}), 3432, 3586], seed=42)
        b.turn = 50
        b.step(38567, 28318)
        self.assertTrue(b.done)
        self.assertEqual(b.winner, 1)
        self.assertEqual(b.teams[1][1].entries, 0)

    def test_draw_is_terminal_despite_unequal_hp(self):
        b = Battle([3586, 4950], [3586, 3432])
        b.turn = 50
        b.step(26056, 26056)
        self.assertIsNone(b.winner)
        self.assertTrue(b.done)

    def test_golden_mark_counts_only_one_fallen_poet_for_scoring(self):
        # Score an observed lineup, including a species outside the playable 24.
        from pvp.settlement import count_survivors
        rows = [dict(id=4000, hp=0, soul=2098), dict(id=4950, hp=5, reserve={'hp': 99}),
                dict(id=3586, hp=1), dict(id=3291, hp=600, extra=True)]
        self.assertEqual(count_survivors(rows), 2)
        rows[1]['marks'] = rows[2]['marks'] = {'黄金万象': 1}
        self.assertEqual(count_survivors(rows), 3)
        rows[0]['hp'] = 300
        self.assertEqual(count_survivors(rows), 3)
        rows[0]['counters'] = {'消逝': 1}
        self.assertEqual(count_survivors(rows), 2)
