"""Regression fixtures for 4982. Provisional branches are recorded in docs/shenliu.md."""
from unittest import TestCase
from unittest.mock import patch

from pvp import shenliu as sl, trial
from pvp.session import Match
from pvp.state import Cast


def battle(left=(4982, 3056), right=(4982, 3056), version=14):
    b = Match(list(left), list(right), experimental=True, seed=42, rules_version=version).battle
    return b, b.front(0), b.front(1)


def apply(b, u, v, mid, eid):
    return sl.hit(b, Cast(u, v, u.skills[mid], True), eid, sl.ROWS[mid, eid])


class ShenliuDeparture(TestCase):
    """On-stage bonuses and side-wide miracles have different lifetimes."""

    def test_departure_removes_stats_but_keeps_team_rites(self):
        b = Match([4982, 3056], [4982], seed=42, experimental=True).battle
        u = b.front(0)
        hp, attack = u.maxhp, u.base['atk']
        sl.assign(b, u, (1, 3))
        sl.complete(b, u, '偏光')
        b.switch(0, 1)
        self.assertEqual(sl.elements(u), ())
        self.assertEqual((u.maxhp, u.hp, u.base['atk']), (hp, hp, attack))
        self.assertTrue(sl.active(b, 0, '和谐'))
        b.switch(0, 0)
        self.assertEqual(sl.elements(u), ())
        self.assertEqual(sl.miracles(b, 0), ['偏光'])

    def test_knocked_out_owner_does_not_complete_rite(self):
        b = Match([4982, 3056], [4982], seed=42, experimental=True).battle
        u = b.front(0)
        sl.assign(b, u, (2, 2, 2))
        b.damage(b.front(1), u, 2000, '真实')
        self.assertEqual(u.hp, 0)
        sl.end_round(b, 0)
        self.assertEqual(sl.miracles(b, 0), [])

    def test_bench_rescue_is_a_targeted_effect(self):
        for enemy in ((4000, 3056), (3056, 4000), (4930, 3056), (3056, 4930)):
            with self.subTest(enemy=enemy):
                b, u, v = battle((3056, 4982), enemy, version=15)
                b.damage(v, u, 1800, '真实')
                self.assertEqual(u.hp, 0)
                self.assertNotIn('神流驱逐', b.party[0])
                self.assertFalse(b.teams[0][1].memory['神流已救'])
                self.assertEqual(bool(b.party[0].get('水之掩藏')), 4930 in enemy)

    def test_own_armor_does_not_block_rescue_and_current_field_does_not_block_arrival(self):
        b, u, v = battle((3056, 4982, 4930), (3056,), version=15)
        b.damage(v, u, 1800, '真实')
        self.assertEqual(u.hp, 1)
        b.party[0]['水之掩藏'] = b.turn + 4
        v.stages['atk'] = 2
        b.turn += 1
        b._next_operation()
        self.assertEqual((b.front(0).uid, v.stages['atk']), (4982, 0))

    def test_rescued_ally_ko_does_not_expel_the_replacement(self):
        for version, expected in ((14, 4982), (15, 3156)):
            with self.subTest(version=version):
                b, u, v = battle((3056, 4982, 3156), version=version)
                b.damage(v, u, 1800, '真实')
                self.assertEqual((u.hp, b.party[0]['神流驱逐']), (1, 2))
                b.damage(v, u, 1800, '真实')
                b.resolve_ko()
                self.assertEqual(b.pending, (0,))
                b.step('switch:2', 38695)
                self.assertEqual(b.front(0).uid, expected)
                if version >= 15:
                    self.assertNotIn('神流驱逐', b.party[0])
                    self.assertTrue(b.committed(1))
                    v.stages['atk'] = 2
                    b.switch(0, 1)
                    self.assertEqual((v.stages['atk'], len(sl.miracles(b, 0))), (0, 3))

    def test_first_empty_arrival_does_not_waste_followup(self):
        b = Match([3056, 4982, 3156], [4982], seed=42, experimental=True).battle
        u, v = b.front(0), b.front(1)
        b.damage(v, u, 1800, '真实')
        b.turn += 1
        b._next_operation()
        p = b.front(0)
        self.assertEqual((p.uid, p.memory['神流救援']), (4982, 1))
        b.switch(0, 2)
        v.stages['atk'] = 2
        b.switch(0, 1)
        self.assertEqual((p.memory['神流救援'], v.stages['atk']), (2, 0))
        self.assertEqual(len(sl.miracles(b, 0)), 3)
        b.switch(0, 2)
        v.stages['atk'] = 2
        b.switch(0, 1)
        self.assertEqual(v.stages['atk'], 2)


