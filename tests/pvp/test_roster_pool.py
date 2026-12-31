"""Source-only consistency between the approved list and simulator picks."""
from collections import Counter
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from pvp import catalog
from pvp.draft.rules import DraftState
from tools import roster_pool


class ReserveRoster(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        report = roster_pool.build_pool()
        cls.members = {r['id']: r for r in report['members']}
        cls.pools = {k: set(v) for k, v in report['views'].items()}
        cls.report = report

    def test_union_matches_the_full_simulator_without_changing_standard(self):
        pools = self.pools
        standard = set(catalog.data())
        trial = set(catalog.data(experimental=True))
        self.assertEqual((len(standard), len(trial)), (24, 242))
        self.assertEqual(len(self.members), 242)
        self.assertEqual(len(self.report['members']), len(self.members))
        self.assertEqual(pools['reserve'], trial)
        self.assertEqual(pools['pending'], set())
        self.assertEqual(len(pools['expanded']), 122)
        self.assertEqual(pools['expanded'], {u for u, r in self.members.items()
                                             if r['source'].split('、')[0] in ('DeepSee-R', '圣皇榜补充', '12月补充名单', '新精灵')})
        self.assertEqual(Counter(r['source'].split('、')[0] for r in self.members.values()),
                         {'双榜及DeepSee-R': 113, '双榜': 7, 'DeepSee-R': 43, '圣皇榜补充': 1, '12月补充名单': 77, '新精灵': 1})
        self.assertEqual({i for i, r in self.members.items() if r['mode'] == '标准'}, standard)
        self.assertEqual({i for i, r in self.members.items() if r['mode'] == '试验'}, trial - standard - pools['expanded'])
        self.assertEqual({i for i, r in self.members.items() if r['mode'] == '扩展试验'}, pools['expanded'])

    def test_december_union_preserves_active_ids_and_separates_forms(self):
        old, listed, added = (self.pools[k] for k in ('legacy165', 'december', 'added'))
        self.assertEqual((len(old), len(listed), len(added)), (164, 222, 77))
        self.assertEqual(self.pools['supplement'], {4982})
        self.assertNotIn(4982, old | listed)
        self.assertIn(4982, self.pools['playable'])
        self.assertIsNone(self.members[4982]['cap'])
        self.assertEqual(old | listed | {4982}, self.pools['reserve'])
        self.assertEqual(listed - old, added)
        self.assertEqual(len(old & listed), 145)
        self.assertEqual({u for u in added if u in self.pools['banned']}, set())
        for uid, name in ((4646, '时钟试炼官·极'), (13311, '圣光灵神SP'), (3311, '圣光灵神'),
                          (4338, '星礼'), (4840, '霞冠·星礼'), (4532, '堕息·迹'),
                          (4373, '龙焉'), (4712, '龙琰'), (4911, '星光·艾欧丽娅')):
            self.assertIn(uid, listed)
            self.assertEqual(self.members[uid]['name'], name)
        self.assertFalse({3041, 4502, 3437, 4800} & listed)
        self.assertTrue({4502, 3437, 4800} <= old)
        self.assertEqual(len(self.pools['reserve']), 242)

    def test_two_forms_keep_their_own_id_and_status(self):
        pet = self.members[3665]
        self.assertEqual((pet['name'], pet['element']), ('厉魇魔王·咤克斯', '邪灵神秘'))
        self.assertEqual((pet['appearance_rank'], pet['ban_rank']), (92, 75))
        self.assertIn(3665, self.pools['onboard'])
        self.assertIn(3665, self.pools['playable'])
        self.assertEqual(self.members[4762]['name'], '湮灭之主·咤克斯')
        self.assertIn(4762, self.pools['playable'])
        with self.assertRaises(ValueError):
            DraftState(available=(3665,))
        self.assertEqual(DraftState(available=(3665,), experimental=True).available, (3665,))

    def test_season_is_an_empty_lineup_not_a_team(self):
        p = self.pools
        self.assertEqual(p['banned'], {4186, 4800, 4000})
        self.assertEqual(p['season'], p['reserve'] - p['banned'])
        self.assertEqual(p['playable'], p['season'] & catalog.data(experimental=True).keys())
        self.assertEqual(len(p['playable']), 239)
        self.assertEqual(Counter(r['cap'] for r in self.members.values()),
                         {0: 3, 2: 12, 3: 25, None: 202})
        self.assertIn(4496, p['season'] & p['expanded'])
        self.assertEqual(self.members[4496]['cap'], 3)

    def test_priority_covers_the_public_monthly_top_100(self):
        p = self.pools
        groups = [p[k] for k in ('verify', 'onboard', 'later', 'banned')]
        self.assertEqual(list(map(len, groups)), [87, 13, 139, 3])
        self.assertEqual(set().union(*groups), p['reserve'])
        self.assertTrue(p['verify'] <= p['playable'])
        self.assertTrue(p['onboard'] <= p['expanded'])
        rankings = json.loads(roster_pool.RANKINGS.read_text(encoding='utf8'))
        king = [g for g in rankings['by_tier'] if g['tier_name'] == '圣皇']
        for group in king:
            self.assertLessEqual({r['id'] for r in group['members']}, p['reserve'])
        month, = (g for g in king if g['seasonMode'] == 1)
        self.assertEqual(p['verify'] | p['onboard'], set(month['appearance_top100_ids']))
        self.assertTrue(all(12 not in ids for ids in p.values()))
        self.assertIn(4496, p['later'])  # Banned frequently, outside the appearance top 100.

    def test_bad_source_rows_cannot_silently_overwrite_a_pet(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / 'input.csv'
            for extra in ('3665,另一只,火,双榜', '0,未知,火,双榜', '20,,火,双榜'):
                with self.subTest(extra=extra):
                    path.write_text('精灵ID,精灵名称,属性,入池依据\n3665,厉魇魔王·咤克斯,邪灵神秘,圣皇榜补充\n'
                                    + extra + '\n', encoding='utf8')
                    with self.assertRaises(ValueError):
                        roster_pool.read_reserve(path)

    def test_plain_summary_includes_the_current_season_and_expansion(self):
        root = Path(__file__).resolve().parents[2]
        run = subprocess.run([sys.executable, '-B', '-S', '-X', 'utf8', '-m', 'tools.roster_pool'],
                             cwd=root, capture_output=True, encoding='utf8', check=True)
        self.assertIn(self.report['season'], run.stdout)
        self.assertIn('扩展试验 122 只', run.stdout)
        self.assertIn('尚不可选 0 只', run.stdout)

    def test_json_output_is_scoped_and_ranked(self):
        root = Path(__file__).resolve().parents[2]
        run = subprocess.run([sys.executable, '-B', '-S', '-X', 'utf8', '-m', 'tools.roster_pool',
                              '--json', '--view', 'onboard'], cwd=root, capture_output=True, encoding='utf8')
        self.assertEqual(run.returncode, 0, run.stderr)
        output = json.loads(run.stdout)
        self.assertEqual(set(output['views']), {'onboard'})
        self.assertEqual([r['id'] for r in output['members']], self.report['views']['onboard'])
        ranks = [r['appearance_rank'] for r in output['members']]
        self.assertEqual(ranks, sorted(ranks))
