"""Rules 6–10. Each example targets a client glossary boundary, not a replay checksum."""
import json
from pathlib import Path
import tempfile
import unittest
from tests.pvp import finish_replacement

from pvp.engine import Battle
from pvp.session import Match
from tests.pvp import NEUTRAL


class CurtainEntries(unittest.TestCase):
    regular = (38225, 38226, 38227, 38228)

    @classmethod
    def butterfly(cls, first):
        return dict(uid=4861, moves=[first]+[move for move in cls.regular if move != first])

    def test_white_uses_only_hp_at_each_new_entry_and_has_no_retroactive_tick(self):
        for seat in (0, 1):
            teams = [[4861, NEUTRAL], [NEUTRAL, 3022]][::1 if seat == 0 else -1]
            b = Battle(*teams, experimental=True, audit=True)
            u, v = b.front(seat), b.front(1-seat)
            self.assertEqual((u.hp, u.maxhp), (477, 481))
            self.assertEqual(v.hp, v.maxhp)
            b.start()
            self.assertEqual(u.hp, 477)
            b.switch(seat, 1)
            b.set_hp(u, 201, '测试')
            b.switch(seat, 0)
            self.assertEqual(u.hp, 199)
            b.switch(1-seat, 1)
            other = b.front(1-seat)
            self.assertEqual(other.hp, other.maxhp-other.maxhp//100)
            self.assertTrue(all(row['residual'] == 0 for row in b.ledger.report(b)['net']))
        old = Battle([4861], [NEUTRAL], experimental=True, rules_version=9)
        self.assertEqual(old.front(0).hp, 481)

    def test_red_uses_only_unique_highest_status_resistance_until_departure(self):
        from pvp.passives import status_resistance
        for sleep in (24, 25, 26):
            lead = dict(uid=NEUTRAL, resist={'睡眠': sleep, '中毒': 25, '固定': 50})
            b = Battle([lead, self.butterfly(38228)], [NEUTRAL], experimental=True)
            u = b.front(0)
            self.assertEqual(status_resistance(b, u, '睡眠'), sleep + 20 * (sleep > 25))
            self.assertEqual(status_resistance(b, u, '中毒'), 25 + 20 * (sleep < 25))
            self.assertEqual((u.resist['睡眠'], u.resist['中毒'], u.resist['固定']), (sleep, 25, 50))
            b.switch(0, 1)
            self.assertEqual(status_resistance(b, u, '睡眠'), sleep)

    def test_blue_grants_one_turn_of_tempering_before_true_damage(self):
        b = Battle([NEUTRAL, self.butterfly(38227)], [NEUTRAL], experimental=True)
        u, v = b.front(0), b.front(1)
        self.assertIn('砥砺', u.status)
        b.damage(v, u, 100, '真实')
        self.assertEqual(u.hp, u.maxhp - 20)
        b.finish_conditions(with_hooks=True)
        self.assertNotIn('砥砺', u.status)

    def test_yellow_blocks_critical_hits_for_two_turns_only(self):
        b = Battle([dict(uid=NEUTRAL, panel={'hp': 2000}), self.butterfly(38226)],
                   [NEUTRAL], experimental=True, seed=6)
        u, v = b.front(0), b.front(1)
        v.give('必暴', 3, removable=False)
        for turn in (1, 2, 3):
            b.start()
            c = b.execute(v, 10008, True)
            self.assertTrue(c.crit)
            self.assertEqual(c.blocked, turn < 3)
            self.assertEqual(bool(c.damage), turn == 3)
            b.finish_conditions(with_hooks=True)
            b._finish_turn()

    def test_black_failure_halves_only_three_kinds_even_if_other_effects_apply(self):
        for blocked in (False, True):
            b = Battle([NEUTRAL, 3022], [dict(uid=NEUTRAL, panel={'hp': 2000})], experimental=True)
            b.party[0]['幕'] = 5
            u, v = b.teams[0][1], b.front(1)
            if blocked:
                u.charges['免异常'] = 1
            b.switch(0, 1)
            self.assertEqual('狂暴' in u.status, not blocked)
            for kind in ('攻击', '固定', '百分比'):
                self.assertEqual(b.damage(u, v, 50, kind), 25 if blocked else 50)
            self.assertEqual(b.damage(u, v, 50, '真实'), 50)
            self.assertEqual(b._outgoing_amount(u, 50, '属性'), 50)
            if blocked:
                u.give('固定百分比输出降低', 1, .5)
                self.assertEqual(b.damage(u, v, 50, '固定'), 12)
                self.assertEqual(u.effects['黑幕降伤'].stop, u.turn + 3)


class SeaOfTrees(unittest.TestCase):
    def test_source_arguments_and_missing_linked_skills_fail_closed(self):
        from copy import deepcopy
        from unittest.mock import patch
        from pvp import trial_effects as effects
        for change, new in (
            ('29211', [[2190, [9]]]), ('29211', [[2190, [11]], [2190, [11]]]),
            ('22517', [[5, [4, 100, -1]]]), ('19461', []),
        ):
            refs = deepcopy(effects.references())
            refs['skills'][change] = new
            try:
                effects._plan.cache_clear()
                with patch.object(effects, 'references', return_value=refs):
                    self.assertFalse(effects.has(29211, 2190))
                    b = Battle([3739], [NEUTRAL], experimental=True)
                    self.assertEqual(b.front(0).maxhp, 491)
            finally:
                effects._plan.cache_clear()

    def test_blocked_recovery_does_not_remove_the_cap_until_after_the_turn(self):
        b = Battle([NEUTRAL, 3739], [NEUTRAL], experimental=True, audit=True)
        u = b.teams[0][1]
        u.give('湮灭', 1)
        b.switch(0, 1)
        self.assertEqual((u.hp, u.maxhp), (491, 594))
        b.finish_conditions(with_hooks=True)
        self.assertEqual((u.hp, u.maxhp), (491, 491))
        b.switch(0, 0)
        b.switch(0, 1)
        self.assertEqual((u.hp, u.maxhp), (594, 594))
        self.assertTrue(all(row['residual'] == 0 for row in b.ledger.report(b)['net']))

    def test_saved_state_and_explicit_pending_labels_are_versioned(self):
        from pvp.trial import soul_note
        for uid, mark in ((3739, 1017), (4861, 2046)):
            self.assertIn('待核', soul_note(uid, mark))
            self.assertNotIn('待核未实现', soul_note(uid, mark))
        for rule in (9, 10):
            game = Match([3739, NEUTRAL], [4861, NEUTRAL], experimental=True, rules_version=rule)
            game.play("switch:1", "switch:1", switch_first=1)
            with tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / "fields.json"
                game.save(path)
                record = json.loads(path.read_bytes())
                replay = Match.replay(record, experimental=True)
                self.assertEqual(bool(replay.battle.party[0].get('苍茫树海')), rule == 10)
                self.assertEqual(replay.battle.front(0).hp, 308 if rule == 10 else 311)

    def test_carrying_the_move_on_entry_grants_temporary_cap_once(self):
        from pvp.trial import missing
        regular = dict(uid=3739, moves=[32662, 26426, 32664, 22517])
        for unit, version, hp in ((3739, 9, 491), (regular, 10, 491), (3739, 10, 594)):
            b = Battle([unit, NEUTRAL], [NEUTRAL], experimental=True, audit=True, rules_version=version)
            u = b.front(0)
            self.assertEqual((u.hp, u.maxhp), (hp, hp))
            b.switch(0, 1)
            b.switch(0, 0)
            self.assertEqual((u.hp, u.maxhp), (hp, hp))
            self.assertTrue(all(row['residual'] == 0 for row in b.ledger.report(b)['net']))
        self.assertIn('2190', missing(3739, 29211, rules_version=9))
        self.assertNotIn('2190', missing(3739, 29211, rules_version=10))

    def test_true_damage_and_expiry_use_distinct_windows(self):
        b = Battle([3739, NEUTRAL], [NEUTRAL], experimental=True, audit=True)
        u, v = b.front(0), b.front(1)
        b.change(v, 1)
        v.give('必中', 3)
        b.pp(u, -3)
        b.damage(v, u, 3, '固定')
        self.assertTrue(v.up and v.value('必中'))
        b.damage(v, u, 100, '真实')
        self.assertFalse(v.up or v.value('必中'))
        self.assertEqual((u.hp, u.maxhp), (491, 594))
        b.finish_conditions(with_hooks=True)
        self.assertEqual((u.hp, u.maxhp), (491, 491))
        self.assertNotIn('苍茫树海', b.party[0])
        self.assertTrue(all(u.pp[m] == sk.pp - 1 for m, sk in u.skills.items()))
        self.assertTrue(all(row['residual'] == 0 for row in b.ledger.report(b)['net']))

    def test_bench_owner_pays_skill_power_but_only_active_ally_can_purge(self):
        b = Battle([3739, NEUTRAL], [NEUTRAL], experimental=True, audit=True)
        owner, ally = b.teams[0]
        v = b.front(1)
        self.assertTrue(b.party[0].get('苍茫树海'))
        b.switch(0, 1)
        b.start()
        v.give('必中', 2)
        b.change(v, 1)
        c = b.execute(v, 10008, True)
        self.assertEqual(owner.hp, 594 - c.move.power)
        self.assertTrue(v.up and v.value('必中'))
        b.damage(v, ally, 10, '真实')
        self.assertFalse(v.up or v.value('必中'))
        self.assertTrue(all(row['residual'] == 0 for row in b.ledger.report(b)['net']))

    def test_full_210_blocks_repeat_the_linked_effects_without_spending_pp(self):
        for hp, layers in ((999, 0), (1000, 1), (2000, 2)):
            b = Battle([dict(uid=3739, panel={'hp': hp})],
                       [dict(uid=NEUTRAL, panel={'hp': 3000})], experimental=True, audit=True)
            b.start()
            u, v = b.front(0), b.front(1)
            before = dict(u.pp)
            b.execute(v, 10008, True)
            self.assertEqual((v.stages['spd'], v.stages['spe']), (-2*layers, -layers))
            original = v.hp
            b.finish_conditions(with_hooks=True)
            self.assertTrue(100*layers <= original-v.hp <= 200*layers)
            self.assertEqual(u.pp, before)
            self.assertTrue(all(row['residual'] == 0 for row in b.ledger.report(b)['net']))


class OpeningPanels(unittest.TestCase):
    def test_executors_change_hp_at_full_and_cap_on_loss(self):
        from pvp import soul_group_b_tail as source
        for bench in (False, True):
            b = Battle(([NEUTRAL] if bench else []) + [4258], [NEUTRAL], experimental=True, audit=True)
            owner = b.teams[0][-1]
            self.assertEqual((owner.memory['执行者'], owner.maxhp, owner.hp), (5, 525, 525))
            self.assertEqual(owner.base['hp'], 485)
            source._executors(b, owner, 4)
            self.assertEqual((owner.hp, owner.maxhp), (517, 517))
            source._executors(b, owner, 4)
            self.assertEqual((owner.hp, owner.maxhp), (517, 517))
            b.set_hp(owner, 180, '测试')
            source._executors(b, owner, 3)
            source._executors(b, owner, 4)
            self.assertEqual((owner.hp, owner.maxhp), (180, 517))
            if bench:
                b.switch(0, 1)
                self.assertEqual(owner.maxhp, 517)
            self.assertTrue(all(row['residual'] == 0 for row in b.ledger.report(b)['net']))
        old = Battle([4258], [NEUTRAL], experimental=True, rules_version=8)
        self.assertEqual(old.front(0).maxhp, 485)

    def test_executors_do_not_revive_or_restore_a_vanished_unit(self):
        from pvp import soul_group_b_tail as source
        b = Battle([4258, NEUTRAL], [NEUTRAL], experimental=True)
        u = b.front(0)
        u.hp = 0
        b.resolve_ko()
        self.assertEqual((u.hp, u.maxhp, u.memory['执行者']), (0, 485, 0))
        u.maxhp = 0
        u.memory['消逝'] = 1
        source._executors(b, u, 2)
        self.assertEqual((u.hp, u.maxhp), (0, 0))

    def test_tortoise_opening_is_once_and_does_not_use_raised_defenses(self):
        for side in (0, 1):
            teams = [[NEUTRAL], [NEUTRAL, 4995]][::1 if side else -1]
            b = Battle(*teams, experimental=True, audit=True)
            u = b.teams[side][1]
            self.assertEqual((u.hp, u.maxhp, u.base['spe']), (473, 473, 216))
            self.assertEqual([u.base[k] for k in ('atk', 'spa', 'def', 'spd')], [318, 308, 358, 358])
            b.trigger('initialize', u)
            b.switch(side, 1)
            self.assertEqual((u.hp, u.maxhp), (473, 473))
        for version, hp in ((8, 1000), (9, 1046)):
            b = Battle([dict(uid=4995, panel={'hp': 1000, 'def': 103, 'spd': 204})],
                       [NEUTRAL], experimental=True, rules_version=version)
            self.assertEqual(b.front(0).hp, hp)


class MatrixAndExchange(unittest.TestCase):
    @staticmethod
    def setup_matrix(rules=9):
        b = Battle([4333, NEUTRAL], [NEUTRAL, 3022], experimental=True, rules_version=rules, audit=True)
        u, v = b.front(0), b.front(1)
        for mid in v.pp:
            v.pp[mid] = v.skills[mid].pp
        return b, u, v

    def test_enemy_entry_fires_once_per_arrival(self):
        for side in (0, 1):
            teams = [[4333], [NEUTRAL, 3022]][::1 if not side else -1]
            b = Battle(*teams, experimental=True)
            u, v = b.front(side), b.front(1-side)
            self.assertEqual((list(v.pp.values()).count(0), u.charges['个人下次必暴']), (1, 2))
            u.charges['个人下次必暴'] = 1
            b.switch(1-side, 1)
            self.assertEqual((list(b.front(1-side).pp.values()).count(0), u.charges['个人下次必暴']), (1, 2))
        old = Battle([4333], [NEUTRAL], experimental=True, rules_version=8)
        self.assertNotIn(0, old.front(1).pp.values())

    def test_attack_and_attribute_thresholds_are_independent(self):
        for attack, buff in ((10, 7), (10, 8), (11, 7), (11, 8)):
            b, u, v = self.setup_matrix()
            v.pp[10008], v.pp[20017] = attack, buff
            b.start()
            for sid, skill in v.skills.items():
                v.pp[sid] = skill.pp
            b.set_hp(u, 400, '测试')
            expected = 50 if attack == 10 else 100
            self.assertEqual(b.damage(v, u, 100, '攻击'), expected)
            self.assertEqual(b.damage(v, u, 100, '固定'), expected)
            self.assertEqual(b.damage(v, u, 40, '百分比'), 40)
            self.assertEqual(b.damage(v, u, 40, '真实'), 40)
            before = u.hp
            b.finish_conditions(with_hooks=True)
            self.assertEqual(u.hp-before, u.maxhp//3 if buff == 7 else 0)
            self.assertTrue(all(row['residual'] == 0 for row in b.ledger.report(b)['net']))

    def test_only_hit_effects_at_low_pp_are_muted(self):
        for pp in (10, 11):
            b, u, v = self.setup_matrix()
            v.pp[10008] = pp
            b.start()
            c = b.execute(v, 10008, True)
            self.assertFalse(c.invalid or c.missed)
            self.assertGreater(c.damage, 0)
            self.assertEqual(c.hit_muted, pp == 10)
        b, u, v = self.setup_matrix()
        b.switch(0, 1)
        v.pp[10008] = 1
        self.assertFalse(b.execute(v, 10008, True).hit_muted)

    def test_critical_and_normal_hits_take_separate_paths(self):
        for guaranteed in (False, True):
            b = Battle([4333], [dict(uid=NEUTRAL, panel={'hp': 1100, 'def': 400, 'spd': 400})],
                       seed=3, experimental=True, audit=True)
            u, v = b.front(0), b.front(1)
            b.start()
            if not guaranteed:
                u.charges.pop('个人下次必暴')
            b.set_hp(u, 100, '测试')
            for mid, skill in v.skills.items():
                v.pp[mid] = skill.pp
            c = b.execute(u, 35684, True)
            self.assertEqual(c.crit, guaranteed)
            self.assertEqual(u.charges['个人下次必暴'], int(guaranteed))
            self.assertEqual(list(v.pp.values()).count(0), int(guaranteed))
            # 35684 drains 198 on its own. Only a non-critical hit adds the soul drain.
            self.assertEqual(1100 - v.hp - c.damage, 198 + (0 if guaranteed else 1100//3))
            self.assertTrue(all(row['residual'] == 0 for row in b.ledger.report(b)['net']))

    def test_owner_departure_clears_matrix_even_on_same_turn_reentry(self):
        b, u, v = self.setup_matrix()
        v.pp[10008] = v.pp[20017] = 0
        b.start()
        self.assertEqual(b.damage(v, u, 100, '攻击'), 50)
        b.switch(0, 1)
        b.switch(0, 0)
        self.assertEqual(b.damage(v, u, 100, '攻击'), 100)
        self.assertEqual(b.damage(v, u, 100, '固定'), 100)
        before = u.hp
        b.finish_conditions(with_hooks=True)
        self.assertEqual(u.hp, before)

    def test_fear_only_when_exchange_gives_the_entrant_more_hp(self):
        for side in (0, 1):
            for seed, fear in ((1, True), (2, False)):
                teams = [[NEUTRAL, 4972], [NEUTRAL]][::-1 if side else 1]
                b = Battle(*teams, seed=seed, experimental=True, audit=True)
                u, v = b.teams[side][1], b.front(1-side)
                b.set_hp(u, 80, '测试')
                b.set_hp(v, 240, '测试')
                b.switch(side, 1)
                self.assertEqual((u.hp, v.hp), (240, 80))
                self.assertEqual('害怕' in v.status, fear)
                self.assertFalse(v.value('封属'))
                self.assertTrue(all(row['residual'] == 0 for row in b.ledger.report(b)['net']))

    def test_direct_exchange_uses_two_original_values_no_heal_or_damage(self):
        for version in (8, 9):
            b = Battle([NEUTRAL, 4972], [dict(uid=NEUTRAL, panel={'hp': 600})],
                       experimental=True, audit=True, rules_version=version)
            entrant = b.teams[0][1]
            b.set_hp(entrant, 310, '测试')
            b.set_hp(b.front(1), 180, '测试')
            b.switch(0, 1)
            if version == 8:
                self.assertEqual((entrant.hp, b.front(1).hp), (310, 180))
                continue
            self.assertEqual((entrant.hp, b.front(1).hp), (180, 310))
            self.assertTrue(b.front(1).value('封属'))
            self.assertTrue(all(row['residual'] == 0 for row in b.ledger.report(b)['net']))
        b = Battle([4972], [dict(uid=NEUTRAL, panel={'hp': 600})], experimental=True)
        self.assertEqual((b.front(0).hp, b.front(1).hp), (381, 381))
        self.assertFalse(b.front(1).value('封属') or b.front(1).status)


class FinalWings(unittest.TestCase):
    """413 can restore HP without reversing the loss of a whole team."""

    @staticmethod
    def two_turns(rules, wing_side, *, limit=50):
        teams = [[dict(uid=4950, panel={'atk': 500})],
                 [dict(uid=NEUTRAL, panel={'hp': 50}), dict(uid=2987, panel={'hp': 70})]]
        if wing_side == 0:
            teams.reverse()
        m = Match(*teams, seed=1, limit=limit, experimental=True, rules_version=rules)
        for move in (10008, 19100):
            pair = [38566, 38566]
            pair[wing_side] = move
            m.play(*pair)
        return m

    def test_no_reopening_after_last_ko_in_either_seat(self):
        for side in (0, 1):
            for limit in (2, 50):
                with self.subTest(side=side, limit=limit):
                    m = self.two_turns(9, side, limit=limit)
                    b = m.battle
                    self.assertEqual((b.done, b.winner, b.finish_reason), (True, 1-side, '阵亡'))
                    self.assertEqual(b.pending, ())
                    self.assertEqual((b.actions(0), b.actions(1)), ([], []))
                    ally, wing = b.teams[side]
                    self.assertIs(b.front(side), wing)
                    self.assertEqual((ally.hp, ally.entries), (50, 1))
                    self.assertEqual(m.steps[-1]['state']['settlement_alive'], [side, 1-side])
                    self.assertTrue(any('复活波克尔' in row for row in b.log))
                    self.assertTrue(any('胜负已锁定' in row for row in b.log))
                    self.assertTrue(all(r['residual'] == 0 for r in m.steps[-1]['trace']['net']))
                    with tempfile.TemporaryDirectory() as folder:
                        path = Path(folder) / 'wing.json'
                        m.save(path)
                        raw = json.loads(path.read_text(encoding='utf8'))
                        fresh = Match.replay(raw, experimental=True)
                        self.assertEqual(fresh.battle.winner, 1-side)
                        raw['steps'][-1]['state']['settlement_alive'][side] = 1
                        with self.assertRaises(ValueError):
                            Match.replay(raw, experimental=True)

    def test_both_teams_gone_is_independent_of_owner_order(self):
        for host in (0, 1):
            b = Battle([2987, NEUTRAL], [2987, NEUTRAL], host=host, experimental=True)
            for wing, reserve in b.teams:
                wing.hp = reserve.hp = 0
                reserve.out = True
            b.resolve_ko()
            self.assertTrue(b.done)
            self.assertIsNone(b.winner)
            self.assertEqual(b.snapshot()['settlement_alive'], [0, 0])
            self.assertTrue(all(team[1].hp for team in b.teams))

    def test_ko_with_a_survivor_keeps_the_real_choice(self):
        b = Battle([2987, NEUTRAL, 3022], [NEUTRAL], experimental=True)
        wing, fallen, live = b.teams[0]
        wing.hp = fallen.hp = 0
        fallen.out = True
        b.resolve_ko()
        self.assertFalse(b.done)
        self.assertNotIn('settlement_alive', b.snapshot())
        self.assertEqual(b.actions(0), ['switch:1', 'switch:2'])
        b.step('switch:1', b.actions(1)[0])
        self.assertIs(b.front(0), fallen)
        self.assertGreater(live.hp, 0)

    def test_reserve_body_is_not_a_wipe(self):
        for host in (0, 1):
            b = Battle([4950], [2987, NEUTRAL], host=host, experimental=True)
            b.front(0).hp = 0
            wing, ally = b.teams[1]
            wing.hp = ally.hp = 0
            ally.out = True
            b.resolve_ko()
            self.assertEqual((b.done, b.winner), (True, 0))
            self.assertGreater(b.front(0).hp, 0)
            self.assertIsNone(b.front(0).reserve)
            self.assertEqual(b.snapshot()['settlement_alive'], [1, 0])

    def test_rule_eight_keeps_the_previous_return_to_play(self):
        m = self.two_turns(8, 1)
        self.assertFalse(m.battle.done)
        self.assertEqual(m.battle.front(1).uid, NEUTRAL)
        self.assertNotIn('settlement_alive', m.steps[-1]['state'])


class VersionedRules(unittest.TestCase):
    def test_new_matches_use_the_reviewed_resolver(self):
        m = Match([2724], [4468], experimental=True)
        self.assertEqual(m.setup['rules_version'], 16)
        self.assertTrue(m.battle.front(0).value('幻影留命'))
        self.assertTrue(m.battle.front(1).charges['永昌玺'])

    def test_preexisting_soulmarks_are_inherited_by_both_resolvers(self):
        for version in (5, 6):
            with self.subTest(version=version):
                b = Battle([2724], [4364], experimental=True, rules_version=version)
                u, v = b.front(0), b.front(1)
                self.assertFalse(b.inflict(v, u, '麻痹'))
                b.damage(v, u, u.maxhp, '真实')
                self.assertEqual(u.hp, 1)
                self.assertGreater(v.charges['群辉加护'], 0)


class SimultaneousEntry(unittest.TestCase):
    """355. The command order is independent of who hosts the match."""

    def test_both_fronts_are_installed_before_first_effect(self):
        for host in (0, 1):
            for first in (0, 1):
                with self.subTest(host=host, first=first):
                    m = Match([NEUTRAL, 3740], [4866, 3512], host=host, experimental=True)
                    m.play('switch:1', 'switch:1', switch_first=first)
                    events = m.steps[-1]['events']
                    names = [s.split()[1] for s in events if s.endswith(' 登场')]
                    self.assertEqual(names, ['怒涛·沧岚', '帝皇之御'][::1 if first == 0 else -1])
                    self.assertIs(m.battle.front(0).rival, m.battle.front(1))
                    self.assertIs(m.battle.front(1).rival, m.battle.front(0))
                    self.assertEqual(m.steps[-1]['switch_first'], first)

    def test_dual_replacement_allows_the_recorded_order(self):
        b = Battle([NEUTRAL, 3740, 3512], [NEUTRAL, 3512, 3740], experimental=True)
        b.front(0).hp = b.front(1).hp = 0
        b.resolve_ko()
        self.assertEqual(len(b.pending), 2)
        events = b.step('switch:1', 'switch:1', switch_first=1)
        self.assertEqual([s.split()[1] for s in events if s.endswith(' 登场')], ['帝皇之御', '怒涛·沧岚'])
        self.assertEqual(b.turn, 2)

    def test_order_validation_precedes_rng_and_state_changes(self):
        for first, right, version in ((True, 'switch:1', 6), (2, 'switch:1', 6),
                                      (1, 20017, 6), (0, 'switch:1', 5)):
            m = Match([NEUTRAL, 3740], [NEUTRAL, 3512], experimental=True, rules_version=version)
            b = m.battle
            before = b.snapshot(), b.rng.getstate()
            with self.assertRaises(ValueError):
                m.play('switch:1', right, switch_first=first)
            self.assertEqual((b.snapshot(), b.rng.getstate()), before)
            self.assertEqual(m.steps, [])

    def test_order_survives_save_and_tampering_is_rejected(self):
        m = Match([NEUTRAL, 3740], [4866, 3512], experimental=True)
        m.play('switch:1', 'switch:1', switch_first=0)
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/'double.json'
            m.save(path)
            data = json.loads(path.read_text(encoding='utf8'))
        restored = Match.replay(data, experimental=True)
        self.assertEqual(restored.steps, m.steps)
        data['steps'][0]['switch_first'] = 1
        with self.assertRaises(ValueError):
            Match.replay(data, experimental=True)

    def test_cli_can_record_the_first_switch(self):
        from contextlib import redirect_stdout
        from io import StringIO
        from unittest.mock import patch
        from pvp.cli import play
        m = Match([NEUTRAL, 3740], [NEUTRAL, 3512], limit=1, experimental=True)
        indices = [str(m.battle.actions(s).index('switch:1')+1) for s in (0, 1)]
        with patch('sys.stdin', StringIO('\n'.join([*indices, '1', '']))), redirect_stdout(StringIO()):
            play(m, False)
        self.assertEqual(m.steps[0].get('switch_first'), 0)


class HitVerdict(unittest.TestCase):
    def test_evasion_invalidates_attack_without_triggering_hit_effects(self):
        for version in (5, 6):
            b = Battle([4950], [NEUTRAL], experimental=True, rules_version=version, audit=True)
            u, v = b.front(0), b.front(1)
            v.give('闪避攻击', 1)
            before = v.hp
            c = b.execute(u, 38566, True)
            self.assertEqual((c.invalid, c.missed), (version == 6, version == 5))
            self.assertEqual((v.hp, c.damage, c.raw), (before, 0, 0))
            self.assertNotIn('讨', v.marks)
            self.assertEqual(u.pp[38566], 19)

    def test_sure_hit_bypasses_dodge_but_does_not_remove_attack_immunity(self):
        b = Battle([4950], [NEUTRAL], experimental=True)
        u, v = b.front(0), b.front(1)
        v.give('闪避攻击', 1)
        v.give('免攻', 1)
        self.assertTrue(b.execute(u, 38567, True).invalid)
        self.assertNotIn('讨', v.marks)
        b.purge(v)
        v.give('闪避攻击', 1)
        c = b.execute(u, 38567, True)
        self.assertFalse(c.missed or c.invalid)
        self.assertGreater(c.damage, 0)

    def test_accuracy_miss_remains_distinct_even_when_a_dodge_is_available(self):
        from dataclasses import replace
        b = Battle([NEUTRAL], [NEUTRAL], experimental=True)
        u, v = b.front(0), b.front(1)
        u.skills[10008] = replace(u.skills[10008], accuracy=0)
        v.temp['闪避'] = 1
        c = b.execute(u, 10008, True)
        self.assertEqual((c.missed, c.invalid), (True, False))

    def test_1579_dodge_uses_state_at_use_and_respects_sure(self):
        for boosted, sure in ((False, False), (True, False), (False, True)):
            b = Battle([NEUTRAL], [dict(uid=4355, soul=1579)], experimental=True)
            u, v = b.front(0), b.front(1)
            if boosted:
                b.change(v, 1, ('spe',))
            if sure:
                u.give('必中', 1)
            c = b.execute(u, 10008, True)
            self.assertEqual((c.invalid, c.missed, c.damage > 0),
                             (not (boosted or sure), False, boosted or sure))

    def test_dodge_can_trigger_skill_invalid_compensation(self):
        b = Battle([3291], [NEUTRAL], seed=4, experimental=True)
        u, v = b.front(0), b.front(1)
        v.give('闪避攻击', 1)
        c = b.execute(u, 30376, True)
        self.assertTrue(c.invalid)
        self.assertEqual(u.memory['星皇之怒'], 1)


class ActionWindows(unittest.TestCase):
    def test_tao_waits_for_end_after_lianzhu_and_only_runs_once(self):
        for version in (5, 6):
            b = Battle([4950], [dict(uid=NEUTRAL, panel={'hp': 1600}), dict(uid=3740, panel={'hp': 1600})],
                       experimental=True, audit=True, rules_version=version)
            b.teams[1][1].marks['连诛'] = 1
            b.step(38568, 20017)
            packets = [(e['phase'], e['skill'], e['loss']) for e in b.ledger.report(b)['events'] if e['loss']]
            # 578 on use deals 1/8 to the marked bench. 577 at attack end
            # then tests the active target's zero attack damage, for 1/2.
            expected = ([('行动后', 38568, 200), ('行动结束', 38568, 800)] if version == 6 else
                        [('先手行动', 38568, 800), ('先手行动', 38568, 200)])
            self.assertEqual(packets, expected)
            self.assertEqual(b.front(1).marks['讨'], 1)

    def test_rage_follows_main_action_without_a_second_pp_cost_or_second_gift(self):
        b = Battle([3291], [dict(uid=NEUTRAL, panel={'hp': 1600})], experimental=True, audit=True)
        u = b.front(0)
        u.hp -= 250
        u.charges['怒概率'] = 1
        before = u.pp[30376]
        b.step(30376, 20017)
        events = [(e['phase'], e['kind'], e['skill']) for e in b.ledger.report(b)['events']]
        self.assertEqual(events, [('使用技能时', '攻击', 30376), ('行动结束', '恢复', None),
                                  ('额外行动', '攻击', 30376), ('额外行动', '百分比', 30376)])
        self.assertEqual((u.uses[30376], u.pp[30376], u.memory['星皇之怒']), (1, before-1, 1))

    def test_405_blocks_all_recovery_during_own_action_only(self):
        b = Battle([NEUTRAL], [NEUTRAL], experimental=True)
        u, v = b.front(0), b.front(1)
        u.hp -= 100
        u.give('禁疗', 1)
        b.action_start(u, 10008)
        self.assertEqual(b.heal(u, 20, skill=False), 0)
        self.assertEqual(b.heal(u, 20), 0)
        b.action_end(u)
        b.action_start(v, 10008)
        self.assertEqual(b.heal(u, 20), 20)
        b.action_end(v)

    def test_gift_is_after_the_action_even_with_skill_healing_sealed(self):
        b = Battle([dict(uid=NEUTRAL, panel={'hp': 800}), 3291], [NEUTRAL], experimental=True)
        u = b.front(0)
        u.hp = 300
        u.give('禁疗', 1)
        b.step(20017, 20017)
        self.assertEqual(u.hp, 400)


class TurnBoundary(unittest.TestCase):
    def test_one_turn_defense_expires_before_after_turn_but_two_turns_remain(self):
        # 330 precedes 329. The final tick of 22 still occurs after expiry.
        for version, duration, hp in ((5, 1, 800), (6, 1, 700), (6, 2, 800)):
            b = Battle([dict(uid=NEUTRAL, panel={'hp': 800})], [NEUTRAL],
                       experimental=True, rules_version=version)
            u = b.front(0)
            u.status['烈焰诅咒'] = 2
            u.give('免百分比', duration)
            b.end_phase()
            self.assertEqual(u.hp, hp)
            self.assertNotIn('烈焰诅咒', u.status)

    def test_next_effect_not_activated_early_and_remaining_time_debits_once(self):
        b = Battle([NEUTRAL], [NEUTRAL], experimental=True)
        u = b.front(0)
        u.give('先制', 2, 3)
        u.give('免百分比', 1, later=True)
        u.temp['精灵先制'] = 7
        b.end_phase()
        self.assertFalse(u.value('免百分比'))
        self.assertNotIn('精灵先制', u.temp)
        self.assertEqual(u.info()['effects']['先制']['left'], 1)
        u.give('免攻击', 1)
        b.inflict(u, u, '中毒', 1)
        b.turn += 1
        b.start()
        self.assertEqual(u.value('先制'), 3)
        self.assertTrue(u.value('免百分比') and u.value('免攻击'))
        self.assertIn('中毒', u.status)
        b.end_phase()
        self.assertFalse(u.value('先制') or u.value('免攻击') or u.value('免百分比'))

    def test_point_priority_applies_at_the_same_boundary_only(self):
        # 338 changes simultaneous end effects independently of 339/340.
        for bonus, first in ((0, 0), (2, 1)):
            b = Battle([NEUTRAL], [NEUTRAL], experimental=True, audit=True, host=0)
            a, d = b.front(0), b.front(1)
            b.initiative = (1, 0)
            d.give('时点先制', 1, bonus, removable=False)
            self.assertEqual(b.priority(1, 10008), 1)
            for u in (a, d):
                u.give('圣甲气魄', 1, 10)
                u.status['沉默'] = 2
            b.end_phase()
            packets = b.ledger.report(b)['events']
            self.assertEqual([p['source']['side'] for p in packets if p['kind'] == '固定'], [first, 1-first])
            self.assertEqual([p['target']['side'] for p in packets if p['kind'] == '百分比'], [0, 1])


class DefeatWindows(unittest.TestCase):
    @staticmethod
    def duel(uid, version=6):
        b = Battle([uid], [{'uid': NEUTRAL, 'panel': {'hp': 1}}, 4364],
                   experimental=True, rules_version=version, audit=True)
        u = b.front(0)
        u.hp -= 300
        if uid == 4586:
            u.charges['空元之烙'] = 1
        return b

    def test_413_precedes_all_414_rewards_including_soul_1727(self):
        for uid, mid, label in ((3847, 38455, '击败后'), (4586, 36998, '空元之烙·击败'),
                                (4515, 36657, '升级北冥狂刃')):
            for version in (5, 6):
                with self.subTest(uid=uid, version=version):
                    b = self.duel(uid, version)
                    b.step(mid, 10008)
                    report = b.ledger.report(b)
                    phase = '击败对手后' if version >= 6 else '击败判定'
                    self.assertEqual([(r['phase'], r['skill']) for r in report['rules']
                                      if label in r['name'] and r['triggered']], [(phase, mid)])
                    if uid != 4515:
                        self.assertEqual(b.front(0).hp, b.front(0).maxhp)
                        self.assertEqual([e['phase'] for e in report['events']
                                          if e['kind'] == '恢复' and e['after'] > e['before']], [phase])
                    if version >= 6:
                        points = [p['phase'] for p in b.timeline if 'hook' not in p]
                        expected = ['被击败时', '击败判定', '被击败后', '击败对手后', '自动补位']
                        self.assertEqual([p for p in points if p in expected], expected)

    def test_winner_must_still_be_alive_after_the_losers_last_effect(self):
        from unittest.mock import patch
        b = self.duel(3847)
        u, v = b.front(0), b.front(1)
        seen = []
        original = b.trigger

        def last_word(phase, unit, *args):
            if phase == 'defeated' and unit is v:
                seen.append((b.phase, u.hp < u.maxhp))
                u.hp = 0
            return original(phase, unit, *args)

        with patch.object(b, 'trigger', last_word):
            b.step(38455, 10008)
        self.assertEqual(seen, [('被击败后', True)])
        self.assertFalse(any(e['kind'] == '恢复' and e['after'] > e['before']
                             for e in b.ledger.report(b)['events']))

    def test_no_victory_credit_for_an_old_target_stay(self):
        from pvp.state import Cast
        b = self.duel(3847)
        u, v = b.front(0), b.front(1)
        c = Cast(u, v, u.skills[38455], True)
        b.switch(1, 1)
        b.switch(1, 0)
        v.hp = 0
        from unittest.mock import patch
        with patch('pvp.registry.move_hook') as hook:
            b.verdict(c)
            hook.assert_not_called()


class FieldWindows(unittest.TestCase):
    def test_deployment_drain_precedes_the_guardians_summon(self):
        for version in (5, 6):
            with self.subTest(version=version):
                b = Battle([3432, {'uid': 3788, 'panel': {'hp': 1200}}], [4766],
                           audit=True, rules_version=version)
                b.party[0]['后继吸取分母'] = 4
                b.switch(0, 1)
                u = b.front(0)
                self.assertEqual((u.hp, u.memory['辛']), (900, 1200) if version >= 6 else (1080, 1020))
                if version >= 6:
                    hit = next(e for e in b.ledger.report(b)['events'] if e['kind'] == '百分比')
                    self.assertEqual(hit['phase'], '出战时')
                    self.assertNotIn('后继吸取分母', b.party[0])

    def test_distinct_windows_bind_both_slots_before_any_entry(self):
        b = Battle([NEUTRAL, 3550, 3432], [4766, 3711, 3586], experimental=True, audit=True)
        b.step('switch:1', 'switch:1', switch_first=0)
        hooks = [(t['phase'], t['uid']) for t in b.timeline if t.get('hook') == 'enter']
        self.assertEqual(hooks, [('出战时', 3711), ('出战后', 3550)])
        phases = [t['phase'] for t in b.timeline if 'hook' not in t]
        order = ['下场时', '下场后', '切换', '出战时', '出战后', '登场时']
        self.assertEqual([p for p in phases if p in order], order)
        self.assertIs(b.front(0).rival, b.front(1))
        # Four on deployment. No enemy selection on the double switch costs one at end.
        self.assertEqual(b.front(1).memory['宁界之律'], 3)
        self.assertEqual(b.teams[1][2].hp, b.teams[1][2].maxhp - b.teams[1][2].maxhp//3)

    def test_expel_binds_a_specific_stay_and_requires_a_live_substitute(self):
        b = Battle([3432, 3711], [4766], audit=True)
        u = b.front(0)
        self.assertFalse(b.request_expulsion(b.front(1)))
        self.assertTrue(b.request_expulsion(u))
        self.assertIs(b.front(0), u)
        b.switch(0, 1)
        b.switch(0, 0)
        b.turn += 1
        b.start()
        self.assertIs(b.front(0), u)
        self.assertTrue(b.request_expulsion(u))
        b.teams[0][1].hp = 0
        b.turn += 1
        b.start()
        self.assertIs(b.front(0), u)
        self.assertNotIn('待驱逐场次', u.memory)
        u.hp = 0
        self.assertFalse(b.request_expulsion(u))

    def test_xin_death_is_immediate_but_displacement_waits_for_next_operation(self):
        from pvp import passives
        b = Battle([3788, 4766], [3432, 3711], seed=2)
        u, v = b.front(0), b.front(1)
        u.memory['辛'] = 60
        self.assertEqual(b.damage(v, u, 100, '攻击'), 40)
        self.assertIs(b.front(1), v)
        for kind in ('固定', '百分比'):
            self.assertEqual(passives.damage_resistance(b, u, kind), 100)
            self.assertEqual(b.damage(v, u, 100, kind), 0)
        self.assertFalse(b.change(u, -1))
        self.assertEqual(b.damage(v, u, 10, '真实'), 10)
        b.switch(0, 1)
        b.turn += 1
        b.start()
        self.assertEqual(b.front(1).uid, 3711)
        b.turn += 1
        b.start()
        self.assertEqual(b.front(1).uid, 3711)

    def test_326_xin_dies_with_owner_then_413_grants_successors_mark(self):
        from pvp import passives
        b = Battle([3788, 4766], [3432, 3711], seed=2, audit=True)
        u = b.front(0)
        u.hp = 0
        b._defeated_at()
        self.assertFalse(u.memory['辛'])
        self.assertNotIn('辛之印记', b.party[0])
        b.resolve_ko()
        finish_replacement(b)
        self.assertEqual(b.front(1).uid, 3711)
        self.assertEqual(b.party[0]['辛之印记'], 4)
        for kind in ('固定', '百分比'):
            self.assertEqual(passives.damage_resistance(b, b.front(0), kind), 100)
        self.assertEqual(passives.damage_resistance(b, b.front(0), '暴击'), 0)
        b.turn = 5
        self.assertEqual(passives.damage_resistance(b, b.front(0), '固定'), 0)


class ActiveTurnStart(unittest.TestCase):
    def test_355_and_333_new_front_only_starts_this_turn(self):
        # Blade lowers three stats on start, not on deployment.
        b = Battle([3432, 4903], [4766, 3586], audit=True)
        b.step('switch:1', 'switch:1')
        phases = [p['phase'] for p in b.timeline if 'hook' not in p]
        self.assertLess(phases.index('登场时'), phases.index('回合开始'))
        self.assertLess(phases.index('回合开始'), phases.index('先手行动'))
        starts = [(p['turn'], p['uid']) for p in b.timeline if p.get('hook') == 'start']
        self.assertIn((1, 4903), starts)
        self.assertNotIn((1, 3432), starts)
        self.assertEqual(b.front(0).field_turns, 1)
        self.assertEqual([b.front(1).stages[k] for k in ('atk', 'spa', 'spe')], [-1]*3)

    def test_outgoing_owner_cannot_debuff_the_foe_before_switching(self):
        for version in (5, 6):
            b = Battle([4903, 3432], [4766], rules_version=version, audit=True)
            self.assertEqual(b.front(1).stages['atk'], -1 if version == 5 else 0)
            b.step('switch:1', b.actions(1)[0])
            self.assertEqual(b.teams[0][0].field_turns, 1 if version == 5 else 0)

    def test_start_effects_before_priority_both_read_the_chosen_commands(self):
        from unittest.mock import patch
        b = Battle([4946], [4766], audit=True, host=1)
        selected = b.actions(0)[0], b.actions(1)[0]
        reads = []
        trigger = b.trigger

        def on_start(phase, u, *args):
            if phase == 'start':
                reads.append((b.turn, u.side, u.temp['选择编号'], b.enemy(u).temp['选择编号']))
            return trigger(phase, u, *args)

        with patch.object(b, 'trigger', on_start):
            b.step(*selected)
        self.assertEqual(reads, [(1, 1, *selected[::-1]), (1, 0, *selected)])


class OperationBoundaries(unittest.TestCase):
    def test_399_exiles_the_next_voluntary_choice_only(self):
        # The seal is created at start, after this turn's player choices.
        b = Battle([3986, 4766], [NEUTRAL, 2724, 4766, 3586], experimental=True, seed=3)
        self.assertEqual(sum(isinstance(x, str) for x in b.actions(1)), 3)
        b.step(b.actions(0)[0], 'switch:3')
        eligible = [f'switch:{i}' for i in b.choices(1)]
        excluded = set(eligible) - set(b.actions(1))
        self.assertIn(len(excluded), (1, 2))
        self.assertTrue(set(eligible).intersection(b.actions(1)))
        b.front(1).hp = 0
        b.resolve_ko()
        self.assertTrue(excluded.issubset(b.actions(1)))

    def test_1806_transfers_after_leaving_and_before_arrival(self):
        b = Battle([4600, 4766], [NEUTRAL, 3586], experimental=True, audit=True)
        u, incoming = b.teams[0]
        incoming.memory['未来链接'] = 3
        u.hp = 120
        b.step('switch:1', 'switch:1')
        events = b.ledger.report(b)['events']
        self.assertEqual([e['phase'] for e in events if e['reason'] == '未来链接'],
                         ['下场后', '下场后'])
        self.assertEqual([e['after'] for e in events if e['kind'] == '同步体力'], [120])
        self.assertGreater(incoming.hp, 120)  # Gaia heals at the later battle-end window.

    def test_start_once_when_replacement_opens_another_choice(self):
        from unittest.mock import patch
        b = Battle([4766], [3432, 4422, 3586], audit=True)
        u, v = b.front(0), b.front(1)
        calls = []
        trigger = b.trigger

        def lethal_start(phase, unit, *args):
            if phase == 'start':
                calls.append(unit.uid)
                if unit is u:
                    v.hp = 0
            return trigger(phase, unit, *args)

        with patch.object(b, 'trigger', lethal_start):
            b.step(b.actions(0)[0], b.actions(1)[0])
            self.assertEqual(b.pending, (1,))
            b.step(b.actions(0)[0], 'switch:1')
            b.step(b.actions(0)[0], b.actions(1)[0])
        self.assertEqual(calls, [4766])
        self.assertEqual(b.turn, 2)


class GlossaryConditions(unittest.TestCase):
    def test_515_binds_source_across_departures_but_only_blocks_that_opponent(self):
        b = Battle([4766, 3586], [3432, 4422])
        u, v = b.front(0), b.front(1)
        skill = next(iter(u.pp))
        self.assertTrue(b.inflict(v, u, '狂信', 3))
        self.assertEqual(u.memory['信仰对象'], v.uid)
        pp = u.pp[skill]
        self.assertIsNone(b.execute(u, skill, True))
        self.assertEqual(u.pp[skill], pp)
        b.switch(1, 1)
        self.assertIsNotNone(b.execute(u, skill, True))
        b.switch(0, 1)
        b.switch(0, 0)
        self.assertNotIn('狂信', u.status)
        self.assertTrue(b.inflict(b.front(1), u, '狂信'))
        self.assertEqual(u.memory['信仰对象'], v.uid)
        self.assertIsNotNone(b.execute(u, skill, True))

    def test_517_team_faith_does_not_confuse_a_mirrored_uid(self):
        b = Battle([4766, 3432], [3432])
        u, friend = b.teams[0]
        self.assertTrue(b.inflict(friend, u, '狂信', 2))
        self.assertEqual(u.memory['信仰对象'], b.front(1).uid)
        self.assertIsNotNone(b.execute(u, next(iter(u.pp)), True))

    def test_515_requires_a_successful_attachment_before_a_faith_can_be_set(self):
        b = Battle([4766], [4422])
        u, v = b.front(0), b.front(1)
        u.status['凝滞'] = 3
        self.assertFalse(b.inflict(v, u, '狂信'))
        self.assertFalse(u.memory['信仰对象'])
        u.status.clear()
        u.give('弹控', 1)
        self.assertFalse(b.inflict(v, u, '狂信'))
        self.assertEqual(v.memory['信仰对象'], u.uid)
        self.assertFalse(u.memory['信仰对象'])

    def test_575_limit_also_applies_to_refresh_and_conversion(self):
        b = Battle([4766], [4422])
        u, v = b.front(0), b.front(1)
        self.assertTrue(b.inflict(v, u, '魇昧', 12))
        self.assertEqual(u.status['魇昧'], b.turn + 5)
        self.assertFalse(b.inflict(v, u, '魇昧', 6))
        b.cleanse(u)
        b.inflict(v, u, '烧伤', 3)
        b.convert_status(u, '魇昧', ('烧伤',), turns=8)
        self.assertEqual(u.status['魇昧'], b.turn + 5)

    def test_280_reduces_only_attacks_received_by_the_opponent(self):
        b = Battle([4766], [3586])
        u, v = b.front(0), b.front(1)
        self.assertTrue(b.inflict(u, u, '山神守护', 2))
        self.assertEqual(b.damage(u, v, 100, '攻击'), 20)
        self.assertEqual(b.damage(v, u, 100, '攻击'), 100)
        self.assertEqual(b.damage(u, v, 30, '真实'), 30)
        self.assertEqual(b.damage(u, v, 100, '固定'), 85)  # Innate resistance only.

    def test_legacy_rules_keep_opaque_status_annotations(self):
        b = Battle([4766], [4422], rules_version=5)
        u, v = b.front(0), b.front(1)
        self.assertTrue(b.inflict(v, u, '狂信'))
        self.assertNotIn('信仰对象', u.memory)
        self.assertIsNotNone(b.execute(u, next(iter(u.pp)), True))
        self.assertTrue(b.inflict(v, u, '魇昧', 6))
        self.assertEqual(u.status['魇昧'], 7)


class EffectDurations(unittest.TestCase):
    def test_313_adds_time_at_once_and_410_never_extends_a_current_turn(self):
        from pvp import primitives as fx
        for version in (5, 6):
            for spent in (False, True):
                with self.subTest(version=version, spent=spent):
                    b = Battle([3711], [4766], rules_version=version)
                    u, v = b.front(0), b.front(1)
                    v.acted = spent
                    fx.run(b, u, v, '命中', (fx.give('免弱化', 2, start=fx.ON_ACTION),
                                           fx.give('当回合', 1), fx.give('下回合', 1, start=fx.NEXT)))
                    self.assertEqual(u.effects['免弱化'].stop, 3 + spent)
                    self.assertEqual(u.effects['免弱化'].start, 1 + (spent and version < 6))
                    self.assertEqual(u.effects['当回合'].stop, 2)
                    self.assertEqual((u.effects['下回合'].start, u.effects['下回合'].stop), (2, 3))

    def test_313_reactive_effect_is_purgeable_immediately_after_late_use(self):
        b = Battle([3788], [4766])
        u, v = b.front(0), b.front(1)
        v.acted = True
        b.execute(u, 26542, False)
        self.assertTrue(u.value('虚空桎梏'))
        self.assertEqual(u.effects['虚空桎梏'].stop, b.turn + 4)
        u.effects.pop('锁回合', None)
        self.assertTrue(b.purge(u))
        self.assertNotIn('虚空桎梏', u.effects)

    def test_738_counter_is_immediate_but_triggered_suppression_is_next_turn(self):
        from pvp import trial_extra_timing as timing
        from pvp.state import Cast
        b = Battle([dict(uid=4468, moves=(36387, 28211, 28212, 36391))], [3711], experimental=True)
        u, v = b.front(0), b.front(1)
        v.acted = True
        timing.hit(b, Cast(u, v, u.skills[28211], False), 738, (4, 1))
        self.assertEqual(u.value('属性技反制'), 28211)
        self.assertEqual(u.effects['属性技反制'].stop, 6)
        status = next(m for m in v.skills.values() if not m.attack)
        self.assertTrue(timing.opponent_used(b, u, v, 28211, 738, (4, 1), Cast(v, u, status, True)))
        self.assertFalse(v.value('属性后攻击抑制'))
        self.assertEqual(v.effects['属性后攻击抑制'].start, 2)


class RingTurnTests(unittest.TestCase):
    def test_139_140_reach_real_turn_end_once_and_legacy_is_unchanged(self):
        for version in (5, 6):
            with self.subTest(version=version):
                b = Battle([dict(uid=4258, soul=1482, panel={'hp': 1800, 'spe': 900})],
                           [dict(uid=NEUTRAL, panel={'hp': 3000, 'spe': 20})],
                           rules_version=version, experimental=True, audit=True)
                b.step(27680, 10039)
                report = b.ledger.report(b)
                self.assertEqual([(e['phase'], e['raw']) for e in report['events']
                                  if e['reason'] == '归零诡雷'],
                                 [('回合结束', 300)] if version >= 6 else [])
                self.assertEqual([r['phase'] for r in report['rules']
                                  if '归零屏障回合结束' in r['name']],
                                 ['回合结束'] if version >= 6 else [])
                self.assertFalse(b.front(0).charges['归零诡雷'])

    def test_140_large_loss_reduces_next_actual_priority(self):
        b = Battle([dict(uid=4258, soul=1482, panel={'hp': 3000, 'def': 100})],
                   [dict(uid=NEUTRAL, panel={'hp': 3000, 'atk': 1500})],
                   experimental=True, audit=True, seed=2)
        u, v = b.front(0), b.front(1)
        before = b.priority(1, 10008)
        u.hp = 3000
        c = b.execute(v, 10008, True)
        self.assertGreater(c.damage, 300)
        self.assertTrue(u.hp)
        self.assertEqual(b.priority(1, 10008), before)
        b.turn += 1
        b.start()
        self.assertEqual(b.priority(1, 10008), before-1)


class SurvivalClocks(unittest.TestCase):
    def test_color_guards_cover_repeated_strikes_until_survival(self):
        b = Battle([4500], [3432])
        u, v = b.front(0), b.front(1)
        v.give('增伤', 2)
        b.change(v, 1)
        v.shield = v.cover = 100
        for kind in ('固定', '百分比', '攻击'):
            self.assertEqual(b.damage(v, u, 117, kind), 0)
        for _ in range(2):
            self.assertFalse(b.inflict(v, u, '麻痹'))
            self.assertFalse(b.change(u, -1))
        b.end_phase()
        self.assertEqual((v.value('增伤'), v.up, v.shield, v.cover), (1, 6, 100, 100))
        self.assertFalse(u.memory['第五解封'])
        b._defeated_at(survivors=True)
        self.assertEqual((v.value('增伤'), v.up, v.shield, v.cover), (0, 0, 0, 0))
        self.assertTrue(u.memory['第五解封'])
        self.assertFalse(u.value('白色龙鳞'))
        b.turn += 1
        b.start()
        self.assertTrue(u.value('白色龙鳞'))

    def test_trigger_then_death_is_not_survival(self):
        b = Battle([4500], [3432])
        u, v = b.front(0), b.front(1)
        v.give('增伤', 2)
        self.assertEqual(b.damage(v, u, 200, '固定'), 0)
        b.damage(v, u, u.hp, '真实')
        b.resolve_ko()
        self.assertEqual((v.value('增伤'), u.memory['红色龙鳞']), (1, 1))

    def test_scale_spends_in_full_round_at_326_not_on_damage(self):
        b = Battle([4500], [3432], audit=True)
        u, v = b.front(0), b.front(1)
        v.give('增伤', 3)
        b.step(28327, 38551)
        self.assertTrue(any(e.get('hook') == 'unbeaten' and e['phase'] == '被击败时'
                            for e in b.timeline))
        self.assertEqual((v.value('增伤'), u.memory['红色龙鳞']), (0, 0))

    def test_legacy_scales_spend_immediately(self):
        b = Battle([4500], [3432], rules_version=5)
        u, v = b.front(0), b.front(1)
        self.assertFalse(b.damage(v, u, 45, '固定'))
        self.assertEqual(b.damage(v, u, 45, '固定'), 45)

    def test_fallen_mark_precedes_erasure(self):
        from pvp.state import Cast
        b = Battle([4661], [3788, 3432], audit=True)
        u, v = b.front(0), b.front(1)
        u.memory['万相乖离'] = 2
        cast = Cast(u, v, u.skills[37459], True)
        v.hp = 0
        b._defeated_at()
        self.assertTrue(b.verdict(cast))
        self.assertEqual((v.memory['消逝'], u.memory['万相乖离']), (0, 2))
        b.resolve_ko(victories={0: cast})
        self.assertGreater(b.party[1]['辛之印记'], b.turn)
        self.assertEqual((v.maxhp, v.memory['消逝'], u.memory['万相乖离']), (0, 1, 0))

    def test_star_recovery_before_fall_check_only_once(self):
        b = Battle([3432], [3432])
        u = b.front(0)
        b.party[0]['星执者'] = 1000
        u.hp = 150
        b.end_phase()
        self.assertEqual((u.hp, b.party[0]['星执者']), (300, 850))

    def test_star_blessing_ticks_even_if_the_leader_falls(self):
        b = Battle([3432, 3291], [3432])
        b.front(0).hp = 0
        b.end_phase()
        self.assertEqual(b.party[0]['星皇之佑'], 2)


class Exposure(unittest.TestCase):
    def test_bench_singer_debuffs_only_low_status_resistance(self):
        from pvp.passives import status_resistance
        b = Battle([3432, 4853], [4766], experimental=True)
        u, v = b.front(0), b.front(1)
        v.resist.update(害怕=50, 疲惫=51, 麻痹=18, 固定=40)
        b.inflict(v, u, '麻痹', chance=.5)
        self.assertEqual(v.memory['曝'], 1)
        self.assertEqual([status_resistance(b, v, key) for key in ('害怕', '疲惫', '麻痹')], [30, 51, 0])
        self.assertEqual((v.resist['害怕'], v.resist['固定']), (50, 40))

    def test_exposed_fall_does_not_fire_either_death_window(self):
        for uid, key in ((4643, '星执者'), (3788, '辛之印记')):
            with self.subTest(uid=uid):
                b = Battle([4853], [uid, 3432], experimental=True)
                v = b.front(1)
                v.memory['曝'] = 1
                v.hp = 0
                b.resolve_ko()
                self.assertEqual((v.maxhp, v.memory['消逝']), (0, 1))
                self.assertNotIn(key, b.party[1])
                self.assertNotIn(v, list(b.members(1)))
                finish_replacement(b)
                self.assertEqual(b.front(1).uid, 3432)

    def test_no_vanish_on_relay_or_active_withdrawal(self):
        b = Battle([4853], [4950, 3432], experimental=True)
        v = b.front(1)
        self.assertIsNotNone(v.reserve)
        v.memory['曝'] = 1
        v.hp = 0
        b.resolve_ko()
        self.assertFalse(v.memory['消逝'])
        self.assertGreater(v.hp, 0)
        b.switch(1, 1)
        self.assertTrue(b.present(v))

    def test_v5_retains_old_exposure(self):
        b = Battle([4853], [3788, 3432], experimental=True, rules_version=5)
        v = b.front(1)
        v.memory['曝'] = 1
        v.hp = 0
        b.resolve_ko()
        self.assertFalse(v.memory['消逝'])
        self.assertIn('辛之印记', b.party[1])


class CyberResonator(unittest.TestCase):
    def test_team_start_priority_is_separate_from_skill_priority_and_end_order(self):
        b = Battle([3432, 4816], [3432], host=1, experimental=True, audit=True)
        self.assertIs(b.party[0]['赛博共振器'], False)
        self.assertEqual(b.point_order(at_start=True), (0, 1))
        self.assertEqual(b.point_order(), (1, 0))
        self.assertEqual(b._order_actions((38551, 38551), (0, 2)), (1, 0))
        b.step('switch:1', 38551)
        self.assertIs(b.party[0]['赛博共振器'], True)
        u = b.front(0)
        self.assertEqual((u.status['沸涌']-b.turn, u.hp), (1, u.maxhp))
        starts = [e['side'] for e in b.timeline if e.get('hook') == 'start']
        self.assertEqual(starts[0], 0)

    def test_actual_fifth_closes_both_before_invalidation(self):
        b = Battle([4816], [4816], experimental=True)
        u, v = b.front(0), b.front(1)
        self.assertTrue(b.execute(u, 29147, True).invalid)
        self.assertTrue(b.execute(v, 38083, False).invalid)
        v.status['疲惫'] = 2
        self.assertIsNone(b.execute(v, 38085, False))
        self.assertTrue(all(team['赛博共振器'] for team in b.party))
        v.status.clear()
        self.assertFalse(b.execute(v, 38085, False).invalid)
        self.assertFalse(any(team['赛博共振器'] for team in b.party))

    def test_zero_pp_restore_reversal_and_flat_drain_at_330(self):
        b = Battle([4816], [dict(uid=3432, panel={'hp': 2000})], experimental=True, audit=True)
        u, v = b.front(0), b.front(1)
        u.hp = 100
        u.pp[29147] = 0
        u.pp[29148] = 1
        b.change(v, 2, ('atk',))
        b.end_phase()
        self.assertEqual((u.pp[29147], u.pp[29148]), (5, 1))
        self.assertEqual((u.shield, u.cover, u.hp, v.hp, v.stages['atk']), (250, 250, 350, 1750, -2))
        b.end_phase()
        self.assertEqual((u.shield, u.cover, v.hp), (250, 250, 1750))

    def test_stacks_then_deals_true_damage_over_three(self):
        b = Battle([4816], [3432], experimental=True)
        u = b.front(0)
        u.status['沸涌'] = b.turn+1
        b.start()
        self.assertEqual((u.status['沸涌']-b.turn, u.hp), (3, u.maxhp))
        b.turn += 1
        b.start()
        self.assertEqual((u.status['沸涌']-b.turn, u.hp), (4, u.maxhp-300))

    def test_2341_reopens_only_with_successful_nonlethal_38084(self):
        from pvp import trial
        from pvp.state import Cast
        b = Battle([4816], [3432], experimental=True)
        u, v = b.front(0), b.front(1)
        self.assertNotIn('2341', trial.missing(4816, 38084, rules_version=6))
        b.party[0]['赛博共振器'] = False
        for attr in ('invalid', 'missed', 'hit_muted'):
            c = Cast(u, v, u.skills[38084], True)
            setattr(c, attr, True)
            b.verdict(c)
            self.assertFalse(b.party[0]['赛博共振器'])
        v.hp = 0
        b.verdict(Cast(u, v, u.skills[38084], True))
        self.assertFalse(b.party[0]['赛博共振器'])
        v.hp = v.maxhp
        b.verdict(Cast(u, v, u.skills[38084], True))
        self.assertTrue(b.party[0]['赛博共振器'])

    def test_older_rules_still_mark_the_feature_missing(self):
        from pvp import trial
        b = Battle([4816], [3432], experimental=True, rules_version=5)
        self.assertIn('2341', trial.missing(4816, 38084, rules_version=5))
        self.assertNotIn('赛博共振器', b.party[0])
        from pvp import trial_souls
        self.assertNotIn(2008, trial_souls.partial_for(5))


class LastScheduledTick(unittest.TestCase):
    def test_1909_at_329_still_repeats_after_debit(self):
        b = Battle([4515], [3432], experimental=True)
        u = b.front(0)
        b.execute(u, 28335, True)
        self.assertEqual(u.value('回合后重设体力'), 28335)
        u.hp = 45
        b.end_phase()
        self.assertEqual(u.hp, u.maxhp)
        self.assertFalse(u.value('回合后重设体力'))
        u.hp = 12
        b.turn += 1
        b.start()
        b.end_phase()
        self.assertEqual(u.hp, 12)

    def test_1655_keeps_last_tick_but_cancelled_markers_do_not_fire(self):
        for cleared in (True, False):
            b = Battle([4515], [3432], experimental=True)
            u = b.front(0)
            u.pp[36657] = 0
            u.give('回合后恢复PP', 1, 36657)
            if cleared:
                b.purge(u)
            b.end_phase()
            self.assertEqual(u.pp[36657], 0 if cleared else 1)
            self.assertFalse(u.value('回合后恢复PP'))

    def test_2067_2068_end_callbacks_do_not_keep_evasion_active(self):
        b = Battle([4554], [3432], experimental=True)
        u, v = b.front(0), b.front(1)
        v.give('免异常', 1)
        v.give('增伤', 5)
        b.execute(u, 28441, True)
        self.assertTrue(u.value('回合后消回合'))
        b.end_phase()
        self.assertFalse(v.value('增伤'))
        for _ in range(2):
            b.turn += 1
            b.start()
            u.hp = 55
            u.pp[28441] = 1
            b.end_phase()
        self.assertEqual((u.hp, u.pp[28441]), (u.maxhp, u.skills[28441].pp))
        self.assertFalse(u.value('闪避攻击') or u.value('圣谕复苏'))

    def test_soul_scheduled_at_start_can_run_after_the_debit(self):
        b = Battle([4644], [dict(uid=4647, panel={'hp': 1000})], experimental=True)
        u, v = b.front(0), b.front(1)
        u.pp[37354] = 1
        v.hp = 100
        b.start()
        b.end_phase()
        self.assertEqual((u.pp[37354], v.hp), (2, 450))
        self.assertFalse(u.value('德莱赫默守备') or v.value('星芳回复'))

    def test_expired_sovereignty_and_thunder_still_settle(self):
        b = Battle([4468], [4765], experimental=True)
        u, v = b.front(0), b.front(1)
        u.give('君临天下', 1, removable=False)
        v.give('雷辰连成', 1, removable=False)
        b.end_phase()
        self.assertEqual((u.hp, sum(u.pp.values())), (1, 0))
        self.assertFalse(u.value('君临天下') or v.value('觉醒'))
        b.turn += 1
        b.start()
        self.assertTrue(u.value('禁换') and v.value('觉醒'))

    def test_death_clause_valid_through_last_included_turn_only(self):
        for duration in (3, 4):
            with self.subTest(duration=duration):
                pet = dict(uid=4677, moves=[37559, 37513, 37514, 37555])
                b = Battle([pet], [dict(uid=3432, panel={'hp': 4000})], experimental=True)
                u, v = b.front(0), b.front(1)
                u.give('必中', 1)
                b.execute(u, 37559, True)
                b.turn = duration
                b.start()
                u.hp = 0
                before = v.hp
                b.end_phase()
                b.resolve_ko()
                self.assertEqual(before-v.hp, 500 if duration == 3 else 0)
                self.assertEqual('疲惫' in v.status, duration == 3)


class PlotDecisions(unittest.TestCase):
    def pair(self, version=6):
        pet = dict(uid=4956, moves=[38592, 38597, 38598, 38599], panel={'hp': 1600})
        return Battle([pet, 3432], [dict(uid=3432, panel={'hp': 3000}), 4766],
                      experimental=True, rules_version=version, audit=True)

    def test_2600_marks_current_rival_and_transfers_instead_of_duplicating(self):
        b = self.pair()
        u, v = b.front(0), b.front(1)
        self.assertEqual(b.party[0]['谋死进度'], '起')
        c = b.execute(u, 29485, True)
        self.assertFalse(c.invalid or c.missed)
        self.assertEqual(v.marks['谋死'], 'A')
        b.switch(1, 1)
        b.execute(u, 29485, True)
        self.assertNotIn('谋死', v.marks)
        self.assertEqual(b.front(1).marks['谋死'], 'A')
        self.assertEqual(b.party[0]['免异常次数'], 1)

    def test_confirmed_initial_status_pairings_and_d_use_attack_only(self):
        from pvp.state import Cast
        for letter, sid, status in [('A', 38592, '害怕'), ('B', 38597, '流血'),
                                    ('C', 38598, '诅咒'), ('D', 38599, '烧伤')]:
            with self.subTest(letter=letter):
                b = self.pair()
                u, v = b.front(0), b.front(1)
                v.marks['谋死'] = letter
                c = Cast(u, v, u.skills[sid], True)
                self.assertEqual(b.damage(u, v, 1, '攻击', cast=c), 1)
                v.status[status] = 2
                self.assertEqual(b.damage(u, v, 1, '固定'), 1)
                if letter != 'D':
                    wrong = Cast(u, v, u.skills[38599], True)
                    self.assertEqual(b.damage(u, v, 1, '攻击', cast=wrong), 1)
                hp = v.hp
                self.assertEqual(b.damage(u, v, 1, '攻击', cast=c), hp)
                self.assertEqual(v.hp, 0)

    def test_lethal_before_retention_advances_once_without_requiring_a_ko(self):
        b = Battle([4956], [3586], experimental=True)
        u, v = b.front(0), b.front(1)
        v.marks['谋死'] = 'AB'
        b.damage(u, v, v.hp, '真实')
        self.assertTrue(v.hp)
        self.assertEqual(b.party[0]['谋死进度'], '承')
        self.assertFalse(b.inflict(v, u, '害怕'))
        self.assertTrue(b.inflict(v, u, '害怕'))
        b.damage(u, v, v.hp, '真实')
        self.assertEqual(b.party[0]['谋死进度'], '转')

    def test_damage_immunity_and_attack_immunity_are_different_rewards(self):
        for stage, mark, next_stage in [('承', 'B', '转'), ('转', 'C', '合')]:
            with self.subTest(stage=stage):
                b = self.pair()
                u, v = b.front(0), b.front(1)
                b.party[0]['谋死进度'] = stage
                v.marks['谋死'] = mark
                b.damage(u, v, v.hp, '真实')
                b.resolve_ko()
                self.assertEqual(b.party[0]['谋死进度'], next_stage)
                b.switch(0, 1)
                actor = b.front(1)
                mid = next(x for x, m in actor.skills.items() if m.attack)
                actor.give('必中', 1)
                cast = b.execute(actor, mid, True)
                self.assertEqual((cast.invalid, cast.damage), (stage == '转', 0))

    def test_only_final_count_ignores_marked_living_members(self):
        for reached in (False, True):
            b = self.pair()
            u, v = b.front(0), b.front(1)
            b.party[0]['谋死进度'] = '合'
            v.marks['谋死'] = 'D'
            if reached:
                b.damage(u, v, v.hp, '真实')
                self.assertEqual(b.party[0]['谋死进度'], '无人生还')
                v.hp = v.maxhp  # retained or revived before the turn cap
            self.assertIn('switch:1', b.actions(1))
            self.assertTrue(b.present(v))
            b.turn = 50
            b._finish_turn()
            self.assertEqual(b.winner, 0 if reached else None)
            self.assertGreater(v.hp, 0)
            self.assertFalse(v.out or v.memory['消逝'])

    def test_purge_gates_status_feedback_without_clearing_sender(self):
        b = self.pair()
        u, v = b.front(0), b.front(1)
        b.start()
        u.status['中毒'] = 3
        b.end_phase()
        self.assertNotIn('中毒', v.status)
        b = self.pair()
        u, v = b.front(0), b.front(1)
        b.start()
        u.status['中毒'] = 3
        v.give('增伤', 2)
        b.end_phase()
        self.assertIn('中毒', u.status)
        self.assertIn('中毒', v.status)
        self.assertFalse(v.value('增伤'))

    def test_v5_does_not_grant_markers(self):
        from pvp import trial
        b = self.pair(5)
        self.assertIn('2600', trial.missing(4956, 29485, rules_version=5))
        self.assertNotIn('谋死进度', b.party[0])
        b.execute(b.front(0), 29485, True)
        self.assertFalse(b.front(1).marks.get('谋死'))

    def test_zero_power_is_pending_and_does_not_create_a_lethal_packet(self):
        for letter, sid, status in [('B', 38597, '流血'), ('C', 38598, '诅咒')]:
            with self.subTest(sid=sid):
                b = self.pair()
                u, v = b.front(0), b.front(1)
                v.marks['谋死'] = letter
                b.party[0]['谋死进度'] = '承' if letter == 'B' else '转'
                v.status[status] = 2
                c = b.execute(u, sid, True)
                self.assertFalse(c.missed or c.invalid)
                self.assertEqual(c.damage, 0)
                self.assertGreater(v.hp, 0)
                self.assertEqual(b.party[0]['谋死进度'], '承' if letter == 'B' else '转')

    def test_optimal_element_attack_defense_and_conflict(self):
        from pvp.catalog import effectiveness
        from pvp.poluo import factor
        b = self.pair()
        u, v = b.front(0), b.front(1)
        v.marks['谋死'] = 'A'
        b.start()
        self.assertEqual(factor(u, v, u.element, 1.375), 1.5)
        self.assertEqual(factor(v, u, v.element, 1.0), .5)
        v.temp['珀萝最优系别'] = v.entries
        ordinary = effectiveness(u.element, v.element)
        self.assertEqual(factor(u, v, u.element, ordinary), ordinary)

    def test_feedback_uses_normal_immunity_and_stable_order(self):
        b = self.pair()
        u, v = b.front(0), b.front(1)
        u.status.update(害怕=3, 冻伤=5)
        v.charges['免异常'] = 1
        self.assertTrue(b.feedback_status(u, v))
        self.assertEqual(v.status, {'冻伤': 5})
        self.assertEqual(u.attempts, [('害怕', 2), ('冻伤', 4)])

    def test_turn_cap_excludes_opponent_only_and_never_spills_into_v5(self):
        for version in (5, 6):
            b = self.pair(version)
            b.party[1]['谋死进度'] = '无人生还'
            b.front(0).marks['谋死'] = 'A'
            b.teams[1][1].marks['谋死'] = 'B'
            b.turn = 50
            b._finish_turn()
            self.assertEqual(b.winner, 1 if version == 6 else None)


class SkillAndDamageWindows(unittest.TestCase):
    def test_four_action_boundaries_and_single_use_pp(self):
        b = Battle([3432], [3432], audit=True)
        b.step(29465, 29465)
        phases = [p['phase'] for p in b.timeline if 'hook' not in p]
        for side in ('先手行动', '后手行动'):
            start = phases.index(side)
            self.assertEqual(phases[start+1:start+5], ['行动开始', '使用技能时', '行动后', '行动结束'])
        self.assertEqual([p['phase'] for p in b.ledger.report(b)['pp'] if p['reason'] == '出招'],
                         ['使用技能时', '使用技能时'])

    def test_stun_never_emits_an_actual_use(self):
        b = Battle([3432], [3432], audit=True)
        b.front(0).status['麻痹'] = 3
        b.step(29465, 29465)
        phases = [p['phase'] for p in b.timeline if 'hook' not in p]
        self.assertEqual([phases.count(k) for k in ('行动开始', '使用技能时', '行动后', '行动结束')],
                         [2, 1, 2, 2])

    def test_606_follows_the_marked_target_not_the_original_attacker(self):
        b = Battle([3432, 3994], [dict(uid=3432, panel={'hp': 4000})], experimental=True, audit=True)
        u, v = b.front(0), b.front(1)
        v.memory['鸣銮之罚'] = 2
        u.give('必暴', 1)
        u.give('必中', 1)
        b.step(38551, 29465)
        packets = b.ledger.report(b)['events']
        attack = next(e for e in packets if e['kind'] == '攻击' and e['skill'] == 38551)
        echo, = (e for e in packets if e['reason'] == '鸣銮之罚')
        self.assertEqual((echo['phase'], echo['raw'], echo['skill']),
                         ('行动结束', attack['loss']//5, 38551))
        self.assertEqual(v.memory['鸣銮之罚'], 1)

    def test_lethal_penalty_survives_retention_then_expires(self):
        b = Battle([3994], [dict(uid=3586, panel={'hp': 2000})], experimental=True)
        u, v = b.front(0), b.front(1)
        v.memory['鸣銮之罚'] = 1
        b.damage(u, v, v.hp, '真实')
        self.assertEqual(v.hp, 1000)
        self.assertEqual(b.heal(v, 100), 60)
        self.assertEqual(b.damage(u, v, 100, '百分比'), 130-130*15//100)  # 3586 resists 15%.
        self.assertEqual(b.damage(u, v, 100, '固定'), 85)
        v.close_turn()
        self.assertEqual(b.heal(v, 100), 100)

    def test_607_personal_next_crit_counts_even_when_invalid(self):
        b = Battle([3994], [3432], experimental=True)
        u = b.front(0)
        u.charges['个人下次必暴'] = 1
        u.give('封攻', 1)
        c = b.execute(u, 38677, False)
        self.assertTrue(c.invalid and not c.crit)
        self.assertTrue(c._rage_triple)
        self.assertEqual(u.charges['个人下次必暴'], 1)

    def test_300_is_hp_increase_and_211_allows_typed_damage(self):
        b = Battle([3994], [3432], experimental=True)
        u, v = b.front(0), b.front(1)
        v.status['砥砺'] = 2
        v.give('禁疗', 1)
        b.action_start(v, 29465)
        hp = v.hp
        b.damage(u, v, 100, '真实')
        self.assertEqual(v.hp, hp-20)
        u.status['臣服'] = 2
        for kind in ('攻击', '固定', '百分比'):
            self.assertEqual(b.damage(u, v, 100, kind), 0)
        self.assertEqual(b.element_damage(u, v, 100, '普通'), 100)

    def test_fork_cannot_consume_the_original_last_tick(self):
        from pvp.snapshot import fork
        b = Battle([4515], [3432], experimental=True)
        u = b.front(0)
        u.give('回合后恢复PP', 1, 36657)
        u.close_turn()
        fork(b, 80).front(0).consume_due('回合后恢复PP')
        self.assertEqual(u.due_value('回合后恢复PP'), 36657)


class EmberAndPenalty(unittest.TestCase):
    def game(self, version=6):
        game = Battle([dict(uid=4912, panel={'hp': 3000}), 3432],
                      [dict(uid=3432, panel={'hp': 9000}), 4766],
                      experimental=True, rules_version=version, audit=True)
        return game, game.front(0), game.front(1)

    def test_first_attack_is_use_not_hit_and_only_once_per_stay(self):
        b, u, v = self.game()
        u.give('封攻', 2)
        self.assertTrue(b.execute(u, 38424, True).invalid)
        self.assertEqual((u.memory['渐烬'], v.hp), (1, 6000))
        b.execute(u, 38424, True)
        self.assertEqual((u.memory['渐烬'], v.hp), (1, 6000))
        b.switch(0, 1)
        b.switch(0, 0)
        u.give('封攻', 2)
        b.execute(u, 38424, True)
        self.assertEqual(v.hp, 3000)
        self.assertEqual(u.memory['渐烬'], 2)

    def test_527_first_use_cap_damage_and_priority_are_distinct(self):
        from pvp import registry
        from pvp.state import Cast
        b, u, v = self.game()
        u.memory['渐烬'] = 5
        c = Cast(u, v, u.skills[38424], True)
        self.assertAlmostEqual(registry.damage_bonus(b, c), .5)
        self.assertEqual(b.priority(0, 29373), u.skills[29373].priority+1)
        u.give('封攻', 1)
        b.execute(u, 38424, True)
        self.assertEqual(u.memory['渐烬'], 5)
        b.teams[1][1].hp = 0
        b.teams[1][1].out = True
        b.switch(0, 1)
        b.switch(0, 0)
        u.give('封攻', 1)
        b.execute(u, 38424, True)
        self.assertEqual(u.memory['渐烬'], 6)

    def test_first_opposing_attack_reduction_only_in_the_current_turn(self):
        b, u, v = self.game()
        v.give('封攻', 2)
        b.execute(v, 38551, False)
        self.assertEqual(b.damage(v, u, 100, '攻击'), 50)
        self.assertEqual(b.damage(v, u, 100, '固定'), 100)
        u.close_turn()
        self.assertEqual(b.damage(v, u, 100, '攻击'), 100)
        u.reset_turn()
        b.execute(v, 38551, False)
        self.assertEqual(b.damage(v, u, 100, '攻击'), 100)

    def test_lethal_recovers_only_with_fuel_and_success_grants_the_sea(self):
        b, u, v = self.game()
        u.memory['渐烬'] = 3
        u.stages['spe'] = -2
        u.status['麻痹'] = 2
        self.assertEqual(b.damage(v, u, 4000, '真实'), 3000)
        self.assertEqual((u.hp, u.status, u.stages['spe']), (u.maxhp, {}, 0))
        self.assertEqual((u.charges['免攻'], b.party[0]['天烬海'], u.memory['渐烬']), (1, 3, 0))
        u.give('封攻', 1)
        b.execute(u, 38424, True)
        self.assertEqual(u.memory['渐烬'], 0)
        b.damage(v, u, u.hp, '真实')
        self.assertFalse(u.hp)
        self.assertFalse(b.heal(u, 3000))

    def test_blocked_rescue_and_non_damage_ko_do_not_grant_effects(self):
        for defeat in ('禁疗', '秒杀', '无层数'):
            b, u, v = self.game()
            if defeat != '无层数':
                u.memory['渐烬'] = 2
            if defeat == '秒杀':
                b.ko(v, u)
            else:
                if defeat == '禁疗':
                    u.give('星火之灼', 2)
                b.damage(v, u, u.hp, '真实')
            self.assertFalse(u.hp or u.charges['免攻'] or b.party[0].get('天烬海'), defeat)

    def test_528_preserves_burn_on_both_sides_and_debits_bench_once(self):
        b, u, v = self.game()
        b.party[0]['天烬海'] = 3
        for p in (u, v):
            p.status.update(烧伤=2, 冻伤=2)
        b.end_phase()
        for p in (u, v):
            self.assertEqual(p.status, {'烧伤': 3})
        self.assertEqual(b.party[0]['天烬海'], 3)
        b.switch(0, 1)
        b._finish_turn()
        b.end_phase(interrupted=True)
        self.assertEqual(b.party[0]['天烬海'], 2)
        self.assertEqual(v.status['烧伤'], 4)

    def test_528_does_not_cancel_defeat_and_ignores_a_reserve(self):
        b, u, v = self.game()
        b.party[0]['天烬海'] = 2
        v.hp = 0
        b.resolve_ko()
        self.assertTrue(v.out and v.memory['消逝'])
        self.assertEqual(v.maxhp, 0)
        self.assertNotIn(v, list(b.members(v.side)))
        self.assertEqual(b.front(1).uid, 4766)
        g = Battle([4912], [4950], experimental=True)
        g.party[0]['天烬海'] = 2
        g.front(1).hp = 0
        g.resolve_ko()
        self.assertTrue(g.front(1).hp and g.present(g.front(1)))

    def test_2506_switches_future_gain_only_after_landing(self):
        b, u, v = self.game()
        v.charges['免攻'] = 1
        self.assertTrue(b.execute(u, 38426, True).invalid)
        self.assertEqual(u.element, '火虫')
        b.pp(u, 1, [38426])
        u.give('必中', 1)
        b.execute(u, 38426, True)
        self.assertEqual((u.element, u.memory['渐烬']), ('虫', 1))
        b.switch(0, 1)
        b.switch(0, 0)
        self.assertEqual(u.element, '虫')
        u.give('封攻', 1)
        b.execute(u, 38424, True)
        self.assertEqual((u.memory['渐烬'], b.party[0]['天烬海']), (1, 2))

    def test_2637_overflow_grants_two_future_turns_not_a_charge(self):
        for before in (2, 3):
            b = Battle([3994], [3432], experimental=True)
            u, v = b.front(0), b.front(1)
            v.memory['鸣銮之罚'] = before
            b.execute(u, 29539, True)
            self.assertEqual(v.memory['鸣銮之罚'], 3)
            v.charges['免攻'] = 3
            self.assertFalse(b.execute(u, 38676, True).pierce)
            for turn in (2, 3, 4):
                u.turn = v.turn = b.turn = turn
                self.assertEqual(b.execute(u, 38676, True).pierce, before == 3 and turn < 4)

    def test_no_ember_or_clock_skill_in_v5(self):
        from pvp import trial_effects, trial_souls
        for mid, eid in ((38426, 2506), (29539, 2637)):
            rows = trial_effects.references()['skills'][str(mid)]
            slot = next(i for i, row in enumerate(rows) if row[0] == eid)
            self.assertFalse(trial_effects.covered(mid, rules_version=5)[slot])
            self.assertTrue(trial_effects.covered(mid, rules_version=6)[slot])
        self.assertNotIn(2099, trial_souls.partial_for(5))
        b, u, v = self.game(5)
        u.give('封攻', 1)
        b.execute(u, 38424, True)
        self.assertFalse(u.memory['渐烬'])
        self.assertEqual(v.hp, v.maxhp)


class EntryAndEndHazards(unittest.TestCase):
    def test_468_is_bound_to_deployment_before_after_deployment_summons(self):
        for version, phase in ((5, '切换'), (6, '出战时')):
            with self.subTest(version=version):
                b = Battle([3524, 3432], [4766, 3788], rules_version=version, audit=True)
                b.front(1).memory['荒古之慑'] = 2
                b.step('switch:1', 'switch:1')
                loss = next(row for row in b.ledger.report(b)['events'] if row['kind'] == '固定')
                self.assertEqual((loss['phase'], loss['raw']), (phase, 180))
                if version == 6:
                    self.assertEqual(loss['loss'], 180)
                    self.assertFalse(b.teams[1][0].memory['荒古之慑'])


class HeroesGlory(unittest.TestCase):
    """299. Five known traits, 90 points between the two attacks, +67 HP."""

    def test_opening_panel_on_either_side_and_in_reserve(self):
        for side in (0, 1):
            for slot in (0, 4):
                with self.subTest(side=side, slot=slot):
                    team = [2987, 3022, 4677, 5000, 3740]
                    team.insert(slot, 4800)
                    left, right = (team, [NEUTRAL]) if side == 0 else ([NEUTRAL], team)
                    b = Battle(left, right, experimental=True, audit=True)
                    u = b.teams[side][slot]
                    self.assertEqual(u.memory['英雄之耀'], 5)
                    self.assertEqual((u.hp, u.maxhp), (508, 508))
                    self.assertEqual([u.base[k] for k in ('atk', 'spa', 'def', 'spd', 'spe')],
                                     [286, 196, 323, 323, 353])
                    report = b.ledger.report(b)
                    events = [e for e in report['events'] if e['reason'] == '英雄之耀']
                    self.assertEqual([(e['phase'], e['kind'], e['net_loss']) for e in events],
                                     [('开局', '体力上限', 0), ('开局', '增加体力', -67)])
                    self.assertEqual((events[0]['max_before'], events[0]['max_after']), (441, 508))
                    self.assertFalse(any(r['residual'] for r in report['net']))

    def test_gain_once_and_no_healing_on_return(self):
        m = Match([4800, 2724], [NEUTRAL, 2987], experimental=True)
        u = m.battle.front(0)
        self.assertEqual((u.hp, u.maxhp), (508, 508))
        u.hp -= 37
        m.play('switch:1', 'switch:1')
        m.play('switch:0', 'switch:0')
        self.assertEqual((u.hp, u.maxhp), (471, 508))

    def test_rule_15_custom_panel_and_uncertain_or_zero_layers(self):
        for allies, spa, layers, cap in (([2724, 4866], 204, 2, 831),
                                        ([2724, 4866], 100, 2, 800),
                                        ([dict(uid=3507, soul=817)], 204, 0, 800),
                                        ([4946], 204, None, 800)):
            with self.subTest(allies=allies, spa=spa):
                panel = dict(hp=800, atk=100, spa=spa)
                b = Battle([dict(uid=4800, panel=panel), *allies], [NEUTRAL],
                           experimental=True, audit=True, rules_version=15)
                u = b.front(0)
                self.assertEqual(u.memory.get('英雄之耀'), layers)
                self.assertEqual((u.hp, u.maxhp, panel['hp']), (cap, cap, 800))
                if cap == 800:
                    self.assertFalse(any(e['reason'] == '英雄之耀' for e in b.ledger.report(b)['events']))

    def test_version_six_replays_keep_the_old_panel(self):
        for rules, cap in ((5, 441), (6, 441), (7, 454)):
            with self.subTest(rules=rules):
                m = Match([4800, 2724], [NEUTRAL, 2987], experimental=True, rules_version=rules)
                m.play('switch:1', 'switch:1')
                with tempfile.TemporaryDirectory() as d:
                    p = Path(d) / 'replay.json'
                    m.save(p)
                    data = json.loads(p.read_text(encoding='utf-8'))
                u = Match.replay(data, experimental=True).battle.teams[0][0]
                self.assertEqual((u.hp, u.maxhp), (cap, cap))


class Turbulence(unittest.TestCase):
    """293–295. Each end effect is separate. The bonus is scoped to paid turns."""

    @staticmethod
    def match(*, rules=None, traits=(), opposing=(), first=(), gone=False):
        who = dict(uid=4797, panel=dict(hp=3000), traits=list(traits))
        lead = dict(uid=NEUTRAL, panel=dict(hp=4000), traits=list(first))
        reserve = dict(uid=4468, traits=list(opposing))
        opts = dict(rules_version=rules) if rules else {}
        b = Battle([who, 3432], [lead, reserve], experimental=True, audit=True, **opts)
        if gone:
            b.teams[1][1].memory['消逝'] = 1
        b.start()
        return b, b.front(0), b.front(1)

    def test_all_five_even_without_shared_trait_and_no_random_draws(self):
        b, u, v = self.match()
        self.assertTrue(u.charges['算力限制'])
        self.assertEqual((u.temp['算力乱流'], u.memory['算力']), (1, 50))
        u.hp -= 300
        b.inflict(u, u, '中毒')
        self.assertIn('中毒', u.status)
        for mid in u.pp:
            u.pp[mid] -= 2
        before, theirs = u.pp.copy(), v.pp.copy()
        rng = b.rng.getstate()
        b.finish_conditions(with_hooks=True)
        self.assertEqual(b.rng.getstate(), rng)
        self.assertNotIn('中毒', u.status)
        self.assertEqual(set(u.stages.values()), {1})
        self.assertEqual(u.pp, {m: n+1 for m, n in before.items()})
        self.assertEqual(v.pp, {m: n-1 for m, n in theirs.items()})
        self.assertEqual((u.hp, v.hp, u.memory['算力']), (2900, 3800, 50))

    def test_resonance_checks_bench_without_stacking_or_reading_vanished_slots(self):
        for key in ('顽强', '回神', '瞬杀'):
            for first, gone, expected in (((), False, 3300), ((), True, 3000), ((key,), False, 3300)):
                with self.subTest(key=key, first=first, gone=gone):
                    b, u, _ = self.match(traits=[key], opposing=[key], first=first, gone=gone)
                    self.assertEqual((u.maxhp, u.hp), (expected, expected))
                    self.assertEqual(u.charges['算力限制'], int(expected == 3000))
                    b.turn += 1
                    b.start()
                    self.assertEqual((u.memory['算力'], u.maxhp), (0, expected))
                    b.switch(0, 1)
                    self.assertEqual((u.maxhp, u.hp), (3000, 3000))
        b, u, _ = self.match(traits=['回神'], opposing=['顽强'])
        self.assertEqual((u.maxhp, u.charges['算力限制']), (3000, 1))

    def test_after_two_paid_turns_roll_independently_and_refund_only_if_all_miss(self):
        from unittest.mock import patch
        from pvp import machines
        for rolls, expected in (([False]*5, (20, 4000, 0)),
                                ([False, False, True, True, False], (0, 4000, 1))):
            b, u, v = self.match()
            for turn in (2, 3):
                b.turn = turn
                b.start()
                self.assertEqual(bool(u.temp['算力乱流']), turn == 2)
            old = v.pp.copy()
            with patch.object(b, 'chance', side_effect=rolls) as rng:
                machines.end(b, u, v)
            self.assertEqual([c.args for c in rng.call_args_list], [(.2,)]*5)
            self.assertEqual((u.memory['算力'], v.hp, u.stages['atk']), expected)
            self.assertEqual(v.pp, {m: n-int(rolls[2]) for m, n in old.items()})

    def test_switch_in_immediately_uses_energy_and_opposing_bench_trait(self):
        b = Battle([NEUTRAL, dict(uid=4797, traits=['回神'])],
                   [dict(uid=4468, traits=['回神']), dict(uid=2724, panel=dict(hp=800))],
                   experimental=True)
        cap = b.teams[0][1].maxhp
        b.step('switch:1', 'switch:1')
        u = b.front(0)
        self.assertEqual((u.maxhp, u.memory['算力']), (cap+cap//10, 50))
        self.assertEqual(b.front(1).hp, 600)

    def test_rule_seven_preserves_independent_rolls_and_looks_only_at_active_target(self):
        from unittest.mock import patch
        from pvp import machines
        b, u, v = self.match(rules=7, traits=['回神'], opposing=['回神'])
        with patch.object(b, 'chance', return_value=False) as rng:
            machines.end(b, u, v)
        self.assertEqual((u.maxhp, u.memory['算力'], v.hp, rng.call_count), (3000, 70, 4000, 5))
