"""Group C through the registered rule-5 event paths and the actual cast resolver."""
import unittest

from pvp import registry, trial_souls
from pvp.engine import Battle
from pvp.state import Cast, CONTROL


def battle(mark, opponent=2724, *, reserves=(), version=5):
    owner = {1588: 4364, 2080: 4364, 1638: 4421, 1678: 4468, 1716: 4502, 2085: 4444}[mark]
    b = Battle([dict(uid=owner, soul=mark, panel={'hp': 4000}), *reserves],
               [dict(uid=opponent, panel={'hp': 4000}), 4377],
               experimental=True, rules_version=version, audit=True)
    return b, b.front(0), b.front(1)


class LightEvents(unittest.TestCase):
    def test_fatal_attack_records_before_replacement_even_without_opponent_used(self):
        for mark in (1588, 2080):
            b, u, v = battle(mark, 4422, reserves=(3389, 4502))
            u.hp = 2
            b.step(27949, 36147)
            self.assertEqual((u.hp, b.pending), (0, (0,)))
            self.assertEqual(b.party[0]['群辉伤害'], u.temp['技能承伤'])
            self.assertGreater(u.temp['技能承伤'], 0)
            self.assertNotIn('群辉待验', u.temp)
            self.assertEqual(sum('消耗群辉加护' in line for line in b.log), 1)
            self.assertFalse(v.value('失先'))
            b.step('switch:2', 'wait')
            self.assertTrue(v.value('失先'))
            self.assertTrue(v.value('禁换'))

    def test_unrelated_zero_hp_cannot_consume_light_after_earlier_damage(self):
        b, u, v = battle(1588, 4422, reserves=(3389,))
        u.temp['技能承伤'] = 60
        registry.opponent_use(b, Cast(v, u, v.skills[36147], True))
        b.damage(v, u, u.hp, '固定')
        b.action_end(v)
        self.assertNotIn('群辉伤害', b.party[0])
        self.assertTrue(u.charges['群辉加护'])
        self.assertNotIn('群辉待验', u.temp)

    def test_record_once_for_the_whole_landed_attack_and_exclude_extra_damage(self):
        for mark in (1588, 2080):
            b, u, v = battle(mark, 4422)
            c = b.execute(v, 36147, True)
            self.assertGreater(c.hits, 1)
            self.assertGreater(c.damage, 0)
            self.assertEqual(b.party[0]['群辉伤害'], c.damage)
            self.assertTrue(any(e['kind'] == '固定' for e in b.ledger.report(b)['events']))
            b.execute(v, 36141, True)
            self.assertEqual(b.party[0]['群辉伤害'], c.damage)

    def test_active_removable_effect_only_and_sure_hit_spends_the_guard(self):
        for mark in (1588, 2080):
            for tag, dodged in (('inherent', False), ('future', False), ('active', True)):
                with self.subTest(mark=mark, tag=tag):
                    b, u, v = battle(mark)
                    v.give('增伤', 2, .1, removable=tag != 'inherent', later=tag == 'future')
                    c = b.execute(v, 17226, True)
                    self.assertEqual(c.missed, dodged)
                    self.assertEqual(c.damage == 0, dodged)
                    self.assertEqual(u.charges['群辉加护'], int(dodged))
                    self.assertFalse(u.temp['闪避'])
                    if dodged:
                        v.give('必中', 1)
                        sure = b.execute(v, 17226, True)
                        self.assertGreater(sure.damage, 0)
                        self.assertFalse(u.charges['群辉加护'])
                        v.effects.pop('必中')
                        self.assertGreater(b.execute(v, 17226, True).damage, 0)

    def test_dodge_drains_by_stay_count_only_on_advanced_form(self):
        for mark in (1588, 2080):
            with self.subTest(mark=mark):
                b, u, v = battle(mark, 4422)
                b.damage(v, u, 1000, '真实')
                v.stages['atk'] = 1  # Donghui's 1860 otherwise grants sure hit.
                v.give('增伤', 2, .1)
                u.temp['闪避'] = .1
                v.charges['技能无效'] = 1
                self.assertTrue(b.execute(v, 28090, True).invalid)
                self.assertEqual(u.hp, 3000)
                for i, mid in enumerate((28090, 36141), 1):
                    self.assertTrue(b.execute(v, mid, True).missed)
                    self.assertFalse(u.down)
                    self.assertEqual(u.temp['闪避'], .1)
                    total = 120 * sum(range(1, i+1)) if mark == 2080 else 0
                    self.assertEqual((u.hp, v.hp), (3000+total, 4000-total))
                self.assertTrue(all(n['residual'] == 0 for n in b.ledger.report(b)['net']))

    def test_expulsion_during_cast_restores_evasion_and_forgets_dodges(self):
        b, u, v = battle(2080, reserves=(3389,))
        v.give('增伤', 1, .1)
        self.assertTrue(b.execute(v, 17226, True).missed)
        self.assertEqual(v.hp, 3880)
        u.temp['闪避'] = .25
        stale = Cast(v, u, v.skills[17226], True)
        registry.opponent_use(b, stale)
        b.switch(0, 1, entering=True)
        b.switch(0, 0, entering=True)
        b.trigger('opponent_used', u, stale)
        self.assertEqual(u.temp['闪避'], .25)
        self.assertEqual(u.charges['群辉加护'], 1)
        self.assertTrue(b.execute(v, 17226, True).missed)
        self.assertEqual(v.hp, 3880-120-1)  # One dodge and the flower's post-use damage.

    def test_non_guard_miss_does_not_inflate_dodge_count_and_cover_blocks_drain(self):
        b, u, v = battle(2080)
        b.damage(v, u, 1000, '真实')
        u.temp['闪避'] = 1
        self.assertTrue(b.execute(v, 17226, True).missed)
        self.assertEqual(v.hp, 4000)
        v.give('增伤', 2, .1)
        v.cover = 50
        self.assertTrue(b.execute(v, 17226, True).missed)
        self.assertEqual((u.hp, v.hp, v.cover), (3070, 3930, 0))
        b.purge(v)
        self.assertTrue(b.execute(v, 17226, True).missed)
        self.assertEqual((u.hp, v.hp), (3190, 3810))

    def test_death_spends_once_per_distinct_ally_and_skips_erased_reserves(self):
        for mark in (1588, 2080):
            with self.subTest(mark=mark):
                b, u, v = battle(mark, reserves=(3389, 4422, 4502, 4468))
                for slot in (1, 2, 1, 0):
                    b.switch(0, slot)
                self.assertEqual(u.charges['群芳加护'], 2)
                for p in b.teams[0][1:]:
                    b.pp(p, -99)
                erased = b.teams[0][-1]
                erased.memory['消逝'] = 1
                erased.hp = 0
                b.damage(v, u, u.hp, '真实')
                b.resolve_ko()
                self.assertTrue(b.pending)
                self.assertEqual(u.charges['群芳加护'], 0)
                for p in b.teams[0][1:-1]:
                    self.assertEqual(p.pp, {mid: min(m.pp, 2) for mid, m in p.skills.items()})
                self.assertFalse(sum(erased.pp.values()))

    def test_reentry_counts_ordinary_defeat_but_excludes_a_vanished_ally(self):
        for mark in (1588, 2080):
            b, u, v = battle(mark, reserves=(3389, 4422, 4502))
            for slot in (1, 2, 3):
                b.switch(0, slot)
            ordinary, gone = b.teams[0][1:3]
            ordinary.hp = gone.hp = 0
            ordinary.out = gone.out = True
            gone.memory['消逝'] = 1
            b.switch(0, 0)
            self.assertEqual(u.charges['群芳加护'], 2)

    def test_no_last_wish_when_suppressed_or_retired_voluntarily(self):
        for flag in ('不触发遗愿', '主动退场'):
            b, u, v = battle(2080, reserves=(3389,))
            b.switch(0, 1)
            b.switch(0, 0)
            p = b.teams[0][1]
            b.pp(p, -99)
            u.temp[flag] = 1
            b.damage(v, u, u.hp, '真实')
            b.resolve_ko()
            self.assertIs(b.front(0), p)
            self.assertEqual(sum(p.pp.values()), 0)