class Shenliu(TestCase):
    def test_versioned_coverage(self):
        mids = [m['id'] for m in trial.roster()[4982]['skills']]
        self.assertEqual(len(mids), 17)
        def gaps(rev):
            return {(mid, int(e)) for mid in mids for e in trial.missing(4982, mid, rules_version=rev)}
        self.assertEqual(gaps(13), set(sl.ROWS))
        self.assertEqual(gaps(14), set())
        b, u, v = battle(version=13)
        b.execute(u, 38695, True)
        self.assertFalse(sl.elements(u))
        self.assertFalse(any(sl.active(b, 0, r) for r in sl.RITES))

    def test_queue_and_grass(self):
        b, u, v = battle()
        base = u.base.copy()
        u.hp = 120
        sl.assign(b, u, (1, 2, 3))
        self.assertEqual((u.hp, u.maxhp), (180, 561))
        for k in ('atk', 'def', 'spa', 'spd'):
            self.assertEqual(u.base[k], base[k] + 40)
        sl.assign(b, u, (1, 2, 3, 2))
        self.assertEqual(sl.elements(u), (2, 3, 2))
        self.assertEqual((u.base['atk'], u.base['spd']), (base['atk'], base['spd'] + 80))
        sl.assign(b, u, ())
        self.assertEqual((u.hp, u.maxhp, u.base), (180, 501, base))

    def test_ritual_mapping_expiry_and_reopen(self):
        for pts, rite in [((1, 1, 1), '源质'), ((1, 1, 2), '偏光'), ((3, 2, 1), '和谐')]:
            with self.subTest(pts=pts):
                b, u, v = battle()
                sl.assign(b, u, pts)
                sl.end_round(b, 0)
                self.assertEqual(sl.elements(u), ())
                self.assertEqual(sl.miracles(b, 0), [rite])
                self.assertEqual(sl.miracles(b, 1), [])
                b.turn = 5
                sl.assign(b, u, pts)
                sl.end_round(b, 0)
                self.assertEqual(sl.elements(u), pts)
                self.assertFalse(any(sl.active(b, 0, r) for r in sl.RITES))
        b, u, v = battle()
        sl.complete(b, u, '源质')
        b.turn = 4
        b.party[0].pop('仪式·偏光')
        apply(b, u, v, 29553, 2646)
        self.assertEqual(b.party[0], {'神迹·源质': 1, '仪式·和谐': 4, '仪式·偏光': 7})

    def test_water_timing_comparison(self):
        # Replay both hypotheses without changing the production order.
        for before, loss in ((False, 0), (True, 75)):
            b, u, v = battle()
            c = Cast(u, v, u.skills[38695], True)
            if before:
                sl.landed(b, c)
            sl.hit(b, c, 2641, (15, 1))
            if not before:
                sl.landed(b, c)
            self.assertEqual((v.maxhp - v.hp, sl.elements(u)), (loss, (1,)))
        b, u, v = battle()
        b.execute(u, 38695, True)
        self.assertGreater(u.temp['造成攻击伤害'], 0)
        self.assertEqual(u.temp['造成伤害'], u.temp['造成攻击伤害'])
        self.assertEqual(sl.elements(u), (1,))

    def test_shields_at_effect_time(self):
        for cover, loss in ((100, 100), (110, 0)):
            b, u, v = battle()
            u.hp, v.shield, v.cover = 1, 100, cover
            apply(b, u, v, 38695, 2640)
            self.assertEqual((u.hp, v.hp), (101 + cover, 501 - loss))
            self.assertEqual((v.shield, v.cover), (0, 0) if loss else (100, 110))

    def test_water_fire_protect_distinct_damage_types(self):
        b, u, v = battle()
        sl.assign(b, u, (1, 1, 2))
        apply(b, u, v, 38695, 2641)
        self.assertEqual(v.hp, 351)
        self.assertEqual(u.effects['神海减伤'].stop, 3)
        self.assertEqual(b.damage(v, u, 100, '攻击'), 50)
        self.assertEqual(b.damage(v, u, 90, '固定'), 90)
        apply(b, u, v, 38696, 2648)
        for kind in ('固定', '百分比'):
            self.assertEqual(b.damage(v, u, 90, kind), 60)

    def test_grass_heal_and_free_pp(self):
        b, u, v = battle()
        sl.assign(b, u, (3,))
        u.hp, u.pp[38695] = 1, 0
        self.assertNotIn(38695, b.actions(0))
        apply(b, u, v, 29552, 2643)
        self.assertEqual(u.hp, 188)
        self.assertIn(38695, b.actions(0))

    def test_drain_only_explicit_immunity_grants_dodge(self):
        b, u, v = battle()
        v.give('免百分比', 2)
        b.execute(u, 29553, True)
        b.finish_conditions(with_hooks=True)
        ev = u.effects['闪避攻击']
        self.assertEqual((v.hp, ev.start, ev.stop, ev.value), (501, 2, 4, 1))
        b, u, v = battle()
        apply(b, u, v, 29553, 2644)
        with patch('pvp.effects.passives.damage_resistance', return_value=100):
            sl.end_round(b, 0)
        self.assertEqual(v.hp, 501)
        self.assertNotIn('闪避攻击', u.effects)

    def test_drain_strict_threshold(self):
        for hp, loss in ((249, 334), (250, 167)):
            b, u, v = battle()
            u.hp = hp
            u.maxhp = 500
            apply(b, u, v, 29553, 2644)
            sl.end_round(b, 0)
            self.assertEqual(v.maxhp - v.hp, loss)

    def test_party_heal_needs_successful_cleanse(self):
        b, u, v = battle()
        ally = b.teams[0][1]
        ally.hp = 1
        sl.assign(b, u, (3,))
        apply(b, u, v, 29553, 2645)
        self.assertEqual(ally.hp, 1)
        u.status['睡眠'] = 1
        apply(b, u, v, 29553, 2645)
        self.assertEqual(ally.hp, 151)
        self.assertFalse(u.status)

    def test_fifth_without_points_then_with_points(self):
        b, u, v = battle()
        b.execute(u, 38697, True)
        self.assertEqual(sl.elements(u), ())
        sl.assign(b, u, (1,))
        v.give('免异常', 2)
        v.status['睡眠'] = 2
        v.stages['atk'] = 2
        b.execute(u, 38697, True)
        self.assertEqual((v.stages['atk'], v.value('免异常'), v.status), (0, 0, {}))
        self.assertNotIn('神话吸取', u.effects)

    def test_fifth_first_use_drain_cap(self):
        b, u, v = battle()
        sl.assign(b, u, (1, 2))
        b.execute(u, 38697, True)
        self.assertEqual(u.effects['神话吸取'].stop, 3)
        self.assertGreater(u.value('神话吸取'), 150)
        hp = v.hp
        sl.finish(b, u, v)
        self.assertEqual(hp - v.hp, 150)

    def test_fifth_reward_requires_confirmed_ko(self):
        b, u, v = battle()
        v.hp = 1
        b.step(38697, 29553)
        self.assertEqual((b.pending, u.charges['神话续命']), ((1,), 2))
        b, u, v = battle()
        v.hp = 1
        sl.complete(b, v, '偏光')
        b.step(38697, 29553)
        self.assertTrue(v.hp)
        self.assertEqual(u.charges['神话续命'], 0)

    def test_ticket_before_miracle_provisional(self):
        b, u, v = battle()
        sl.complete(b, u, '源质')
        u.charges['神话续命'] = 1
        b.damage(v, u, 1800, '真实')
        self.assertEqual((u.hp, sl.miracles(b, 0)), (1, ['源质']))
        b.damage(v, u, 1800, '真实')
        self.assertEqual((u.hp, sl.miracles(b, 0)), (1, []))
        self.assertIn('睡眠', v.status)

    def test_miracle_damage_heal_pp(self):
        b, u, v = battle()
        sl.complete(b, u, '和谐')
        for mid, loss in ((38697, 70), (38695, 100)):
            c = Cast(v, u, v.skills[mid], True)
            self.assertEqual(b.damage(v, u, 100, '攻击', cast=c), loss)
        sl.complete(b, u, '偏光')
        u.hp = 100
        b.damage(u, v, 100, '攻击')
        self.assertEqual(u.hp, 145)
        u.pp[38695] = 0
        sl.complete(b, u, '源质')
        self.assertIn(38695, b.actions(0))

    def test_first_late_and_prevented(self):
        b, u, v = battle()
        b.execute(u, 29552, True)
        self.assertEqual(v.value('封属'), 1)
        b, u, v = battle()
        c = Cast(u, v, u.skills[38695], False)
        sl.used(b, c)
        self.assertEqual(c.multiplier, 1.75)
        sl.complete(b, u, '偏光')
        c = Cast(u, v, u.skills[38695], False)
        sl.used(b, c)
        self.assertEqual(c.multiplier, 2.5)
        b, u, v = battle()
        u.temp['选择编号'], u.hp, u.status['睡眠'] = 29552, 99, 4
        sl.assign(b, u, (1, 2))
        sl.finish(b, u, v)
        self.assertEqual((u.hp, u.status, sl.elements(u)), (346, {}, (1, 2, 3)))

    def test_rescue_attempts_both_clears_on_forced_entry(self):
        for buff in ('强化', '回合', '无'):
            b, u, v = battle((3056, 4982, 3156))
            b.damage(v, u, 1800, '真实')
            self.assertEqual(u.hp, 1)
            if buff == '回合':
                v.give('免异常', 3)
            elif buff == '强化':
                v.stages['atk'] = 2
            b.turn += 1
            b._next_operation()
            p = b.front(0)
            self.assertEqual((p.uid, v.value('免异常'), v.stages['atk']), (4982, 0, 0))
            self.assertEqual(len(sl.miracles(b, 0)), 0 if buff == '无' else 3)
            self.assertEqual(bool(p.value('免异常')), buff != '无')

    def test_fire_compares_identical_sp_attack_panels(self):
        results = []
        for points in ((), (2,)):
            b, u, v = battle()
            if points:
                sl.assign(b, u, points)
            else:
                u.base['spa'] += 40
            b.execute(u, 38696, True)
            self.assertEqual(sl.elements(u), points + (2,))
            results.append(u.temp['造成攻击伤害'])
        self.assertGreater(results[0], 0)
        self.assertEqual(results[0] * 3, results[1] * 2)

    def test_reentry_elements_provisional_first_use_resets(self):
        b, u, v = battle()
        sl.assign(b, u, (1, 2))
        b.execute(u, 38697, True)
        self.assertEqual(u.charges['神话使用'], 1)
        b.switch(0, 1)
        b.switch(0, 0)
        self.assertEqual(sl.elements(u), (1, 2))
        self.assertEqual(u.charges['神话使用'], 0)
        self.assertNotIn('神话吸取', u.effects)

    def test_blocked_recovery_does_not_force_entry(self):
        b, u, v = battle((3056, 4982, 3156))
        u.give('星火之灼', 3)
        b.damage(v, u, 1800, '真实')
        self.assertFalse(u.hp)
        self.assertNotIn('神流驱逐', b.party[0])
        # Provisional. A failed recovery still used the first lethal event.
        self.assertEqual(b.teams[0][1].memory['神流已救'], 1)

    def test_origin_prevents_bench_rescue_for_either_party(self):
        for side in (0, 1):
            b, u, v = battle((3056, 4982, 3156))
            sl.complete(b, b.front(side), '源质')
            b.damage(v, u, 1800, '真实')
            self.assertFalse(u.hp)
            self.assertNotIn('神流驱逐', b.party[0])
            self.assertFalse(b.teams[0][1].memory['神流已救'])

    def test_prayer_immunity_passes_to_next_front(self):
        b, u, v = battle((dict(uid=4982, moves=[38695, 29559, 29552, 38696, 38697]), 3056))
        b.execute(u, 29559, True)
        self.assertEqual(u.hp, 0)
        b.switch(0, 1, replacement=True)
        ward = b.front(0).effects['免异常']
        self.assertEqual(ward.stop - ward.start, 3)
        self.assertNotIn('祈祷免异常', b.party[0])
