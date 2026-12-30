"""Group B's public interface, without modifying the central trial registry."""
import unittest
from unittest.mock import patch

from pvp import Battle, registry, soul_group_b as group, trial_souls
from pvp.catalog import DEFAULT
from pvp.soul_terms import _verified
from pvp.state import Cast


MARK_IDS = (1016, 1120, 1620, 1155, 1971, 1165, 1959, 1203, 1241, 1204, 1834,
            1218, 1730, 1246, 1253, 2176, 2098, 1260, 2121, 1356, 2051, 1357,
            1389, 1409, 2028, 1410, 1438, 1992, 2139, 1499, 1509, 1555, 1735, 1569)


def fixture(sid, version=5):
    uid = group.MARKS[sid][0]
    # Construct using a historical, inactive version to bypass any installed
    # rule-5 opening hooks. Keep the callback checks independent of integration.
    b = Battle([dict(uid=uid, soul=sid), 2724], [2724, 3741],
               experimental=True, rules_version=min(version, 4), audit=True)
    b.rules_version = version
    return b, b.front(0), b.front(1)


class GroupB(unittest.TestCase):
    def test_owners_signatures_and_pure_previews(self):
        self.assertEqual(set(group.MARKS), set(MARK_IDS))
        self.assertEqual(len({m[0] for m in group.MARKS.values()}), 22)
        for sid in MARK_IDS:
            with self.subTest(mark=sid):
                uid, eid, args, active, missing = group.MARKS[sid]
                self.assertNotIn(uid, DEFAULT)
                self.assertTrue(active and missing)
                self.assertEqual(_verified(sid, eid, args), args)
                b, u, v = fixture(sid)
                self.assertEqual((u.uid, u.soul_eid), (uid, eid))
                group.enter(b, u, v)
                group.start(b, u, v)
                before = b.snapshot(), b.rng.getstate(), list(b.log), dict(u.temp)
                for mid in u.skills:
                    value = group.priority_bonus(b, u, mid)
                    self.assertIs(type(value), int)
                    self.assertEqual(value, group.priority_bonus(b, u, mid))
                self.assertEqual(group.priority_bonus(b, u, -1), 0)
                self.assertEqual(before, (b.snapshot(), b.rng.getstate(), b.log, dict(u.temp)))

    def test_every_old_version_and_non_trial_are_inert(self):
        for sid in MARK_IDS:
            for version in range(1, 5):
                with self.subTest(mark=sid, version=version):
                    self.assert_inert(*fixture(sid, version))
        b = Battle([4950], [4766], rules_version=5)
        self.assert_inert(b, b.front(0), b.front(1))

    def assert_inert(self, b, u, v):
        m = next(m for m in u.skills.values() if m.attack)
        other = next(m for m in v.skills.values() if m.attack)
        c = Cast(u, v, m, True, damage=301)
        before = b.snapshot(), b.rng.getstate(), list(b.log), dict(u.temp)
        group.enter(b, u, v)
        group.start(b, u, v)
        self.assertEqual(group.priority_bonus(b, u, m.id), 0)
        group.prepare(b, c)
        group.after_attack(b, c)
        group.used(b, c)
        group.opponent_used(b, u, Cast(v, u, other, False, damage=301))
        group.finish(b, u, v)
        other_cast = Cast(v, u, other, False, damage=301)
        group.pre_use(b, u, v, c)
        group.initialize(b, u, v)
        group.use(b, u, v, c)
        group.element_loss(b, u, v, 12)
        self.assertFalse(group.immune(b, u, v, '弱化'))
        self.assertIsNone(group.pending_damage(b, u, v, '攻击', 5, other_cast))
        self.assertIsNone(group.lethal_damage(b, u, v, '真实', u.hp, None))
        group.dealt_damage(b, u, v, '属性', 7, None)
        group.opponent_use(b, u, v, other_cast)
        group.on_attack(b, u, v, other_cast)
        group.purged(b, u, v, {'免弱化': 1})
        group.boosts_cleared(b, u, v, {'atk': 2})
        group.verdict(b, c, False)
        group.enemy_entry(b, u, v)
        group.action_end(b, u, v)
        group.turn_end(b, u, v)
        self.assertIsNone(group.incoming_damage(b, u, v, '攻击', 500, other_cast))
        self.assertIsNone(group.damage_bonus(b, u, v, c))
        self.assertFalse(group.reflect_status(b, u, v, '害怕'))
        group.leave(b, u, v, '主动')
        group.after_turn(b, u, v)
        self.assertEqual((c.crit, c.multiplier), (False, 1))
        self.assertEqual(before, (b.snapshot(), b.rng.getstate(), b.log, dict(u.temp)))

    def test_retirement_hooks_are_restricted_to_final_front_and_current_version(self):
        for sid in (1204, 1834, 2098, 2139, 1569):
            b, u, v = fixture(sid)
            part = group._BY_MARK[sid]
            with self.subTest(sid=sid), patch.object(part, 'defeated') as callback:
                b.trigger('defeated', u)
                u.hp = 0
                b.trigger('defeated', u)
                u.out = True
                for key in ('不触发遗愿', '消逝'):
                    with patch.dict(u.temp if key == '不触发遗愿' else u.memory, {key: 1}):
                        b.trigger('defeated', u)
                with patch.object(b, 'rules_version', 4):
                    b.trigger('defeated', u)
                with patch.object(b, 'experimental', False):
                    b.trigger('defeated', u)
                self.assertIsNone(trial_souls.get_hook(b, u, 'defeated'))
                b.trigger('defeated', u)
                callback.assert_called_once_with(b, u, v)
                b.index[0] = 1
                b.trigger('defeated', u)
                callback.assert_called_once()

    def test_one_paid_use_can_trigger_before_hit_and_one_landed_response(self):
        b, u, v = fixture(2098)
        part = group._BY_MARK[2098]
        move = next(m for m in v.skills.values() if m.attack)
        with patch.object(part, 'opponent_use') as paid, patch.object(part, 'on_attack') as landed:
            c = Cast(v, u, move, True, hits=4, damage=0)
            registry.opponent_use(b, c)
            registry.on_attack(b, c)
            paid.assert_called_once_with(b, u, v, c)
            landed.assert_called_once_with(b, u, v, c)
            for flags in ({'invalid': True}, {'missed': True}, {'bonus': True}):
                registry.on_attack(b, Cast(v, u, move, True, **flags))
            for actor in (u, v):
                with patch.object(actor, 'entries', actor.entries+1):
                    registry.opponent_use(b, c)
                    registry.on_attack(b, c)
            paid.assert_called_once()
            landed.assert_called_once()

    def test_extra_callbacks_require_the_exact_owner_and_cast(self):
        b, u, v = fixture(1959)
        c = Cast(u, v, next(m for m in u.skills.values() if m.attack), True)
        part = group._BY_MARK[1959]
        with patch.object(part, 'pre_use') as paid:
            group.pre_use(b, u, v, c)
            with patch.object(c, 'bonus', True):
                group.pre_use(b, u, v, c)
            with patch.object(v, 'entries', v.entries+1):
                group.pre_use(b, u, v, c)
            with patch.object(u, 'soul_eid', -1):
                group.pre_use(b, u, v, c)
            paid.assert_called_once_with(b, u, v, c)
        with patch.object(part, 'survive_damage') as survive:
            u.hp = 0
            self.assertIsNone(trial_souls.get_hook(b, u, 'survive_damage'))
            hook = trial_souls.get_hook(b, u, 'survive_damage', allow_dead=True)
            hook(b, u, v, '真实', 0, None)
            with patch.object(u, 'out', True):
                hook(b, u, v, '真实', 1, None)
            with patch.object(b, 'rules_version', 4):
                hook(b, u, v, '真实', 1, None)
            hook(b, u, v, '真实', 1, None)
            survive.assert_called_once_with(b, u, v, '真实', 1, None)

    def test_use_and_legacy_pre_use_cannot_spend_the_same_cast_twice(self):
        for sid in (1016, 1959, 2176, 1509, 1735):
            b, u, v = fixture(sid)
            move = next(m for m in u.skills.values() if m.attack)
            c = Cast(u, v, move, True)
            with self.subTest(sid=sid), patch.object(group._BY_MARK[sid], 'pre_use') as paid:
                group.use(b, u, v, c)
                group.pre_use(b, u, v, c)
                group.use(b, u, v, c)
                paid.assert_called_once_with(b, u, v, c)
                group.use(b, u, v, Cast(u, v, move, True))
                self.assertEqual(paid.call_count, 2)

    def test_retention_zero_is_a_valid_damage_result_and_has_no_second_debit(self):
        b, u, v = fixture(1959)
        u.hp = 1
        u.status.update(超频=4, 烧伤=4)
        with patch.object(b, 'rules_version', 4):
            self.assertIsNone(group.lethal_damage(b, u, v, '属性', 1, None))
        self.assertIsNone(group.lethal_damage(b, u, v, '真实', 0, None))
        self.assertTrue('烧伤' in u.status)
        self.assertEqual(group.lethal_damage(b, u, v, '属性', 1, None), 0)
        group.survive_damage(b, u, v, '属性', 1, None)
        self.assertEqual((u.hp, u.status), (1, {'超频': 4}))

    def test_dealt_event_reentry_and_early_exit_restore_listener(self):
        b, u, v = fixture(2028)
        part = group._BY_MARK[2028]
        def forward(*_):
            group.dealt_damage(b, u, v, '真实', 25, None)
            raise RuntimeError('test')
        with patch.object(part, 'dealt_damage', side_effect=forward) as called:
            with self.assertRaises(RuntimeError):
                group.dealt_damage(b, u, v, '固定', 10, None)
            self.assertNotIn('双龙结算中', u.temp)
            called.assert_called_once()
            group.dealt_damage(b, u, v, '固定', 0, None)
            before = v.hp
            v.hp = 0
            group.dealt_damage(b, u, v, '固定', 5, None)
            v.hp = before
            with patch.object(b, 'rules_version', 4):
                group.dealt_damage(b, u, v, '固定', 5, None)
            called.assert_called_once()

    def test_wrong_mark_owner_eid_inactive_or_fallen(self):
        for key, value in (('uid', 4258), ('soul', 1482), ('soul_eid', 0),
                           ('trial_only', False), ('hp', 0)):
            b, u, v = fixture(1569)
            setattr(u, key, value)
            self.assert_inert(b, u, v)
        b, u, v = fixture(1569)
        b.index[0] = 1
        self.assert_inert(b, u, v)

    def test_cast_belongs_to_exact_entry_and_original_target(self):
        b, u, v = fixture(2139)
        c = Cast(u, v, u.skills[35285], True, damage=300)
        b.index[1] = 1
        group.used(b, c)
        self.assertFalse(v.effects or b.front(1).effects)
        self.assertEqual(v.hp, v.maxhp)
        b.index[1] = 0
        v.entries += 1
        group.used(b, c)
        self.assertFalse(v.effects)
        v.entries -= 1
        u.entries += 1
        group.used(b, c)
        self.assertFalse(v.effects)
        group.used(b, Cast(u, v, c.move, True, damage=300))
        self.assertEqual((v.value('封属'), v.hp), (1, v.maxhp-120))

    def test_opponent_attack_targets_exact_entry_and_zero_damage_is_still_use(self):
        b, u, v = fixture(2139)
        move = next(m for m in v.skills.values() if m.attack)
        b.pp(u, -99)
        stale = Cast(v, u, move, False, missed=True)
        u.entries += 1
        group.opponent_used(b, u, stale)
        group.after_turn(b, u, v)
        self.assertFalse(any(u.pp.values()))
        group.opponent_used(b, u, Cast(v, u, move, False, invalid=True))
        group.after_turn(b, u, v)
        self.assertEqual(u.pp[35285], 8)