class DragonAndFallEvents(unittest.TestCase):
    def test_dido_odd_and_even_entry_fields_terminate_at_departure(self):
        for turn in (1, 2):
            b = Battle([2724, dict(uid=4377, panel={'hp': 4000})],
                       [dict(uid=4502, panel={'hp': 4000})], experimental=True)
            b.turn = turn
            b.start()
            b.switch(0, 1)
            u, v = b.front(0), b.front(1)
            b.damage(v, u, 500, '真实')
            v.temp['闪避'] = 1
            c = b.execute(u, 35911, True)
            self.assertFalse(c.missed)
            self.assertEqual((c.evaded, c.invalid), (turn == 2, turn == 2))
            v.temp['闪避'] = 0
            self.assertEqual(b.execute(u, 35911, True).multiplier, 1 if turn == 1 else 2.3)
            b.end_phase()
            self.assertEqual((u.hp, u.pp[35911]), (3800, 18) if turn == 1 else (3500, 19))
            b.switch(0, 0)
            self.assertFalse(u.value('灵籁泳馆') or u.value('星璨舞台') or u.value('必中'))

    def test_zhao_mutes_hit_defined_segments_but_keeps_base_attack_damage(self):
        b, u, v = battle(1638, 4422)
        c = b.execute(v, 36147, True)
        self.assertTrue(c.hit_muted)
        self.assertFalse(c.invalid or c.missed)
        self.assertEqual(c.hits, 1)  # 1863 is a hit clause, unlike innate 31.
        self.assertGreater(c.damage, 0)
        self.assertEqual(u.maxhp-u.hp, c.damage)
        self.assertFalse(v.up)
        self.assertFalse(v.charges['命中失效'])
        self.assertFalse(b.execute(v, 28090, True).hit_muted)
        self.assertEqual(u.down, 6)
        b.turn += 1
        b.start()
        later = b.execute(v, 36147, True)
        self.assertFalse(later.hit_muted)
        self.assertGreater(later.hits, 1)
        self.assertTrue(v.up)

    def test_zhao_reentry_invalid_attack_and_preexisting_mutes(self):
        b, u, v = battle(1638, 4468, reserves=(3389,))
        b.switch(0, 1)
        b.switch(0, 0)
        v.charges['命中失效'] = 2
        v.charges['封攻'] = 1
        self.assertTrue(b.execute(v, 36386, True).invalid)
        self.assertEqual(v.charges['命中失效'], 1)
        self.assertTrue(b.execute(v, 36386, True).hit_muted)
        self.assertTrue(b.execute(v, 36386, True).hit_muted)
        self.assertFalse(v.charges['命中失效'] or u.value('受疗降低'))
        b.turn += 1
        b.start()
        self.assertFalse(b.execute(v, 36386, True).hit_muted)
        self.assertEqual(u.value('受疗降低'), 100)

    def test_trace_reverses_after_final_death_only_and_honors_stat_immunity(self):
        for flag in ('normal', '不触发遗愿', '免弱化', 'double'):
            with self.subTest(flag=flag):
                b, u, v = battle(1716, 3389)
                v.stages.update(atk=4, spa=-2)
                if flag == '免弱化':
                    v.give('免弱化', 1)
                elif flag == '不触发遗愿':
                    u.temp[flag] = 1
                elif flag == 'double':
                    b.damage(u, v, v.hp, '真实')
                b.damage(v, u, u.hp, '真实')
                b._defeated_at()
                self.assertEqual(v.stages['atk'], 4)
                b.resolve_ko()
                self.assertEqual(v.stages['atk'], -4 if flag == 'normal' else 4)
                self.assertEqual(v.stages['spa'], -2)

    def test_pre_v5_does_not_dodge_mute_or_reverse(self):
        for version in range(1, 5):
            for mark in (1588, 2080, 1638, 1716):
                b, u, v = battle(mark, version=version)
                v.give('增伤', 2, .1)
                c = b.execute(v, 17226, True)
                self.assertFalse(c.hit_muted or c.missed)
                v.stages['spe'] = 2
                b.damage(v, u, u.hp, '真实')
                b.resolve_ko()
                self.assertEqual(v.stages['spe'], 2)

    def test_seal_immunity_query_is_pure_and_uses_opening_count(self):
        b, u, v = battle(1678)
        query = trial_souls.get_hook(b, u, 'blocks_status')
        self.assertIsNotNone(query)
        for count in (3, 4, 6):
            u.charges['永昌玺'] = count
            b.turn += 1
            b.start()
            u.charges['永昌玺'] = 0
            before = b.snapshot(), b.rng.getstate(), b.log[:]
            for status in CONTROL:
                self.assertEqual(query(b, u, v, status), count >= 4)
            self.assertTrue(query(b, u, v, '臣服'))
            for status in ('烧伤', '沉默', '星赐', '凝滞'):
                self.assertFalse(query(b, u, v, status))
            self.assertEqual((b.snapshot(), b.rng.getstate(), b.log[:]), before)

    def test_four_seals_protect_only_against_control_for_the_opening_turn(self):
        b, u, v = battle(1678)
        for n in (4, 3):
            u.charges['永昌玺'] = n
            b.turn += 1
            b.start()
            b.purge(u)
            self.assertEqual(bool(u.value('免控制类异常')), n >= 4)
            self.assertFalse(b.immune(u, '异常'))
            if hasattr(b, '_conditional_immunity'):  # Engine 1e07b26 and later.
                self.assertEqual(b.inflict(v, u, '害怕'), n < 4)
                self.assertTrue(b.inflict(v, u, '烧伤'))

    def test_four_seals_preserve_independent_active_and_pending_timers(self):
        for later in (True, False):
            b, u, v = battle(1678)
            u.give('免控制类异常', 4, later=later)
            existing = u.effects['免控制类异常']
            original = vars(existing).copy()
            u.charges['永昌玺'] = 4
            b.trigger('start', u)
            self.assertIs(u.effects['免控制类异常'], existing)
            self.assertEqual(vars(existing), original)

    def test_inherent_segments_survive_zhao_and_all_crit_under_reign(self):
        for foe in (4421, 2724):
            b = Battle([dict(uid=4468, moves=(36387, 28211, 28212, 36391))],
                       [dict(uid=foe, panel={'hp': 6000})], experimental=True, audit=True)
            b.start()
            u = b.front(0)
            if foe == 2724:
                u.charges['永昌玺'] = 6
                b.turn += 1
                b.start()
            c = b.execute(u, 36387, True)
            self.assertEqual(c.hit_muted, foe == 4421)
            self.assertGreater(c.hits, 1)
            events = b.ledger.report(b)['events']
            attacks = [e for e in events if e['kind'] == '攻击']
            self.assertEqual([e['formula']['hits'] for e in attacks], [c.hits])
            if foe == 2724:
                self.assertTrue(all(e['crit'] for e in attacks))
            self.assertEqual([e['loss'] for e in events if e['kind'] != '攻击'],
                             [74] if foe == 4421 else [222, 221])


