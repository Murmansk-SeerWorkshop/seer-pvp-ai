"""Glossary 297 redirects an actual skill use without replacing a PP slot."""
import unittest
from unittest.mock import patch

from pvp import Battle, trial_effects, trial_souls
from pvp.catalog import skill


def pair(owner=4422, *, version=5, target=4808, **kwargs):
    b = Battle([dict(uid=owner, panel={'hp': 12000}, **kwargs), 4946],
               [dict(uid=target, panel={'hp': 16000}), 3056],
               rules_version=version, experimental=True, audit=True, seed=2)
    u, v = b.front(0), b.front(1)
    u.memory['入魅'] = 1
    return b, u, v


class EnchantedMove(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(trial_souls, 'get_hook', return_value=None, create=True))
        self.enterContext(patch.object(trial_effects, 'events', return_value=None, create=True))

    def test_query_preserves_slots_rng_pp_and_marker_and_excludes_original_priority(self):
        b, u, v = pair()
        u.give('攻击先制', 1, 2)
        state = b.snapshot(), b.rng.getstate(), b.log[:]
        for mid in u.skills:
            self.assertEqual(b.effective_move(u, mid), skill(4808, 13749, experimental=True))
            self.assertEqual(b.priority(0, mid), 2)
        self.assertEqual((b.snapshot(), b.rng.getstate(), b.log), state)
        u.give('失先', 1)
        self.assertEqual(b.priority(0, 36141), 0)
        b.switch(1, 1)
        self.assertEqual(b.effective_move(u, 36141), u.skills[36141])
        self.assertEqual(u.memory['入魅'], 1)
        b.switch(1, 0)
        self.assertEqual(b.effective_move(u, 36141).id, 13749)

    def test_actual_move_uses_the_selected_slot_and_only_450_once(self):
        for mid in (36141, 28090, 36147):
            b, u, v = pair()
            b.set_hp(u, 9000, '消耗')
            before = u.pp.copy()
            original = u.skills.copy()
            c = b.execute(u, mid, True)
            self.assertEqual((c.original_id, c.id, c.hits, c.power, c.damage), (mid, 13749, 1, 0, 0))
            self.assertTrue(c.move.attack)
            self.assertFalse(c.move.special or c.move.fifth or c.move.sure)
            self.assertFalse(u.memory['入魅'] or u.value('大雨'))
            self.assertEqual((u.last_move, u.uses[mid], u.uses[13749]), (mid, 1, 0))
            before[mid] -= 1
            self.assertEqual((u.pp, u.skills), (before, original))
            self.assertTrue(88 <= u.hp-9000 <= 331)
            self.assertEqual(v.hp, v.maxhp)
            report = b.ledger.report(b)
            self.assertEqual([(e['move'], e['skill']) for e in report['pp']], [(mid, 13749)])
            heals = [e for e in report['events'] if e['recovered']]
            self.assertEqual([(e['skill'], e['recovered']) for e in heals], [(13749, u.hp-9000)])
            self.assertFalse(any(e['residual'] for e in report['net']))
            self.assertIn('使用 摸摸', ' '.join(b.log))
            self.assertNotIn('使用 ' + u.skills[mid].name, ' '.join(b.log))
            self.assertEqual(b.effective_move(u, mid), original[mid])

    def test_actual_invalid_missed_and_hit_muted_spend_without_recovery(self):
        for flag in ('invalid', 'missed', 'muted'):
            b, u, v = pair()
            b.set_hp(u, 9000, '消耗')
            if flag == 'invalid':
                v.give('免攻', 1)
            elif flag == 'missed':
                v.temp['闪避'] = 1
            else:
                u.charges['命中失效'] = 1
            pp = u.pp[36147]
            c = b.execute(u, 36147, True)
            self.assertEqual((c.invalid, c.missed, c.hit_muted),
                             (flag == 'invalid', flag == 'missed', flag == 'muted'))
            self.assertEqual((c.id, u.hp, u.pp[36147], u.memory['入魅']), (13749, 9000, pp-1, 0))

    def test_blocked_before_use_keeps_marker_no_pp_is_paid_and_an_inactive_enemy_pauses_it(self):
        b, u, v = pair()
        mid = 36141
        pp = u.pp[mid]
        u.status['睡眠'] = b.turn+1
        self.assertIsNone(b.execute(u, mid, True))
        self.assertEqual((u.pp[mid], u.memory['入魅']), (pp, 1))
        u.status.clear()
        u.pp[mid] = 0
        self.assertIsNone(b.execute(u, mid, True))
        self.assertEqual((u.uses[mid], u.memory['入魅']), (0, 1))
        u.pp[mid] = pp
        b.switch(1, 1)
        self.assertEqual(b.execute(u, mid, True).id, mid)
        self.assertEqual(u.memory['入魅'], 1)
        b.switch(1, 0)
        self.assertEqual(b.execute(u, mid, True).id, 13749)
        self.assertEqual((u.uses[mid], u.pp[mid], u.memory['入魅']), (2, pp-2, 0))

    def test_user_benefits_survive_but_inherent_pierce_does_not(self):
        b, u, v = pair(4125)
        v.give('免攻', 1)
        c = b.execute(u, 38247, True)  # 699 is on the original move.
        self.assertTrue(c.invalid)
        self.assertFalse(c.pierce)
        u.memory['入魅'] = 1
        u.charges['穿免攻'] = 1
        u.give('必中', 1)
        v.temp['闪避'] = 1
        c = b.execute(u, 38247, True)
        self.assertTrue(c.pierce)
        self.assertFalse(c.invalid or c.missed or u.charges['穿免攻'])

    def test_zero_pp_soul_reads_the_slot_and_does_not_add_13749_to_inventory(self):
        b, u, v = pair(4661)
        u.pp[37460] = 0
        c = b.execute(u, 37460, True)
        self.assertEqual((c.id, u.pp[37460], u.temp['零气'], u.memory['万相乖离']), (13749, 0, 1, 1))
        self.assertNotIn(13749, u.pp)

    def test_one_pp_and_repeat_uses_do_not_grant_a_fresh_forty_pp_slot(self):
        b, u, v = pair()
        u.pp[28090] = 1
        u.pp[36147] = 1
        for mid in (28090, 36147):
            for _ in range(3):
                self.assertIn(mid, b.actions(0))
                self.assertNotIn(13749, b.actions(0))
                self.assertEqual(b.effective_move(u, mid).id, 13749)
            c = b.execute(u, mid, True)
            self.assertEqual((c.id, c.original_id, u.pp[mid]), (13749, mid, 0))
            self.assertNotIn(mid, b.actions(0))
            u.memory['入魅'] = 1
            self.assertIsNone(b.execute(u, mid, True))
            self.assertEqual(u.memory['入魅'], 1)
        self.assertEqual([(r['move'], r['before'], r['after']) for r in b.ledger.report(b)['pp']],
                         [(28090, 1, 0), (36147, 1, 0)])

    def test_switching_out_preserves_the_mark_without_transferring_it_to_a_teammate(self):
        b, u, v = pair()
        b.switch(0, 1)
        self.assertFalse(b.front(0).memory['入魅'])
        self.assertNotEqual(b.effective_move(b.front(0), 38536).id, 13749)
        b.switch(0, 0)
        self.assertEqual(b.execute(u, 28090, True).id, 13749)
        self.assertFalse(u.memory['入魅'])

    def test_rechecks_current_opponent_after_commands_and_never_exposes_the_slot_in_usage_text(self):
        for depart in (True, False):
            b, u, v = pair()
            u.pp[28090] = 1
            original = u.skills[28090]
            logs = b.step(28090, 'switch:1' if depart else 29127)
            self.assertEqual(u.memory['入魅'], int(depart))
            expected = original.name if depart else '摸摸'
            self.assertIn(f'我方 {u.name} 使用 {expected}', logs)
            self.assertNotIn(f'我方 {u.name} 使用 '+('摸摸' if depart else original.name), logs)
            self.assertEqual(u.pp[28090], 0)
            self.assertFalse(any(e['residual'] for e in b.ledger.report(b)['net']))

    def test_ancient_type_comparison_tracks_the_attack_and_not_the_status_slot(self):
        b, u, v = pair(3524)
        u.last_move = 38074
        self.assertEqual(b.priority(0, 25892), 1)
        b.execute(u, 25892, True)
        self.assertEqual(u.last_move, 25892)
        self.assertEqual(b.priority(0, 38074), u.skills[38074].priority+1)
        b.execute(u, 25892, True)
        self.assertEqual(b.priority(0, 38074), u.skills[38074].priority)

    def test_2326_only_the_actual_replacement_is_marked(self):
        b = Battle([4808], [4422, 3056, 4946], experimental=True, seed=2)
        b.party[1]['后继入魅'] = 1
        b.ko(b.front(0), b.front(1))
        b.resolve_ko()
        self.assertEqual(b.pending, (1,))
        self.assertEqual(b.party[1]['后继入魅'], 1)
        b.step(b.actions(0)[0], 'switch:2')
        self.assertEqual([u.memory['入魅'] for u in b.teams[1]], [0, 0, 1])
        self.assertNotIn('后继入魅', b.party[1])
        self.assertEqual(b.effective_move(b.front(1), 38536).id, 13749)

    def test_natural_13749_is_not_a_transformation_and_older_replays_skip_it(self):
        b, u, v = pair(4808, moves=[13749, 29127, 29128, 38054])
        del u.memory['入魅']
        c = b.execute(u, 13749, True)
        self.assertIsNone(c.original_id)
        self.assertEqual((c.id, u.pp[13749]), (13749, 39))
        for version in range(1, 5):
            b, u, v = pair(version=version)
            c = b.execute(u, 36147, True)
            self.assertEqual((c.id, u.memory['入魅']), (36147, 1))
            self.assertIsNone(c.original_id)
