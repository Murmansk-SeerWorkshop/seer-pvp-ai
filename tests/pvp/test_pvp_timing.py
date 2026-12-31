"""Independent examples for order, interruption and the timing of conditional effects."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from pvp import Battle, trial_effects, trial_souls
from pvp.session import Match, describe
from pvp.state import Cast


def panel(uid, hp=1000, **stats):
    return dict(uid=uid, panel=dict(hp=hp, **stats))


class Initiative(unittest.TestCase):
    def test_new_matches_default_to_helper_82_and_glossary_330(self):
        for b in (Battle([3586], [3586], seed=7), Match([3586], [3586], seed=7).battle):
            self.assertEqual(b.tie_break, 'random')
            self.assertEqual(b._order_actions((26056, 26056)), (1, 0))
            b.initiative = (1, 0)
            self.assertEqual(b.end_order, (0, 1))

    def test_equal_priority_speed_obeys_host_without_consuming_rng(self):
        for host in (0, 1):
            b = Battle([3586], [3586], host=host, tie_break='host')
            state = b.rng.getstate()
            self.assertEqual(b._order_actions((26056, 26056)), (host, 1-host))
            self.assertEqual(b.rng.getstate(), state)
            b.front(1-host).give('先制', 1, 1)
            self.assertEqual(b._order_actions((26056, 26056))[0], 1-host)

    def test_random_variant_replays_and_persists(self):
        for key in ('tie_break', 'turn_end_order'):
            with self.assertRaises(ValueError):
                Match(**{key: 'bogus'})
        m = Match([3586], [3586], seed=7, host=0, limit=1, tie_break='random', turn_end_order='host')
        m.play(26056, 26056)
        self.assertEqual(m.battle.initiative, (1, 0))
        with TemporaryDirectory() as d:
            p = Path(d)/'timing.json'
            m.save(p)
            copy = Match.replay(json.loads(p.read_text(encoding='utf8')))
            self.assertEqual(copy.setup, m.setup)
            self.assertEqual(copy.battle.initiative, (1, 0))

    def test_switch_changes_target_but_does_not_take_first_attack(self):
        b = Battle([panel(4950, 957)], [panel(3586), panel(4766)], limit=1)
        old, new = b.teams[1]
        with patch.object(b, 'verdict', wraps=b.verdict) as verdict:
            b.step(38567, 'switch:1')
        cast = verdict.call_args.args[0]
        self.assertIs(cast.target, new)
        self.assertEqual(old.hp, old.maxhp)
        self.assertTrue(cast.first)
        self.assertEqual(b.front(0).temp['本招先制'], 0)
        self.assertNotIn('攻击先制', b.front(0).effects)

    def test_no_skill_gives_challenger_priority(self):
        b = Battle([3586, 4766], [3586, 4766], host=0)
        self.assertEqual(b._order_actions(('switch:1', 'switch:1')), (1, 0))
        self.assertEqual(b._order_actions(('wait', 'switch:1')), (1, 0))
        self.assertEqual(b._order_actions(('switch:1', 'wait')), (1, 0))

    def test_priority_zero_after_counter_even_if_counter_already_used(self):
        b = Battle([panel(3524)], [panel(3432)], limit=1)
        b.front(0).give('先制', 2, 3)
        b.front(1).give('先制', 2, 4)
        with patch.object(b, 'verdict', wraps=b.verdict) as verdict:
            b.step(38075, 38552)
        cast = next(a.args[0] for a in verdict.call_args_list if a.args[0].id == 38075)
        self.assertFalse(cast.first)
        self.assertEqual((b.front(0).temp['本招先制'], cast.hits), (0, 1))

    def test_bound_suppresses_priority_from_opponents_attack_choice(self):
        # Glossary 14 suppresses both 盛凌's base priority and its conditional +1.
        for legacy in (False, True):
            with self.subTest(legacy=legacy):
                b = Battle([panel(3311, spe=50)], [panel(3586, spe=900)], legacy_replay=legacy)
                commands = (38633, 38119)
                self.assertEqual(b._priorities(commands), (4, 0))
                self.assertTrue(b.inflict(b.front(1), b.front(0), '束缚'))
                self.assertEqual(b._priorities((38633, 26056)), (0, 0))
                self.assertEqual(b._priorities(commands), (1 if legacy else 0, 0))
                self.assertEqual(b._order_actions(commands), (0, 1) if legacy else (1, 0))
                b.cleanse(b.front(0))
                b.front(0).give('失先', 1)
                self.assertEqual(b._priorities(commands), (1 if legacy else 0, 0))

    def test_expelled_unit_cannot_lend_selected_skill_to_replacement(self):
        b = Battle([3586], [3586, 3673], limit=1)
        b.front(0).give('先制', 1, 5)
        def expel_first(u, mid, first):
            if first:
                b.expel(b.enemy(u))
        with patch.object(b, 'execute', side_effect=expel_first) as act:
            b.step(26056, 26056)
        self.assertEqual(act.call_count, 1)
        self.assertEqual(b.front(1).uid, 3673)


class TrialIncomingAttack(unittest.TestCase):
    """Glossary 466 requires a landed attack skill, independent of HP loss."""

    @staticmethod
    def pair(attacker=3541, target=3507, version=5):
        b = Battle([panel(attacker, 8000), 3022], [panel(target, 8000), 2724],
                   experimental=True, audit=True, seed=1, rules_version=version)
        return b, b.front(0), b.front(1)

    def test_164_and_1188_once_after_standard_hooks_even_if_damage_or_hit_effects_blocked(self):
        for guard, muted in ((False, False), (True, False), (False, True)):
            b, u, v = self.pair(4422)
            if guard:
                b.grant_attack_immunity(v, 1)
            if muted:
                u.charges['命中失效'] = 1
            order = []
            with patch.object(b, 'on_attacked', side_effect=lambda *a: order.append('standard')), \
                    patch.object(trial_effects, 'on_attack', create=True,
                                 side_effect=lambda game, c: order.append((game, c))) as receive:
                c = b.execute(u, 36147, True)
            self.assertEqual((c.hits, c.damage == 0, c.hit_muted), (1 if muted else 14, guard, muted))
            receive.assert_called_once_with(b, c)
            self.assertEqual(order, ['standard', (b, c)])

    def test_no_reaction_to_attribute_miss_invalid_immunity_bonus_or_ko(self):
        with patch.object(trial_effects, 'on_attack', create=True) as receive:
            b, u, v = self.pair()
            self.assertFalse(b.execute(u, 29016, True).move.attack)
            v.temp['闪避'] = 1
            self.assertTrue(b.execute(u, 31661, True).missed)
            u.charges['技能无效'] = 1
            self.assertTrue(b.execute(u, 31663, True).invalid)
            v.charges['免攻'] = 1
            self.assertTrue(b.execute(u, 31663, True).blocked)
            b.after_use(Cast(u, v, u.skills[31663], True, bonus=True))
            v.hp = 1
            b.execute(u, 31663, True)
            self.assertEqual(v.hp, 0)
            receive.assert_not_called()

    def test_no_reaction_if_either_owner_left_and_returned(self):
        for side in (0, 1):
            b, u, v = self.pair()

            def replace(*args):
                b.switch(side, 1)
                b.switch(side, 0)

            with patch.object(b, 'on_attacked', side_effect=replace), \
                    patch.object(trial_effects, 'on_attack', create=True) as receive:
                c = b.execute(u, 31663, True)
            self.assertGreater(c.damage, 0)
            receive.assert_not_called()

    def test_rule_gate_is_on_the_defender_and_optional(self):
        with patch.object(trial_effects, 'on_attack', create=True) as receive:
            for target, version in ((3507, 1), (3507, 2), (3507, 3), (3507, 4), (3311, 5)):
                b, u, v = self.pair(target=target, version=version)
                b.execute(u, 31663, True)
            receive.assert_not_called()
        with patch.object(trial_effects, 'on_attack', None, create=True):
            b, u, v = self.pair()
            self.assertGreater(b.execute(u, 31663, True).damage, 0)


class TrialBeforeDamage(unittest.TestCase):
    """1959 is a hit clause whose fallback changes the attack itself."""

    def setUp(self):
        # Isolate the hit clause from 128's immunity and 2141's start bonus.
        self.enterContext(patch.multiple(trial_souls, enter=None, start=None))
        has = trial_effects.has

        def recognize(sid, eid, *, rules_version):
            if eid == 1959:
                return True  # The registry must still require the actual source row.
            return has(sid, eid, rules_version=rules_version)

        def resolve(b, c):
            v = c.target
            self.assertEqual(v.hp, v.maxhp)
            self.assertNotIn('睡眠', v.status)
            status = {36696: '睡眠', 38524: '冰封'}[c.id]
            return 1 if b.purge(v) and b.inflict(c.user, v, status) else 2

        self.enterContext(patch.object(trial_effects, 'has', recognize))
        self.enterContext(patch.object(trial_effects, 'hit'))
        self.before = self.enterContext(patch.object(trial_effects, 'before_damage',
                                                     create=True, side_effect=resolve))

    @staticmethod
    def pair(attacker=4329, version=5):
        b = Battle([attacker, 3022], [panel(2724, 30000), 3507], experimental=True,
                   audit=True, seed=1, rules_version=version)
        return b, b.front(0), b.front(1)

    def test_old_sleep_cleared_before_new_sleep_and_ice_survive_this_hit(self):
        for uid, mid, status in ((4329, 36696, '睡眠'), (4942, 38524, '冰封')):
            b, u, v = self.pair(uid)
            v.status['睡眠'] = v.turn+4
            v.give('先制', 2)
            c = b.execute(u, mid, True)
            self.before.assert_called_once_with(b, c)
            self.before.reset_mock()
            self.assertEqual((set(v.status), c.multiplier), ({status}, 1))
            self.assertFalse(v.value('先制'))
            self.assertGreater(c.damage, 0)

    def test_fallback_applies_before_floor_and_carries_formula_without_extra_draws(self):
        states = []
        for mode in ('empty', 'immune', 'floor'):
            b, u, v = self.pair()
            u.give('增伤', 1, .25)
            if mode == 'immune':
                v.give('先制', 2)
                v.charges['免异常'] = 1
            if mode == 'floor':
                u.give('最低伤害', 1, 9000)
            c = b.execute(u, 36696, True)
            hit = next(e for e in b.ledger.report(b)['events'] if e['kind'] == '攻击')
            self.assertEqual((c.multiplier, hit['formula']['multiplier']), (2.5, 2.5))
            self.assertEqual(c.raw, 9000 if mode == 'floor' else int(hit['formula']['base']*2.5))
            self.assertEqual(hit['raw'], c.raw)
            self.assertFalse(v.status or v.charges['免异常'])
            states.append(b.rng.getstate())
        self.assertEqual(states[1:], states[:2])

    def test_invalid_crit_guard_muted_and_unrelated_skill_do_not_purge_or_double(self):
        for mode in ('invalid', 'immune', 'crit', 'muted', 'other'):
            b, u, v = self.pair(4942)
            v.give('先制', 2)
            if mode == 'crit':
                u.give('必暴', 1)
                v.charges['抵暴'] = 1
            elif mode == 'immune':
                v.charges['免攻'] = 1
            elif mode == 'invalid':
                u.charges['技能无效'] = 1
            elif mode == 'muted':
                u.charges['命中失效'] = 1
            c = b.execute(u, 38522 if mode == 'other' else 38524, True)
            self.assertEqual(c.invalid, mode in ('invalid', 'immune', 'crit'))
            self.assertTrue(v.value('先制'))
            self.assertFalse(v.status)
            self.before.assert_not_called()

    def test_pre_damage_effect_spent_once_for_multiple_segments_even_on_an_immune_target(self):
        b, u, v = self.pair()
        v.give('免攻击', 1, removable=False)
        v.give('先制', 1)
        with patch.object(trial_effects, 'prepare', lambda game, c: setattr(c, 'hits', 3)):
            c = b.execute(u, 36696, True)
        self.before.assert_called_once_with(b, c)
        self.assertEqual((c.damage, set(v.status)), (0, {'睡眠'}))

    def test_pre_damage_fallback_applies_to_each_segment_without_rerunning_the_effect(self):
        b, u, v = self.pair()
        with patch.object(trial_effects, 'prepare', lambda game, c: setattr(c, 'hits', 3)):
            c = b.execute(u, 36696, True)
        self.before.assert_called_once_with(b, c)
        hits = [e for e in b.ledger.report(b)['events'] if e['kind'] == '攻击']
        self.assertEqual([e['formula']['multiplier'] for e in hits], [2, 2, 2])
        self.assertEqual(c.raw, sum(e['formula']['base']*2 for e in hits))

    def test_hit_override_requires_actual_landing_and_a_valid_multiplier(self):
        b, u, v = self.pair()
        u.give('觉醒', 1)
        u.charges['技能无效'] = 1
        c = b.execute(u, 36696, True)
        self.assertTrue(c.invalid and c.bypass)
        self.before.assert_not_called()
        u.charges['命中失效'] = 1
        self.assertEqual(b.execute(u, 36696, True).multiplier, 2)
        self.before.assert_called_once()
        self.before.side_effect = None
        self.before.return_value = True
        with self.assertRaisesRegex(ValueError, '1959'):
            b.execute(u, 36696, True)

    def test_ineligible_old_unbound_or_bonus_attacks_do_not_use_the_hook(self):
        for version in range(1, 5):
            b, u, v = self.pair(version=version)
            b.execute(u, 36696, True)
        b, u, v = self.pair()
        b.strike(Cast(u, v, u.skills[36696], True, bonus=True, power=50))
        with patch.object(trial_effects, 'has', return_value=False):
            b.execute(u, 36696, True)
        self.before.assert_not_called()
        with patch.object(trial_effects, 'before_damage', None):
            v.status['睡眠'] = v.turn+2
            b.execute(u, 36696, True)
            self.assertFalse(v.status)


class TrialDispatch(unittest.TestCase):
    """Exercise optional callbacks independently of the trial effect catalogue."""

    def test_missing_hooks_and_standard_owners(self):
        with patch.multiple(trial_effects, create=True, verdict=None, priority_bonus=None, turn_end=None):
            b = Battle([4866], [panel(2724)], experimental=True)
            self.assertEqual(b.priority(0, 29255), 0)
            b.step(29255, 23977)

        def unexpected(*args):
            self.fail('standard owner entered a trial callback')

        with patch.multiple(trial_effects, create=True, verdict=unexpected,
                            priority_bonus=unexpected, turn_end=unexpected):
            for trial in (False, True):
                b = Battle([panel(3586)], [panel(3586)], experimental=trial)
                b.step(26056, 26056)

    def test_priority_uses_current_foe_pp_before_suppression_and_without_draws(self):
        # 2302 appears on an attribute move as well as damaging moves.
        def bonus(b, u, mid):
            self.assertIs(u, b.front(0))
            return sum(pp < 3 for pp in b.enemy(u).pp.values())

        for uid, mid, base in [(4866, 29255, 0), (4933, 38492, 3)]:
            with self.subTest(mid=mid), patch.object(trial_effects, 'priority_bonus', bonus, create=True):
                b = Battle([panel(uid, spe=1)], [2724, 3432], experimental=True, audit=True)
                u, v = b.front(0), b.front(1)
                # Four real slots. PP 3 is excluded, PP 0 included.
                v.pp.update({17226: 0, 23977: 3, 23976: 1, 12011: 2})
                before = b.snapshot(), b.rng.getstate(), b.ledger.report(b)
                self.assertIn(f'先制+{base+3}', describe(b, 0, mid))
                self.assertEqual(b.priority(0, mid), base+3)
                self.assertEqual((b.snapshot(), b.rng.getstate(), b.ledger.report(b)), before)
                v.pp[12011] = 3
                self.assertEqual(b.priority(0, mid), base+2)
                u.status['束缚'] = 2
                self.assertEqual(b.priority(0, mid), 0)
                u.status.clear()
                u.give('失先', 1)
                self.assertEqual(b.priority(0, mid), 0)
                u.effects.clear()
                b.switch(1, 1)
                self.assertEqual(b.priority(0, mid, against=38552), 0)
                self.assertEqual(b._priorities((mid, 'switch:0')), (0, 0))

    def test_action_order_freezes_priority_once_before_spending_pp(self):
        seen = []

        def bonus(b, u, mid):
            seen.append((b.phase, u.uid, mid, u.pp[mid]))
            return 4

        b = Battle([panel(4866, spe=1)], [panel(3586, spe=900)], experimental=True, limit=1)
        u = b.front(0)
        pp = u.pp[29255]
        with patch.object(trial_effects, 'priority_bonus', bonus, create=True):
            b.step(29255, 31894)
        self.assertEqual(seen, [('先制判定', 4866, 29255, pp)])
        self.assertEqual((b.initiative, u.temp['本招先制'], u.pp[29255]), ((0, 1), 4, pp-1))

    def test_turn_end_runs_once_per_living_front_even_after_double_switch(self):
        for mode, order in [('host', [1, 0]), ('initiative', [0, 1])]:
            b = Battle([2724, 3577], [4866, 4933], host=1,
                       turn_end_order=mode, experimental=True)
            seen = []

            def end(b, u, v):
                seen.append((b.phase, u, v))

            with patch.object(trial_effects, 'turn_end', end, create=True):
                b.finish_conditions()
                b.step('switch:1', 'switch:1')
            self.assertEqual(seen, [('回合结束', b.teams[s][1], b.teams[1-s][1]) for s in order])

    def test_end_reads_only_live_timers_and_skips_a_fallen_second_owner(self):
        b = Battle([3577], [2724], experimental=True, host=1, audit=True)
        u, v = b.front(0), b.front(1)
        v.give('测试时限', 2)
        seen = []

        def end(b, owner, foe):
            if owner.value('测试时限'):
                seen.append((b.turn, owner))
            if b.turn == 3:
                b.ko(owner, foe)

        with patch.object(trial_effects, 'turn_end', end, create=True):
            for _ in range(3):
                b.step(26031, 23977)
        self.assertEqual(seen, [(1, v), (2, v)])
        self.assertEqual((u.hp, b.winner), (0, 1))
        self.assertEqual([e['phase'] for e in b.ledger.report(b)['events'] if e['kind'] == '归零'],
                         ['回合结束'])

    def test_deferred_pp_change_keeps_the_original_skill_and_owner(self):
        b = Battle([3541], [panel(2724, 5000)], experimental=True, audit=True)
        u = b.front(0)
        u.pp.update(dict.fromkeys(u.pp, 1))

        def verdict(b, c, ko):
            if c.user is u and not ko:
                b.pp(u, 2)

        with patch.object(trial_effects, 'verdict', verdict, create=True):
            b.step(38372, 23977)
        changes = [e for e in b.ledger.report(b)['pp'] if e['phase'] == '击败判定']
        self.assertEqual(len(changes), len(u.pp))
        self.assertEqual({(e['target']['uid'], e['skill']) for e in changes}, {(3541, 38372)})
        self.assertEqual({e['move']: e['after'] for e in changes},
                         {mid: 2 if mid == 38372 else 3 for mid in u.pp})

    def test_end_precedes_expiry_and_verdict_accounts_for_after_turn_loss(self):
        b = Battle([panel(3577)], [panel(2724, 800)], experimental=True, audit=True)
        u, v = b.front(0), b.front(1)
        v.effects.pop('幻影留命', None)
        v.hp = 800//3 + 1  # 26032 drains a third; 沉默 takes the final point.
        v.status.update(沉默=2, 睡眠=2)
        seen = []

        def end(b, owner, foe):
            seen.append((b.phase, owner, foe.hp))

        def verdict(b, c, ko):
            seen.append((b.phase, c.user, c.id, ko, b.ledger.skill))

        with patch.multiple(trial_effects, create=True, turn_end=end, verdict=verdict):
            b.step(26032, 23977)
        self.assertEqual(seen, [('回合结束', u, 1), ('回合结束', v, u.hp),
                                ('击败判定', u, 26032, True, 26032)])
        self.assertEqual(b.winner, 0)

    def test_ko_interrupt_skips_dead_owner_and_replacement_never_repeats_hooks(self):
        b = Battle([panel(3541)], [panel(2724, 1), 3577, 4866], experimental=True, audit=True)
        u, v = b.front(0), b.front(1)
        v.effects.pop('幻影留命', None)
        u.give('先制', 1, 5)
        with patch.object(trial_effects, 'verdict', create=True) as verdict, \
                patch.object(trial_effects, 'turn_end', create=True) as end:
            b.step(38372, 23977)
            self.assertNotIn('战斗阶段结束', [e['phase'] for e in b.timeline])
            self.assertEqual(b.pending, (1,))
            b.step(b.actions(0)[0], 'switch:2')
        end.assert_called_once_with(b, u, v)
        verdict.assert_called_once()
        battle, cast, ko = verdict.call_args.args
        self.assertEqual((battle, cast.user, cast.target, cast.id, ko), (b, u, v, 38372, True))

    def test_verdict_requires_live_owner_and_landed_hit_not_positive_damage(self):
        for case in ('免攻', '免攻击', '命中失效', '技能无效', '未命中', '无法行动', '离场', '阵亡', '强制命中'):
            with self.subTest(case=case), patch.object(trial_effects, 'verdict', create=True) as fn:
                b = Battle([panel(3541), 3577], [panel(2724, 5000)], experimental=True)
                u, v = b.front(0), b.front(1)
                if case in ('免攻', '免攻击'):
                    v.give(case, 1)
                elif case in ('命中失效', '技能无效', '强制命中'):
                    u.charges['命中失效' if case == '强制命中' else case] = 1
                    if case == '强制命中':
                        u.give('觉醒', 1)
                elif case == '未命中':
                    v.temp['闪避'] = 1
                elif case == '无法行动':
                    u.give('停动', 1)
                c = b.execute(u, 31661 if case == '未命中' else 38372, True)
                if case == '离场':
                    b.expel(u)
                elif case == '阵亡':
                    b.ko(v, u)
                if c:
                    b.verdict(c)
                if case in ('免攻击', '强制命中'):
                    fn.assert_called_once_with(b, c, False)
                    self.assertEqual(c.damage == 0, case == '免攻击')
                else:
                    fn.assert_not_called()

    def test_many_segments_have_one_hit_one_soul_and_one_verdict(self):
        actor = dict(uid=4712, moves=[15247, 28934, 28936, 37743])
        b = Battle([actor], [panel(3414, 5000)], seed=1, experimental=True, audit=True)
        b.start()
        u, v = b.front(0), b.front(1)
        v.shield = 200
        v.charges['攻击转化'] = 1
        u.give('必中', 1)
        with patch.object(trial_effects, 'hit', wraps=trial_effects.hit) as hit, \
                patch.object(trial_souls, 'after_attack', wraps=trial_souls.after_attack) as soul, \
                patch.object(trial_effects, 'verdict', create=True) as verdict:
            c = b.execute(u, 15247, True)
            b.verdict(c)
        self.assertTrue(4 <= c.hits <= 6)
        self.assertEqual((c.damage, v.shield, v.charges['攻击转化']), (0, 200, 1))
        attacks = [e for e in b.ledger.report(b)['events'] if e['kind'] == '攻击']
        self.assertEqual([(e['reason'], e['formula']['hits']) for e in attacks], [('魔君抵挡', c.hits)])
        hit.assert_called_once_with(b, c)
        soul.assert_called_once_with(b, c)
        verdict.assert_called_once_with(b, c, False)


class TrialSoulDispatch(unittest.TestCase):
    """Exercise the phase boundaries separately from individual trial soulmarks."""

    def observe(self):
        calls = []
        # The clock probe observes only the four substituted phases.
        self.enterContext(patch.object(trial_souls, 'get_hook', return_value=None))

        def record(name):
            def callback(b, u, v):
                self.assertIs(u, b.front(u.side))
                self.assertIs(v, b.enemy(u))
                self.assertTrue(u.hp)
                calls.append((name, b.phase, b.turn, u.side, u.slot, v.slot))
            return callback

        self.enterContext(patch.multiple(trial_souls, create=True, enter=record('enter'),
                                         start=record('start'), finish=record('finish'),
                                         after_turn=record('soul')))
        self.enterContext(patch.object(trial_effects, 'after_turn', record('skill'), create=True))
        return calls

    def test_older_rules_and_standard_owners_do_not_dispatch(self):
        calls = self.observe()
        for version in range(1, 5):
            b = Battle([2724], [2724], experimental=True, rules_version=version)
            b.step(23977, 23977)
        for trial in (False, True):
            b = Battle([3586], [3586], experimental=trial)
            b.step(26056, 26056)
        self.assertEqual(calls, [])
        b = Battle([2724], [3586], experimental=True)
        b.start()
        self.assertEqual(calls, [('enter', '登场时', 1, 0, 0, 0), ('start', '回合开始', 1, 0, 0, 0)])

    def test_opening_host_order_finish_initiative_and_after_turn_host_order(self):
        calls = self.observe()
        m = Match([panel(2724, spe=900)], [panel(2724, spe=1)], host=1, experimental=True,
                  turn_end_order='initiative')
        self.assertEqual(calls, [('enter', '登场时', 1, side, 0, 0) for side in (1, 0)])
        calls.clear()
        m.play(23977, 23977)
        expected = [('start', '回合开始', 1, side, 0, 0) for side in (1, 0)]
        expected += [('finish', '战斗阶段结束', 1, side, 0, 0) for side in (0, 1)]
        expected += [(name, '回合结束后', 1, side, 0, 0) for side in (1, 0) for name in ('soul', 'skill')]
        self.assertEqual(calls, expected)
        hooks = [(e['hook'], e['side'], e['soul']) for e in m.battle.timeline if 'hook' in e]
        self.assertEqual(hooks, [(hook, side, 128) for hook, order in (
            ('start', (1, 0)), ('battle_end', (0, 1)), ('after_turn', (1, 0))) for side in order])
        with TemporaryDirectory() as d:
            path = Path(d)/'timing.json'
            m.save(path)
            calls.clear()
            replay = Match.replay(json.loads(path.read_text(encoding='utf8')), experimental=True)
            self.assertEqual(replay.steps, m.steps)
            self.assertEqual(calls[2:], expected)

    def test_double_switch_both_new_opponents_are_visible_before_entry(self):
        calls = self.observe()
        for host in (0, 1):
            b = Battle([2724, 3740], [4866, 3512], host=host, experimental=True)
            calls.clear()
            b.step('switch:1', 'switch:1')
            self.assertEqual(calls[:2], [('enter', '登场时', 1, s, 1, 1) for s in (1-host, host)])
            self.assertEqual([name for name, *_ in calls].count('enter'), 2)
            self.assertTrue(all(p == q == 1 for *_, p, q in calls))
            calls.clear()
            b.trigger('start', b.teams[0][0])
            b.trigger('battle_end', b.teams[1][0], b.front(0))
            self.assertEqual(calls, [])

    def test_ko_interrupts_finish_and_manual_entry_does_not_repeat_after_turn(self):
        calls = self.observe()
        b = Battle([panel(4866, spe=900)], [panel(2724, 1), 3740, 3512], experimental=True)
        calls.clear()
        b.step(38252, 23977)
        self.assertEqual(b.pending, (1,))
        expected = [('start', '回合开始', 1, side, 0, 0) for side in (0, 1)]
        expected += [(name, '回合结束后', 1, 0, 0, 0) for name in ('soul', 'skill')]
        self.assertEqual(calls, expected)
        calls.clear()
        b.step(b.actions(0)[0], 'switch:2')
        self.assertEqual(calls, [('enter', '登场时', 1, 1, 2, 0)])
        calls.clear()
        b.start()
        self.assertEqual(calls, [('start', '回合开始', 2, 0, 0, 2), ('start', '回合开始', 2, 1, 2, 0)])

    def test_start_ko_and_replacement_do_not_restart_the_turn(self):
        calls = self.observe()

        def start(b, u, v):
            calls.append(('start', u.side, u.uid))
            if u.side == 0:
                b.ko(u, v)

        with patch.object(trial_souls, 'start', start):
            b = Battle([4866], [2724, 3740, 3512], experimental=True)
            b.step(38252, 23977)
            self.assertEqual(b.pending, (1,))
            self.assertEqual(calls[-1], ('start', 0, 4866))
            calls.clear()
            b.step(b.actions(0)[0], 'switch:1')
        self.assertEqual(calls, [('enter', '登场时', 1, 1, 1, 0)])
        self.assertEqual((b.turn, b.phase, b.front(1).stay), (1, '选招', 1))

    def test_after_turn_skips_fallen_owners_and_rechecks_after_the_soul(self):
        b = Battle([panel(2724, 800)], [panel(4866, 800)], experimental=True)
        u, v = b.front(0), b.front(1)
        u.effects.pop('幻影留命', None)
        u.hp = 1
        u.status['沉默'] = 2

        def sacrifice(battle, owner, foe):
            self.assertIs(owner, v)
            self.assertEqual(foe.hp, 0)
            battle.sacrifice(owner)

        with patch.object(trial_souls, 'after_turn', side_effect=sacrifice, create=True) as soul, \
                patch.object(trial_effects, 'after_turn', create=True) as skill:
            b.finish_conditions(with_hooks=True)
        soul.assert_called_once_with(b, v, u)
        skill.assert_not_called()
        self.assertEqual((u.hp, v.hp), (0, 0))

    def test_optional_hooks_are_safe_when_the_trial_catalogue_has_no_handlers(self):
        with patch.multiple(trial_souls, create=True, enter=None, start=None, finish=None, after_turn=None), \
                patch.object(trial_souls, 'get_hook', return_value=None), \
                patch.object(trial_effects, 'after_turn', None, create=True):
            m = Match([2724], [2724], experimental=True)
            m.play(23977, 23977)
            self.assertFalse(any('hook' in e for e in m.battle.timeline))


class PhaseOrder(unittest.TestCase):
    def test_turn_end_heal_before_after_turn_loss_even_on_interruption(self):
        # 星哲 276 heals at turn end. 沉默 25 and 烈焰诅咒 22 tick afterwards.
        for loss in ('沉默', '烈焰诅咒'):
            with self.subTest(loss=loss):
                b = Battle([panel(4422, 800)], [3586], audit=True)
                u = b.front(0)
                u.hp = 50
                u.status.update({'星哲': 2, loss: 2})
                b.end_phase(interrupted=True)
                self.assertEqual(u.hp, 150)
                events = b.ledger.report(b)['events']
                self.assertEqual([(e['phase'], e['kind']) for e in events],
                                 [('回合结束', '恢复'), ('回合结束后', '百分比')])
                self.assertFalse(u.status)

    def test_after_turn_loss_uses_host_order_and_not_newly_evolved_silence(self):
        b = Battle([panel(4422, 800)], [panel(4422, 800)], host=1, turn_end_order='initiative', audit=True)
        b.initiative = (0, 1)
        for side in (0, 1):
            b.front(side).status.update(烈焰诅咒=2, 空定=2)
        b.end_phase()
        losses = [e for e in b.ledger.report(b)['events'] if e['kind'] == '百分比']
        self.assertEqual([e['target']['side'] for e in losses], [1, 0])
        for side in (0, 1):
            self.assertEqual(b.front(side).status, {'沉默': 4})

    def test_battle_end_is_initiative_but_after_turn_is_always_host_first(self):
        for mode, ends in [('host', [0, 1]), ('initiative', [1, 0])]:
            b = Battle([3586], [3586], host=0, turn_end_order=mode, limit=1)
            b.front(1).give('先制', 1, 1)
            with patch.object(b, 'trigger', wraps=b.trigger) as calls:
                b.step(26056, 26056)
            seen = [(evt.args[0], evt.args[1].side) for evt in calls.call_args_list
                    if evt.args[0] in ('battle_end', 'end', 'after_turn')]
            self.assertEqual(seen, [('battle_end', 1), ('battle_end', 0)] +
                             [('end', s) for s in ends] + [('after_turn', 0), ('after_turn', 1)])

    def test_first_action_fall_skips_battle_end_heal_and_serpent_clear(self):
        b = Battle([panel(4766)], [3673], limit=1)
        b.start()
        u, v = b.front(0), b.front(1)
        u.hp = 460
        u.give('先制', 1, 6)
        b.change(u, 1)
        v.hp = 1
        v.status['中毒'] = 2
        u.status['沉默'] = 2
        b.step(29046, 26275)
        self.assertEqual(v.hp, 0)
        self.assertFalse(v.acted)
        self.assertTrue(u.up)
        self.assertNotIn('睡眠', u.status)
        self.assertEqual(u.hp, 460-125)  # Turn-end poison-like loss still ticks.

    def test_second_action_fall_allows_serpent_and_gaia_effects(self):
        b = Battle([panel(4766)], [3673], limit=1)
        b.start()
        u, v = b.front(0), b.front(1)
        u.hp = 460
        v.hp = 1
        v.give('先制', 1, 6)
        v.status['中毒'] = 2
        v.status['害怕'] = 2
        b.change(u, 1)
        b.step(29046, 26275)
        self.assertEqual(v.hp, 0)
        self.assertTrue(v.acted)
        self.assertFalse(u.up)
        self.assertIn('睡眠', u.status)
        self.assertEqual(u.hp, 460+333)

    def test_fall_at_turn_end_is_too_late_for_serpent(self):
        b = Battle([4766], [3673], limit=1)
        b.start()
        u, v = b.front(0), b.front(1)
        b.change(u, 1)
        v.hp = 1
        v.status.update(沉默=2, 害怕=2)
        u.status['害怕'] = 2
        b.step(29046, 26275)
        self.assertEqual(v.hp, 0)
        self.assertTrue(u.up)
        self.assertNotIn('睡眠', u.status)

    def test_interruption_preserves_turn_end_including_rong(self):
        b = Battle([3586, panel(4950, 1077)], [3673])
        b.switch(0, 1)
        u, v = b.front(0), b.front(1)
        u.memory['钺蓄势'] = 610
        b.end_phase(interrupted=True)
        self.assertEqual((u.memory['钺蓄势'], len(v.status)), (10, 2))

    def test_interruption_suppresses_tide_shield_and_thunder_recovery(self):
        b = Battle([panel(4946)], [panel(4422)])
        u, v = b.front(0), b.front(1)
        u.hp = 310
        v.temp['天奔护盾'] = 1
        b.end_phase(interrupted=True)
        self.assertEqual((u.hp, v.shield, u.memory['涅槃']), (310, 0, 0))
        b.end_phase()
        self.assertEqual((u.hp, v.shield, u.memory['涅槃']), (1000, 333, 1))

    def test_defeated_at_precedes_verdict_and_defeated_after_follows_it(self):
        for uid, key, at_verdict in [(4643, '星执者', True), (3788, '辛之印记', False)]:
            b = Battle([panel(3586)], [uid], limit=1)
            u, v = b.front(0), b.front(1)
            u.give('先制', 1, 6)
            seen = []
            with patch.object(b, 'after_use', side_effect=lambda c: setattr(c.target, 'hp', 0)), \
                    patch.object(b, 'verdict', side_effect=lambda c: seen.append(key in b.party[1])):
                b.step(26056, b.actions(1)[0])
            self.assertIn(key, b.party[1])
            self.assertEqual(seen, [at_verdict])


class EffectPrerequisites(unittest.TestCase):
    def test_rong_cannot_steal_while_prohibited_or_issue_conditional_penalty(self):
        b = Battle([panel(4950, 957)], [panel(3586)])
        u, v = b.front(0), b.front(1)
        u.give('禁止强化', 2)
        b.change(v, 2, ('def',))
        c = b.execute(u, 38566, True)
        self.assertFalse(c.invalid or c.missed)
        self.assertEqual((v.stages['def'], u.stages['def']), (2, 0))
        self.assertNotIn('降先制', v.effects)

    def test_removing_an_enemy_boost_is_enough_even_at_cap(self):
        b = Battle([3586], [3586])
        u, v = b.front(0), b.front(1)
        b.change(u, 6)
        b.change(v, 1)
        self.assertTrue(b.steal(u, v))
        self.assertFalse(v.up)
        self.assertEqual(u.stages['atk'], 6)

    def test_sorensen_scales_from_missing_hp(self):
        for lost in (0, 80, 450):
            b = Battle([panel(3414)], [panel(3673)])
            u, v = b.front(0), b.front(1)
            b.change(u, 1)
            u.hp -= lost
            b.end_phase()
            self.assertEqual(v.hp, 1000-min(lost, 333))
            self.assertEqual(u.hp, 1000-lost+min(lost, 333))


if __name__ == '__main__':
    unittest.main()
