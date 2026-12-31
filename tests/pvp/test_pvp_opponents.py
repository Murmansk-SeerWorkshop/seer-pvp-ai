"""Matchups from the AlphaSeer recording. Rule checks, not whole-video outcomes."""
import unittest

from pvp import Battle


def duel(uid, *, moves=None, soul=None, target=3432, hp=3000):
    b = Battle([dict(uid=uid,moves=moves,soul=soul,panel={'hp':hp})],
               [dict(uid=target,panel={'hp':30000},soul=748 if target==3432 else None)],seed=7)
    return b,b.front(0),b.front(1)


class Donghui(unittest.TestCase):
    def test_static_drain_is_fixed_damage_not_percentage(self):
        b,u,v=duel(4422)
        v.give('免百分比',1,removable=False)
        u.hp=100
        c=b.execute(u,36141,True)
        self.assertEqual(v.maxhp-v.hp-c.damage,400)
        self.assertEqual(u.hp,500)

    def test_conditional_precedence_and_opening_gate(self):
        b,u,v=duel(4422)
        b.start()
        self.assertEqual((b.priority(0,36141),b.priority(0,28091),b.priority(0,36147)),(4,1,0))
        b.change(u,1,('acc',))
        self.assertEqual(b.priority(0,36141),3)
        v.give('测试',2)
        b.execute(v,31086,True)
        self.assertFalse(v.value('测试'))
        self.assertIn('疲惫',v.status)
        self.assertEqual(u.shield,0)
        b.end_phase()
        self.assertEqual(u.shield,1000)
        b.turn+=1
        b.start()
        v.give('测试',2)
        b.execute(v,31086,True)
        self.assertTrue(v.value('测试'))

    def test_pp_clear_is_conditional_and_applies_once(self):
        for who in ('neither','foe','me','both'):
            b,u,v=duel(4422,target=4950)
            if who in ('foe','both'):
                b.change(v,1,('spa',))
            if who in ('me','both'):
                b.change(u,1,('def',))
            u.hp=222
            b.execute(u,28091,True)
            self.assertEqual(sum(not pp for pp in v.pp.values()),0 if who=='neither' else 2)
            self.assertEqual(u.charges['免异常'],int(who!='neither'))
            self.assertEqual((u.up,v.up,u.hp),(0,0,u.maxhp))
            self.assertEqual(v.hp,20000)
            self.assertFalse(u.value('先制'))
            u.turn+=1
            self.assertEqual(u.value('先制'),2)

    def test_all_spent_snapshots_reduction_before_recovery(self):
        b,u,v=duel(4422)
        u.hp = 100
        b.change(v,1,('atk',))
        b.pp(u,-1)
        b.end_phase()
        self.assertEqual((v.up,u.hp),(0,1100))
        self.assertEqual(list(u.pp.values()),[7]*5)
        self.assertEqual(b.damage(v,u,500,'固定'),0)
        self.assertEqual(b.damage(v,u,500,'百分比'),0)
        self.assertEqual(b.damage(v,u,100,'真实'),100)
        u.turn+=1
        self.assertEqual(b.damage(v,u,500,'固定'),0)
        u.turn+=1
        self.assertEqual(b.damage(v,u,500,'固定'),500)

    def test_fifth_multihit_and_lost_pp(self):
        b,u,v=duel(4422)
        b.pp(u,-2,[36141])
        c=b.execute(u,36147,True)
        self.assertEqual((c.hits,u.up),(21,6))
        self.assertEqual(v.maxhp-v.hp,c.damage+120)
        self.assertEqual(u.pp[36147],6)
        b,u,v=duel(4422,target=3291)
        c=b.execute(u,36147,True)
        self.assertEqual(v.maxhp-v.hp,c.damage+40)
        self.assertTrue(any('真实伤害 -40' in s for s in b.log))

    def test_invalid_static_and_rebound_when_rain_is_purged(self):
        b,u,v=duel(4422)
        v.give('免攻',3)
        c=b.execute(u,36141,True)
        self.assertTrue(c.invalid)
        self.assertFalse(v.value('免攻'))
        self.assertEqual(v.status['沉默']-v.turn,3)
        b.execute(u,28090,True)
        self.assertEqual(v.down,6)
        self.assertIn('冰封',v.status)
        b.cleanse(v)
        self.assertTrue(b.purge(u))
        self.assertIn('冰封',v.status)

    def test_first_strike_conditions_and_progressive_secondary(self):
        b,u,v=duel(4422)
        b.change(u,-1,('spe',))
        c=b.execute(u,36146,True)
        self.assertEqual((v.maxhp-v.hp-c.damage,u.down),(1000,0))
        self.assertTrue(v.value('封属'))
        before=v.hp
        c=b.execute(u,36146,False)
        self.assertEqual(before-v.hp-c.damage,900)


