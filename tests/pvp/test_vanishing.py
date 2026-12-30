"""Glossary 239. A vanished slot remains addressable for playback only."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from pvp import items
from pvp.session import Match, canonical


POTION = 'item:300701'
SACRIFICE = dict(uid=4643, moves=[37350, 28722, 28723, 37352])


class DepartureTests(unittest.TestCase):
    def play(self, left, right, *commands, **settings):
        if any(action in items.COMMANDS for pair in commands for action in pair):
            settings.setdefault('inventory', items.practice_inventory())
        game = Match(left, right, **settings)
        b = game.battle
        for pair in commands:
            for side, command in enumerate(pair):
                self.assertIn(command, b.actions(side))
            game.play(*pair)
        with TemporaryDirectory() as folder:
            path = Path(folder)/'replay.json'
            game.save(path)
            other = Match.replay(json.loads(path.read_text(encoding='utf8')),
                                 experimental=b.experimental).battle
        self.assertEqual(canonical(b.snapshot()), canonical(other.snapshot()))
        self.assertEqual(b.rng.getstate(), other.rng.getstate())
        return game

    def vanished(self, game, side=1):
        u = game.battle.teams[side][0]
        self.assertTrue(u.out and u.memory['消逝'])
        self.assertEqual((u.hp, u.maxhp), (0, 0))
        return u

    def test_2072_keeps_law_but_cannot_exchange_pp_with_vanished_predecessor(self):
        for version, blessing, pp in ((4, 1, 0), (5, 0, 5)):
            with self.subTest(version=version):
                game = self.play([SACRIFICE, 3711], [dict(uid=3711, soul=987)],
                                 (37350, 32518), seed=3, rules_version=version)
                self.assertEqual(self.vanished(game, 0).memory['琼华之庇'], blessing)
                new = game.battle.front(0)
                self.assertEqual(new.memory['宁界之律'], 4)
                self.assertEqual(list(new.pp.values()), [20, pp, pp, pp, 0])
                self.assertEqual(game.battle.previous[0], 0)

    def test_type_selection_ignores_vanished_enemy(self):
        for version, expected in ((4, 1), (5, .5)):
            game = self.play([3711], [SACRIFICE, 3056], (29299, 37350), (38317, 19366),
                             rules_version=version)
            self.vanished(game)
            hit = next(e for e in game.steps[-1]['trace']['events']
                       if e['kind'] == '攻击' and e['skill'] == 38317)
            self.assertEqual(hit['formula']['factor'], expected)

    def test_1724_protection_survives_ordinary_ko_only(self):
        fallen = self.play([4950, 3432], [dict(uid=4500, panel={'hp': 60}), 3056],
                           (38567, POTION), (38567, POTION), inventory=[{}, {300701: 2}]).battle
        self.assertTrue(fallen.teams[1][0].out)
        self.assertEqual(fallen.teams[1][0].maxhp, 60)
        self.assertTrue(fallen.bench_safe(fallen.teams[0][1]))
        game = self.play([4661, 3432], [4500, 3432], (37460, POTION), (37460, 'item:300749'))
        self.vanished(game)
        self.assertFalse(game.battle.bench_safe(game.battle.teams[0][1]))

    def test_849_bench_damage_returns_after_dragon_vanishes(self):
        game = self.play([4661, 3550], [4500, 2724, 3432], (37460, POTION),
                         (37460, 'item:300749'), ('switch:1', 'switch:1'),
                         ('wait', 17226), experimental=True)
        self.vanished(game)
        p = game.battle.teams[1][2]
        self.assertEqual(p.maxhp - p.hp, p.maxhp // 3)

    def test_487_five_laws_no_longer_protect_bench(self):
        game = self.play([4661], [dict(uid=3711, panel={'hp': 100}), 3432, 3056],
                         (POTION, 'switch:1'), ('item:300749', 'switch:0'),
                         (37460, 'item:300750'), (37460, 'switch:1'))
        self.assertEqual(self.vanished(game).memory['宁界之律'], 5)
        self.assertFalse(game.battle.bench_safe(game.battle.teams[1][2]))

    def test_2584_can_grant_new_star_aid(self):
        game = self.play([4661, dict(uid=3056, panel={'hp': 100})],
                         [dict(uid=3291, panel={'hp': 100}), 4950],
                         (37460, POTION), ('switch:1', 'switch:1'), ('wait', 38567), ('item:300750', 38567))
        self.vanished(game)
        self.assertTrue(game.battle.teams[0][1].out)
        self.assertTrue(game.battle.party[1].get('额外星皇'))

    def test_4930_existing_mark_expires_and_vanished_owner_cannot_renew_it(self):
        game = self.play([4661], [dict(uid=4930, panel={'hp': 100}), 3056],
                         (37460, POTION), (POTION, 'switch:1'), ('wait', POTION), *[(POTION, POTION)]*3, (37458, POTION),
                         inventory=[{300701: 4}, {300701: 6}])
        self.vanished(game)
        self.assertEqual(game.steps[0]['state']['party'][1]['金之肃革'], 5)
        self.assertEqual(game.battle.party[1]['金之肃革'], 5)
        self.assertEqual(list(game.battle.front(1).pp.values()), [0]*5)

    def test_2038_vanished_users_last_turn_does_not_block_verse(self):
        game = self.play([4853], [SACRIFICE, 2724, 3432], (29216, 37350),
                         (29216, 'switch:1'), ('wait', 'switch:2'), experimental=True)
        self.assertFalse(self.vanished(game).temp['使用技能'])
        self.assertEqual(game.battle.front(0).memory['唱词2374'], 1)

    def test_1972_vanished_opponents_past_status_attempt_does_not_block_healing(self):
        for move in (37353, 37349):
            game = self.play([dict(uid=4661, panel={'hp': 900}), 4761],
                             [dict(uid=4643, panel={'hp': 200}), 2724],
                             (37460, move), ('switch:1', 'switch:1'), ('wait', 17226), experimental=True)
            self.assertFalse(self.vanished(game).attempts)
            self.assertEqual(game.battle.front(0).hp, 375)

    def test_blue_scale_breaks_2122_cover_and_pays_pp_once(self):
        for version, marker, pp in ((4, 1, 19), (5, 0, 20)):
            game = self.play([3613], [4500], (37193, 28327), rules_version=version)
            u = game.battle.front(0)
            self.assertEqual((u.cover, u.charges['琼林'], u.pp[37193]), (0, marker, pp))
        game = self.play([dict(uid=3613, moves=[37193, 32042, 26131, 37194], panel={'hp': 3000})],
                         [dict(uid=4500, panel={'hp': 3000})], (37193, 36632), (32042, 36632))
        u = game.battle.front(0)
        self.assertEqual((u.cover, u.charges['琼林'], u.pp[37193], u.pp[32042]), (0, 0, 20, 19))
