"""Opening, side ownership and replay invariants for the rule 13 resolver."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from pvp.engine import Battle
from pvp.session import Match
from pvp.state import Cast
from tests.pvp import NEUTRAL


def gear(suit=0, title=0, other=0):
    return [dict(suit=suit, title=title), dict(suit=other)]


def unit(uid=NEUTRAL, hp=1000, **kwargs):
    return dict(uid=uid, panel=dict(atk=300, spa=300, **{'def': 250}, spd=250, spe=310, hp=hp), **kwargs)


def fight(suit=0, other=0, **options):
    return Battle([unit(), unit(3056)], [unit(), unit(3056)], experimental=True,
                  equipment=gear(suit, other=other), **options)


class SettlementSources(unittest.TestCase):
    def test_equal_guaranteed_first_uses_host_even_at_lower_speed_and_priority(self):
        for host in (0, 1):
            for version in (12, 13):
                b = Battle([unit()], [unit()], experimental=True, host=host, rules_version=version)
                moves = (10008, 10008)
                priorities = [2, 2]
                priorities[host] = 0
                b.front(host).base['spe'] = 100
                for team in b.party:
                    team['下招必先必中'] = True
                self.assertEqual(b._order_actions(moves, priorities)[0], host if version == 13 else 1-host)
                self.assertEqual(b._order_actions(('wait', 'wait'))[0], 1-host)
                self.assertEqual(b._order_actions(('wait', 10008))[0], 1)

    def test_successor_1812_has_its_own_tier_and_does_not_spend_on_comparison(self):
        b = Battle([unit()], [unit()], experimental=True, host=0)
        b.party[0]['下招必先必中'] = True
        b.front(1).charges['首招必先必中'] = 1
        self.assertEqual(b._order_actions((10008, 10008), (4, 0))[0], 1)
        self.assertEqual(b.front(1).charges['首招必先必中'], 1)
        b.front(0).charges['首招必先必中'] = 1
        self.assertEqual(b._order_actions((10008, 10008), (0, 4))[0], 0)

    def test_resist_rounds_the_amount_prevented_not_remaining(self):
        for version, expected in ((12, (0, 65, 130)), (13, (1, 66, 130))):
            for kind in ('固定', '百分比'):
                with self.subTest(version=version, kind=kind):
                    b = Battle([unit()], [unit()], experimental=True, rules_version=version)
                    u, v = map(b.front, (0, 1))
                    v.resist[kind] = 35
                    self.assertEqual(tuple(b.damage(u, v, n, kind) for n in (1, 101, 200)), expected)
                    self.assertEqual(v.hp, 1000-sum(expected))
                    v.resist[kind] = 105
                    self.assertEqual(b.damage(u, v, 101, kind), 0)
                    self.assertEqual(b.damage(u, v, 101, '真实'), 101)

    def test_star_missed_attack_rolls_only_the_extra_action(self):
        for version in (12, 13):
            b = Battle([unit(3291)], [unit(hp=5000)], experimental=True, rules_version=version)
            u, v = map(b.front, (0, 1))
            u.charges['天敌攻击落空'] = u.charges['怒概率'] = 1
            v.give('增伤', 2)
            prior = dict(v.pp)
            c = b.execute(u, 30376, True)
            self.assertTrue(c.missed and not c.invalid)
            self.assertEqual((c.damage, u.uses[30376], u.pp[30376]), (0, 1, 19))
            self.assertEqual(v.pp, prior)
            self.assertEqual(u.memory['星皇之怒'], int(version == 13))
            self.assertEqual(v.hp < v.maxhp, version == 13)

    def test_star_protection_expires_when_lead_exits_but_gift_stays(self):
        from pvp.field_rules import gift
        for version in (12, 13):
            b = Battle([unit(4950), unit(3291)], [unit()], experimental=True, rules_version=version)
            u = b.front(0)
            self.assertTrue(b.immune(u, '异常'))
            b.switch(0, 1)
            b.switch(0, 0)
            # The entry immunity of 2149 is independent of the star's protection.
            u.effects.pop('固有免控', None)
            self.assertEqual(b.immune(u, '异常'), version == 12)
            self.assertEqual(b.immune(u, '弱化'), version == 12)
            u.hp = 500
            gift(b, u)
            self.assertEqual(u.hp, 750)

    def test_star_no_gift_from_summon_to_teammate_after_rong_switch(self):
        from pvp.field_rules import gift
        for version in (12, 13):
            b = Battle([unit(4950), unit()], [unit()], experimental=True, rules_version=version)
            b.party[0]['额外星皇'] = True
            b.switch(0, 1)
            u = b.front(0)
            u.hp = 500
            gift(b, u)
            self.assertEqual(u.hp, 625 if version == 12 else 500)
            self.assertFalse(b.immune(u, '异常'))

    def test_star_real_roster_does_not_require_rong_on_team(self):
        from pvp.field_rules import gift
        b = Battle([unit(), unit(3291)], [unit()], experimental=True)
        u = b.front(0)
        u.hp = 500
        gift(b, u)
        self.assertEqual(u.hp, 625)


class LethalWindows(unittest.TestCase):
    """Record the instantaneous HP floor, independently of end-of-turn healing."""

    @staticmethod
    def issue_sp_hit(uid, rules_version=15, cover=0):
        from pvp.soul_group_d_late import selected

        b = Battle([unit(uid)], [unit(13311)], experimental=True, audit=True, rules_version=rules_version)
        u, v = b.front(0), b.front(1)
        choice = next(iter(v.skills))
        selected(b, u, v, next(iter(u.skills)), choice)
        b.action_start(v, choice)
        v.temp['使用技能'] = choice
        u.cover = cover
        loss = b.damage(v, u, 37, '固定')
        return b, u, v, loss

    def test_sp_consumes_the_reaction_without_inventing_a_lethal_debit(self):
        for uid, mark in ((5000, '轮回已用'), (3467, '艾恩斯·已触发'), (3577, '圣光祝福回合'),
                          (4586, '空元之渎'), (4648, '星海保命')):
            with self.subTest(uid=uid):
                b, u, v, loss = self.issue_sp_hit(uid)
                self.assertEqual(loss, 37)
                self.assertTrue(u.memory[mark])
                expected = (1000, 1000, 1000) if uid == 4648 else (963, 0, 0)
                self.assertEqual((u.hp, u.shield, u.cover), expected)
                self.assertFalse(v.charges['免攻'])
                self.assertFalse(any(e['residual'] for e in b.ledger.report(b)['net']))

    def test_sp_does_not_repeat_the_once_per_battle_recovery(self):
        b, u, v, _ = self.issue_sp_hit(4648)
        u.cover = 0
        self.assertEqual(b.damage(v, u, 37, '固定'), 37)
        self.assertEqual((u.hp, u.shield, u.cover), (963, 1000, 0))

    def test_sp_no_virtual_event_on_full_absorption_or_archive(self):
        for version, cover in ((14, 0), (15, 50)):
            _, u, _, loss = self.issue_sp_hit(5000, version, cover)
            self.assertFalse(u.memory['轮回已用'])
            self.assertEqual(loss, 0 if cover else 37)
            self.assertEqual(u.hp, 1000 - loss)

    def test_first_lethal_requires_the_opponents_action(self):
        for uid, move in ((5000, 31140), (3467, 31268)):
            for at, actor in (('行动后', 0), ('行动后', 1), ('战斗阶段结束', None), ('回合结束', None)):
                with self.subTest(uid=uid, at=at, actor=actor):
                    b = Battle([unit(uid)], [unit(3056, 10000)], experimental=True, seed=46, audit=True)
                    u, v = b.front(0), b.front(1)
                    remaining = []

                    def issue_hit(b, phase):
                        side = b._acting[0] if b._acting else None
                        if not remaining and (phase, side) == (at, actor):
                            b.damage(v, u, 5000, '真实')
                            remaining.append(u.hp)

                    b.phase_observer = issue_hit
                    b.step(move, 19366)
                    self.assertEqual(remaining, [int(actor == 1)])

    def test_once_triggered_protection_still_applies_to_later_packets(self):
        for uid, move in ((5000, 31140), (3467, 31268)):
            b = Battle([unit(uid)], [unit(3056, 10000)], experimental=True, seed=46, audit=True)
            u, v = b.front(0), b.front(1)
            remaining = []

            def chain(b, phase):
                if ((phase == '行动后' and b._acting and b._acting[0] == 1)
                        or phase == '战斗阶段结束'):
                    b.damage(v, u, 5000, '真实')
                    remaining.append(u.hp)

            b.phase_observer = chain
            b.step(move, 19366)
            self.assertEqual(remaining, [1, 1])


class GroupTiming(unittest.TestCase):
    def test_status_tick_after_actions_cannot_hand_over_to_reserve(self):
        for version in (12, 13):
            b = Battle([unit(4950)], [unit()], experimental=True, rules_version=version)
            u = b.front(0)
            u.hp = 1
            u.status['沉默'] = u.turn + 2
            b.end_phase()
            self.assertEqual(u.hp, 0)
            b.resolve_ko()
            self.assertEqual(u.hp, 1000 if version == 12 else 0)
            self.assertEqual(u.out, version == 13)

    def test_retiring_the_reserve_accounts_for_hp_without_damage(self):
        from pvp.ledger import Ledger
        for side in (0, 1):
            teams = [[unit(4950)], [unit(2987)]]
            b = Battle(*teams[::1 if not side else -1], experimental=True, audit=True)
            u = b.front(side)
            u.hp, u.reserve.hp = 1, 501
            key = u.reserve.role
            u.status['沉默'] = b.turn + 2
            b.ledger = Ledger(b)
            b.end_phase()
            b.resolve_ko()
            report = b.ledger.report(b)
            row, = (r for r in report['net'] if r['role'] == key and r['side'] == side)
            self.assertEqual((row['net_loss'], row['residual'], row.get('retired_hp')), (501, 0, 501))
            self.assertFalse(any(e['target']['role'] == key for e in report['events']))

    def test_action_ko_keeps_handoff_and_shared_slot(self):
        b = Battle([unit(4950)], [unit()], experimental=True)
        u = b.front(0)
        u.hp = 0
        u.reserve.hp = 329
        u.charges['择系'] = 1
        b.end_phase(interrupted=True)
        b.resolve_ko()
        self.assertEqual((u.hp, u.out, u.reserve, u.charges['择系']), (329, False, None, 0))

    def test_gift_clock_freezes_only_when_paired(self):
        from pvp.field_rules import finish_conditions
        b = Battle([unit(4950), unit(3291)], [unit()], experimental=True)
        u = b.front(0)
        finish_conditions(b, 0)
        self.assertEqual(b.party[0]['星皇之佑'], 3)
        u.reserve = None
        finish_conditions(b, 0)
        self.assertEqual(b.party[0]['星皇之佑'], 2)

    def test_offstage_support_does_not_stack_and_switch_drops_only_tao(self):
        from pvp.passives import on_support
        b = Battle([unit(4950)], [unit(), unit(3291)], experimental=True)
        v, source = b.teams[1]
        v.marks['讨'] = 1
        on_support(b, source, v)
        on_support(b, source, v)
        self.assertEqual(source.marks.get('连诛'), 1)
        b.switch(1, 1)
        self.assertNotIn('讨', v.marks)
        b.switch(1, 0)
        self.assertEqual(source.marks.get('连诛'), 1)

    def test_yu_reflects_attribute_damage_but_not_other_packets(self):
        b = Battle([unit(4712)], [unit(), unit(4950)], experimental=True)
        b.switch(1, 1)
        u, v = map(b.front, (0, 1))
        self.assertEqual(v.lead, '御')
        before = u.hp
        loss = b.element_damage(u, v, 70, '龙')
        self.assertGreater(loss, 0)
        self.assertEqual(before-u.hp, loss)
        b.damage(u, v, 10, '固定')
        self.assertEqual(before-u.hp, loss)


class Opening(unittest.TestCase):
    def test_pact_on_bench_is_once_and_bypasses_attack_shield(self):
        b = Battle([NEUTRAL, unit(4373), 4712], [unit()], experimental=True)
        p = b.teams[0][1]
        self.assertEqual((p.base['def'], p.base['spe'], p.maxhp, p.hp), (320, 380, 1070, 1070))
        b.switch(0, 1)
        b.switch(0, 0)
        b.switch(0, 1)
        self.assertEqual((p.maxhp, p.base['atk']), (1070, 370))
        v = b.front(1)
        v.shield = 1000
        c = Cast(p, v, p.skills[35891], True, power=150)
        b.strike(c)
        self.assertLess(v.hp, 1000)
        self.assertEqual(v.shield, 1000)

    def test_pact_requires_the_correct_owner_and_version(self):
        for left, right, version in (([unit(4373)], [4712], 13),
                                     ([unit(4373), 4712], [NEUTRAL], 12)):
            b = Battle(left, right, experimental=True, rules_version=version)
            self.assertEqual(b.front(0).maxhp, 1000)
            self.assertEqual(b.front(0).base['spa'], 300)

    def test_shared_title_and_suit_then_entry(self):
        b = Battle([unit(), unit(4258)], [unit()], experimental=True, equipment=gear(447, 494))
        p, reserve = b.teams[0]
        self.assertEqual((p.base['atk'], p.base['spd'], p.base['spe'], p.hp), (330, 280, 395, 1100))
        self.assertEqual((reserve.maxhp, reserve.hp, reserve.base['atk']), (1140, 1140, 370))
        b.switch(0, 1)
        b.switch(0, 0)
        self.assertEqual((p.hp, reserve.hp, b.front(1).hp), (1100, 1140, 1000))

    def test_invalid_input_cannot_silently_change_a_replay(self):
        for payload in ([], [{}, {}, {}], [{}, None], [dict(suit=True), {}],
                        gear(448), gear(title=-1), [dict(suits=447), {}], gear(title='494')):
            with self.subTest(payload=payload), self.assertRaises(ValueError):
                Battle([NEUTRAL], [NEUTRAL], experimental=True, equipment=payload)
        with self.assertRaises(ValueError):
            Battle([NEUTRAL], [NEUTRAL], experimental=True, equipment=gear(447), rules_version=12)
        with self.assertRaises(ValueError):
            Battle([dict(uid=NEUTRAL, equipment=447)], [NEUTRAL], experimental=True)

    def test_same_seed_replays_and_caller_cannot_mutate_team(self):
        e = gear(462, 572, 447)
        m = Match([unit()], [unit()], seed=83, experimental=True, equipment=e)
        e[0]['title'] = 300
        m.play(10008, 10008)
        with TemporaryDirectory() as d:
            p = Path(d)/'battle.json'
            m.save(p)
            doc = json.loads(p.read_text(encoding='utf8'))
        self.assertEqual(doc['setup']['equipment'][0]['title'], 572)
        verified = Match.replay(doc, experimental=True)
        self.assertEqual(verified.battle.snapshot(), m.battle.snapshot())


class EquipmentEffects(unittest.TestCase):
    def test_flat_then_percent_before_special_panel(self):
        from pvp.equipment import TITLES
        self.assertEqual(len(TITLES), 8)
        b = Battle([unit(), unit(4661)], [unit()], experimental=True, equipment=gear(387, 494))
        u, special = b.teams[0]
        self.assertEqual([u.base[k] for k in ('atk', 'spa', 'def', 'hp')], [363, 363, 280, 1040])
        expected = (363*2 + 280*2 + 335 + 1040)//2
        self.assertEqual(set(special.base.values()), {expected})

    def test_dawn_compares_speed_without_mutating_stats(self):
        for status, first in ((None, 0), ('中毒', 1), ('狂暴', 0)):
            b = fight(447)
            u, v = map(b.front, (0, 1))
            v.base['spe'] = 375
            if status:
                u.status[status] = 3
            b.start()
            self.assertEqual(b._order_actions((10008, 10008))[0], first)
            self.assertEqual(v.base['spe'], 375)

    def test_dawn_thresholds_and_miss(self):
        for hp, extra in ((530, 100), (531, 200)):
            b = fight(447, 447)
            u, v = map(b.front, (0, 1))
            u.hp, v.hp = hp, 529
            b.after_use(Cast(u, v, u.skills[10008], True, missed=True))
            self.assertEqual((u.hp, v.hp), (hp, 529+200-extra))
            v.hp = 530
            b.after_use(Cast(u, v, u.skills[10008], True, invalid=True))
            self.assertEqual(v.hp, 530)
            v.hp = 0
            b.after_use(Cast(u, v, u.skills[10008], True))
            self.assertEqual(v.hp, 0)

    def test_dawn_reduces_red_only_and_checks_half_strictly(self):
        for hp, taken in ((529, 80), (530, 90), (531, 90)):
            b = fight(447)
            u, v = map(b.front, (0, 1))
            u.hp = hp
            self.assertEqual(b.damage(v, u, 100, '攻击'), taken)
            self.assertEqual(b.damage(v, u, 100, '固定'), 100)

    def test_silver_first_and_second_and_erosion_defense(self):
        for suit, first, expected in ((365, True, 1.6), (365, False, 1.3),
                                      (447, True, 1.2), (462, False, 1.4),
                                      (387, True, 1.0)):
            b = fight(suit, audit=True)
            u, v = map(b.front, (0, 1))
            c = Cast(u, v, u.skills[10008], first, checked_crit=True, power=40)
            b.strike(c)
            self.assertAlmostEqual(c.multiplier, expected)
            self.assertEqual(c._formula['defense'], 212 if suit == 387 else 250)

    def test_wing_first_surviving_turn_and_switch(self):
        b = fight(462)
        u, v = map(b.front, (0, 1))
        u.hp = 400
        b.start()
        self.assertEqual(b.damage(v, u, 100, '固定'), 75)
        self.assertEqual(b.damage(v, u, 100, '百分比'), 75)
        b.end_phase()
        self.assertEqual(u.cover, 300)
        b._finish_turn()
        b.start()
        b.damage(v, u, 100, '固定')
        self.assertEqual(u.cover, 200)
        c = Cast(u, v, u.skills[10008], True, checked_crit=True, power=40)
        b.strike(c)
        self.assertAlmostEqual(c.multiplier, 1.8)
        b.end_phase()
        self.assertEqual(u.cover, 200)
        b.switch(0, 1)
        b.switch(0, 0)
        self.assertEqual(u.charges['影翼增伤'], 0)

    def test_wing_uses_existing_cover_even_if_no_hp_was_lost(self):
        b = fight(462)
        u = b.front(0)
        u.cover = 149
        b.step(20017, 20017)
        self.assertEqual((u.cover, u.charges['影翼增伤']), (149, 20))

    def test_corrosion_resistance_reduces_cap_only_on_failed_paralysis(self):
        for blocked in (False, True):
            b = fight(387)
            u, v = map(b.front, (0, 1))
            if blocked:
                v.resist['麻痹'] = 100
            b.step(20017, 10008)
            self.assertNotIn('麻痹', v.status)
            b.start()
            self.assertEqual('麻痹' in v.status, not blocked)
            self.assertEqual(v.maxhp, 834 if blocked else 1000)

    def test_royal_hit_threshold_and_transfer(self):
        for loss in (299, 300):
            b = fight(429)
            u, v = map(b.front, (0, 1))
            b.start()
            u.hp = 500
            b.after_use(Cast(v, u, v.skills[10008], True, damage=loss))
            self.assertEqual(v.hp, 700 if loss < 300 else 1000)
            b.end_phase()
            self.assertEqual(u.hp, 500 + 1105//4)
            b._finish_turn()
            b.switch(0, 1)
            p = b.front(0)
            c = Cast(p, v, p.skills[19366], True, checked_crit=True, power=40)
            b.strike(c)
            self.assertAlmostEqual(c.multiplier, 1.4 if loss >= 300 else 1.0)
            self.assertFalse(b.party[0].get('皇御增伤'))

    def test_royal_quiet_only_next_turn(self):
        b = fight(429)
        u, v = map(b.front, (0, 1))
        b.step(20017, 20017)
        b.start()
        b.after_use(Cast(u, v, u.skills[10008], True, missed=True))
        self.assertEqual(v.hp, 1000-1105*15//100)
        b.after_use(Cast(v, u, v.skills[10008], False, damage=200))
        b.end_phase()
        b._finish_turn()
        b.start()
        old = v.hp
        b.after_use(Cast(u, v, u.skills[10008], True, missed=True))
        self.assertEqual(v.hp, old)

    def test_unique_highest_resistance_heal_decay_tie_and_immunity(self):
        b = fight(476)
        u, v = map(b.front, (0, 1))
        u.hp = 100
        u.resist.update({'麻痹': 55, '睡眠': 5, '固定': 90})
        self.assertFalse(b.inflict(v, u, '麻痹'))
        self.assertEqual(u.hp, 430)
        self.assertFalse(b.inflict(v, u, '麻痹'))
        self.assertEqual(u.hp, 705)
        self.assertTrue(b.inflict(v, u, '睡眠', 4))
        self.assertEqual(u.status['睡眠'], u.turn+2)
        u.give('免异常', 1)
        self.assertFalse(b.inflict(v, u, '麻痹'))
        self.assertEqual(u.hp, 705)
        b.switch(0, 1)
        b.switch(0, 0)
        u.hp = 100
        self.assertFalse(b.inflict(v, u, '麻痹'))
        self.assertEqual(u.hp, 430)
        from pvp.passives import status_resistance
        u.resist['睡眠'] = 55
        self.assertEqual(status_resistance(b, u, '睡眠'), 0)
        self.assertEqual(status_resistance(b, u, '麻痹'), 0)
        self.assertEqual(u.resist['麻痹'], 55)

    def test_cloud_crit_any_entry_then_suppresses_recovery_only_that_turn(self):
        b = fight(446)
        u, v = map(b.front, (0, 1))
        b.start()
        c = b.execute(u, 10008, True)
        self.assertTrue(c.crit)
        from pvp import equipment
        b._at_action_boundary(c, equipment.attack_end)
        v.hp = 500
        self.assertEqual(b.heal(v, 100), 25)
        b.end_phase()
        b._finish_turn()
        self.assertEqual(b.heal(v, 100), 100)
        self.assertFalse(equipment.entry_crit(b, u))
        b.switch(1, 1)
        self.assertTrue(equipment.entry_crit(b, u))

    def test_cloud_no_damage_triggers_both(self):
        from pvp import equipment
        b = fight(446)
        u, v = map(b.front, (0, 1))
        v.hp = 600
        c = Cast(u, v, u.skills[10008], True, missed=True)
        b._at_action_boundary(c, equipment.attack_end)
        self.assertEqual(v.hp, 500)
        self.assertEqual(b.heal(v, 100), 25)


class OpeningLimits(unittest.TestCase):
    def test_prey_subtracts_the_rounded_loss_and_restores_only_the_cap(self):
        from pvp.soul_lanterns import remove_limits
        for version, hp, cut in ((12, 1009, 403), (13, 1009, 404), (13, 1000, 400)):
            b = Battle([4745], [unit(hp=hp)], experimental=True, rules_version=version)
            p = b.front(1)
            self.assertEqual((p.maxhp, p.hp, p.shield, p.cover), (cut,)*4)
            remove_limits(b)
            remove_limits(b)
            self.assertEqual((p.maxhp, p.hp), (hp, cut))

    def test_dragon_stat_exchange_does_not_heal_or_erase_a_wound(self):
        for version, expected in ((12, 300), (13, 432)):
            b = Battle([NEUTRAL, unit(4921)], [unit(hp=662)], experimental=True,
                       rules_version=version, audit=True)
            v = b.front(1)
            b.set_hp(v, 300, '测试')
            v.give('受疗降低', 2, 100)
            b.switch(0, 1)
            self.assertEqual((v.maxhp, v.hp, v.base['def']), (794, expected, 118))
            self.assertFalse(any(e.get("kind") == "恢复" for e in b.ledger.report(b)["events"]))
            self.assertTrue(all(x["residual"] == 0 for x in b.ledger.report(b)["net"]))

    def test_dragon_small_stat_is_clamped_and_equal_caps_do_not_trigger(self):
        b = Battle([unit(4921)], [dict(uid=NEUTRAL, panel={"hp": 600, "spa": 83})], experimental=True)
        v = b.front(1)
        self.assertEqual((v.base['spa'], v.maxhp, v.hp), (1, 720, 720))
        same = Battle([unit(4921)], [unit(hp=800)], experimental=True)
        self.assertEqual((same.front(1).hp, same.front(1).base['atk']), (800, 300))
        self.assertFalse(same.front(0).memory['极龙成长'])

    def dragon(self, **kwargs):
        config = unit(4921, resist={'麻痹': 5, '烧伤': 5, '害怕': 5, '睡眠': 5},
                      resist_slots=[['麻痹', '烧伤'], ['害怕'], ['睡眠']])
        b = Battle([config, NEUTRAL], [unit()], experimental=True, audit=True, seed=7, **kwargs)
        return b, b.front(0), b.front(1)

    def test_dragon_uses_explicit_slots_only_on_actual_new_status(self):
        with self.assertRaises(ValueError):
            self.dragon(rules_version=12)
        for slots in ([['麻痹']], [['烧伤'], ['烧伤'], []], [['暴击'], [], []], [['中毒'], [], []]):
            with self.subTest(slots=slots), self.assertRaises(ValueError):
                Battle([unit(4921, resist={'烧伤': 5, '暴击': 35}, resist_slots=slots)],
                       [NEUTRAL], experimental=True)
        b, u, v = self.dragon()
        b.pp(u, -3)
        self.assertTrue(b.inflict(v, u, '烧伤', 2))
        self.assertTrue(all(n == u.skills[k].pp for k, n in u.pp.items()))
        b.pp(u, -1)
        b.inflict(v, u, '烧伤', 4)
        self.assertEqual(u.memory['极龙成长'], 1)
        self.assertTrue(all(n == u.skills[k].pp-1 for k, n in u.pp.items()))
        u.resist['睡眠'] = 100
        self.assertFalse(b.inflict(v, u, '睡眠'))
        self.assertEqual(u.memory['极龙成长'], 1)
        no_slots = Battle([unit(4921, resist={'麻痹': 5})], [unit()], experimental=True)
        no_slots.inflict(no_slots.front(0), no_slots.front(0), '麻痹')
        self.assertEqual(no_slots.front(0).memory['极龙成长'], 0)

    def test_dragon_second_and_third_slots_delay_invalidity(self):
        for status, effect, mid in (('害怕','封属',20017), ('睡眠','封攻',10008)):
            b, u, v = self.dragon()
            self.assertTrue(b.inflict(v, u, status))
            self.assertFalse(v.value(effect))
            b.end_phase()
            b._finish_turn()
            self.assertTrue(v.value(effect))
            self.assertTrue(b.execute(v, mid, True).invalid)
            b.end_phase()
            b._finish_turn()
            self.assertFalse(v.value(effect))

    def test_dragon_overflow_uses_adjusted_amount_then_expires_on_leave(self):
        from pvp.soul_group_d_late import _dragon_heal
        b, u, v = self.dragon()
        b.set_hp(u, 750, '测试')
        u.give('受疗降低', 1, 50)
        _dragon_heal(b, u, v)
        self.assertEqual((u.hp, u.maxhp, u.charges['极龙临时上限']), (850, 850, 50))
        self.assertTrue(all(x["residual"] == 0 for x in b.ledger.report(b)["net"]))
        b.switch(0, 1)
        self.assertEqual((u.maxhp, u.hp), (800, 800))

    def test_dragon_growth_and_no_overflow_type_window(self):
        from pvp import attack_rules
        from pvp.catalog import best_type, effectiveness
        from pvp.soul_group_d_late import _dragon_heal
        b, u, v = self.dragon()
        b.inflict(u, u, '烧伤', 1)
        b.set_hp(u, 300, '测试')
        _dragon_heal(b, u, v)
        self.assertEqual((u.hp, u.maxhp), (700, 800))
        self.assertEqual(u.charges['极龙择系'], 2)
        b._finish_turn()
        v.element = '暗影'
        m = next(m for m in u.skills.values() if m.attack)
        c = Cast(u, v, m, True, power=m.power)
        attack_rules.power_and_type(b, c)
        self.assertEqual(c.factor, best_type((u.element,), v.element))
        v.temp['珀萝最优系别'] = v.entries
        c = Cast(u, v, m, True, power=m.power)
        attack_rules.power_and_type(b, c)
        self.assertEqual(c.factor, effectiveness(m.element, v.element))
