"""Checks that mechanics actually consume the pinned SeerAPI numbers."""
import json
import unittest
from tests.pvp import finish_replacement
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from pvp import Battle
from pvp.catalog import DEFAULT, effectiveness, profile, skill
from pvp.terms import combat, explain, references, skill_args, soul_args


class FullSnapshotTests(unittest.TestCase):
    def setUp(self):
        from tools import seerapi_snapshot
        self.api = seerapi_snapshot
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.index = dict(format='sharded-v1', resource_hash='v', shard_count=1,
                          by_id={'0': '0000', '8': '0000'},
                          shards={'0000': dict(path='id/shards/0000.json', count=2)})
        self.rows = {'0': {'id': 0}, '8': {'id': 8}}

    def write_table(self):
        base = self.root / 'battle_effect'
        (base / 'id/shards').mkdir(parents=True, exist_ok=True)
        (base / 'resource.hash').write_text('v', encoding='utf8')
        (base / 'id-index.json').write_text(json.dumps(self.index), encoding='utf8')
        (base / 'id/shards/0000.json').write_text(json.dumps(self.rows), encoding='utf8')

    def test_snapshot_checks_all_rows_including_zero_and_rejects_mixed_resources(self):
        self.write_table()
        self.assertEqual(self.api.read_resource(self.root, 'battle_effect'), self.rows)
        self.index['resource_hash'] = 'stale'
        self.write_table()
        with self.assertRaises(ValueError):
            self.api.read_resource(self.root, 'battle_effect')

    def test_bad_ids_incomplete_shards_and_paths_cannot_pass(self):
        for rows in ({'0': {'id': 0}}, {'0': {'id': False}, '8': {'id': 8}},
                     {'0': {'id': 0}, '8': {'id': 9}}, {**self.rows, '9': {'id': 9}}):
            with self.subTest(rows=rows):
                self.rows = rows
                self.write_table()
                with self.assertRaises(ValueError):
                    self.api.read_resource(self.root, 'battle_effect')
        self.index['shards']['0000']['path'] = '../untrusted.json'
        self.write_table()
        with self.assertRaises(ValueError):
            self.api.read_resource(self.root, 'battle_effect')

    def test_download_rejects_non_commit_arguments_before_network_or_writes(self):
        with patch.object(self.api.subprocess, 'run') as run:
            for ref in ('main', '--help', '../foo', '1'*39):
                with self.assertRaises(ValueError):
                    self.api.fetch(self.root / 'download', ref)
            with self.assertRaises(FileExistsError):
                self.api.fetch(self.root, 'a'*40)
            run.assert_not_called()

    def test_cached_snapshot_rechecks_contents_even_when_ids_are_unchanged(self):
        import hashlib
        self.write_table()
        blobs = {}
        for path in self.root.rglob('*'):
            if path.is_file():
                data = path.read_bytes()
                oid = hashlib.sha1(f'blob {len(data)}\0'.encode() + data).hexdigest()
                blobs[path.relative_to(self.root).as_posix()] = oid
        manifest = self.root / 'source-manifest.json'
        manifest.write_text(json.dumps(dict(commit='a'*40, blobs=blobs)), encoding='utf8')
        self.assertEqual(self.api.verify_manifest(self.root), 'a'*40)
        self.rows['8']['name'] = 'changed'
        self.write_table()
        with self.assertRaisesRegex(ValueError, '0000.json'):
            self.api.verify_manifest(self.root)

    def test_reverse_skill_index_keeps_duplicate_effects_and_unused_types(self):
        terms = {'5': dict(info='提升', args_num=3, skill=[{'id': 93}, {'id': 93}]),
                 '6': dict(info=None, args_num=0, skill=[])}
        skills = {'93': dict(skill_effect=[{'effect': {'id': 5}}]*2)}
        result = self.api.effect_index(skills, terms)
        self.assertEqual((result['5']['clauses'], result['5']['skills']), (2, 1))
        self.assertEqual(result['6']['clauses'], 0)
        terms['5']['skill'].pop()
        with self.assertRaisesRegex(ValueError, '5.*93'):
            self.api.effect_index(skills, terms)

    def test_soul_audit_separates_missing_effects_and_mismatched_arguments(self):
        def mark(args):
            return dict(effect=dict(effect={'id': 15}, effect_args=args))
        marks = {'1': {'effect': None}, '2': mark(None), '3': mark([3, 8]), '4': mark([0])}
        missing, mismatched = self.api.soul_issues(marks, {'15': {'args_num': 1}})
        self.assertEqual(missing, [1])
        self.assertEqual(mismatched, [(2, 15, 1, None), (3, 15, 1, [3, 8])])

    def test_changed_order_and_soul_args_stop_before_table_rebuild(self):
        refs = dict(skills={'9': [[2, [0]], [4, [10]]]}, hidden={'9': 3}, souls={'20': [7, [1]]})
        effects = [dict(effect={'id': 4}, args=[10]), dict(effect={'id': 2}, args=[0])]
        tables = dict(skill={'9': dict(skill_effect=effects, hide_effect={'id': 3})},
                      soulmark={'20': dict(effect=dict(effect={'id': 7}, effect_args=[True]))})
        with patch('pvp.terms.references', return_value=refs), patch.object(
                self.api.import_seerapi_combat, 'build') as build:
            with self.assertRaisesRegex(ValueError, '技能 9'):
                self.api.verify_bindings(self.root, tables)
            effects.reverse()
            with self.assertRaisesRegex(ValueError, '魂印 20'):
                self.api.verify_bindings(self.root, tables)
            build.assert_not_called()

    def test_effect_numbers_do_not_replace_parameter_validation_or_order(self):
        skills = {'15': {'skill_effect': [
            {'effect': {'id': 5}, 'args': [3, 100, -1]},
            {'effect': {'id': 5}, 'args': [2, 100, -1, 5, 100, -1]},
            {'effect': {'id': 7}, 'args': []}]}}
        types = {'5': {'args_num': 3}}
        self.assertEqual(self.api.argument_issues(skills, types),
                         [(15, 2, 5, 3, [2, 100, -1, 5, 100, -1]), (15, 3, 7, None, [])])

    def test_trial_probe_uses_legal_commands_and_preserves_unsupported_effects(self):
        cases = [(4500, 28328, 3), (4661, 37460, 1), (3541, 38372, 1), (2724, 17226, 1)]
        for uid, mid, steps in cases:
            with self.subTest(uid=uid, mid=mid):
                result = self.api.probe(uid, mid, self.root)
                self.assertEqual(result['steps'], steps)
                self.assertTrue(result['used'])
                self.assertEqual(references()['skills'][str(result['opponent_move'])], [])
                if uid == 3541:
                    from pvp.trial import missing
                    self.assertEqual(result['skipped'], list(missing(uid, mid)))
                    self.assertNotIn('1821', result['skipped'])
                    self.assertIn(1821, result['triggered'])
                    other = self.api.probe(uid, mid, self.root, foe=10008)
                    self.assertNotEqual(other['initiative'], result['initiative'])
                    self.assertIn(1821, other['triggered'])

    def test_triggered_requires_the_target_skill_and_side_not_just_a_log_line(self):
        base = dict(source=dict(side=0, uid=3541), skill=38372, triggered=True)
        def event(eid, **changes):
            return dict(base, seerapi=[dict(effect_id=eid)], **changes)
        rules = [event(1821), event(1821), event(1156, triggered=False),
                 event(1163, source=dict(side=1, uid=3541)), event(2458, skill=31661),
                 event(2459, source=dict(side=0, uid=2724)), base]
        self.assertEqual(self.api.triggered_effects(rules, 3541, 38372), [1821])


