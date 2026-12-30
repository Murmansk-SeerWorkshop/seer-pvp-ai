"""Inventory is per side. A potion consumes one decision, never a skill use."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from pvp.snapshot import fork
from pvp.engine import Battle
from pvp.session import Match, describe


def make(inventory=None, **kwargs):
    from pvp.items import practice_inventory
    return Battle([dict(uid=4950, panel={'hp': 1200}), 4422],
                  [dict(uid=4950, panel={'hp': 1200}), 4422],
                  inventory=practice_inventory() if inventory is None else inventory,
                  audit=True, **kwargs)


class BattleItems(TestCase):
    def test_old_battles_and_missing_inventory_do_not_add_actions(self):
        for version in range(1, 6):
            b = Battle([4950], [4422], rules_version=version)
            self.assertTrue(all(isinstance(a, int) for a in b.actions(0)))
            self.assertFalse(any('药剂' in key for key in b.party[0]))
            if version < 5:
                with self.assertRaises(ValueError):
                    make(rules_version=version)

    def test_reject_ambiguous_unknown_and_impossible_counts(self):
        for bad in ([], {}, [{}, {}, {}], [{}], [1, {}],
                    [{300749: -1}, {}], [{300749: 6}, {}], [{300701: 100}, {}],
                    [{'300749': 1, 300749: 2}, {}], [{True: 1}, {}],
                    [{'0300749': 1}, {}], [{300701: True}, {}],
                    [{300749: 1.5}, {}], [{12345: 1}, {}]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                make(bad)

    def test_pp_and_hp_recovery_cap_independently_without_swapping_bodies(self):
        from pvp.items import remaining
        b = make()
        u = b.front(0)
        u.hp = 1110
        u.pp.update({29466: 0, 29467: 4, 38566: 6, 38568: 0})
        reserve = u.reserve.info()
        self.assertIn('全能恢复', describe(b, 0, 'item:300701'))
        b.step('item:300701', 'item:300751')
        self.assertEqual(u.hp, 1200)
        self.assertEqual(u.pp, {29466: 3, 29467: 5, 38566: 9, 38568: 3, 38567: 5})
        self.assertEqual(u.reserve.info(), reserve)
        self.assertFalse(u.last_move)
        self.assertFalse(u.uses)
        self.assertEqual(remaining(b, 0)[300701], 0)
        self.assertEqual(remaining(b, 1)[300701], 1)
        self.assertNotIn('item:300701', b.actions(0))
        self.assertFalse(any(r['reason'] == '出招' for r in b.ledger.report(b)['pp']))
        self.assertFalse(any(r['residual'] for r in b.ledger.report(b)['net']))

    def test_status_cure_is_not_stage_reset(self):
        b = make()
        u, v = b.front(0), b.front(1)
        for pet in (u, v):
            pet.hp = 500
            pet.status.update({'麻痹': 4, '臣服': 4})
            pet.stages.update(atk=-2, spa=2)
            pet.pp[38566] = 0
        b.step('item:300749', 'item:300750')
        self.assertEqual((u.hp, u.pp[38566], u.stages['atk'], u.stages['spa']), (670, 0, -2, 2))
        self.assertFalse(u.status)
        self.assertEqual((v.hp, v.pp[38566], v.stages['atk'], v.stages['spa']), (500, 5, 0, 2))
        self.assertEqual(set(v.status), {'麻痹', '臣服'})

    def test_item_does_not_cast_or_respond_to_starfire_and_resolves_before_attack(self):
        b = make()
        u, v = b.front(0), b.front(1)
        u.hp = 1
        u.give('禁换', 2)
        u.status['瘫痪'] = 3
        v.give('星火', 3)
        self.assertIn('item:300751', b.actions(0))
        b.step('item:300751', 38567)
        trace = b.ledger.report(b)
        self.assertEqual(b.initiative, (1, 0))
        self.assertEqual((trace['events'][0]['kind'], trace['events'][0]['after']), ('恢复', 331))
        self.assertNotIn('星火抑制', u.effects)
        self.assertEqual([p['move'] for p in trace['pp'] if p['reason'] == '出招'], [38567])
        self.assertFalse(any(x['residual'] for x in trace['net']))

    def test_depleted_inventory_does_not_leak_to_the_other_player_or_search(self):
        from pvp.items import remaining
        b = make([{'300750': 1}, {}])
        original, state = b.snapshot(), b.rng.getstate()
        self.assertNotIn('item:300750', b.actions(1))
        self.assertIn('item:300750', b.actions(0))
        clone = fork(b, 204)
        clone.step('item:300750', 'switch:1')
        self.assertEqual(remaining(clone, 0)[300750], 0)
        self.assertEqual(remaining(b, 0)[300750], 1)
        for cmd in ('item:300701', 'item:3000750', 'item:-1', 'item:300750:1', 300750):
            with self.assertRaises(ValueError):
                b.step(cmd, 'switch:1')
            self.assertEqual((b.snapshot(), b.rng.getstate()), (original, state))

    def test_out_of_pp_no_stock_and_knockout(self):
        b = make([{'300750': 1}, {}])
        u = b.front(0)
        for mid in u.pp:
            u.pp[mid] = 0
        self.assertIn('item:300750', b.actions(0))
        b.pending = (0,)
        self.assertEqual(b.actions(0), ['switch:1'])
        self.assertNotEqual(b.actions(1), ['wait'])
        with self.assertRaises(ValueError):
            b.step('item:300750', 'wait')
        b.done = True
        self.assertEqual(b.actions(0), [])

    def test_inventory_is_shared_with_bench_and_survives_save_replay(self):
        from pvp.items import remaining
        inv = [{300749: 2}, {'300750': 1}]
        m = Match([4950, 4422], [4950, 4422], inventory=inv)
        inv[0].clear()
        m.play('item:300749', 'switch:1')
        m.play('switch:1', 'item:300750')
        m.play('item:300749', 'switch:0')
        self.assertEqual(remaining(m.battle, 0)[300749], 0)
        with TemporaryDirectory() as root:
            p = Path(root) / 'battle.json'
            m.save(p)
            data = json.loads(p.read_text(encoding='utf8'))
        replay = Match.replay(data)
        self.assertEqual(replay.battle.snapshot(), m.battle.snapshot())
        self.assertEqual(replay.setup, m.setup)
        data['setup']['inventory'][0]['300749'] = 3
        with self.assertRaises(ValueError):
            Match.replay(data)


class ReversePotion(TestCase):
    """28383 / 69. The first turn is a real cast against a standard combatant."""

    def opener(self, *, hp=700, right=None, count=2):
        from pvp.items import practice_inventory
        inv = practice_inventory()
        inv[0][300701] = inv[1][300701] = count
        game = Match([dict(uid=4532, panel={'hp': 3000, 'spe': 950})],
                     [dict(uid=3432, panel={'hp': hp, 'spe': 70}), *(right or ())],
                     experimental=True, inventory=inv)
        game.play(28383, 38551)
        u = game.battle.front(1)
        self.assertTrue(u.value('体力药剂反转'))
        self.assertEqual((u.hp, u.pp[38551]), (hp, 19))
        return game

    def test_nominal_healing_reverses_at_full_hp_other_properties_are_independent(self):
        for ident, cost, pp in ((300701, 150, 20), (300749, 170, 19),
                                (300750, 0, 20), (300751, 330, 19)):
            with self.subTest(ident=ident):
                game = self.opener()
                b, action = game.battle, f'item:{ident}'
                self.assertEqual('反转' in describe(b, 1, action), bool(cost))
                game.play('item:300750', action)
                u = b.front(1)
                self.assertEqual((u.hp, u.pp[38551]), (700-cost, pp))
                self.assertEqual(b.party[1][action], int(ident == 300701))
                trace = game.steps[-1]['trace']
                self.assertFalse(any(e['residual'] for e in trace['net']))
                losses = [e for e in trace['events'] if e['kind'] == '扣除体力']
                self.assertEqual([e['loss'] for e in losses], [cost] if cost else [])
                self.assertFalse(any(r['reason'] == '出招' for r in trace['pp']))
                with TemporaryDirectory() as folder:
                    path = Path(folder)/'match.json'
                    game.save(path)
                    replay = Match.replay(json.loads(path.read_text('utf8')), experimental=True)
                    self.assertEqual(replay.battle.snapshot(), b.snapshot())
                    self.assertEqual(replay.battle.rng.getstate(), b.rng.getstate())

    def test_lethal_reversal_stops_attack_and_preserves_manual_replacement(self):
        game = self.opener(hp=100, right=[4510, 3056])
        b = game.battle
        before = b.front(0).pp[36748]
        game.play(36748, 'item:300751')
        self.assertEqual(b.pending, (1,))
        self.assertEqual(b.party[1]['item:300751'], 0)
        self.assertEqual(b.front(0).pp[36748], before)
        debit = next(e for e in game.steps[-1]['trace']['events'] if e['kind'] == '扣除体力')
        self.assertEqual((debit['raw'], debit['loss']), (330, 100))
        self.assertEqual(b.actions(1), ['switch:1', 'switch:2'])
        game.play(b.actions(0)[0], 'switch:1')
        self.assertNotIn('反转', describe(b, 1, 'item:300701'))

    def test_reversed_ailment_cure_and_independent_stage_reset(self):
        b = self.opener().battle
        u = b.front(1)
        u.status['麻痹'] = 8
        u.stages['atk'] = -3
        u.shield = u.cover = 44
        b.step('item:300701', 'item:300749')
        self.assertNotIn('麻痹', u.status)
        self.assertEqual((u.hp, u.shield, u.cover, u.stages['atk']), (530, 44, 44, -3))
        b.step('item:300701', 'item:300750')
        self.assertEqual((u.hp, u.stages['atk']), (530, 0))

    def test_five_rounds_and_purge_then_recover_normally(self):
        game = self.opener(hp=1500, count=7)
        b = game.battle
        for turn in range(2, 8):
            self.assertEqual('反转' in describe(b, 1, 'item:300701'), turn <= 6)
            game.play('item:300701', 'item:300701')
        self.assertEqual(b.front(1).hp, 1500 - 5*150 + 150)
        b = self.opener().battle
        u = b.front(1)
        self.assertTrue(b.purge(u))
        u.hp = 300
        b.step('item:300701', 'item:300701')
        self.assertEqual(u.hp, 450)

    def test_410_recovery_may_hide_reversal_in_final_bar(self):
        from pvp.items import practice_inventory
        game = Match([4532], [dict(uid=3056, panel={'hp': 700})], inventory=practice_inventory(),
                     experimental=True)
        game.play(28383, 19366)
        game.play('item:300750', 'item:300701')
        events = game.steps[-1]['trace']['events']
        self.assertEqual([(e['phase'], e['after']) for e in events if e['target']['side'] == 1],
                         [('使用药剂', 550), ('回合结束后', 700)])
