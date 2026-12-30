"""Regression tests for real-world anchors and spurious simulated victories."""
import unittest
from tests.pvp import finish_replacement
from pvp import Battle


class Boundaries(unittest.TestCase):
    def test_rong_cannot_swap_back_above_lowered_hp_cap(self):
        b=Battle([4422,{'uid':4950,'panel':{'hp':2000}}],[4354])
        b.party[0]['龙神惩戒']=1
        b.switch(0,1)
        u=b.front(0)
        self.assertEqual((u.maxhp,u.hp,u.reserve.hp),(1800,1800,1800))
        b.execute(u,38568,True)
        self.assertEqual(u.hp,1800)

    def test_ko_from_start_phase_effect_precedes_selection(self):
        for bench in ([],[3432]):
            b=Battle([3673,*bench],[3613])
            u,v=b.front(0),b.front(1)
            u.hp=10
            b.change(v,1)
            v.give('失强吸取',3)
            b.turn+=1
            b.start()
            self.assertTrue(u.out)
            if bench:
                finish_replacement(b)
                self.assertEqual((b.front(0).uid,b.front(0).turn,b.front(0).stay),(3432,2,1))
                self.assertTrue(b.actions(0))
            else:
                self.assertTrue(b.done)
                self.assertEqual(b.winner,1)

    def test_no_attack_floor_can_revive_zero_red(self):
        b = Battle([3432,4950],[{'uid':4510,'panel':{'hp':3000}}],seed=8)
        b.switch(0,1)
        u,v = b.front(0),b.front(1)
        u.give('最低伤害',2,400)
        v.status['沸涌'] = 2
        c = b.execute(u,38567,True)
        self.assertEqual((u.lead,c.raw,c.damage),('御',0,0))
        self.assertTrue(v.marks['讨'])
        self.assertEqual(v.hp,1500)

    def test_sacrifice_is_not_a_kill_by_an_earlier_attacker(self):
        for actor,skill in [(4510,28318),(4676,37510)]:
            with self.subTest(actor=actor):
                b = Battle([4950],[{'uid':actor,'panel':{'hp':20000}},3432],seed=42)
                b.step(38567,skill)
                self.assertTrue(b.teams[1][0].out)
                self.assertFalse(b.done)
                self.assertEqual(len(b.teams[0]),1)
                finish_replacement(b)
                self.assertEqual(b.front(1).uid,3432)

    def test_replacement_hazard_can_end_or_continue_battle(self):
        for bench in ([],[4766]):
            with self.subTest(bench=bench):
                b = Battle([3524],[4510,{'uid':3432,'panel':{'hp':70},'soul':748},*bench])
                v=b.front(1)
                v.memory['荒古之慑']=1
                b.ko(b.front(0),v)
                b.resolve_ko()
                if bench:
                    self.assertEqual(b.actions(1), ['switch:1', 'switch:2'])
                    b.step(b.actions(0)[0], 'switch:1')
                finish_replacement(b)
                self.assertTrue(b.teams[1][1].out)
                if bench:
                    self.assertFalse(b.done)
                    self.assertEqual(b.front(1).uid,4766)
                else:
                    self.assertTrue(b.done)
                    self.assertEqual(b.winner,0)

    def test_replacement_hazard_allows_reserve(self):
        b = Battle([3524],[4510,{'uid':4950,'panel':{'hp':70}}])
        v=b.front(1)
        v.memory['荒古之慑']=1
        b.ko(b.front(0),v)
        b.resolve_ko()
        self.assertFalse(b.done)
        finish_replacement(b)
        self.assertEqual((b.front(1).lead,b.front(1).hp,b.front(1).reserve),('钺',70,None))


class Observations(unittest.TestCase):
    def test_fresh_video_endpoints_constrain_foe_and_clear_pp(self):
        from pvp.evidence import audit, field_report
        result = field_report()
        self.assertEqual([row['turn'] for row in result['rounds']], [6, 7, 8])
        self.assertEqual(result['capacities'], [1099, 1100])
        self.assertEqual([r['delta'] for r in result['rounds']], [50, 13, 117])
        self.assertEqual([r['pp_ok'] for r in result['rounds']], [True, True, True])
        self.assertEqual(result['rounds'][0]['zeroed'], [29466, 29467])
        self.assertTrue(result['rounds'][0]['clear_ok'])
        self.assertIn('1099', audit())

    def test_bad_observation_cannot_contaminate_other_rounds(self):
        from pvp.evidence import field_report, observations
        rows = observations()
        rows[0]['after']['pp']['29466'] = 4
        rows[0]['boosts']['before'] = [0]*6
        rows[0]['hit']['damage'] = 999
        result = field_report(rows)
        self.assertEqual(result['capacities'], [])
        self.assertFalse(result['rounds'][0]['clear_ok'])
        self.assertFalse(result['rounds'][0]['pp_ok'])
        self.assertEqual(result['rounds'][1:], field_report()['rounds'][1:])

    def test_measured_hp_and_pp_dont_hide_unexplained_changes(self):
        from pvp.evidence import compare
        hp, pp = compare()
        self.assertEqual(hp.measured, (1077,909))
        self.assertEqual(hp.actual, hp.measured)
        self.assertEqual(pp.measured, (4,))
        self.assertEqual(pp.actual, pp.measured)
        self.assertIn('BV1EMh26GEn3',hp.link)
        self.assertIn('BV12BS3zSEg2',pp.link)
        self.assertIn('4→0', pp.pending)
        self.assertIn('699→749', pp.pending)
        self.assertIn('瀚·星火灼夜',pp.pending)

    def test_breaking_either_rule_only_fails_its_own_real_anchor(self):
        from unittest.mock import patch
        from pvp.evidence import compare
        with patch('pvp.rong.exchange',return_value=None):
            hp,pp=compare()
            self.assertFalse(hp.matches)
            self.assertTrue(pp.matches)
        with patch('pvp.state.Unit.spend_pp',return_value=None):
            hp,pp=compare()
            self.assertTrue(hp.matches)
            self.assertFalse(pp.matches)
        self.assertTrue(all(c.matches for c in compare()))

    def test_audit_reports_limits_and_no_auto_recommendation(self):
        from pvp.evidence import audit, examples
        report=audit()
        for s in ('局部','横幅候选 117 条','辨出 88 条','局面可用 29 条','未核实','归山老犬','排除原因'):
            self.assertIn(s,report)
        self.assertNotIn('首选命中', report)
        self.assertNotIn('常用招基线', report)
        sample=examples(4950)
        self.assertIn('t=11031', sample)
        self.assertIn('钺·破夜黎明',sample)
        self.assertIn('天奔流·东辉',sample)
        self.assertIn('https://www.bilibili.com/video/BV12BS3zSEg2/?t=69',sample)
        self.assertNotIn('t=11037',sample)
        self.assertIn('没有',examples(3291))