class CombatTables(unittest.TestCase):
    def test_entire_roster_is_covered_and_uses_the_skill_snapshot(self):
        table = combat()
        self.assertEqual(table['resource_hash']['skill'], references()['resource_hash']['skill'])
        known = set()
        for uid in DEFAULT:
            for row in profile(uid)['skills']:
                s = skill(uid, row['id'])
                known.add(str(s.id))
                category, tid, power, pp, accuracy, priority, sure, crit = table['skills'][str(s.id)]
                self.assertEqual((s.attack, s.special), (category != 4, category == 2))
                self.assertEqual((s.power, s.pp, s.accuracy, s.priority, s.sure, s.crit),
                                 (power, pp, accuracy / 100, priority, sure, (crit or 0) / 100))
                self.assertEqual(s.element, ''.join(table['elements'][str(i)] for i in table['combinations'][str(tid)]))
        self.assertEqual(set(table['skills']), known)
        self.assertEqual(len(known), 463)

    def test_relations_are_directed_and_include_zero(self):
        table = combat()
        keys = sorted(table['elements'], key=int)
        self.assertEqual(len(keys), 26)
        for key in keys:
            self.assertEqual([effectiveness(table['elements'][key], table['elements'][k]) for k in keys],
                             table['relations'][key])
        self.assertEqual((effectiveness('电', '地面'), effectiveness('地面', '电')), (0, 2))


