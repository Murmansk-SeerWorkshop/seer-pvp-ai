"""Rule 5, group E. Exercise each hit clause with its actual trial learnset."""
from functools import partial
import unittest

from tests.pvp.test_trial_extra_e import cast, hit


fixture = partial(cast, target=2724, target_hp=1500, seed=13)


class TrialMiddleHits(unittest.TestCase):
    def test_1092_only_failed_second_move_binding_deals_extra_damage(self):
        for case in ('first', 'bound', 'immune', 'converted', 'reflected'):
            with self.subTest(case=case):
                b, c = fixture(4840, 38162, first=case == 'first', target=3432)
                u, v = c.user, c.target
                u.hp = 701
                if case == 'immune':
                    v.give('免异常', 1)
                elif case == 'converted':
                    b.party[v.side]['星执'] = '束缚'
                elif case == 'reflected':
                    v.give('弹控', 1)
                self.assertIs(hit(b, c, 1092), case != 'first')
                self.assertEqual(u.attempts, [] if c.first else [('束缚', 1)])
                self.assertEqual('束缚' in v.status, case == 'bound')
                self.assertEqual('束缚' in u.status, case == 'reflected')
                self.assertEqual('星赐' in v.status, case == 'converted')
                self.assertEqual(v.hp, 1500 if case in ('first', 'bound') else 1150)

    def test_1110_reversal_blocks_one_status_move_or_clears_boosts(self):
        b, c = fixture(4444, 38382)
        v = c.target
        self.assertFalse(hit(b, c, 1110))
        v.stages.update(spe=2, atk=-1)
        self.assertTrue(hit(b, c, 1110))
        self.assertEqual((v.stages['spe'], v.stages['atk']), (-2, -1))
        self.assertFalse(b.execute(v, 17226, False).invalid)
        self.assertTrue(b.execute(v, 23977, False).invalid)
        self.assertFalse(v.charges['封属'])
        for locked in (False, True):
            b, c = fixture(4444, 38382)
            v = c.target
            v.stages['spe'] = 2
            v.give('免弱化', 1)
            if locked:
                v.give('锁强化', 1)
            self.assertIs(hit(b, c, 1110), not locked)
            self.assertEqual(v.stages['spe'], 2 if locked else 0)
            self.assertFalse(v.charges['封属'])

    def test_1135_low_only_heals_first_then_deals_equal_fixed_damage(self):
        for uid, sid in ((3847, 25513), (4600, 37093)):
            for hp, reduction, gain in ((600, 0, 0), (501, 0, 699), (300, 50, 600), (1, 100, 0)):
                with self.subTest(sid=sid, hp=hp, reduction=reduction):
                    b, c = fixture(uid, sid)
                    c.user.hp = hp
                    c.user.give('受疗降低', 1, reduction)
                    c.target.resist['固定'] = 50
                    self.assertIs(hit(b, c, 1135), bool(gain))
                    self.assertEqual((c.user.hp, c.target.hp), (hp+gain, 1500-gain//2))

    def test_1137_low_percent_drain_and_1189_second_fixed_drain(self):
        for eid, uid, sid, kind, damage in ((1137, 3491, 31404, '百分比', 500),
                                           (1189, 3389, 30854, '固定', 300)):
            for first in (True, False):
                for hp in (599, 600):
                    b, c = fixture(uid, sid, first=first)
                    c.user.hp = hp
                    c.target.resist[kind] = 10
                    c.target.cover = 50
                    active = hp < 600 if eid == 1137 else not first
                    self.assertIs(hit(b, c, eid), active)
                    loss = damage*9//10-50 if active else 0
                    self.assertEqual((c.user.hp, c.target.hp), (hp+loss, 1500-loss))
            b, c = fixture(uid, sid, first=False)
            c.user.hp = 400
            c.target.give('免'+kind, 1)
            self.assertFalse(hit(b, c, eid))
            self.assertEqual((c.user.hp, c.target.hp), (400, 1500))

    def test_1168_either_status_doubles_once_and_obeys_stage_cap(self):
        for mine in (True, False):
            for theirs in (True, False):
                b, c = fixture(4902, 29350)
                if mine:
                    c.user.status['烧伤'] = 2
                if theirs:
                    c.target.status['中毒'] = 2
                self.assertTrue(hit(b, c, 1168))
                self.assertEqual(set(c.user.stages.values()), {2 if mine or theirs else 1})
                c.user.stages.update(dict.fromkeys(c.user.stages, 6))
                self.assertFalse(hit(b, c, 1168))

    def test_1192_and_1359_transfer_only_debuffs_or_remove_them_on_failure(self):
        for uid, sid, eid in ((4600, 37093, 1192), (4355, 27926, 1359)):
            for case in ('success', 'immune', 'locked', 'empty'):
                with self.subTest(eid=eid, case=case):
                    b, c = fixture(uid, sid)
                    u, v = c.user, c.target
                    if case != 'empty':
                        u.stages.update(atk=-2, spe=-3, acc=1)
                    if case == 'immune':
                        v.give('免弱化', 1)
                    if case == 'locked':
                        u.give('锁弱化', 1)
                    self.assertIs(hit(b, c, eid), case in ('success', 'immune'))
                    boost = int(eid == 1359 and case == 'success')
                    self.assertEqual(u.stages['acc'], int(case != 'empty')+boost)
                    self.assertEqual(u.stages['atk'], -2 if case == 'locked' else boost)
                    self.assertEqual(u.down, 2 if case == 'locked' else 0)
                    self.assertEqual((v.stages['atk'], v.stages['spe'], v.stages['acc']),
                                     (-2, -3, 0) if case == 'success' else (0, 0, 0))

    def test_1215_only_a_shield_can_trigger_the_conditional_drop(self):
        for shield, hp, immune, step in ((0, 1100, False, 0), (50, 1100, False, -2),
                                         (50, 1200, False, -1), (50, 1100, True, 0)):
            b, c = fixture(4187, 34904)
            c.user.hp = hp
            v = c.target
            v.hp, v.shield, v.cover = 1200, shield, 20
            if immune:
                v.give('免弱化', 1)
            self.assertIs(hit(b, c, 1215), bool(shield))
            self.assertEqual((v.shield, v.cover, set(v.stages.values())), (0, 20, {step}))

    def test_1368_clear_shield_blocks_only_the_following_turn(self):
        for first in (True, False):
            b, c = fixture(4288, 35439, first=first)
            v = c.target
            v.acted = not first
            v.cover = 99
            self.assertFalse(hit(b, c, 1368))
            self.assertNotIn('技能无效', v.effects)
            v.shield = 1
            self.assertTrue(hit(b, c, 1368))
            self.assertEqual((v.shield, v.cover), (0, 99))
            for turn in (1, 2, 3):
                v.turn = turn
                self.assertEqual(v.value('技能无效'), int(turn == 2))

    def test_1222_and_1316_take_distinct_random_slots_only_when_first(self):
        for uid, sid, eid in ((5000, 31142, 1222), (4515, 36653, 1222),
                              (3550, 31580, 1316), (4921, 35390, 1316)):
            for first in (True, False):
                with self.subTest(sid=sid, first=first):
                    b, c = fixture(uid, sid, first=first)
                    before = b.rng.getstate()
                    self.assertIs(hit(b, c, eid), first)
                    self.assertEqual(before != b.rng.getstate(), first)
                    self.assertEqual(list(c.target.pp.values()).count(0), 2 if first and eid == 1222 else 0)
                    self.assertEqual(list(c.user.stages.values()).count(1), 3 if first and eid == 1316 else 0)

    def test_1222_respects_pp_protection_and_1316_cannot_boost_past_the_cap(self):
        b, c = fixture(5000, 31142)
        c.target.memory['琼华之庇'] = 2
        self.assertTrue(hit(b, c, 1222))
        self.assertEqual(list(c.target.pp.values()).count(1), 2)
        self.assertFalse(c.target.memory['琼华之庇'])
        b, c = fixture(3550, 31580)
        c.user.stages.update(dict.fromkeys(c.user.stages, 6))
        self.assertFalse(hit(b, c, 1316))
        self.assertEqual(set(c.user.stages.values()), {6})

    def test_1229_1273_1356_use_distinct_hp_bases(self):
        for uid, sid, eid, hp, base in ((3407, 38407, 1229, 1001, 1001),
                                        (3507, 31478, 1273, 1200, 1200),
                                        (4706, 37647, 1273, 1200, 1200),
                                        (3940, 33693, 1356, 900, 1500),
                                        (4358, 35811, 1356, 900, 1500)):
            for active in (False, True):
                with self.subTest(sid=sid, active=active):
                    b, c = fixture(uid, sid, crit=active and eid == 1356)
                    c.user.hp = hp if active else hp-1
                    c.target.hp = 1000
                    c.target.resist['百分比'] = 20
                    self.assertIs(hit(b, c, eid), active)
                    self.assertEqual(c.target.hp, 1000-(base//3*8//10 if active else 0))

    def test_1298_offstage_true_debit_counts_only_hp_lost_after_the_floor(self):
        b, c = fixture(3550, 31577, bench=(dict(uid=3389, panel={'hp': 1000}),))
        b.rules_version = 15
        p = b.teams[1][1]
        b.set_hp(p, 72, '消耗')
        c.target.stages['spa'] = 2
        self.assertTrue(hit(b, c, 1298))
        self.assertEqual(p.hp, 1)
        self.assertEqual(b.party[1].get('场下受伤'), 71)
        packets = [e for e in b.ledger.report(b)['events'] if e['kind'] == '真实']
        self.assertEqual([e['loss'] for e in packets], [71])

    def test_1298_success_selects_a_living_reserve_and_leaves_at_least_one(self):
        for hp, protected, after in ((900, False, 650), (250, False, 1), (50, True, 50)):
            b, c = fixture(3550, 31577, bench=(3491, dict(uid=3389, panel={'hp': 1003})))
            v, fallen, reserve = b.teams[1]
            fallen.hp, reserve.hp = 0, hp
            reserve.shield = reserve.cover = 300
            if protected:
                reserve.memory['宁界之律'] = 5
            before = b.rng.getstate()
            self.assertFalse(hit(b, c, 1298))
            self.assertEqual(b.rng.getstate(), before)
            v.stages['spa'] = 2
            self.assertTrue(hit(b, c, 1298))
            self.assertEqual((v.up, v.hp, fallen.hp, reserve.hp), (0, 1500, 0, after))
            self.assertEqual((reserve.shield, reserve.cover), (300, 300))
        b, c = fixture(3550, 31577)
        c.target.stages['spa'] = 2
        before = b.rng.getstate()
        self.assertTrue(hit(b, c, 1298))
        self.assertEqual(b.rng.getstate(), before)

    def test_1298_locked_boosts_save_the_draw_and_direct_loss_reconciles(self):
        bench = (dict(uid=3491, panel={'hp': 900}), dict(uid=3389, panel={'hp': 1003}))
        b, c = fixture(3550, 31577, bench=bench)
        c.target.stages['spe'] = 1
        c.target.give('锁强化', 1)
        before = b.rng.getstate()
        self.assertFalse(hit(b, c, 1298))
        self.assertEqual(b.rng.getstate(), before)
        b.purge(c.target)
        self.assertTrue(hit(b, c, 1298))
        self.assertNotEqual(b.rng.getstate(), before)
        report = b.ledger.report(b)
        self.assertTrue(all(row['residual'] == 0 for row in report['net']))
        event, = [row for row in report['events'] if row['kind'] == '扣除体力']
        self.assertIn(event['target']['slot'], (1, 2))
        self.assertEqual(event['loss'], event['before']//4)

    def test_1323_crit_uses_hp_actually_restored_after_clipping(self):
        for uid, sid, expected in ((3739, 32665, 150), (4644, 37357, 301)):
            for hp, crit in ((300, False), (300, True), (1199, True), (1200, True)):
                b, c = fixture(uid, sid, crit=crit, damage=301)
                c.user.hp = hp
                c.target.resist['固定'] = 100
                gain = min(expected, 1200-hp)
                self.assertIs(hit(b, c, 1323), bool(gain))
                self.assertEqual((c.user.hp, c.target.hp), (hp+gain, 1500-(gain if crit else 0)))