class Wuwei(unittest.TestCase):
    def test_initial_panel_and_manual_final_panel(self):
        b=Battle([4661],[4422])
        u=b.front(0)
        self.assertEqual(set(u.base.values()),{160})
        self.assertEqual(u.hp,160)
        b,u,v=duel(4661)
        self.assertEqual(u.maxhp,3000)
        self.assertIn(37460,b.actions(0))
        self.assertEqual(u.pp[37460],0)

    def test_pp_is_inverted_and_original_amount_controls_passive(self):
        b,u,v=duel(4661)
        u.status['冻伤']=3
        u.pp[28781]=3
        b.execute(u,28781,True)
        self.assertNotIn('冻伤',u.status)
        self.assertEqual((u.pp[28781],u.charges['免异常']),(1,1))
        self.assertEqual(u.memory['万相乖离'],0)
        u.pp[28781]=0
        u.give('封属',2)
        u.stages['atk']=0
        c=b.execute(u,28781,True)
        self.assertTrue(c.bypass)
        self.assertEqual((u.pp[28781],u.stages['atk'],u.memory['万相乖离']),(4,2,1))

    def test_fifth_removes_a_condition_after_use_and_resets_on_ko(self):
        b,u,v=duel(4661)
        c=b.execute(u,37460,True)
        self.assertFalse(c.missed)
        self.assertEqual(c.power,0)
        c=b.execute(u,37460,True)
        self.assertEqual(c.power,220)
        v.hp=10
        c=b.execute(u,37460,True)
        b.verdict(c)
        self.assertFalse(v.memory['消逝'])
        b.resolve_ko(victories={0: c})
        self.assertEqual((v.hp,v.maxhp,u.memory['万相乖离']),(0,0,0))
        self.assertTrue(v.memory['消逝'])
        self.assertEqual(b.winner,0)

    def test_no_action_triggers_all_satisfied_passives_once(self):
        b,u,v=duel(4661)
        u.hp-=1
        u.status['麻痹']=3
        b.change(v,1)
        v.give('测试',2)
        before=dict(v.pp)
        self.assertIsNone(b.execute(u,37458,True))
        b.end_phase()
        self.assertEqual(sum(u.pp.values()),0)
        self.assertFalse(v.value('测试'))
        self.assertTrue(all(v.pp[k] == max(0,n-2) for k,n in before.items()))
        v.turn+=1
        self.assertEqual(v.value('降先制'),2)
        self.assertEqual(v.value('禁换'),1)

    def test_selected_pp_drained_does_not_free_cast_after_forced_stop(self):
        b,u,v=duel(4661,target=4950)
        v.pp[38568]=1
        u.give('先制',1,6)
        b.step(37458,38568)
        self.assertEqual((v.lead,v.pp[38568]),('钺',0))
        self.assertFalse(v.uses[38568])

    def test_idle_no_pp_does_not_pay_twice(self):
        b,u,v=duel(4661)
        u.pp[28780]=0
        before=dict(v.pp)
        b.end_phase()
        self.assertEqual(before,v.pp)

    def test_defensive_response_and_drain_against_percent_immunity(self):
        b,u,v=duel(4661,target=3291)
        b.execute(u,28780,True)
        self.assertTrue(u.value('免异常'))
        b.execute(u,28781,True)
        self.assertEqual(v.hp,v.maxhp-300)