class TermSourceTests(unittest.TestCase):
    def test_hit_suppression_respects_separate_skill_tags(self):
        b = Battle([4950], [dict(uid=4422, panel={'hp': 1400})], seed=5)
        u = b.front(0)
        u.charges['命中失效'] = 1
        u.hp = 100
        c = b.execute(u, 38567, True)
        self.assertGreater(c.damage, 0)
        self.assertEqual(c.multiplier, 1.5)  # 2588 iconHit excluded, soul bonus remains
        self.assertEqual(u.hp, min(u.maxhp, 100+c.damage))  # 2589 iconInherent
        b.front(1).hp = 0
        b.verdict(c)
        self.assertFalse(b.party[0].get('额外星皇'))  # 2584 iconHit

    def test_donghui_hit_suppression_removes_combo_and_ko_reward(self):
        b = Battle([4422], [4422])
        u = b.front(0)
        u.charges['命中失效'] = 1
        c = b.execute(u, 36147, True)
        self.assertEqual(c.hits, 1)
        self.assertFalse(u.up)
        b.front(1).hp = 0
        b.verdict(c)
        self.assertEqual(u.pp[36147], u.skills[36147].pp-1)

    def test_reentry_is_not_another_lead_trigger(self):
        b = Battle([3788, 4510], [4422], seed=1)
        self.assertEqual(b.front(1).value('禁换'), 1)
        b.step('switch:1', 28091)
        b.step(28318, 28091)
        finish_replacement(b)
        self.assertEqual((b.front(0).uid, b.front(0).entries), (3788, 2))
        self.assertFalse(b.front(1).value('禁换'))

    def test_provisional_starfire_branch_is_identified_in_audit(self):
        # Client 738 and 1861 use different terms. A real match is still needed.
        b = Battle([4950], [4422], audit=True)
        owner, foe = b.front(0), b.front(1)
        owner.give('星火', 4)
        b.execute(foe, 28091, True)
        b.turn += 1
        b.start()
        c = b.execute(foe, 36141, True)
        self.assertEqual(c.damage, 0)
        self.assertFalse(c.invalid)
        self.assertTrue(owner.value('星火'))
        self.assertTrue(any('待实战核对' in r['name'] for r in b.ledger.report(b)['rules']))
        self.assertIn('待实战核对', explain('skill', 36141))

    def test_bound_parameter_ranges(self):
        from pvp.skill_terms import special_args
        for sid, eid, bad in [(28091, 1419, [1, 6]), (29467, 2586, [2, 150]), (36139, 36, [106]),
                              (29467, 993, [1, 999]), (36146, 1206, [40, 10, 20])]:
            with self.subTest(sid=sid), patch.dict(references()['skills'], {str(sid): [[eid, bad]]}):
                with self.assertRaises(ValueError):
                    special_args(sid, eid)

    def test_query_distinguishes_metadata_binding_and_local_logic(self):
        self.assertIn('词条参数', explain('skill', 38567))
        self.assertIn('面板', explain('skill', 38567))
        self.assertIn('共享效果', explain('skill', 10713))
        self.assertIn('本地脚本', explain('skill', 37909))
        self.assertIn('护盾', explain('soul', 1639))
        self.assertIn('本地脚本', explain('soul', 2149))
        self.assertIn('抵挡', explain('soul', 728))

    def test_exact_effect_in_correct_namespace(self):
        self.assertEqual(skill_args(36147, 1737, 1), (40,))
        self.assertEqual(skill_args(36147, 1156, 0), ())
        self.assertEqual(soul_args(728, 1011, 6), (2, 1, 3, 50, 50, 1))
        for call, args in ((skill_args, (38236, 450, 0)), (skill_args, (36147, 1737, 2)),
                           (soul_args, (728, 1012, 6)), (soul_args, (36147, 1737, 1))):
            with self.subTest(args=args), self.assertRaises(ValueError):
                call(*args)

    def test_ambiguous_missing_or_bad_parameter_is_not_usable(self):
        for rows in ([], [[1737, [40]], [1737, [41]]], [[1737, [True]]], [[1737, ['40']]]):
            with self.subTest(rows=rows), patch.dict(references()['skills'], {'36147': rows}):
                with self.assertRaisesRegex(ValueError, '36147'):
                    skill_args(36147, 1737, 1)

    def test_changed_args_reach_combo_fixed_and_true_damage(self):
        rows = deepcopy(references()['skills']['36147'])
        dict(rows)[1737][0] = 41
        dict(rows)[1863][:] = [2, 3]
        with patch.dict(references()['skills'], {'36147': rows}):
            b = Battle([4422], [dict(uid=3586, panel={'hp': 2200})], audit=True)
            b.front(1).give('免固定', 1)
            c = b.execute(b.front(0), 36147, True)
            self.assertEqual(c.hits, 5)
            events = b.ledger.report(b)['events']
            self.assertEqual([(e['kind'], e['raw']) for e in events if e['kind'] in ('固定', '真实')],
                             [('固定', 41), ('真实', 41)])

    def test_rong_follows_effect_1549_for_next_attack(self):
        rows = deepcopy(references()['skills']['38567'])
        dict(rows)[1549][0] = 4
        with patch.dict(references()['skills'], {'38567': rows}):
            b = Battle([4950], [dict(uid=3586, panel={'hp': 1600})])
            u = b.front(0)
            b.execute(u, 38567, False)
            self.assertEqual(u.effects['攻击先制'].value, 4)