class GhostEvents(unittest.TestCase):
    def test_enter_against_empty_fifth_grants_only_determinable_ghosts(self):
        for remaining, status in ((0, False), (1, False), (0, True)):
            b, u, v = battle(2085, 4502, reserves=(3389,))
            b.switch(0, 1)
            v.pp[28297] = remaining
            if status:
                v.status['烧伤'] = 3
            b.switch(0, 0)
            granted = remaining == 0 and not status
            for key in ('鬼祰·魑', '免攻击', '穿限'):
                self.assertEqual(bool(u.value(key)), granted)
            v.give('承伤上限', 2, 10)
            if granted:
                self.assertEqual(b.damage(v, u, 20, '攻击'), 0)
                self.assertEqual(b.damage(u, v, 20, '攻击'), 20)
                c = b.execute(u, 38382, True)
                self.assertEqual(c.multiplier, 2)
                b.turn += 2
                b.start()
                self.assertEqual(b.damage(v, u, 20, '攻击'), 20)

    def test_missing_fifth_and_non_full_own_fifth_do_not_grant_four_kinds(self):
        for opponent in (2724, 4502):
            b, u, v = battle(2085, opponent, reserves=(3389,))
            b.switch(0, 1)
            if opponent == 4502:
                u.pp[38384] -= 1
                v.pp[28297] = 0
            b.switch(0, 0)
            self.assertFalse(u.value('鬼祰·魑') or u.value('免攻击') or u.value('穿限'))

    def test_cursed_target_loses_last_wish_even_after_cleansing(self):
        for cursed in (True, False):
            b, u, v = battle(2085, 4502, reserves=(3389,))
            b.switch(0, 1)
            if cursed:
                v.status['星赐'] = 2
            b.switch(0, 0)
            b.cleanse(v)
            u.stages['atk'] = 2
            v.hp = 1
            b.step(38382, 28295)
            self.assertTrue(v.out)
            self.assertEqual(u.stages['atk'], 2 if cursed else -2)

    def test_curse_lock_does_not_follow_an_enemy_to_another_slot_or_cancel_revival(self):
        b, u, v = battle(2085, 4502, reserves=(3389,))
        b.switch(0, 1)
        v.status['星赐'] = 2
        b.switch(0, 0)
        v.give('堕世', 1, removable=False)
        v.hp = 1
        b.execute(u, 38382, True)
        self.assertEqual(v.hp, v.maxhp)
        self.assertFalse(v.temp['不触发遗愿'])
        b.switch(1, 1)
        other = b.front(1)
        b.damage(u, other, other.hp, '真实')
        b.end_phase(interrupted=True)
        self.assertFalse(other.temp['不触发遗愿'])

    def test_expulsion_clears_curse_lock_and_allows_last_wish_before_manual_replacement(self):
        b = Battle([3389, 4444, 4502], [4502, 2724, 4377], experimental=True)
        v = b.front(1)
        v.status['星赐'] = 2
        b.switch(0, 1)
        u = b.front(0)
        self.assertTrue(u.charges['鬼帝穿减目标'])
        b.switch(0, 2, entering=True)
        self.assertFalse(u.charges['鬼帝穿减目标'])
        b.front(0).stages['spe'] = 2
        b.damage(b.front(0), v, v.hp, '真实')
        b.end_phase(interrupted=True)
        b.resolve_ko()
        self.assertEqual(b.pending, (1,))
        self.assertEqual(b.front(0).stages['spe'], -2)
        b.step(b.actions(0)[0], 'switch:2')
        self.assertEqual(b.front(1).uid, 4377)
        self.assertFalse(b.front(1).temp['不触发遗愿'])

    def test_curse_suppression_requires_rule_five_and_an_actual_fall(self):
        for version in range(1, 6):
            for voluntary in (False, True):
                b, u, v = battle(2085, 4502, reserves=(3389,), version=version)
                b.switch(0, 1)
                v.status['星赐'] = 2
                b.switch(0, 0)
                if voluntary:
                    b.sacrifice(v)
                else:
                    b.damage(u, v, v.hp, '真实')
                b.end_phase(interrupted=True)
                self.assertEqual(bool(v.temp['不触发遗愿']), version == 5 and not voluntary)