class PartyEffects(unittest.TestCase):
    def test_golden_immediate_weakening_query_and_elemental_loss_follow_current_pair(self):
        b, u, v = fixture(2098)
        p = b.teams[0][1]
        u.hp -= 4
        other = b.teams[1][1]
        group.element_loss(b, u, other, 4)
        group.element_loss(b, u, v, 0)
        self.assertEqual(u.hp, u.maxhp-4)
        group.element_loss(b, u, v, 4)
        self.assertEqual(u.hp, u.maxhp)
        self.assertLess(v.hp, v.maxhp)
        p.hp = 0
        self.assertFalse(group.immune(b, u, v, '弱化'))
        p.out = True
        before = b.snapshot(), b.rng.getstate(), list(b.log)
        self.assertTrue(group.immune(b, u, v, '弱化'))
        self.assertFalse(group.immune(b, u, v, '异常'))
        self.assertFalse(group.immune(b, u, other, '弱化'))
        self.assertEqual(before, (b.snapshot(), b.rng.getstate(), b.log))
        with patch.dict(p.memory, {'消逝': 1}):
            self.assertFalse(group.immune(b, u, v, '弱化'))

    def test_darkness_ticks_once_with_benched_source_and_dynamic_mature_effect(self):
        from pvp import soul_group_b_special as field

        b = Battle([4766, 3941], [3586], experimental=True)
        p, v = b.teams[0][1], b.front(1)
        v.memory['晦暗之因'] = 4
        b.pp(p, -1)
        before, planter = v.pp.copy(), p.pp.copy()
        field.team_after_turn(b, v)
        field.team_after_turn(b, v)
        self.assertEqual((v.memory['晦暗之因'], p.pp), (5, planter))
        self.assertEqual(v.pp, {mid: n-1 for mid, n in before.items()})
        self.assertEqual(field.heal_reduction(b, v), 25)
        self.assertEqual(field.heal_reduction(b, p), 0)
        with patch.dict(p.memory, {'消逝': 1}):
            self.assertEqual(field.heal_reduction(b, v), 0)
        v.memory.pop('晦暗之因')
        self.assertEqual(field.heal_reduction(b, v), 0)

    def test_tether_needs_source_and_skips_reflected_and_true_packets(self):
        from pvp import soul_group_b_special as field

        b = Battle([4766, 4125], [3586], experimental=True)
        u, v = b.front(0), b.front(1)
        v.charges['宙变之殢'] = 1
        self.assertEqual(field.received_damage(b, u, '固定', 100), 100)
        self.assertEqual(field.received_damage(b, u, '属性', 100, src=v), 50)
        self.assertEqual(field.received_damage(b, u, '真实', 100, src=v), 100)
        self.assertEqual(field.received_damage(b, u, '固定', 100, src=v, reflected=True), 100)
        self.assertEqual(field.received_damage(b, u, '固定', 100, src=u), 100)
        b.teams[0][1].memory['消逝'] = 1
        self.assertEqual(field.received_damage(b, u, '固定', 100, src=v), 100)

    def test_exile_excludes_only_voluntary_departure_and_always_leaves_one_choice(self):
        from pvp import soul_group_b_special as field

        for size in range(1, 7):
            team = [3586, 4766, 3673, 4903, 4422, 3056][:size]
            b = Battle([3986], team, experimental=True, seed=66)
            u, v = b.front(0), b.front(1)
            field.team_start(b, u)
            old = b.rng.getstate()
            field.team_start(b, u)
            self.assertEqual(b.rng.getstate(), old)
            b.turn += 1  # 399 is created after this turn's voluntary decision.
            available = [p for p in b.teams[1] if p is not v and field.can_switch_in(b, p)]
            removed = size - 1 - len(available)
            self.assertGreaterEqual(removed, int(size > 2))
            self.assertLessEqual(removed, max(0, min(size-2, 2 if size < 5 else 3)))
            self.assertEqual(len(b.choices(1)), size-1)
            b.turn += 1
            for p in b.teams[1]:
                p.reset_turn()
                self.assertTrue(field.can_switch_in(b, p))

    def test_bench_oracle_shield_strict_threshold_and_active_switch_only(self):
        from pvp import soul_group_b_special as field

        b = Battle([4766, dict(uid=3986, panel={'hp': 800})],
                   [3586, dict(uid=4766, panel={'hp': 1200})], experimental=True)
        u, p = b.teams[0]
        field.team_enter(b, u)
        u.reset_turn()
        field.team_enter(b, u)
        self.assertEqual(u.shield, 240)
        p.hp = 400
        self.assertFalse(field.protects_bench(b, p))
        p.hp -= 1
        self.assertTrue(field.protects_bench(b, p))
        self.assertEqual(b.pp(p, -1), -len(p.pp))
        p.memory['消逝'] = 1
        self.assertFalse(field.protects_bench(b, p))
        p.memory.pop('消逝')
        b.switch(1, 1, entering=True)
        v = b.front(1)
        field.team_enter(b, v)
        self.assertFalse(v.memory['神印'])
        b.switch(1, 0, entering=True)
        b.switch(1, 1)
        field.team_enter(b, v)
        self.assertEqual(v.memory['神印'], 1)
        field.team_finish(b, u)
        field.team_finish(b, u)
        self.assertEqual(v.hp, 1100)

    def test_golden_mark_consumes_on_a_real_replacement_even_when_clear_fails(self):
        from pvp import soul_group_b_special as field
        from pvp.settlement import count_survivors

        for effect, stages in ((True, False), (False, True), (True, True), (False, False)):
            b = Battle([4000, 4766, 3586], [3673], experimental=True)
            u, v = b.front(0), b.front(1)
            if effect:
                v.give('先制', 3)
            if stages:
                v.stages['def'] = 1
            u.hp = 0
            b.resolve_ko()
            self.assertEqual(count_survivors(p.info() for p in b.teams[0]), 3)
            b.step('switch:1', b.actions(1)[0])
            ally = b.front(0)
            field.team_enter(b, ally)
            self.assertNotIn('黄金万象', ally.marks)
            self.assertEqual(b.teams[0][2].marks['黄金万象'], 1)
            self.assertFalse(v.up or v.value('先制'))
            self.assertEqual(bool(ally.value('固有免控')), effect or stages)
            v.give('先制', 1)
            field.team_enter(b, ally)
            self.assertTrue(v.value('先制'))

    def test_alive_poet_blocks_only_bench_to_live_front(self):
        from pvp import soul_group_b_special as field

        b = Battle([3586, 4000], [3673, 4766], experimental=True)
        u, p = b.teams[0]
        v, q = b.teams[1]
        self.assertTrue(field.blocks_bench_target(b, p, u))
        self.assertTrue(field.blocks_bench_target(b, q, u))
        self.assertFalse(field.blocks_bench_target(b, v, u))
        self.assertFalse(field.blocks_bench_target(b, q, p))
        p.hp = 0
        self.assertFalse(field.blocks_bench_target(b, q, u))

    def test_frost_and_dragon_formula_queries_are_pure(self):
        from pvp import soul_group_b_special as field

        b, u, v = fixture(1971)
        u.memory['寂杀之魄'] = 2
        attack = next(m for m in v.skills.values() if m.attack)
        self.assertFalse(field.no_priority(b, v, attack, 1))
        v.status['烧伤'] = 2
        self.assertTrue(field.no_priority(b, v, attack, 2))
        self.assertFalse(field.no_priority(b, v, attack, 3))
        u.status['疲惫'] = 2
        before = b.snapshot(), b.rng.getstate(), list(b.log)
        self.assertTrue(field.no_priority(b, v, attack, 6))
        self.assertFalse(field.no_priority(b, v, attack, 7))
        self.assertFalse(field.no_priority(b, v, attack, -1))
        self.assertEqual(before, (b.snapshot(), b.rng.getstate(), b.log))
        b, u, v = fixture(1409)
        c = Cast(v, u, attack, True)
        self.assertIsNone(field.type_cap(b, c))
        u.status['烧伤'] = 2
        b.trigger('start', u)
        self.assertEqual(field.type_cap(b, c), 2)
        u.entries += 1
        self.assertIsNone(field.type_cap(b, c))

    def test_saint_first_idle_turn_caps_positive_attack_priority_once(self):
        from pvp import soul_group_b_special as field

        b, u, v = fixture(2121)
        group.enter(b, u, v)
        v.temp['使用技能'] = 1
        b.trigger('end', u)
        self.assertNotIn('圣光攻击先制上限', v.effects)
        v.reset_turn()
        b.trigger('end', u)
        self.assertFalse(v.value('圣光攻击先制上限'))
        v.turn += 1
        v.reset_turn()
        for m in v.skills.values():
            for value in (-1, 0, 1, 10):
                self.assertEqual(field.no_priority(b, v, m, value), m.attack and value > 0)
        b.trigger('end', u)
        v.turn += 1
        self.assertFalse(v.value('圣光攻击先制上限'))
        group.enter(b, u, v)
        u.entries += 1
        b.trigger('end', u)
        self.assertFalse(v.charges['圣光未用技能'] == u.entries)

    def test_confirmed_new_status_survives_same_phase_cleansing(self):
        from pvp import soul_group_b_special as field

        for immune in (False, True):
            b, u, v = fixture(2028)
            u.hp = 100
            field.status_event(b, u, '睡眠', immune=immune)
            group.start(b, u, v)
            group.turn_end(b, u, v)
            group.after_turn(b, u, v)
            self.assertEqual(u.hp, 100 if immune else 100+u.maxhp//5)
        for immune in (False, True):
            b, u, v = fixture(2121)
            group.enter(b, u, v)
            field.status_event(b, v if immune else u, '麻痹', immune=immune)
            v.give('增伤', 1)
            group.finish(b, u, v)
            group.after_turn(b, u, v)
            self.assertFalse(v.value('增伤'))

    def test_dark_reflection_replaces_only_the_active_rival_status(self):
        from pvp import soul_group_b_special as field

        b, u, v = fixture(1834)
        self.assertIsNone(field.reflect_as(b, u, v, '麻痹'))
        group.start(b, u, v)
        self.assertEqual(field.reflect_as(b, u, v, '麻痹'), '害怕')
        self.assertIsNone(field.reflect_as(b, u, u, '麻痹'))
        self.assertIsNone(field.reflect_as(b, u, b.teams[1][1], '麻痹'))
        u.turn += 2
        self.assertIsNone(field.reflect_as(b, u, v, '麻痹'))

    def test_dragons_protect_after_receipt_even_if_team_changes_front(self):
        from pvp import soul_group_b_special as field

        for status, dragon in (('臣服', '金祖之龍'), ('疲惫', '玄源之㡣')):
            for sacrificed in (True, False):
                b = Battle([4766, 4186, 3586], [3673], experimental=True)
                u, p, q = b.teams[0]
                p.memory[dragon+'阵亡'] = int(sacrificed)
                field.status_event(b, u, status, immune=True)
                self.assertFalse(field.blocks_status(b, u, status))
                field.status_event(b, u, status)
                self.assertEqual(field.blocks_status(b, u, '烧伤'), not sacrificed)
                b.switch(0, 2)
                self.assertEqual(field.blocks_status(b, q, '睡眠'), not sacrificed)
                self.assertFalse(field.blocks_status(b, b.front(1), '烧伤'))
                p.reset_turn()
                self.assertFalse(field.blocks_status(b, q, '睡眠'))

    def test_root_needs_a_landed_attack_not_full_suppression(self):
        b, u, v = fixture(1834)
        u.memory['秽黯之根'] = 1
        move = next(m for m in u.skills.values() if m.attack)
        group.used(b, Cast(u, v, move, True, hit_muted=True))
        self.assertEqual(v.hp, v.maxhp)
        group.used(b, Cast(u, v, move, True, hit_muted=True, raw=50))
        self.assertEqual(v.hp, v.maxhp-80)

    def test_pre_debit_pp_snapshot_beats_current_zero_or_free_use(self):
        b, u, v = fixture(2051)
        u.memory['旧日之晷'] = 1
        m = next(m for m in v.skills.values() if m.attack)
        v.last_move = m.id
        for before, after in ((2, 0), (1, 1)):
            c = Cast(v, u, m, True)
            c.pp_before_use = before
            v.pp[m.id] = after
            group.opponent_use(b, u, v, c)
            self.assertEqual(c.invalid, before == 1)

    def test_secondary_helpers_never_apply_to_standard_rules_or_an_old_trial(self):
        from pvp import soul_group_b_special as field

        for b in (Battle([3586], [4766]), Battle([3986, 4000], [4766, 3586],
                                                   experimental=True, rules_version=4)):
            u, v = b.front(0), b.front(1)
            v.give('命运之轮·易伤', 2, 30)
            v.give('倪克斯失先', 2)
            v.temp['神秘结界'] = 1
            c = Cast(u, v, next(m for m in u.skills.values() if m.attack), True)
            before = b.snapshot(), b.rng.getstate(), list(b.log)
            field.team_enter(b, u)
            field.team_start(b, u)
            field.team_finish(b, u)
            field.attacked(b, c)
            field.status_event(b, u, '麻痹')
            self.assertIsNone(field.reflect_as(b, u, v, '麻痹'))
            self.assertIsNone(field.type_cap(b, c))
            self.assertFalse(field.no_priority(b, v, c.move, 2))
            self.assertFalse(field.blocks_status(b, u, '疲惫'))
            self.assertTrue(field.can_switch_in(b, v))
            self.assertEqual(field.received_damage(b, v, '固定', 200), 200)
            self.assertEqual(before, (b.snapshot(), b.rng.getstate(), b.log))