class HelperSequenceTests(unittest.TestCase):
    def setUp(self):
        self.b = Battle([4422], [4422], audit=True)
        self.u, self.v = self.b.front(0), self.b.front(1)

    def test_176_177_178_flat_then_percentage_then_cap(self):
        self.v.give('抵减', 1, 40)
        self.v.give('减伤', 1, .5)
        self.v.give('承伤上限', 1, 200)
        self.assertEqual(self.b.damage(self.u, self.v, 480, '攻击'), 200)
        self.assertEqual(self.b.damage(self.u, self.v, 240, '攻击'), 100)

    def test_output_cap_is_also_after_percentage_reduction(self):
        self.v.give('减伤', 1, .5)
        self.u.give('输出上限', 1, 150)
        self.assertEqual(self.b.damage(self.u, self.v, 400, '攻击'), 150)

    def test_180_before_181_conversion_does_not_spend_shield(self):
        self.v.hp -= 140
        self.v.shield = 90
        self.v.charges['攻击转化'] = 1
        self.assertEqual(self.b.damage(self.u, self.v, 100, '攻击'), 0)
        self.assertEqual((self.v.hp, self.v.shield), (self.v.maxhp - 40, 90))
        self.assertEqual(self.b.damage(self.u, self.v, 100, '攻击'), 10)
        self.assertEqual(self.v.shield, 0)

    def test_174_ordinary_first_strike_bonus_adds_to_other_boosts(self):
        b = Battle([3673], [dict(uid=4422, panel={'hp': 1600})], audit=True)
        b.front(0).give('增伤', 1, .5)
        c = b.execute(b.front(0), 32336, True)
        # 普通两项各 50% 累加，32336 首次使用的额外 25% 独立相乘。
        self.assertEqual(c.multiplier, (1+.5+.5)*1.25)

    def test_177_ordinary_percent_reduction_is_additive(self):
        b = Battle([4422], [3673])
        u, v = b.front(0), b.front(1)
        v.give('减伤', 1, .5)
        c = b.execute(u, 36141, True)
        self.assertEqual(c.damage, 0)

    def test_old_ancient_soul_cannot_deal_more_than_missing_hp(self):
        b = Battle([dict(uid=3524, soul=832)], [4422])
        u, v = b.front(0), b.front(1)
        u.last_move = 31565
        u.hp -= 19
        b.trigger('selected', u, 25892, 'wait')
        self.assertEqual((u.hp, v.hp), (u.maxhp, v.maxhp - 19))