class Sate(unittest.TestCase):
    def test_missing_fifth_or_dynamic_fifth_uses_only_the_current_cast(self):
        from pvp import sand
        from pvp.state import Cast

        for side in (0, 1):
            for enemy, regular, fifth in ((2724, 12011, None), (4677, 37515, 28810), (4706, 37641, 28886)):
                lineup = [[enemy], [dict(uid=4354, panel={'hp': 1000})]]
                b = Battle(*(lineup[::-1] if side else lineup), experimental=True)
                u, v = b.front(side), b.front(1-side)
                sand.start(b, v)
                for sid in (regular, fifth):
                    if sid is None:
                        continue
                    with self.subTest(side=side, enemy=enemy, skill=sid):
                        c = Cast(u, v, b.effective_move(u, sid), True, factor=1.0)
                        self.assertEqual(sand.cap(b, v, u, 2000, c), 500 if sid == fifth else 250)

    def test_attribute_limit_heals_only_after_loss_and_while_alive(self):
        from pvp import sand

        for version, hp, expected in ((14, 1000, 0), (15, 1000, 1000), (15, 250, 0)):
            b = Battle([2724], [dict(uid=4354, panel={'hp': 1000})],
                       experimental=True, rules_version=version)
            u, v = b.front(0), b.front(1)
            sand.start(b, v)
            v.hp = hp
            loss = b.element_damage(u, v, 10000, '普通')
            self.assertEqual((loss, v.hp), (250 if version >= 15 else 1000, expected))

    def test_siphon_is_true_damage_and_cannot_take_retained_hp(self):
        from pvp import sand
        from pvp.state import Cast

        for version, expected_hp, recovered in ((14, 0, 37), (15, 1, 36)):
            b = Battle([4354], [2724], experimental=True, rules_version=version, audit=True)
            u, v = b.front(0), b.front(1)
            b.set_hp(u, 50, '消耗')
            b.set_hp(v, 37, '消耗')
            v.cover = 100
            sand.hit(b, Cast(u, v, u.skills[38118], True))
            self.assertEqual((v.hp, v.cover, u.hp), (expected_hp, 100, 50 + recovered))
            if version == 15:
                packets = [e['loss'] for e in b.ledger.report(b)['events'] if e['kind'] == '真实']
                self.assertEqual(packets, [36])
                self.assertFalse(any(e['residual'] for e in b.ledger.report(b)['net']))

    def test_sick_target_instead_takes_fixed_damage_absorbed_by_cover(self):
        from pvp import sand
        from pvp.state import Cast

        b = Battle([4354], [2724], experimental=True, audit=True)
        u, v = b.front(0), b.front(1)
        v.status['烧伤'] = 1
        v.cover = 1000
        sand.hit(b, Cast(u, v, u.skills[38118], True))
        self.assertEqual(v.hp, v.maxhp)
        self.assertLess(v.cover, 1000)
        self.assertNotIn('真实', [e['kind'] for e in b.ledger.report(b)['events']])

    def test_sand_dodge_has_no_sleep_or_debuff_from_sheila(self):
        b,u,v=duel(4354,target=4422,hp=30000)
        b.execute(u,27923,True)
        c=b.execute(v,36146,False)
        self.assertFalse(c.missed)
        self.assertEqual(sum(pp==0 for pp in v.pp.values()),2)
        self.assertNotIn('睡眠',v.status)
        self.assertFalse(v.down)

    def test_attribute_fifth_cannot_raise_unknown_element(self):
        for enemy,sid in ((4500,36632),(4510,36613)):
            b,u,v=duel(4354,target=enemy,hp=9000)
            c=b.execute(v,sid,True)
            self.assertTrue(0<=c.damage<=4500)

    def test_advanced_dust_survives_miss_and_invalid_but_restores_pp(self):
        b,u,v=duel(4354)
        self.assertTrue(u.charges['黯穹之尘'])
        u.pp[27923]=1
        v.give('免攻',1)
        c=b.execute(u,38118,True)
        self.assertTrue(c.invalid)
        self.assertTrue(u.charges['黯穹之尘'])
        self.assertEqual(u.pp[27923],3)
        b.purge(v)
        b.execute(u,38118,True)
        self.assertFalse(u.charges['黯穹之尘'])
        self.assertEqual(u.pp[27923],5)
        b.execute(u,38348,False)
        self.assertTrue(u.charges['黯穹之尘'])

    def test_old_and_new_cap_check_strictly_above_not_equal(self):
        from pvp.state import Cast
        from pvp.catalog import effectiveness
        b,u,v=duel(4354)
        b.start()
        u.hp=1900
        c=Cast(v,u,v.skills[31091],True)
        fifth=effectiveness(c.move.element,u.element)
        c.factor=fifth
        self.assertEqual(b.damage(v,u,2000,'攻击',cast=c),1500)
        u.hp=1900
        c.factor=fifth+.25
        self.assertEqual(b.damage(v,u,2000,'攻击',cast=c),750)
        self.assertGreater(u.hp,1150)
        u.hp=1500
        b.turn+=1
        b.start()
        self.assertEqual(b.damage(v,u,2000,'攻击',cast=c),1500)
        b,u,v=duel(4354,soul=1578)
        b.start()
        self.assertFalse(u.charges['黯穹之尘'])
        self.assertEqual(b.damage(v,u,2000,'攻击',cast=c),1500)
        u.hp=1200
        b.end_phase()
        u.turn+=1
        self.assertEqual(u.value('先制'),2)

    def test_repeat_and_change_are_compared_after_enemy_use(self):
        b,u,v=duel(4354)
        b.execute(v,31086,True)
        self.assertFalse(u.charges['免异常'])
        b.execute(v,31086,True)
        self.assertTrue(u.charges['免异常'])
        u.charges.clear()
        b.execute(v,25652,True)
        self.assertFalse(u.charges['黯穹之尘'])
        b.end_phase()
        self.assertTrue(u.charges['黯穹之尘'])

    def test_sand_guard_distinguishes_hit_effect_from_red_damage(self):
        b,u,v=duel(4354,target=4950)
        b.execute(u,27923,True)
        self.assertEqual(b.damage(v,u,100,'固定'),60)
        self.assertTrue(b.purge(u))
        self.assertTrue(v.charges['命中失效'])
        u.give('测试',3)
        c=b.execute(v,38566,True)
        self.assertGreater(c.damage,0)
        self.assertTrue(u.value('测试'))
        self.assertFalse(v.charges['命中失效'])

    def test_cannot_block_pierce_and_invalid_fifth_no_free_status(self):
        b,u,v=duel(4354)
        v.give('免攻',2)
        b.change(v,1)
        c=b.execute(u,35788,True)
        self.assertFalse(c.invalid)
        self.assertEqual(v.down,6)
        self.assertTrue(v.charges['封属'])
        c=b.execute(u,38348,True)
        self.assertTrue(c.invalid)
        self.assertNotIn('臣服',v.status)

    def test_fifth_conditions_and_low_hp(self):
        b,u,v=duel(4354)
        u.hp=1000
        c=b.execute(u,38348,True)
        self.assertTrue({'臣服','石化','束缚'}<=v.status.keys())
        b.verdict(c)
        self.assertEqual(u.hp,1000+c.damage//2)
        b,u,v=duel(4354)
        b.execute(u,38348,True)
        self.assertEqual(set(v.status),{'束缚'})
